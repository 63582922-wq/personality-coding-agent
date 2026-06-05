## 访问方式与限制
当前环境通过 git 直连 GitHub 存在不稳定/超时问题，但可以通过 GitHub API 与 raw 文件拉取关键源码与文档进行梳理。

## MiroFish 仓库结构速览（nativ3ai/MiroFish main）
从 GitHub API 树结构可见：
- backend（Python/FastAPI 风格，含 graph/simulation/report 多服务）
- frontend（Vue，含 Step1–Step5、GraphPanel、Counterfactual 等组件）
- tests/fixtures 内置 actions.jsonl 与 run_state.json 示例工件

## 与本项目的融合策略（不做“生搬硬拽”，按需求导向融合）

### 1) profile 化的运行参数思想
MiroFish 提供本地精简 profile（lean）来限制最大 agent 数和最大轮数，以适配本地推理吞吐。
本项目融合点：
- life-sim 增加 bounded_30m 模式作为默认配置，硬约束 time_limit_seconds=1800
- 将“agent 总数上限”和“每轮参与上限”拆开：max_agents≤200，agents_per_round 控制轮内吞吐
- 增加 concurrency（轮内并发）降低墙钟时间

对应落点：
- [schemas.py](file:///Users/cft/Desktop/xgbm/web/backend/life_sim/schemas.py)
- [simulation.py](file:///Users/cft/Desktop/xgbm/web/backend/life_sim/simulation.py)

### 2) actions 工件与可观测
MiroFish fixtures 中存在 actions.jsonl / run_state.json 的工件组织方式；本项目已采用 actions.jsonl 作为 UI 实时驱动核心，并扩展：
- agent_spawned（动态 agent 生成事件）
- run_notice（时间预算触发的可观测事件）

### 3) UI 信息架构与交互范式
MiroFish 前端是“Step1–Step5 + 图谱 + 动作流 + 反事实工作台”范式；本项目在不改动成熟分析页的前提下已实现同范式的 life-sim 独立链路，并持续对齐：
- 先骨架、后跳动（action 级增量）
- Graph/Split/Workbench 三视图
- 队列/运行/完成/失败全生命周期状态

## 尚需补齐（需要你确认的融合边界）
MiroFish 的核心在 GraphRAG、实体抽取、仿真平台（twitter/reddit）等，本项目当前 life-sim 的核心是“人生推演”与“反事实对比”。如果要做“代码级深度融合到同一引擎”，需要明确：
- 是将 MiroFish 的图谱抽取/实体体系作为本项目的 Stage/Persona 生成来源？
- 还是仅吸收其 profile/工件/可观测/UI 范式（当前已做）？

