from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


RunStatus = Literal["queued", "running", "done", "failed", "stopped"]
ViewMode = Literal["graph", "split", "workbench"]
RunKind = Literal["base", "branch"]


class LifeSimUserProfile(BaseModel):
    gender: Optional[str] = None
    region: Optional[str] = None
    occupation: Optional[str] = None
    family_background: Optional[str] = None
    notes: Optional[str] = None


class LifeSimConfig(BaseModel):
    mode: Literal["bounded_30m", "heavy"] = "bounded_30m"
    time_limit_seconds: int = Field(default=1800, ge=300, le=1800)
    stages: int = Field(default=8, ge=6, le=16)
    rounds_per_stage: int = Field(default=6, ge=2, le=32)
    agents_per_round: int = Field(default=5, ge=1, le=32)
    concurrency: int = Field(default=3, ge=1, le=8)
    max_agents: int = Field(default=200, ge=8, le=200)
    key_years_max: int = Field(default=24, ge=8, le=80)
    debate_enabled: bool = True
    temperature: float = Field(default=0.55, ge=0.0, le=1.2)
    max_tokens_per_call: int = Field(default=450, ge=128, le=4096)


class LifeSimStartBody(BaseModel):
    seed_payload: Dict[str, Any]
    birth: Optional[Dict[str, Any]] = None
    locale: str = "zh"
    ui_origin: Optional[str] = None
    config: Optional[LifeSimConfig] = None
    user_profile_optional: Optional[LifeSimUserProfile] = None


class LifeSimBranchBody(BaseModel):
    injection_point: str = Field(..., description="age/stage/year/event_id")
    injection_text: str = Field(..., min_length=1, max_length=8000)
    locale: str = "zh"
    config: Optional[LifeSimConfig] = None
    user_profile_optional: Optional[LifeSimUserProfile] = None


class LifeSimRunRow(BaseModel):
    run_id: str
    kind: RunKind
    status: RunStatus
    step: str
    progress: float
    created_at: int
    updated_at: int
    started_at: Optional[int] = None
    finished_at: Optional[int] = None
    base_run_id: Optional[str] = None
    birth_iso: Optional[str] = None
    locale: str = "zh"
    title: str = ""
    last_error: Optional[str] = None
    queue_position: Optional[int] = None
    queue_size: Optional[int] = None
    elapsed_seconds: Optional[int] = None
    eta_seconds: Optional[int] = None
    estimated_wait_seconds: Optional[int] = None
    running_run_id: Optional[str] = None


class LifeSimStartResponse(BaseModel):
    ok: bool = True
    run_id: str


class LifeSimRunResponse(BaseModel):
    ok: bool = True
    run: LifeSimRunRow


class LifeSimListResponse(BaseModel):
    ok: bool = True
    runs: List[LifeSimRunRow]


class LifeSimResultResponse(BaseModel):
    ok: bool = True
    run: LifeSimRunRow
    report: str = ""
    timeline: Dict[str, Any] = Field(default_factory=dict)
    graph: Dict[str, Any] = Field(default_factory=dict)


class LifeSimDiffResponse(BaseModel):
    ok: bool = True
    base_run_id: str
    branch_run_id: str
    summary: str = ""
    diffs: List[Dict[str, Any]] = Field(default_factory=list)
