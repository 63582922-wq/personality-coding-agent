from __future__ import annotations

from typing import Any, Dict


def build_seed_from_xgbm_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    只保留 xgbm 本地测算“结构化事实”，不携带任何模型生成文案。
    """
    p = dict(payload or {})
    p.pop("assistant_reply", None)
    p.pop("full_ai_report", None)
    p.pop("personality_synthesis", None)
    p.pop("interpretation_frame", None)
    p.pop("algorithm_note", None)
    p.pop("sources", None)
    p.pop("disclaimer", None)
    return {
        "birth": p.get("birth"),
        "triangle": p.get("triangle"),
        "visualization": p.get("visualization"),
        "fusion_codes_outer3": p.get("fusion_codes_outer3"),
        "fusion_codes_inner3": p.get("fusion_codes_inner3"),
        "fusion_labels": p.get("fusion_labels"),
        "fusion_inner_labels": p.get("fusion_inner_labels"),
        "inner_top_digit": p.get("inner_top_digit"),
        "fusion_groups": p.get("fusion_groups"),
        "inner_fusion_groups": p.get("inner_fusion_groups"),
        "local_extensions": p.get("local_extensions"),
    }

