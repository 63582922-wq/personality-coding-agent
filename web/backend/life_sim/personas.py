from __future__ import annotations

from typing import Any, Dict, List

from .persona_registry import base_pool

def build_personas(locale: str, max_agents: int) -> List[Dict[str, Any]]:
    base = base_pool(locale)
    out = base[: max(3, min(len(base), max_agents))]
    return [dict(p) for p in out]
