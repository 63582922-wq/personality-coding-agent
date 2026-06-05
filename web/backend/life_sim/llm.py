from __future__ import annotations

from typing import Any, Dict, List

from personality_encoder.ai_narrative import _openai_compatible_chat


def chat(
    *,
    messages: List[Dict[str, Any]],
    max_tokens: int,
    temperature: float,
) -> str:
    return _openai_compatible_chat(
        messages=messages, max_tokens=max_tokens, temperature=temperature
    )

