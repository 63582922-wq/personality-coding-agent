## 目标与约束

### 运行时长（硬约束）
- 单次推演（Step1–Step5 全流程）必须在 30 分钟内完成（本地与 Render 均适用）。
- debate（skeptic + reconcile）功能与交互必须完整保留，不删减、不绕过。

### 核心策略（在不删 debate 的前提下实现 30 分钟）
推演时长的主导项是模型调用次数与单次调用延迟。为保证 ≤30 分钟，采取三层约束：
1. 预算：设置 time_limit_seconds=1800，并在 run_simulation 内做 deadline 预算调度，临近预算时停止进入下一 round，仍继续生成报告与工件，确保全流程结束。
2. 规模：不再“每回合所有 agent 全出手”。每回合限制 active agents（agents_per_round），但允许运行中动态扩展 agent pool（max_agents≤200）。
3. 吞吐：对同一 round 内的 agent_action 调用并发执行（concurrency），降低 wall-clock。

## 现状：7 个 agent 是否足以支撑完整人生推演？

### 结论
7 个固定 agent（尤其缺少显式的财务/职业/关系/健康/风险等专精角色）只能产出“单视角偏方法论”的推演，不足以覆盖“人生推演”的多域约束与证据链要求。它可以作为基础引擎，但不足以作为高可信度的决策级推演框架。

### 原因（简要）
- 人生推演天然是多域问题：职业/教育、家庭关系、财务风险、健康压力、迁移选择、法律合规、晚期传承等，每域的知识结构与风险表达不同。
- 单靠“命理/性格/系统动力学”容易出现：
  - 缺少可执行的职业与财务约束（现金流、杠杆、风险边界）
  - 缺少关系与沟通策略的细分（边界、冲突修复脚本）
  - 缺少健康与压力管理的预警信号与恢复节奏
  - 缺少合规/法律风险的兜底提示

## agent 类型缺口分析与补充方案

### 缺口（按最影响可信度的优先级）
1. 职业/能力栈：长期路线、试错成本、机会窗口
2. 财务/风险：现金流、风险敞口、杠杆边界、纪律
3. 关系/家庭：沟通脚本、边界、冲突修复、亲子
4. 健康/压力：负荷-恢复、倦怠征兆、生活纪律
5. 合规/法律风险：合同、劳动、家庭、资产风险提示
6. 迁移/生活方式：环境约束、试住策略、迁移决策维度
7. 晚期/传承：价值观传承、关系修复、角色收束

### 补充方案（不固定总数量，只给阈值）
- 设置 max_agents≤200，作为“可扩展上限”。
- 基础 pool：保留原有方法论型角色（八字/紫微/占星/MBTI/行为分析/系统动力学）作为稳定底座。
- 动态扩展：根据阶段标题与 seed 关键词，在推演过程中按需加入：
  - career_coach、education_planner、leadership_mentor、entrepreneur_mentor
  - finance_planner、legal_risk
  - relationship_therapist、parenting_coach
  - health_advisor、burnout_specialist
  - relocation_strategist、legacy_planner
- 轮内参与：每回合从 pool 里挑选 active agents（agents_per_round），以保证吞吐与预算可控。

## 动态 Agent 机制（已落地的运行机制）
- pool 允许在推演中增长（直到 max_agents 上限），通过 action `agent_spawned` 做可观测事件。
- 每回合不固定总数量，只限制 active agents 数量上限（agents_per_round），满足 30 分钟硬约束。

## 与 MiroFish 的对齐点（方法论层）
MiroFish 在本地/资源受限运行时也采用“精简 profile、限制 agents 与 rounds”的策略来保证可运行与可交互性。当前实现吸收了这类 profile 化思想，但保持本项目的 life-sim 结构（Step1–Step5 + debate + actions.jsonl）不变。

