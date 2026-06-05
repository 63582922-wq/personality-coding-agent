from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Tuple


def _hash01(s: str) -> float:
    h = hashlib.sha256(s.encode("utf-8")).hexdigest()[:12]
    return int(h, 16) / int("f" * 12, 16)


def _norm(s: str) -> str:
    return str(s or "").strip().lower()


def _contains_any(hay: str, needles: List[str]) -> bool:
    x = _norm(hay)
    return any(n and n in x for n in needles)


def _seed_text(seed: Dict[str, Any]) -> str:
    parts: list[str] = []
    try:
        parts.append(str(seed.get("birth") or ""))
    except Exception:
        pass
    try:
        parts.append(str(seed.get("fusion_labels") or ""))
    except Exception:
        pass
    try:
        parts.append(str(seed.get("fusion_inner_labels") or ""))
    except Exception:
        pass
    return _norm(" ".join(parts))


def _templates_zh() -> List[Dict[str, Any]]:
    return [
        {
            "key": "bazi_master",
            "name": "子平八字资深命理师",
            "school": "中式命理",
            "methodology": "以八字流派的‘格局/喜忌/行运’框架做一生阶段推演，但不输出迷信指令；所有结论必须绑定到 seed 中可追溯的结构化特征。",
            "constraints": "避免确定性断言，用‘倾向/可能/易出现’表达。每段给出触发→反应→误会→替代路径。",
            "tone": "简洁、像资深咨询师的口吻，直说关键。",
            "tags": ["stage", "family", "career", "relationship", "health", "stress"],
        },
        {
            "key": "ziweidoushu",
            "name": "紫微斗数大师",
            "school": "中式命理",
            "methodology": "用斗数的‘主轴/宫位关系’隐喻进行阶段叙事，强调人际与选择路径。",
            "constraints": "不编造具体外部事实；只在事件层给‘可能类型’与‘风险提示’。",
            "tone": "结构化、抓主轴。",
            "tags": ["stage", "relationship", "family", "career"],
        },
        {
            "key": "western_astrology",
            "name": "星座学与占星盘解读大师",
            "school": "西式体系",
            "methodology": "用‘人格驱动力/关系模式/压力-资源转换’做阶段推演。",
            "constraints": "不出现专业盘术语堆砌；用生活化描述。",
            "tone": "清晰、有画面。",
            "tags": ["stage", "relationship", "stress", "growth"],
        },
        {
            "key": "mbti",
            "name": "MBTI 资深讲师",
            "school": "性格模型",
            "methodology": "用功能倾向与决策风格解释不同阶段的选择路径与误区。",
            "constraints": "避免给类型标签；聚焦行为模式与沟通策略。",
            "tone": "务实、可操作。",
            "tags": ["stage", "communication", "career", "relationship"],
        },
        {
            "key": "behavior_analyst",
            "name": "行为分析推演大师",
            "school": "行为/规律",
            "methodology": "用触发-反应-强化-替代的行为链条推演人生关键节点。",
            "constraints": "每个阶段必须给出可替代动作与可观察信号。",
            "tone": "冷静、像教练。",
            "tags": ["stage", "habits", "stress", "relationship", "career"],
        },
        {
            "key": "systems_dynamics",
            "name": "系统动力学大师",
            "school": "行为/规律",
            "methodology": "用反馈回路与路径依赖解释人生轨道如何被早期选择放大/纠偏。",
            "constraints": "必须输出‘关键杠杆点’与‘小改动大影响’建议。",
            "tone": "高度抽象但落地。",
            "tags": ["stage", "leverage", "career", "finance", "stress"],
        },
        {
            "key": "career_coach",
            "name": "职业发展教练",
            "school": "职业/成长",
            "methodology": "以能力栈、机会窗口、试错成本为轴，提出阶段性职业路线与备选方案。",
            "constraints": "不许编造具体公司/职位，只写类型与策略；每段至少给一个可执行的小动作。",
            "tone": "干脆、偏行动。",
            "tags": ["career", "education", "growth"],
        },
        {
            "key": "finance_planner",
            "name": "个人财务规划师",
            "school": "财务/风险",
            "methodology": "用现金流、风险敞口、杠杆边界、资产配置做长期推演。",
            "constraints": "不提供投资承诺；只给风险区间与纪律；必须指出触发条件与可观测指标。",
            "tone": "谨慎、量化。",
            "tags": ["finance", "leverage", "risk"],
        },
        {
            "key": "relationship_therapist",
            "name": "关系与沟通治疗师",
            "school": "关系/心理",
            "methodology": "从依恋模式、边界、冲突修复路径推演关键关系节点。",
            "constraints": "不下定论；强调沟通脚本与边界设定；避免标签化。",
            "tone": "温和但有边界。",
            "tags": ["relationship", "family", "communication"],
        },
        {
            "key": "health_advisor",
            "name": "健康与压力管理顾问",
            "school": "健康/习惯",
            "methodology": "用负荷-恢复、睡眠/运动/饮食纪律推演健康风险与恢复策略。",
            "constraints": "不替代医疗建议；只给可行的生活习惯与预警信号。",
            "tone": "克制、强调可执行。",
            "tags": ["health", "stress", "habits"],
        },
        {
            "key": "education_planner",
            "name": "学习与技能规划师",
            "school": "学习/成长",
            "methodology": "以学习曲线与迁移能力为核心，给出阶段性技能栈与学习路径。",
            "constraints": "不堆课程名；只给技能模块、练习方式与反馈机制。",
            "tone": "结构化、务实。",
            "tags": ["education", "career", "growth"],
        },
        {
            "key": "entrepreneur_mentor",
            "name": "创业与机会识别导师",
            "school": "商业/机会",
            "methodology": "从市场窗口、资源约束、试错节奏推演创业或副业路径。",
            "constraints": "不许编造融资/收入；只给试验设计与风险止损线。",
            "tone": "现实主义。",
            "tags": ["career", "finance", "risk", "leverage"],
        },
        {
            "key": "legal_risk",
            "name": "合规与法律风险顾问",
            "school": "合规/风险",
            "methodology": "识别阶段性的合同、劳动、家庭、资产等常见法律风险点。",
            "constraints": "不提供具体法律结论；只给风险清单与建议咨询方向。",
            "tone": "严谨、清单化。",
            "tags": ["risk", "finance", "family", "career"],
        },
        {
            "key": "parenting_coach",
            "name": "亲子与养育教练",
            "school": "家庭/发展",
            "methodology": "从家庭系统与发展任务角度推演养育压力与关系调整。",
            "constraints": "不评价对错；只给沟通与习惯建议。",
            "tone": "温和、可执行。",
            "tags": ["family", "relationship", "stress"],
        },
        {
            "key": "leadership_mentor",
            "name": "领导力与影响力导师",
            "school": "组织/影响力",
            "methodology": "从影响力、资源整合、决策框架推演中后期路径。",
            "constraints": "避免宏大空话；每段给出一条可执行的影响力动作。",
            "tone": "简洁、偏战略。",
            "tags": ["career", "leverage", "growth"],
        },
        {
            "key": "burnout_specialist",
            "name": "倦怠与复原专家",
            "school": "心理/复原",
            "methodology": "识别压力周期与倦怠征兆，给出复原节奏与边界策略。",
            "constraints": "避免医疗化诊断；只给信号与策略。",
            "tone": "明确、注重恢复。",
            "tags": ["stress", "health", "habits"],
        },
        {
            "key": "legacy_planner",
            "name": "传承与晚期规划师",
            "school": "人生/传承",
            "methodology": "围绕价值观传承、关系修复、资产与角色收束做晚期推演。",
            "constraints": "不渲染情绪；以计划与沟通为主。",
            "tone": "沉静、诚实。",
            "tags": ["legacy", "family", "health", "relationship"],
        },
        {
            "key": "relocation_strategist",
            "name": "迁移与生活方式策略师",
            "school": "环境/选择",
            "methodology": "从环境约束与生活方式匹配度推演关键迁移节点。",
            "constraints": "不编造城市细节；只给决策维度与试住策略。",
            "tone": "理性、强调取舍。",
            "tags": ["career", "family", "health", "risk"],
        },
    ]


def _templates_en() -> List[Dict[str, Any]]:
    return [
        {
            "key": "career_coach",
            "name": "Career Coach",
            "school": "Career",
            "methodology": "Plans stages with skill stack, opportunity windows, and controlled experiments.",
            "constraints": "No fabricated companies; provide actions and observable signals.",
            "tone": "Direct and actionable.",
            "tags": ["career", "education", "growth"],
        }
    ]


def catalog(locale: str) -> List[Dict[str, Any]]:
    if _norm(locale).startswith("en"):
        return _templates_en() + _templates_zh()
    return _templates_zh()


def base_pool(locale: str) -> List[Dict[str, Any]]:
    c = catalog(locale)
    keep = {"bazi_master", "ziweidoushu", "western_astrology", "mbti", "behavior_analyst", "systems_dynamics"}
    out = [p for p in c if str(p.get("key") or "") in keep]
    return out


def ensure_stage_agents(
    *,
    seed: Dict[str, Any],
    locale: str,
    stage_title: str,
    pool: List[Dict[str, Any]],
    max_agents: int,
) -> List[Dict[str, Any]]:
    have = {str(p.get("key") or "") for p in pool}
    if len(have) >= max_agents:
        return pool
    st = _norm(stage_title)
    sd = _seed_text(seed)
    candidates = catalog(locale)
    scored: list[Tuple[int, Dict[str, Any]]] = []
    for p in candidates:
        k = str(p.get("key") or "")
        if not k or k in have:
            continue
        tags = [str(x) for x in (p.get("tags") or [])]
        score = 0
        if _contains_any(st, ["求学", "学习", "技能", "边界"]):
            score += 4 if "education" in tags else 0
        if _contains_any(st, ["社会", "试错", "职业", "能力", "影响力"]):
            score += 4 if "career" in tags else 0
        if _contains_any(st, ["关系", "家庭", "责任"]):
            score += 4 if ("relationship" in tags or "family" in tags) else 0
        if _contains_any(st, ["资源", "杠杆"]):
            score += 4 if ("finance" in tags or "leverage" in tags) else 0
        if _contains_any(st, ["压力", "重整", "情绪"]):
            score += 4 if ("stress" in tags or "health" in tags) else 0
        if _contains_any(st, ["晚", "传承", "回馈", "终局", "总结"]):
            score += 4 if ("legacy" in tags or "family" in tags or "health" in tags) else 0
        if _contains_any(sd, ["创业", "副业", "公司", "生意"]):
            score += 3 if "leverage" in tags else 0
        if _contains_any(sd, ["财", "资产", "风险", "债"]):
            score += 2 if ("finance" in tags or "risk" in tags) else 0
        if score <= 0:
            continue
        scored.append((score, p))
    scored.sort(key=lambda x: -x[0])
    out = list(pool)
    for _, p in scored:
        if len(out) >= max_agents:
            break
        out.append(p)
    return out


def pick_active_agents(
    *,
    seed: Dict[str, Any],
    stage_title: str,
    round_index: int,
    pool: List[Dict[str, Any]],
    agents_per_round: int,
) -> List[Dict[str, Any]]:
    n = max(1, min(int(agents_per_round), len(pool)))
    st = _norm(stage_title)
    sd = _seed_text(seed)
    scored: list[Tuple[int, float, Dict[str, Any]]] = []
    for p in pool:
        tags = [str(x) for x in (p.get("tags") or [])]
        score = 0
        if "stage" in tags:
            score += 3
        if _contains_any(st, ["求学", "学习", "技能"]) and "education" in tags:
            score += 4
        if _contains_any(st, ["社会", "职业", "能力", "影响力"]) and "career" in tags:
            score += 4
        if _contains_any(st, ["关系", "家庭"]) and ("relationship" in tags or "family" in tags):
            score += 4
        if _contains_any(st, ["资源", "杠杆"]) and ("finance" in tags or "leverage" in tags):
            score += 4
        if _contains_any(st, ["压力", "重整", "情绪"]) and ("stress" in tags or "health" in tags):
            score += 4
        if _contains_any(st, ["晚", "传承", "终局"]) and ("legacy" in tags or "health" in tags):
            score += 4
        if _contains_any(sd, ["创业", "副业"]) and "leverage" in tags:
            score += 2
        jitter = _hash01(f"{p.get('key')}|{stage_title}|{round_index}")
        scored.append((score, jitter, p))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [p for _, __, p in scored[:n]]

