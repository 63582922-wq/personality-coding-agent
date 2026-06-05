from __future__ import annotations

from typing import Any, Dict

from .llm import chat


def build_final_report(*, seed: Dict[str, Any], timeline: Dict[str, Any], locale: str) -> str:
    sys = (
        "你是咨询师辅助工具的总报告撰写官。严格输出纯文本，不要 Markdown、不要项目符号、不要特殊符号。"
        "输出结构固定，用中文标题+全角冒号，每段之间空一行：\n"
        "概览：\n"
        "人生阶段总览：\n"
        "关键年份：\n"
        "对话建议：\n"
        "风险提示：\n"
        "结语：\n"
        "要求：所有结论必须引用 evidence 线索（用‘证据：…’短句），避免绝对断言。"
    )
    user = (
        "你收到的材料是：\n"
        f"- seed.birth: {seed.get('birth')}\n"
        f"- inner_top_digit: {seed.get('inner_top_digit')}\n"
        f"- fusion_labels: {seed.get('fusion_labels')}\n"
        f"- fusion_inner_labels: {seed.get('fusion_inner_labels')}\n"
        f"- timeline.stages_count: {len((timeline.get('stages') or []))}\n\n"
        "请基于 timeline 中每个阶段的 moderator 摘要，写成一篇咨询师可快速读懂的总报告。"
    )
    return chat(messages=[{"role": "system", "content": sys}, {"role": "user", "content": user}], max_tokens=1400, temperature=0.4)

