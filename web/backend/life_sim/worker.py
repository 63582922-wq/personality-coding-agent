from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict

from .personas import build_personas
from .report import build_final_report
from .schemas import LifeSimConfig
from .simulation import _parse_moderator_block, build_graph_from_seed_and_timeline, build_stages, run_simulation
from .storage import LifeSimStore

# #region debug-point B:worker-telemetry
_DBG_URL = "http://127.0.0.1:7777/event"
_DBG_SESSION = "life-sim-e2e-audit"
try:
    _p = ".dbg/life-sim-e2e-audit.env"
    with open(_p, "r", encoding="utf-8") as _f:
        _c = _f.read()
    for _ln in _c.splitlines():
        if _ln.startswith("DEBUG_SERVER_URL="):
            _DBG_URL = _ln.split("=", 1)[1].strip() or _DBG_URL
        if _ln.startswith("DEBUG_SESSION_ID="):
            _DBG_SESSION = _ln.split("=", 1)[1].strip() or _DBG_SESSION
except Exception:
    pass


def _dbg(hypothesis_id: str, location: str, msg: str, data: Dict[str, Any] | None = None) -> None:
    try:
        import json as _json
        import urllib.request as _ur

        _ur.urlopen(
            _ur.Request(
                _DBG_URL,
                data=_json.dumps(
                    {
                        "sessionId": _DBG_SESSION,
                        "runId": "audit",
                        "hypothesisId": hypothesis_id,
                        "location": location,
                        "msg": f"[DEBUG] {msg}",
                        "data": data or {},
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


def _data_dir() -> Path:
    base = os.environ.get("XGBM_DATA_DIR")
    if base and base.strip():
        return Path(base.strip())
    return Path(__file__).resolve().parents[1] / "data"


def start_worker_thread() -> None:
    import threading

    t = threading.Thread(target=run_forever, kwargs={"sleep_s": 1.0}, daemon=True)
    t.start()
    _dbg("B", "life_sim/worker.py:start_worker_thread", "worker thread started", {})


def run_forever(*, sleep_s: float = 1.0) -> None:
    store = LifeSimStore(_data_dir())
    store.init()
    while True:
        claimed = store.claim_next_queued()
        if not claimed:
            time.sleep(sleep_s)
            continue
        run_id, meta = claimed
        _dbg("B", "life_sim/worker.py:run_forever", "claimed queued run", {"run_id": run_id})
        try:
            _run_once(store, run_id, meta)
        except Exception as e:
            if str(e) == "run stopped":
                _dbg("B", "life_sim/worker.py:run_forever", "run stopped", {"run_id": run_id})
                store.update_run(
                    run_id,
                    status="stopped",
                    step="stopped",
                    progress=1.0,
                    finished_at=int(time.time()),
                    last_error=None,
                )
                store.append_action(
                    run_id,
                    {"type": "run_state", "ts": int(time.time()), "step": "stopped"},
                )
                continue
            _dbg("B", "life_sim/worker.py:run_forever", "run failed", {"run_id": run_id, "error": str(e)})
            store.update_run(
                run_id,
                status="failed",
                step="failed",
                progress=1.0,
                finished_at=int(time.time()),
                last_error=str(e),
            )
            store.append_action(
                run_id,
                {
                    "type": "error",
                    "ts": int(time.time()),
                    "message": str(e),
                },
            )


def _run_once(store: LifeSimStore, run_id: str, meta: Dict[str, Any]) -> None:
    cfg = LifeSimConfig(**(meta.get("config") or {}))
    locale = meta.get("locale") or "zh"
    seed = store.load_run_seed(run_id)
    _dbg(
        "B",
        "life_sim/worker.py:_run_once",
        "run started",
        {"run_id": run_id, "locale": locale, "debate_enabled": bool(cfg.debate_enabled), "max_agents": int(cfg.max_agents)},
    )

    store.append_action(run_id, {"type": "run_state", "ts": int(time.time()), "step": "cast"})
    store.update_run(run_id, step="cast", progress=0.02)
    personas = build_personas(locale, cfg.max_agents)
    store.save_json(run_id, "personas.json", {"personas": personas})
    _dbg("B", "life_sim/worker.py:_run_once", "cast built", {"run_id": run_id, "personas": len(personas)})

    store.append_action(run_id, {"type": "run_state", "ts": int(time.time()), "step": "simulation"})
    store.update_run(run_id, step="simulation", progress=0.05)
    _dbg("B", "life_sim/worker.py:_run_once", "simulation started", {"run_id": run_id})

    stages = build_stages(cfg.stages)
    timeline_live: Dict[str, Any] = {
        "stages": [{"stage_index": int(s["stage_index"]), "title": str(s["title"]), "rounds": []} for s in stages]
    }
    stage_by_index = {int(s["stage_index"]): s for s in timeline_live["stages"]}

    total_events = max(
        1,
        cfg.stages
        * cfg.rounds_per_stage
        * (int(cfg.agents_per_round) + 1 + (2 if cfg.debate_enabled else 0)),
    )
    event_done = 0
    last_progress_update_ts = 0.0
    last_snapshot_write_ts = 0.0

    def emit_action(evt: Dict[str, Any]) -> None:
        nonlocal event_done, last_progress_update_ts, last_snapshot_write_ts
        r = store.get_run(run_id)
        if r and r.status == "stopped":
            raise RuntimeError("run stopped")
        store.append_action(run_id, evt)
        if str(evt.get("type") or "") == "agent_spawned":
            pk = str(evt.get("persona_key") or "")
            if pk and not any(str(p.get("key") or "") == pk for p in personas):
                personas.append(
                    {
                        "key": pk,
                        "name": str(evt.get("persona_name") or pk),
                        "school": str(evt.get("school") or ""),
                        "methodology": str(evt.get("methodology") or ""),
                        "constraints": str(evt.get("constraints") or ""),
                        "tone": str(evt.get("tone") or ""),
                    }
                )
                store.save_json(run_id, "personas.json", {"personas": personas})

        t = str(evt.get("type") or "")
        if t in ("agent_action", "moderator", "skeptic", "reconcile"):
            event_done += 1
            now = time.time()
            if now - last_progress_update_ts >= 0.5:
                store.update_run(
                    run_id,
                    progress=min(0.85, 0.05 + 0.8 * (event_done / total_events)),
                )
                last_progress_update_ts = now

        should_snapshot = (
            (not cfg.debate_enabled and t == "moderator") or (cfg.debate_enabled and t == "reconcile")
        )
        if should_snapshot:
            stage_index = int(evt.get("stage_index") or 0)
            round_index = int(evt.get("round_index") or 0)
            text = str(evt.get("text") or "")
            parsed = _parse_moderator_block(text)
            st = stage_by_index.get(stage_index)
            if st is not None:
                rounds = st.get("rounds") or []
                existing = None
                for rr in rounds:
                    if int(rr.get("round_index") or -1) == round_index:
                        existing = rr
                        break
                round_out = {"round_index": round_index, "moderator": text, **parsed}
                if existing is not None:
                    existing.update(round_out)
                else:
                    rounds.append(round_out)
                    st["rounds"] = rounds

            now = time.time()
            if now - last_snapshot_write_ts >= 0.8:
                graph_live = build_graph_from_seed_and_timeline(seed, timeline_live, personas=personas)
                store.save_json(run_id, "timeline.partial.json", timeline_live)
                store.save_json(run_id, "graph.partial.json", graph_live)
                last_snapshot_write_ts = now

    sim = run_simulation(
        seed=seed,
        locale=locale,
        personas=personas,
        stages=stages,
        rounds_per_stage=cfg.rounds_per_stage,
        agents_per_round=cfg.agents_per_round,
        concurrency=cfg.concurrency,
        max_agents=cfg.max_agents,
        time_limit_seconds=cfg.time_limit_seconds,
        debate_enabled=cfg.debate_enabled,
        max_tokens=cfg.max_tokens_per_call,
        temperature=cfg.temperature,
        injection_text=meta.get("injection_text"),
        emit_action=emit_action,
    )
    personas = list(sim.get("personas") or personas)
    store.save_json(run_id, "personas.json", {"personas": personas})
    store.save_json(run_id, "timeline.json", sim["timeline"])
    store.save_json(run_id, "graph.json", sim["graph"])

    store.append_action(run_id, {"type": "run_state", "ts": int(time.time()), "step": "report"})
    store.update_run(run_id, step="report", progress=0.9)
    report = build_final_report(seed=seed, timeline=sim["timeline"], locale=locale)
    store.save_json(run_id, "report.json", {"report": report})

    store.append_action(run_id, {"type": "run_state", "ts": int(time.time()), "step": "done"})
    store.update_run(
        run_id,
        status="done",
        step="done",
        progress=1.0,
        finished_at=int(time.time()),
        last_error=None,
    )
    _dbg("B", "life_sim/worker.py:_run_once", "run done", {"run_id": run_id})


if __name__ == "__main__":
    run_forever()
