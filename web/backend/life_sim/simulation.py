from __future__ import annotations

import hashlib
import time
from concurrent.futures import as_completed
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Tuple

from .llm import chat
from .persona_registry import ensure_stage_agents, pick_active_agents


def _hash_seed(seed: Dict[str, Any]) -> str:
    raw = repr(seed).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def build_stages(stages: int) -> List[Dict[str, Any]]:
    names = [
        "幼年与家庭底色",
        "求学与自我边界",
        "初入社会与试错",
        "能力成型与选择",
        "关系与责任扩张",
        "资源积累与杠杆",
        "压力周期与重整",
        "影响力与沉淀",
        "中后期转向与回馈",
        "晚期收束与传承",
        "晚年身心与关系",
        "终局叙事与总结",
    ]
    out: list[Dict[str, Any]] = []
    for i in range(stages):
        out.append(
            {
                "stage_index": i,
                "title": names[i] if i < len(names) else f"阶段{i+1}",
                "age_range": None,
            }
        )
    return out


def persona_round_prompt(
    *,
    persona: Dict[str, Any],
    seed: Dict[str, Any],
    life_state: Dict[str, Any],
    stage_title: str,
    stage_index: int,
    round_index: int,
    injection_text: str | None,
) -> List[Dict[str, Any]]:
    seed_digest = _hash_seed(seed)
    injection = injection_text.strip() if injection_text else ""
    sys = (
        "你是一个用于咨询师辅助的推演引擎中的子角色。你必须严格输出纯文本，不要 Markdown。"
        "你只能基于给定的结构化 seed 与当前状态做推演，不允许编造具体外部事实。"
        "要用‘倾向/可能/常见’表达，不要绝对断言。"
        "每次输出必须是 5-8 行短句，每行以「主题：」开头，中文全角冒号。"
        "主题可用：事件、机会、风险、关系、职业、财富、健康、情绪、建议、证据。"
        "证据行必须引用 seed 中的字段名路径（例如 visualization.outer_right.source_digits），至少 1 条。"
    )
    user = (
        f"【角色】{persona.get('name')} / {persona.get('school')}\n"
        f"【方法】{persona.get('methodology')}\n"
        f"【约束】{persona.get('constraints')}\n"
        f"【口吻】{persona.get('tone')}\n\n"
        f"【推演阶段】{stage_title}（第{stage_index+1}段）\n"
        f"【回合】{round_index+1}\n"
        f"【Seed指纹】{seed_digest}\n\n"
        f"【当前状态】{life_state}\n\n"
        f"【可选分支注入】{injection if injection else '无'}\n\n"
        f"【Seed（节选）】\n"
        f"- birth: {seed.get('birth')}\n"
        f"- inner_top_digit: {seed.get('inner_top_digit')}\n"
        f"- fusion_labels: {seed.get('fusion_labels')}\n"
        f"- fusion_inner_labels: {seed.get('fusion_inner_labels')}\n"
        f"- visualization keys: {list((seed.get('visualization') or {}).keys())}\n\n"
        "请输出本回合你认为最重要的事件候选与建议（5-8 行）。"
    )
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def moderator_prompt(
    *,
    seed: Dict[str, Any],
    life_state: Dict[str, Any],
    stage_title: str,
    stage_index: int,
    round_index: int,
    agent_outputs: List[Tuple[Dict[str, Any], str]],
) -> List[Dict[str, Any]]:
    sys = (
        "你是推演引擎的仲裁官（Moderator）。你要把多个流派的输出合并为一个‘被采纳事件’与状态增量。"
        "严格纯文本，不要 Markdown。"
        "输出固定 6 行：\n"
        "阶段主题：...\n"
        "被采纳事件：...\n"
        "核心风险：...\n"
        "关键机会：...\n"
        "状态增量：{resource:+?,stress:+?,relationship:+?,health:+?}（四项都要）\n"
        "证据链：...（至少 2 条，引用 seed 路径或 agent name）"
    )
    joined = "\n\n".join(
        [
            f"[{p.get('name')}/{p.get('school')}]\n{txt.strip()}"
            for p, txt in agent_outputs
        ]
    )
    user = (
        f"【推演阶段】{stage_title}（第{stage_index+1}段） 回合{round_index+1}\n"
        f"【当前状态】{life_state}\n\n"
        f"【各角色输出】\n{joined}\n\n"
        "请按格式输出。"
    )
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def skeptic_prompt(
    *,
    seed: Dict[str, Any],
    stage_title: str,
    stage_index: int,
    round_index: int,
    moderator_text: str,
) -> List[Dict[str, Any]]:
    sys = (
        "你是推演引擎的怀疑论审计官（Skeptic）。你只做质疑与校验，不做叙事。严格纯文本，不要 Markdown。"
        "输出固定 5 行：\n"
        "矛盾点：...\n"
        "证据不足：...\n"
        "过度确定：...\n"
        "需要补充：...\n"
        "建议修订：...\n"
        "每行必须尽量引用 seed 路径或指出缺少的证据类型。"
    )
    user = (
        f"【阶段】{stage_title}（第{stage_index+1}段）回合{round_index+1}\n"
        f"【Moderator 摘要】\n{moderator_text}\n\n"
        f"【seed 摘要】birth={seed.get('birth')} fusion_labels={seed.get('fusion_labels')} inner_top_digit={seed.get('inner_top_digit')}\n\n"
        "请按格式输出。"
    )
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def reconcile_prompt(
    *,
    seed: Dict[str, Any],
    life_state: Dict[str, Any],
    stage_title: str,
    stage_index: int,
    round_index: int,
    moderator_text: str,
    skeptic_text: str,
) -> List[Dict[str, Any]]:
    sys = (
        "你是推演引擎的复议仲裁官（Reconciler）。你要在不改变格式的前提下修订 Moderator 摘要，使其更可证据化、"
        "更少绝对断言，并补齐缺失项。严格纯文本，不要 Markdown。"
        "输出仍为固定 6 行（与 Moderator 完全一致的 6 行格式）。"
    )
    user = (
        f"【阶段】{stage_title}（第{stage_index+1}段）回合{round_index+1}\n"
        f"【当前状态】{life_state}\n\n"
        f"【原 Moderator】\n{moderator_text}\n\n"
        f"【Skeptic 审计】\n{skeptic_text}\n\n"
        "请输出修订后的 6 行。"
    )
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def _pick_domain_nodes(seed: Dict[str, Any]) -> List[tuple[str, str, str]]:
    nodes: list[tuple[str, str, str]] = []
    for i, label in enumerate((seed.get("fusion_labels") or [])[:3]):
        nodes.append((f"domain:outer:{i}", f"对外：{label}", "domain"))
    for i, label in enumerate((seed.get("fusion_inner_labels") or [])[:3]):
        nodes.append((f"domain:inner:{i}", f"对内：{label}", "domain"))
    nodes.append(("domain:down", "对下", "domain"))
    return nodes


def build_graph_from_seed_and_timeline(
    seed: Dict[str, Any],
    timeline: Dict[str, Any],
    *,
    personas: List[Dict[str, Any]],
) -> Dict[str, Any]:
    nodes: list[Dict[str, Any]] = []
    edges: list[Dict[str, Any]] = []

    def add_node(key: str, label: str, group: str) -> None:
        nodes.append({"id": key, "label": label, "group": group})

    add_node("seed", "Seed", "core")
    birth = (seed.get("birth") or {}).get("iso") or "birth"
    add_node("birth", str(birth), "core")
    edges.append({"source": "seed", "target": "birth", "type": "has"})

    top = seed.get("inner_top_digit") or {}
    top_digit = top.get("digit")
    if isinstance(top_digit, int):
        add_node("trait:inner_top", f"内核：{top_digit}", "trait")
        edges.append({"source": "seed", "target": "trait:inner_top", "type": "has"})

    for nid, label, group in _pick_domain_nodes(seed):
        add_node(nid, label, group)
        edges.append({"source": "seed", "target": nid, "type": "has"})

    for p in personas[:80]:
        pid = f"persona:{p.get('key')}"
        add_node(pid, str(p.get("name") or p.get("key") or "persona"), "persona")
        edges.append({"source": "seed", "target": pid, "type": "casts"})

    vis = seed.get("visualization") or {}
    for k in list(vis.keys())[:24]:
        nid = f"vis:{k}"
        add_node(nid, k, "xgbm")
        edges.append({"source": "seed", "target": nid, "type": "has"})

    for st in (timeline.get("stages") or [])[:80]:
        sidx = st.get("stage_index")
        sid = f"stage:{sidx}"
        add_node(sid, st.get("title") or sid, "stage")
        edges.append({"source": "birth", "target": sid, "type": "leads"})
        rounds = st.get("rounds") or []
        if isinstance(rounds, list):
            for rr in rounds[:64]:
                ridx = rr.get("round_index")
                eid = f"event:{sidx}:{ridx}"
                label = str(rr.get("event") or rr.get("adopted_event") or rr.get("moderator") or "").strip()
                label = label.replace("\n", " ")
                if len(label) > 26:
                    label = label[:26] + "…"
                add_node(eid, label or f"事件 {sidx}-{ridx}", "event")
                edges.append({"source": sid, "target": eid, "type": "has"})
                for dn, _, _ in _pick_domain_nodes(seed):
                    edges.append({"source": eid, "target": dn, "type": "touches"})

    coords: Dict[str, Dict[str, float]] = {}
    n = len(nodes) or 1
    for i, node in enumerate(nodes):
        angle = (i / n) * 6.283185307179586
        r = 160.0 if node["group"] != "core" else 80.0
        coords[node["id"]] = {
            "x": 220.0 + r * __import__("math").cos(angle),
            "y": 220.0 + r * __import__("math").sin(angle),
        }
    return {"nodes": nodes, "edges": edges, "coords": coords}


def _parse_moderator_block(text: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for ln in (text or "").splitlines():
        s = ln.strip()
        if not s:
            continue
        if "：" not in s:
            continue
        k, v = s.split("：", 1)
        k = k.strip()
        v = v.strip()
        if k == "阶段主题":
            out["stage_theme"] = v
        elif k == "被采纳事件":
            out["adopted_event"] = v
        elif k == "核心风险":
            out["core_risk"] = v
        elif k == "关键机会":
            out["key_opportunity"] = v
        elif k == "状态增量":
            out["state_delta_raw"] = v
        elif k == "证据链":
            out["evidence"] = v
    return out


def _is_valid_moderator_block(text: str) -> bool:
    parsed = _parse_moderator_block(text)
    required = ("stage_theme", "adopted_event", "core_risk", "key_opportunity", "state_delta_raw", "evidence")
    return all(parsed.get(k) for k in required)


def _retry_moderator_like(messages: List[Dict[str, Any]], *, max_tokens: int, temperature: float) -> str:
    return chat(messages=messages, max_tokens=max_tokens, temperature=temperature)


def run_simulation(
    *,
    seed: Dict[str, Any],
    locale: str,
    personas: List[Dict[str, Any]],
    stages: List[Dict[str, Any]],
    rounds_per_stage: int,
    agents_per_round: int,
    concurrency: int,
    max_agents: int,
    time_limit_seconds: int,
    debate_enabled: bool,
    max_tokens: int,
    temperature: float,
    injection_text: str | None,
    emit_action,
) -> Dict[str, Any]:
    life_state: Dict[str, Any] = {"resource": 0, "stress": 0, "relationship": 0, "health": 0}
    timeline: Dict[str, Any] = {"stages": []}
    pool: list[Dict[str, Any]] = [dict(p) for p in (personas or [])]
    start_ts = time.time()
    deadline = start_ts + max(300, min(int(time_limit_seconds), 1800))
    safety = 60.0
    avg_stats: dict[str, float] = {"avg": 18.0, "n": 0.0}

    def _time_left() -> float:
        return deadline - time.time()

    def _budget_exceeded() -> bool:
        return _time_left() <= 0.0

    def _should_stop_before_round() -> bool:
        left = _time_left()
        if left <= safety:
            return True
        per_round_est = (max(1, agents_per_round) / max(1, concurrency) + (3 if debate_enabled else 1)) * float(
            avg_stats["avg"]
        )
        return left <= per_round_est + safety

    def _emit_budget_notice(reason: str) -> None:
        emit_action(
            {
                "type": "run_notice",
                "ts": int(time.time()),
                "reason": reason,
                "time_limit_seconds": int(time_limit_seconds),
                "elapsed_seconds": int(time.time() - start_ts),
            }
        )

    for stage in stages:
        if _budget_exceeded():
            _emit_budget_notice("time_limit_reached_before_stage")
            break
        stage_index = int(stage["stage_index"])
        stage_title = str(stage["title"])
        stage_out: Dict[str, Any] = {"stage_index": stage_index, "title": stage_title, "rounds": []}
        for r in range(rounds_per_stage):
            if _should_stop_before_round():
                _emit_budget_notice("time_budget_stop_before_round")
                break
            pool2 = ensure_stage_agents(
                seed=seed,
                locale=locale,
                stage_title=stage_title,
                pool=pool,
                max_agents=max(8, min(int(max_agents), 200)),
            )
            if len(pool2) != len(pool):
                for p in pool2[len(pool) :]:
                    emit_action(
                        {
                            "type": "agent_spawned",
                            "ts": int(time.time()),
                            "persona_key": p.get("key"),
                            "persona_name": p.get("name"),
                        }
                    )
                pool = pool2
            active = pick_active_agents(
                seed=seed,
                stage_title=stage_title,
                round_index=r,
                pool=pool,
                agents_per_round=max(1, min(int(agents_per_round), 32)),
            )
            agent_outputs: list[Tuple[Dict[str, Any], str]] = []
            results: dict[str, Tuple[Dict[str, Any], str, int]] = {}
            def _call(p: Dict[str, Any]) -> Tuple[str, str, int]:
                msgs = persona_round_prompt(
                    persona=p,
                    seed=seed,
                    life_state=life_state,
                    stage_title=stage_title,
                    stage_index=stage_index,
                    round_index=r,
                    injection_text=injection_text,
                )
                t0 = time.time()
                txt = chat(messages=msgs, max_tokens=max_tokens, temperature=temperature)
                dt_ms = int((time.time() - t0) * 1000)
                return str(p.get("key") or ""), txt, dt_ms

            with ThreadPoolExecutor(max_workers=max(1, min(int(concurrency), 8))) as ex:
                futs = [ex.submit(_call, p) for p in active]
                for f in as_completed(futs):
                    if _budget_exceeded():
                        _emit_budget_notice("time_limit_reached_during_agent_calls")
                        break
                    try:
                        key, txt, dt_ms = f.result()
                    except Exception as e:
                        emit_action(
                            {
                                "type": "error",
                                "ts": int(time.time()),
                                "stage_index": stage_index,
                                "round_index": r,
                                "message": str(e),
                            }
                        )
                        continue
                    results[key] = (next((p for p in active if str(p.get("key") or "") == key), {}), txt, dt_ms)
                    avg_stats["n"] = float(avg_stats["n"]) + 1.0
                    avg_stats["avg"] = (float(avg_stats["avg"]) * (avg_stats["n"] - 1.0) + dt_ms / 1000.0) / float(
                        avg_stats["n"]
                    )

            for p in active:
                key = str(p.get("key") or "")
                if key not in results:
                    continue
                persona, txt, dt_ms = results[key]
                emit_action(
                    {
                        "type": "agent_action",
                        "ts": int(time.time()),
                        "stage_index": stage_index,
                        "round_index": r,
                        "persona_key": persona.get("key"),
                        "persona_name": persona.get("name"),
                        "latency_ms": dt_ms,
                        "text": txt,
                    }
                )
                agent_outputs.append((persona, txt))

            mod_msgs = moderator_prompt(
                seed=seed,
                life_state=life_state,
                stage_title=stage_title,
                stage_index=stage_index,
                round_index=r,
                agent_outputs=agent_outputs,
            )
            t0 = time.time()
            merged = _retry_moderator_like(
                mod_msgs,
                max_tokens=max_tokens,
                temperature=max(0.2, temperature - 0.2),
            )
            if not _is_valid_moderator_block(merged):
                merged = _retry_moderator_like(
                    mod_msgs
                    + [
                        {
                            "role": "user",
                            "content": "你刚才没有按固定 6 行格式输出。现在只输出 6 行，且每行必须分别以：阶段主题：/被采纳事件：/核心风险：/关键机会：/状态增量：/证据链：开头；不要任何多余解释。",
                        }
                    ],
                    max_tokens=max_tokens,
                    temperature=max(0.2, temperature - 0.25),
                )
            dt = int((time.time() - t0) * 1000)
            emit_action(
                {
                    "type": "moderator",
                    "ts": int(time.time()),
                    "stage_index": stage_index,
                    "round_index": r,
                    "latency_ms": dt,
                    "text": merged,
                }
            )
            parsed = _parse_moderator_block(merged)
            round_out: Dict[str, Any] = {"round_index": r, "moderator": merged, **parsed}

            if debate_enabled:
                smsgs = skeptic_prompt(
                    seed=seed,
                    stage_title=stage_title,
                    stage_index=stage_index,
                    round_index=r,
                    moderator_text=merged,
                )
                t0 = time.time()
                stext = chat(messages=smsgs, max_tokens=max_tokens, temperature=max(0.2, temperature - 0.2))
                dt = int((time.time() - t0) * 1000)
                emit_action(
                    {
                        "type": "skeptic",
                        "ts": int(time.time()),
                        "stage_index": stage_index,
                        "round_index": r,
                        "latency_ms": dt,
                        "text": stext,
                    }
                )
                rmsgs = reconcile_prompt(
                    seed=seed,
                    life_state=life_state,
                    stage_title=stage_title,
                    stage_index=stage_index,
                    round_index=r,
                    moderator_text=merged,
                    skeptic_text=stext,
                )
                t0 = time.time()
                revised = _retry_moderator_like(
                    rmsgs,
                    max_tokens=max_tokens,
                    temperature=max(0.2, temperature - 0.25),
                )
                if not _is_valid_moderator_block(revised):
                    revised = _retry_moderator_like(
                        rmsgs
                        + [
                            {
                                "role": "user",
                                "content": "你刚才没有按固定 6 行格式输出。现在只输出 6 行，且每行必须分别以：阶段主题：/被采纳事件：/核心风险：/关键机会：/状态增量：/证据链：开头；不要任何多余解释。",
                            }
                        ],
                        max_tokens=max_tokens,
                        temperature=max(0.2, temperature - 0.3),
                    )
                dt = int((time.time() - t0) * 1000)
                emit_action(
                    {
                        "type": "reconcile",
                        "ts": int(time.time()),
                        "stage_index": stage_index,
                        "round_index": r,
                        "latency_ms": dt,
                        "text": revised,
                    }
                )
                round_out["moderator"] = revised
                round_out.update(_parse_moderator_block(revised))

            stage_out["rounds"].append(round_out)

            for key in ("resource", "stress", "relationship", "health"):
                if key not in life_state:
                    life_state[key] = 0

        timeline["stages"].append(stage_out)
    graph = build_graph_from_seed_and_timeline(seed, timeline, personas=pool)
    return {"timeline": timeline, "graph": graph, "life_state": life_state, "personas": pool}
