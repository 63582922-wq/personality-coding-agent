from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from .schemas import (
    LifeSimBranchBody,
    LifeSimDiffResponse,
    LifeSimListResponse,
    LifeSimResultResponse,
    LifeSimRunResponse,
    LifeSimStartBody,
    LifeSimStartResponse,
)
from .seed import build_seed_from_xgbm_payload
from .llm import chat as llm_chat
from .storage import LifeSimStore, gen_run_id


def _data_dir() -> Path:
    import os

    base = os.environ.get("XGBM_DATA_DIR")
    if base and base.strip():
        return Path(base.strip())
    return Path(__file__).resolve().parents[1] / "data"


store = LifeSimStore(_data_dir())


router = APIRouter(prefix="/api/life-sim", tags=["life-sim"])


def _compute_eta_seconds(
    *,
    progress: float,
    started_at: Optional[int],
    created_at: Optional[int],
    now: int,
) -> Optional[int]:
    base = started_at if started_at is not None else created_at
    if base is None:
        return None
    if progress <= 0.02:
        return None
    elapsed = max(0, now - int(base))
    if elapsed < 3:
        return None
    total = int(elapsed / max(1e-6, float(progress)))
    remain = max(0, total - elapsed)
    if remain > 24 * 3600:
        return None
    return remain


def _queue_stats(run_id: str) -> Tuple[Optional[int], Optional[int], Optional[str]]:
    with store.connect() as conn:
        row = conn.execute("SELECT created_at FROM life_sim_runs WHERE run_id = ?", (run_id,)).fetchone()
        if not row:
            return None, None, None
        created_at = int(row["created_at"])
        qsize = conn.execute("SELECT COUNT(1) AS c FROM life_sim_runs WHERE status='queued'").fetchone()
        size = int(qsize["c"] or 0)
        qpos = conn.execute(
            "SELECT COUNT(1) AS c FROM life_sim_runs WHERE status='queued' AND created_at <= ?",
            (created_at,),
        ).fetchone()
        pos = int(qpos["c"] or 0)
        rr = conn.execute(
            "SELECT run_id FROM life_sim_runs WHERE status='running' ORDER BY started_at ASC LIMIT 1"
        ).fetchone()
        running_id = str(rr["run_id"]) if rr and rr["run_id"] else None
    return (pos if pos > 0 else None), (size if size > 0 else None), running_id


def _avg_duration_seconds() -> Optional[int]:
    with store.connect() as conn:
        rows = conn.execute(
            """
            SELECT started_at, finished_at
            FROM life_sim_runs
            WHERE started_at IS NOT NULL AND finished_at IS NOT NULL AND finished_at > started_at
            ORDER BY finished_at DESC
            LIMIT 10
            """
        ).fetchall()
    ds = [int(r["finished_at"]) - int(r["started_at"]) for r in rows if r["finished_at"] and r["started_at"]]
    if not ds:
        return None
    return int(sum(ds) / max(1, len(ds)))


def _augment_run(r: Any) -> Any:
    now = int(time.time())
    started_at = getattr(r, "started_at", None)
    created_at = getattr(r, "created_at", None)
    elapsed = None
    base_ts = started_at if started_at is not None else (int(created_at) if created_at is not None else None)
    if base_ts is not None and str(getattr(r, "status", "")) != "queued":
        elapsed = max(0, now - int(base_ts))
    eta = _compute_eta_seconds(
        progress=float(getattr(r, "progress", 0.0) or 0.0),
        started_at=started_at,
        created_at=created_at,
        now=now,
    )
    upd: Dict[str, Any] = {"elapsed_seconds": elapsed, "eta_seconds": eta}
    if str(getattr(r, "status", "")) == "queued":
        pos, size, running_id = _queue_stats(str(getattr(r, "run_id", "")))
        avg = _avg_duration_seconds()
        default_base = avg if (avg is not None and avg >= 300) else 900
        wait = None
        if pos is not None:
            ahead = max(0, int(pos) - 1)
            wait = default_base * ahead
        if running_id:
            rr = store.get_run(running_id)
            if rr:
                rem = _compute_eta_seconds(
                    progress=float(rr.progress or 0.0),
                    started_at=rr.started_at,
                    created_at=rr.created_at,
                    now=now,
                )
                if rem is not None:
                    wait = (wait or 0) + rem
                else:
                    wait = (wait or 0) + default_base
        upd.update(
            {
                "queue_position": pos,
                "queue_size": size,
                "estimated_wait_seconds": wait,
                "running_run_id": running_id,
            }
        )
    return r.model_copy(update=upd)

def _load_json_fallback(run_id: str, names: list[str]) -> Dict[str, Any]:
    for name in names:
        try:
            obj = store.load_json(run_id, name)
            if isinstance(obj, dict):
                return obj
        except Exception:
            continue
    return {}


@router.on_event("startup")
def _startup() -> None:
    store.init()


@router.post("/start", response_model=LifeSimStartResponse)
def start(body: LifeSimStartBody) -> LifeSimStartResponse:
    seed = build_seed_from_xgbm_payload(body.seed_payload)
    birth_iso = ""
    try:
        birth_iso = str((seed.get("birth") or {}).get("iso") or "")
    except Exception:
        birth_iso = ""
    run_id = gen_run_id()
    from .schemas import LifeSimConfig

    cfg = body.config or LifeSimConfig()
    store.create_run(
        run_id=run_id,
        kind="base",
        locale=body.locale or "zh",
        birth_iso=birth_iso,
        title=birth_iso or "life-sim",
        config=cfg,
        user_profile=(body.user_profile_optional.model_dump() if body.user_profile_optional else {}),
    )
    store.save_json(run_id, "seed.json", seed)
    store.append_action(run_id, {"type": "run_state", "ts": int(time.time()), "step": "seed"})
    # #region debug-point B:api-start
    try:
        import json as _json, urllib.request as _ur

        _p = ".dbg/life-sim-e2e-audit.env"
        _u, _s = "http://127.0.0.1:7777/event", "life-sim-e2e-audit"
        try:
            with open(_p, "r", encoding="utf-8") as _f:
                _c = _f.read()
            for _ln in _c.splitlines():
                if _ln.startswith("DEBUG_SERVER_URL="):
                    _u = _ln.split("=", 1)[1].strip() or _u
                if _ln.startswith("DEBUG_SESSION_ID="):
                    _s = _ln.split("=", 1)[1].strip() or _s
        except Exception:
            pass
        _ur.urlopen(
            _ur.Request(
                _u,
                data=_json.dumps(
                    {
                        "sessionId": _s,
                        "runId": "audit",
                        "hypothesisId": "B",
                        "location": "life_sim/router.py:/start",
                        "msg": "[DEBUG] life-sim start created",
                        "data": {"run_id": run_id, "birth_iso": birth_iso, "seed_keys": list(seed.keys())[:12]},
                        "ts": int(time.time() * 1000),
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            ),
            timeout=0.5,
        ).read()
    except Exception:
        pass
    # #endregion
    return LifeSimStartResponse(run_id=run_id)


@router.get("/runs", response_model=LifeSimListResponse)
def runs(limit: int = 50) -> LifeSimListResponse:
    return LifeSimListResponse(runs=list(store.list_runs(limit=limit)))


@router.get("/run/{run_id}", response_model=LifeSimRunResponse)
def run(run_id: str) -> LifeSimRunResponse:
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(status_code=404, detail="run not found")
    return LifeSimRunResponse(run=_augment_run(r))


@router.get("/run/{run_id}/result", response_model=LifeSimResultResponse)
def result(run_id: str) -> LifeSimResultResponse:
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(status_code=404, detail="run not found")
    report = ""
    timeline: Dict[str, Any] = {}
    graph: Dict[str, Any] = {}
    try:
        report = (store.load_json(run_id, "report.json") or {}).get("report") or ""
    except Exception:
        report = ""
    timeline = _load_json_fallback(run_id, ["timeline.json", "timeline.partial.json"])
    graph = _load_json_fallback(run_id, ["graph.json", "graph.partial.json"])
    return LifeSimResultResponse(run=_augment_run(r), report=report, timeline=timeline, graph=graph)


@router.get("/run/{run_id}/graph")
def graph(run_id: str) -> Dict[str, Any]:
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(status_code=404, detail="run not found")
    return _load_json_fallback(run_id, ["graph.json", "graph.partial.json"])

@router.get("/run/{run_id}/seed")
def seed(run_id: str) -> Dict[str, Any]:
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(status_code=404, detail="run not found")
    try:
        return {"ok": True, "seed": store.load_run_seed(run_id)}
    except Exception:
        return {"ok": True, "seed": {}}


@router.get("/run/{run_id}/personas")
def personas(run_id: str) -> Dict[str, Any]:
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(status_code=404, detail="run not found")
    try:
        return {"ok": True, "personas": store.load_json(run_id, "personas.json")}
    except Exception:
        return {"ok": True, "personas": {}}


@router.post("/run/{run_id}/chat")
def chat(run_id: str, body: Dict[str, Any]) -> Dict[str, Any]:
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(status_code=404, detail="run not found")
    message = str((body or {}).get("message") or "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="message required")
    try:
        seed_obj = store.load_run_seed(run_id)
    except Exception:
        seed_obj = {}
    try:
        report_obj = store.load_json(run_id, "report.json") or {}
        report_text = str(report_obj.get("report") or "")
    except Exception:
        report_text = ""

    sys = (
        "你是咨询师的快速助手。严格纯文本，不要 Markdown。"
        "只回答用户本轮问题，不要重写整份报告。"
        "可引用推演结论，但要用‘倾向/可能’表达，并提示不确定性。"
    )
    user = (
        f"【用户问题】{message}\n\n"
        f"【推演总报告】\n{report_text[:12000]}\n\n"
        f"【seed 摘要】birth={seed_obj.get('birth')} inner_top_digit={seed_obj.get('inner_top_digit')}\n"
    )
    reply = llm_chat(
        messages=[{"role": "system", "content": sys}, {"role": "user", "content": user}],
        max_tokens=800,
        temperature=0.5,
    )
    return {"ok": True, "reply": reply}


@router.post("/run/{base_run_id}/branch", response_model=LifeSimStartResponse)
def branch(base_run_id: str, body: LifeSimBranchBody) -> LifeSimStartResponse:
    base = store.get_run(base_run_id)
    if not base:
        raise HTTPException(status_code=404, detail="base run not found")
    run_id = gen_run_id(prefix="lsb")
    from .schemas import LifeSimConfig

    cfg = body.config or LifeSimConfig()
    store.create_run(
        run_id=run_id,
        kind="branch",
        locale=body.locale or base.locale,
        birth_iso=base.birth_iso or "",
        title=f"{base.title}-branch",
        config=cfg,
        user_profile=(body.user_profile_optional.model_dump() if body.user_profile_optional else {}),
        base_run_id=base_run_id,
        injection_point=body.injection_point,
        injection_text=body.injection_text,
    )
    seed = store.load_run_seed(base_run_id)
    store.save_json(run_id, "seed.json", seed)
    store.append_action(
        run_id,
        {
            "type": "run_state",
            "ts": int(time.time()),
            "step": "seed",
            "base_run_id": base_run_id,
        },
    )
    return LifeSimStartResponse(run_id=run_id)


@router.get("/run/{run_id}/diff", response_model=LifeSimDiffResponse)
def diff(run_id: str, base: str) -> LifeSimDiffResponse:
    base_run = store.get_run(base)
    branch_run = store.get_run(run_id)
    if not base_run or not branch_run:
        raise HTTPException(status_code=404, detail="run not found")
    try:
        base_tl = store.load_json(base, "timeline.json") or {}
    except Exception:
        base_tl = {}
    try:
        br_tl = store.load_json(run_id, "timeline.json") or {}
    except Exception:
        br_tl = {}
    diffs: list[Dict[str, Any]] = []
    b_stages = base_tl.get("stages") or []
    r_stages = br_tl.get("stages") or []
    n = min(len(b_stages), len(r_stages))
    for i in range(n):
        b_last = (((b_stages[i] or {}).get("rounds") or [])[-1:] or [{}])[0].get("moderator") or ""
        r_last = (((r_stages[i] or {}).get("rounds") or [])[-1:] or [{}])[0].get("moderator") or ""
        if b_last.strip() != r_last.strip():
            diffs.append({"stage_index": i, "base": b_last, "branch": r_last})
    summary = f"差异阶段数：{len(diffs)}"
    return LifeSimDiffResponse(base_run_id=base, branch_run_id=run_id, summary=summary, diffs=diffs[:50])


@router.get("/run/{run_id}/actions")
def actions(run_id: str, cursor: int = 0) -> Dict[str, Any]:
    p = store.artifacts_path(run_id) / "actions.jsonl"
    if not p.exists():
        return {"ok": True, "cursor": 0, "lines": []}
    lines, new_cursor = _read_from(p, cursor)
    return {"ok": True, "cursor": new_cursor, "lines": lines}


@router.post("/run/{run_id}/stop")
def stop(run_id: str) -> Dict[str, Any]:
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(status_code=404, detail="run not found")
    if r.status in ("done", "failed"):
        return {"ok": True, "status": r.status}
    store.update_run(run_id, status="stopped", step="stopped", progress=r.progress)
    store.append_action(run_id, {"type": "run_state", "ts": int(time.time()), "step": "stopped"})
    return {"ok": True, "status": "stopped"}


@router.post("/run/{run_id}/resume")
def resume(run_id: str) -> Dict[str, Any]:
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(status_code=404, detail="run not found")
    if r.status not in ("stopped", "failed"):
        return {"ok": True, "status": r.status}
    store.update_run(run_id, status="queued", step="seed", progress=r.progress, last_error=None)
    store.append_action(run_id, {"type": "run_state", "ts": int(time.time()), "step": "queued"})
    return {"ok": True, "status": "queued"}


@router.get("/run/{run_id}/stream")
def stream(run_id: str, cursor: int = 0) -> StreamingResponse:
    p = store.artifacts_path(run_id) / "actions.jsonl"

    async def gen():
        nonlocal cursor
        yield f"event: hello\ndata: {json.dumps({'ok': True, 'cursor': cursor})}\n\n"
        while True:
            if not p.exists():
                await _sleep(0.5)
                continue
            data, new_cursor = _read_from(p, cursor)
            cursor = new_cursor
            for line in data:
                yield f"event: action\ndata: {line}\n\n"
            await _sleep(0.5)

    return StreamingResponse(gen(), media_type="text/event-stream")


async def _sleep(sec: float) -> None:
    import asyncio

    await asyncio.sleep(sec)


def _read_from(path: Path, cursor: int) -> tuple[list[str], int]:
    b = path.read_bytes()
    if cursor < 0:
        cursor = 0
    if cursor > len(b):
        cursor = len(b)
    tail = b[cursor:]
    lines = tail.decode("utf-8", errors="replace").splitlines()
    return lines, len(b)
