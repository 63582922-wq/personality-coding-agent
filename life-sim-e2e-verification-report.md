# 深度推演（Step1–Step5）全链路合规性与可用性验证报告

生成时间：2026-06-03  
范围：xgbm「群智能体深度推演」新增链路（不改动原分析页输出）

## 1. 验证结论概览

### 1.1 生产级闭环能力
- 结论：**基本具备闭环**（可创建 run → 队列消费 → 推演过程产出 actions/timeline/graph/report → 前端可视化拉取），但存在**影响生产可用性的高风险点**（见 6.1）。

### 1.2 合规性（流程真实、非玩具）
- 结论：**流程为真实后端任务队列 + 工件落盘 + 前端轮询回放**，不是纯前端模拟；推演输出由后端 worker 实际生成，并以 artifacts/actions 形式落地。

### 1.3 风险评级（按影响范围）
- P0（阻断/严重误导）：2 项
- P1（体验显著受损/高概率触发）：3 项
- P2（局部缺陷/可接受但需迭代）：若干

## 2. 环境与部署前置核验

### 2.1 关键前置
- 后端：FastAPI（web/backend/main.py）启动时包含 life_sim_router，并启动后台 worker thread。
- 存储：SQLite（life_sim.sqlite3）+ artifacts 目录 + actions.jsonl（每 run）。
- AI Key：/api/status 返回 ai_key_configured=true（否则推演会失败）。
- build_mark 一致性：前端 EXPECTED_API_BUILD_MARK 与后端 /api/status build_mark 必须一致，否则前端会持续提示“前后端不一致”并误导用户。

### 2.2 可独立部署运行
- 结论：**可独立运行**（单服务进程内 worker 线程）；Render 上需挂载持久盘并设置 XGBM_DATA_DIR，确保 artifacts/db 不丢失。

## 3. Step1–Step5 全流程链路核验（端到端）

### Step 0（入口衔接）
- 入口：原分析页顶部按钮「群agent深度推演」（仅新增入口，不改原 AI 输出）。
- 输入：以 /api/encode 或原分析页 /api/compute 产出的结构化 payload 作为 seed_payload（过滤 AI 文案字段）。
- 输出：/api/life-sim/start 返回 run_id，并导航至 /life-sim/process/{run_id}。

### Step 1 Seed（输入包）
- 输入：seed_payload（xgbm 结构化结果）。
- 输出：artifacts/<run_id>/seed.json；前端通过 /api/life-sim/run/{id}/seed 展示。
- 核验点：Seed 展示为真实 JSON（非占位），且明确“不包含原分析页 AI 文案”。
- 状态：通过。

### Step 2 Cast（角色编排）
- 输入：locale + config.max_agents。
- 输出：personas.json；前端通过 /api/life-sim/run/{id}/personas 展示。
- 核验点：展示角色数量与基本信息。
- 状态：通过（但缺少“启用/禁用/编辑 persona”能力，见 6.2）。

### Step 3 Simulation（推演执行与讨论）
- 输入：seed + personas + stages + rounds + debate_enabled。
- 输出：
  - actions.jsonl（agent_action/moderator/skeptic/reconcile/run_state/error）
  - timeline.json / graph.json（完成态）
  - timeline.partial.json / graph.partial.json（运行中增量快照）
- 核验点：
  - 运行中能看到 actions 增长、进度条推进、当前节点提示；
  - debate_enabled=true 时，每回合应出现 skeptic/reconcile 两类动作。
- 状态：通过（debate 动作与增量图谱已接入；停止的即时性仍有限，见 6.1）。

### Step 4 Report（总报告）
- 输入：seed + timeline
- 输出：report.json；前端通过 /api/life-sim/run/{id}/result 展示 report 文本。
- 状态：通过（需要以完成态 run 进一步覆盖验收，见 6.1 的队列/阻塞风险）。

### Step 5 Interaction（追问）
- 输入：用户问题 + run_id
- 输出：/api/life-sim/run/{id}/chat（reply）
- 状态：通过（基本可用）。

## 4. 接口连通性与输入输出匹配

核心 API（抽样）：
- POST /api/life-sim/start：seed_payload → run_id
- GET /api/life-sim/run/{id}：run 状态 + queue/eta 派生字段（queue_position/estimated_wait_seconds/eta_seconds）
- GET /api/life-sim/run/{id}/seed、/personas、/result、/actions
- POST /api/life-sim/run/{id}/stop、/resume
- POST /api/life-sim/run/{id}/branch、GET /diff

结论：接口连通，数据结构一致，关键字段缺失已补齐（started_at/finished_at + eta/queue 计算）。

## 5. 运行时证据（关键路径）

以下为一次真实链路的关键证据片段（来自调试会话日志）：
- 前端点击入口并拿到 run_id（start 成功返回）：
  - App.tsx:startLifeSimFromCurrent 记录“start clicked / run created”
- 后端 /start 落盘 seed 并进入队列：
  - life_sim/router.py:/start 记录“start created”
- LifeSim 页轮询 run/result/actions，且 run 状态为 queued：
  - LifeSimPage.tsx:pollRun 记录 status=queued

## 6. 问题清单（风险等级 + 影响范围）

### 6.1 P0 / P1（必须修复）
1) P0：单 worker 队列长时间 queued 时，用户容易误判“没反应”
   - 已做：展示队列位置/当前运行任务/预计等待（estimated_wait_seconds）、进度条、当前节点提示。
   - 剩余风险：若 worker 被卡在单次 LLM 调用，stop 不会立即生效，队列仍可能长时间不动。

2) P0：life-sim 路由曾因 App 早返回导致全局主题/语言状态未生效
   - 已修复：App.tsx 不再在 hooks 之前早返回；life-sim 页新增主题/语言切换按钮。

3) P1：任务重启/异常中断时的恢复策略不足
   - 风险：进程重启可能留下“running 但无人执行”的假状态；以及用户对 stopped/failed 的可恢复性认知不清。
   - 建议：启动时对 running 任务做恢复/回收策略（队列重入或标记失败并提示）。

### 6.2 P2（建议迭代）
- Cast 缺少 persona 选择器（启用/禁用/权重/编辑），影响“可控推演”。
- 图谱布局与标签密度仍需进一步提升（目前通过缩放/hover/展开标签缓解，但仍非 MiroFish 等级）。
- 估时为经验估算（基于历史/默认基线），在模型耗时波动下可能不准确。

## 7. 已完成修复点（对应用户 2/3）

### 7.1 日夜模式 / 中英文模式一致性
- life-sim 页接入 App 的 theme/locale 全局状态与切换能力；
- 消除主要中英混杂（按钮、步骤、面板标题、图谱控制）。

### 7.2 状态可视化与交互反馈
- run 元信息增强：started_at/finished_at、queue_position/queue_size、eta_seconds、estimated_wait_seconds
- UI 增强：进度条、预计剩余/等待、当前处理节点（liveHint）、队列提示更明确

