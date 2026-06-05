from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

from .schemas import LifeSimConfig, LifeSimRunRow, RunStatus


def _now() -> int:
    return int(time.time())


def gen_run_id(prefix: str = "ls") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


class LifeSimStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "life_sim.sqlite3"
        self.artifacts_dir = self.data_dir / "life_sim_artifacts"
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def init(self) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS life_sim_runs (
                  run_id TEXT PRIMARY KEY,
                  kind TEXT NOT NULL,
                  status TEXT NOT NULL,
                  step TEXT NOT NULL,
                  progress REAL NOT NULL,
                  created_at INTEGER NOT NULL,
                  updated_at INTEGER NOT NULL,
                  started_at INTEGER,
                  finished_at INTEGER,
                  base_run_id TEXT,
                  birth_iso TEXT,
                  locale TEXT NOT NULL,
                  title TEXT NOT NULL,
                  config_json TEXT NOT NULL,
                  user_profile_json TEXT NOT NULL,
                  injection_point TEXT,
                  injection_text TEXT,
                  last_error TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_life_sim_runs_updated
                ON life_sim_runs(updated_at DESC)
                """
            )
            conn.commit()
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(life_sim_runs)").fetchall()}
            if "started_at" not in cols:
                conn.execute("ALTER TABLE life_sim_runs ADD COLUMN started_at INTEGER")
            if "finished_at" not in cols:
                conn.execute("ALTER TABLE life_sim_runs ADD COLUMN finished_at INTEGER")
            conn.commit()

    def artifacts_path(self, run_id: str) -> Path:
        p = self.artifacts_dir / run_id
        p.mkdir(parents=True, exist_ok=True)
        return p

    def create_run(
        self,
        *,
        run_id: str,
        kind: str,
        locale: str,
        birth_iso: str,
        title: str,
        config: LifeSimConfig,
        user_profile: Dict[str, Any],
        base_run_id: Optional[str] = None,
        injection_point: Optional[str] = None,
        injection_text: Optional[str] = None,
    ) -> None:
        now = _now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO life_sim_runs(
                  run_id, kind, status, step, progress,
                  created_at, updated_at, started_at, finished_at,
                  base_run_id, birth_iso, locale, title,
                  config_json, user_profile_json,
                  injection_point, injection_text, last_error
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    run_id,
                    kind,
                    "queued",
                    "seed",
                    0.0,
                    now,
                    now,
                    None,
                    None,
                    base_run_id,
                    birth_iso,
                    locale,
                    title,
                    json.dumps(config.model_dump(), ensure_ascii=False),
                    json.dumps(user_profile, ensure_ascii=False),
                    injection_point,
                    injection_text,
                    None,
                ),
            )
            conn.commit()

    def get_run(self, run_id: str) -> Optional[LifeSimRunRow]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM life_sim_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        if not row:
            return None
        return LifeSimRunRow(
            run_id=row["run_id"],
            kind=row["kind"],
            status=row["status"],
            step=row["step"],
            progress=float(row["progress"] or 0.0),
            created_at=int(row["created_at"]),
            updated_at=int(row["updated_at"]),
            started_at=int(row["started_at"]) if row["started_at"] is not None else None,
            finished_at=int(row["finished_at"]) if row["finished_at"] is not None else None,
            base_run_id=row["base_run_id"],
            birth_iso=row["birth_iso"],
            locale=row["locale"],
            title=row["title"],
            last_error=row["last_error"],
        )

    def list_runs(self, limit: int = 50) -> Iterable[LifeSimRunRow]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM life_sim_runs ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        for row in rows:
            yield LifeSimRunRow(
                run_id=row["run_id"],
                kind=row["kind"],
                status=row["status"],
                step=row["step"],
                progress=float(row["progress"] or 0.0),
                created_at=int(row["created_at"]),
                updated_at=int(row["updated_at"]),
                started_at=int(row["started_at"]) if row["started_at"] is not None else None,
                finished_at=int(row["finished_at"]) if row["finished_at"] is not None else None,
                base_run_id=row["base_run_id"],
                birth_iso=row["birth_iso"],
                locale=row["locale"],
                title=row["title"],
                last_error=row["last_error"],
            )

    def update_run(
        self,
        run_id: str,
        *,
        status: Optional[RunStatus] = None,
        step: Optional[str] = None,
        progress: Optional[float] = None,
        started_at: Optional[int] = None,
        finished_at: Optional[int] = None,
        last_error: Optional[str] = None,
    ) -> None:
        parts: list[str] = []
        params: list[Any] = []
        if status is not None:
            parts.append("status = ?")
            params.append(status)
        if step is not None:
            parts.append("step = ?")
            params.append(step)
        if progress is not None:
            parts.append("progress = ?")
            params.append(progress)
        if started_at is not None:
            parts.append("started_at = ?")
            params.append(started_at)
        if finished_at is not None:
            parts.append("finished_at = ?")
            params.append(finished_at)
        if last_error is not None:
            parts.append("last_error = ?")
            params.append(last_error)
        parts.append("updated_at = ?")
        params.append(_now())
        params.append(run_id)
        with self.connect() as conn:
            conn.execute(
                f"UPDATE life_sim_runs SET {', '.join(parts)} WHERE run_id = ?",
                tuple(params),
            )
            conn.commit()

    def claim_next_queued(self) -> Optional[Tuple[str, Dict[str, Any]]]:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT run_id, config_json, user_profile_json, locale, birth_iso, kind, base_run_id, injection_point, injection_text
                FROM life_sim_runs
                WHERE status = 'queued'
                ORDER BY created_at ASC
                LIMIT 1
                """
            ).fetchone()
            if not row:
                return None
            run_id = row["run_id"]
            now = _now()
            changed = conn.execute(
                "UPDATE life_sim_runs SET status = 'running', step='seed', progress=0.0, updated_at=?, started_at=? WHERE run_id=? AND status='queued'",
                (now, now, run_id),
            ).rowcount
            conn.commit()
        if not changed:
            return None
        payload: Dict[str, Any] = {
            "config": json.loads(row["config_json"] or "{}"),
            "user_profile": json.loads(row["user_profile_json"] or "{}"),
            "locale": row["locale"],
            "birth_iso": row["birth_iso"],
            "kind": row["kind"],
            "base_run_id": row["base_run_id"],
            "injection_point": row["injection_point"],
            "injection_text": row["injection_text"],
        }
        return run_id, payload

    def load_run_seed(self, run_id: str) -> Dict[str, Any]:
        p = self.artifacts_path(run_id) / "seed.json"
        return json.loads(p.read_text(encoding="utf-8"))

    def save_json(self, run_id: str, name: str, obj: Any) -> None:
        p = self.artifacts_path(run_id) / name
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(p)

    def load_json(self, run_id: str, name: str) -> Any:
        p = self.artifacts_path(run_id) / name
        return json.loads(p.read_text(encoding="utf-8"))

    def append_action(self, run_id: str, event: Dict[str, Any]) -> None:
        p = self.artifacts_path(run_id) / "actions.jsonl"
        line = json.dumps(event, ensure_ascii=False)
        with open(p, "a", encoding="utf-8") as f:
            f.write(line + "\n")
