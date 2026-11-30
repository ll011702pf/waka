# WAKA —— 支持 MCP + A2A 协同与沙箱接管的通用 AI Agent 平台

> 一款对标 Manus 交互范式、支持完全私有化部署的多智能体（Multi-Agent）产品实践项目。系统通过 **Planner + ReAct 双智能体动态规划架构**，融合 **独立 Linux 浏览器沙箱（noVNC 人工接管）**、**MCP 标准化工具生态** 与 **A2A 跨智能体专家委派协议**，解决复杂长链路任务中的“执行迷失、垂直领域幻觉、黑盒不可控与上下文膨胀”四大核心痛点。

---

## 目录

1. [产品背景与核心痛点](#一产品背景与核心痛点)
2. [产品架构与多智能体协同机制](#二产品架构与多智能体协同机制)
3. [核心产品体验与人机协同（HITL）设计](#三核心产品体验与人机协同hitl设计)
4. [标杆垂直场景：A 股财报智能分析闭环](#四标杆垂直场景a-股财报智能分析闭环)
5. [生产级稳定性与容错策略](#五生产级稳定性与容错策略)
6. [AI 产品评估指标体系与演进路线图](#六ai-产品评估指标体系与演进路线图)
7. [项目结构与一键部署指南](#七项目结构与一键部署指南)

---

## 一、产品背景与核心痛点

传统单轮对话式大模型（Chatbot）或静态工作流（Workflow）在面对复杂真实业务任务时，普遍存在以下瓶颈：

| 核心痛点 | 传统方案局限 | WAKA 的产品化解决方案 |
| :--- | :--- | :--- |
| **1. 长链路任务易迷失** | 静态工作流无法应对运行时的意外变化；单 Agent 一步走到底极易偏离目标 | **Planner + ReAct 动态重规划**：每执行完一个原子步骤，根据真实返回结果动态增删/修正后续计划（`UPDATING`） |
| **2. 垂直场景幻觉与上下文膨胀** | 裸大模型聊财报易编造财务数字；把所有垂直工具硬塞给单个主 Agent 会导致 Token 暴涨、选错工具 | **MCP 取真数 + A2A 专家解耦**：用 MCP 拉取结构化真实报表消除幻觉，用 A2A 将深度分析委派给独立外部专家 Agent，实现能力封装与上下文隔离 |
| **3. 执行黑盒与人机边界模糊** | 用户不知道 AI 卡在哪一步；遇到登录态、验证码或关键分支决策时只能中断报错 | **双栏透明工作台 + 三级 HITL**：右侧实时投射「WAKA 的电脑」，支持输入框上方非阻塞选项确认条与 noVNC 远程桌面一键接管 |
| **4. 成本与性能不可观测** | 缺乏单任务 Token 消耗、缓存命中率与各子 Agent 上下文增长的可视化监控 | **内置会话级可观测调试面板**：实时统计每轮 Prompt/Completion/Cached Tokens、耗时曲线、子任务分工与记忆栈明细 |

---

## 二、产品架构与多智能体协同机制

### 2.1 整体业务与技术架构

```text
                                 ┌──────────────────────────┐
                HTTP (80/8088)   │       Nginx Gateway      │
             ───────────────────►│  统一反向代理 / WebSocket │
                                 └────────────┬─────────────┘
                                              │
                         ┌────────────────────┴────────────────────┐
                         │ /                                       │ /api
                         ▼                                         ▼
              ┌─────────────────────┐                   ┌─────────────────────┐
              │   Next.js 16 前端    │                   │   FastAPI 后端引擎   │
              │ • 双栏透明工作台     │                   │ • PlannerReActFlow  │
              │ • 内联 HITL 确认条   │                   │ • Memory 压缩与回滚  │
              │ • noVNC 远程接管层   │                   │ • SSE 实时事件流     │
              │ • Token/Agent 监控台 │                   └──────────┬──────────┘
              └─────────────────────┘                              │
                   ┌─────────────────┬─────────────────┬───────────┴───────────┬──────────────────┐
                   ▼                 ▼                 ▼                       ▼                  ▼
            ┌─────────────┐   ┌─────────────┐   ┌─────────────┐        ┌──────────────┐   ┌──────────────┐
            │ PostgreSQL  │   │    Redis    │   │   Sandbox   │        │  MCP 服务生态 │   │  A2A 外部专家 │
            │ 会话与分角色 │   │ Stream 队列 │   │ Ubuntu+VNC  │        │ • Tavily 搜索 │   │ • 中文财报分析│
            │ JSONB 记忆库 │   │ 异步任务调度 │   │ Chrome+Shell│        │ • 高德地图    │   │   专家 Agent  │
            └─────────────┘   └─────────────┘   └─────────────┘        │ • AkShare财报 │   │ (JSON-RPC)   │
                                                                       └──────────────┘   └──────────────┘
```

### 2.2 核心状态机设计（三层嵌套状态机）

系统通过三层状态机（编排流状态 `FlowStatus` → 会话状态 `SessionStatus` → 计划/步骤/工具细分状态）协同驱动前后端交互与异常恢复：

#### （1）智能体编排流状态：`FlowStatus`（6 个核心状态）

```mermaid
flowchart TD
    Start(["用户发消息 / 启动任务"]) --> CheckStatus{"检查 SessionStatus"}
    CheckStatus -- "PENDING 首次提问\n(跳过 roll_back)" --> IDLE["IDLE 空闲"]
    CheckStatus -- "COMPLETED 续聊\n(先 roll_back 兜底清理)" --> IDLE
    CheckStatus -- "RUNNING 中途插话\n(先 roll_back 删断链 tool_calls)" --> PLANNING
    CheckStatus -- "WAITING 恢复\n(roll_back 补全 message_ask_user 响应)" --> EXECUTING

    IDLE -- "SessionStatus 置 RUNNING" --> PLANNING["PLANNING 规划中\nPlannerAgent.create_plan()"]
    PLANNING -- "无步骤 / 计划为空" --> COMPLETED
    PLANNING -- "生成步骤列表" --> EXECUTING["EXECUTING 执行中\nReActAgent.execute_step()"]

    EXECUTING -- "调 message_ask_user" --> WAIT(["发出 WaitEvent 并挂起\nSessionStatus 切 WAITING"])
    EXECUTING -- "单步完成 -> compact_memory()" --> UPDATING["UPDATING 重规划\nPlannerAgent.update_plan()"]
    UPDATING --> EXECUTING

    EXECUTING -- "所有步骤完成 (get_next_step = None)" --> SUMMARIZING["SUMMARIZING 汇总交付\nReActAgent.summarize()"]
    SUMMARIZING --> COMPLETED["COMPLETED 已完成\nPlanEvent(COMPLETED) + DoneEvent"]
    COMPLETED --> Reset(["self.status 复位 IDLE\nSessionStatus 切 COMPLETED"])
```

| 状态 | 进入条件 | 触发的核心动作 | 产出的事件（领域事件 → SSE） | 下一跳流转 |
| :--- | :--- | :--- | :--- | :--- |
| **`IDLE`** | 流对象刚创建，或上一轮任务结束复位 | 准备启动一轮新任务 | 无 | → `PLANNING` |
| **`PLANNING`** | 从 `IDLE` 进入，或用户在 `RUNNING` 中途插话重规划 | 调用 `PlannerAgent.create_plan()` 理解意图、拆解原子步骤 | • `TitleEvent`（`title`）<br>• `MessageEvent`（`message`）<br>• `PlanEvent(CREATED)`（`plan`） | • 有步骤 → `EXECUTING`<br>• 无步骤 → `COMPLETED` |
| **`EXECUTING`** | 规划完成、计划更新完成，或从 `WAITING` 恢复续跑 | 1. 调 `plan.get_next_step()` 取下一未完成步骤<br>2. 调 `ReActAgent.execute_step()` 迭代调用沙箱/MCP/A2A 工具<br>3. 若模型调 `message_ask_user`，立即挂起并返回<br>4. 每步结束调用 `react.compact_memory()` 压缩记忆 | • `StepEvent(STARTED)`（`step`）<br>• `ToolEvent(CALLING/CALLED)`（`tool`）<br>• `MessageEvent`（`message`）<br>• `WaitEvent(question, options)`（`wait`）<br>• `StepEvent(COMPLETED/FAILED)`（`step`）<br>• 异常时 `ErrorEvent`（`error`） | • 跑完一步 → `UPDATING`<br>• 全部跑完（`step is None`）→ `SUMMARIZING`<br>• 触发 `WaitEvent` → 挂起结束本轮流 |
| **`UPDATING`** | `ReActAgent` 执行完一个步骤并完成记忆压缩后 | 调用 `PlannerAgent.update_plan(plan, step)`，根据刚完成的真实结果动态增删/调整剩余未完成步骤 | • `PlanEvent(UPDATED)`（`plan`） | → `EXECUTING` |
| **`SUMMARIZING`** | `plan.get_next_step()` 返回 `None`（所有步骤均已完成） | 调用 `ReActAgent.summarize()` 汇总全流程结果，并将交付物附件同步上传至 COS（沙箱 404 时复用 COS 历史记录） | • `MessageEvent(attachments=[...])`（`message`） | → `COMPLETED` |
| **`COMPLETED`** | 汇总完成，或规划判定无可执行步骤 | 将 `plan.status` 标记为 `COMPLETED`，重置 `self.status = IDLE`，循环结束 | • `PlanEvent(COMPLETED)`（`plan`）<br>• `DoneEvent`（`done`） | 退出 `while True` 循环并复位 `IDLE` |

#### （2）外层会话状态：`SessionStatus`（4 个状态）

| 状态 | 触发进入条件 | 后端行为（`PlannerReActFlow.invoke`） | 前端表现（`use-session-detail.ts`） |
| :--- | :--- | :--- | :--- |
| **`PENDING`** | 新建会话，尚未发过任何消息 | 直接从 `IDLE → PLANNING` 开始全新规划 | 显示首页推荐问题或空对话引导 |
| **`RUNNING`** | 用户发送消息启动任务，或后台流正在执行 | **若此时用户中途插话发新消息**：先对 `planner` 和 `react` 调用 `roll_back()` 清理未闭合 `tool_calls`，再将流状态切回 `PLANNING` 重新规划 | 展示「正在思考中...」与停止按钮；实时渲染右侧「WAKA 的电脑」 |
| **`WAITING`** | 执行过程中触发 `message_ask_user` 并发出 `WaitEvent` | 暂停本轮任务释放流；**当用户点击选项或回复后**：直接将流状态设为 `EXECUTING`（跳过重新规划，直接继续当前步骤） | 结束当前转圈，在输入框上方滑出**非阻塞内联确认条（`AskUserDialog`）**展示问题与快捷选项 |
| **`COMPLETED`** | 收到 `DoneEvent` 或 `ErrorEvent` | 本轮任务流退出并持久化最终 `events` 与 `memories` | 停止转圈，展示最终回复与交付物文件卡片 |

#### （3）计划、步骤与工具细分状态（驱动 UI 局部刷新）
- **`ExecutionStatus`**（`PENDING` / `RUNNING` / `COMPLETED` / `FAILED`）：挂在 `Plan` 与 `Step` 上，驱动 `plan.get_next_step()` 选择下一个未完成步骤。
- **`PlanEventStatus`**（`CREATED` / `UPDATED` / `COMPLETED`）：通知前端新建、刷新或完结底部任务进度条。
- **`StepEventStatus`**（`STARTED` / `COMPLETED` / `FAILED`）：通知前端折叠/展开左侧对话流中的步骤卡片。
- **`ToolEventStatus`**（`CALLING` / `CALLED`）：`CALLING` 时先展示「正在执行...」并预览参数；`CALLED` 后更新结果与截图/卡片内容。

---

### 2.3 关键架构取舍（Product & Architecture Trade-offs）

1. **为什么选择「Planner + ReAct 串行动态重规划」，而非盲目上多 Agent 并行？**
   - 真实复杂任务（如“先查股票代码 → 拉取最新财报 → 排查异常科目 → 定向深挖风险 → 出具报告”）具有强前后置数据依赖。
   - 盲目并行会导致子 Agent 之间缺乏共享事实依据、Token 消耗翻倍且冲突难合并；串行执行配合每步后的 `update_plan` 动态重规划，在准确性、可解释性与 Token 经济性上综合最优。

2. **MCP 与 A2A 的边界如何划分？（工具协议 vs 智能体协议）**
   - **MCP（Model Context Protocol）定位“手脚与标准化数据源”**：采用**扁平展开（Flat Schema）**注入 `tools` 列表，适合入参结构明确的能力（如联网搜索、地图查询、拉取 A 股标准财务报表）。
   - **A2A（Agent-to-Agent Protocol）定位“外部垂直领域专家”**：遵循标准 `/.well-known/agent-card.json` 发现机制与 JSON-RPC 2.0 `message/send` 通信。任务启动时自动将已启用外部专家的 `AgentCard`（名称、擅长领域、技能标签）注入主控系统提示词，实现**用户无感知的自动意图路由与专业子任务委派**。
   - **分层收益**：通用工具留在主控 WAKA，重领域 SOP 与专有数据源封装在外部 A2A Agent 内部，既防止主控上下文爆炸，又支持异构模型选型与权限隔离。

3. **上下文工程与记忆模型设计（Memory & Context Compression）**
   - **分角色隔离存储**：PostgreSQL `JSONB` 中按 `session_id + agent_name` 隔离记忆——`PlannerAgent` 仅消费每步最终摘要（`step.result`），上下文极度轻量；`ReActAgent` 维护工具调用流水。
   - **按步主动压缩（`compact_memory`）**：每完成一个子步骤，自动剔除历史消息中的推理思考链（`reasoning_content`）及大体积网页 DOM 快照（`browser_view` / `browser_navigate`），在保留核心数据结论的同时显著压降长任务后期 Token 成本。
   - **断链回滚保护（`roll_back`）**：当任务被暂停、停止或用户中途追问时，自动检测并清理未闭合的 `tool_calls`，杜绝大模型 API 报上下文格式校验错误。

---

## 三、核心产品体验与人机协同（HITL）设计

1. **双栏透明工作台（「对话流」+「WAKA 的电脑」）**
   - 左侧以结构化步骤折叠面板展示思考与结论，底部常驻实时任务计划进度条；
   - 右侧联动展示当前正在执行的终端输出、搜索结果卡片、网页实时画面及 Markdown/代码交付物预览，消除长耗时等待焦虑。

2. **渐进式三级人机协同（Human-in-the-Loop）**
   - **L1 静默进度通报（`message_notify_user`）**：一句话同步当前动作，不打断执行流。
   - **L2 非阻塞内联确认条（`message_ask_user` + `options`）**：当需要用户做方向决策或补充信息时，在输入框正上方平滑滑出内联确认卡片（附带 2~4 个预设快捷选项按钮），既不遮挡上方正文与右侧工作台，又支持一键点选或直接在输入框自定义回复。
   - **L3 noVNC 沙箱浏览器实时接管**：沙箱内置 `Xvfb + x11vnc + websockify`，前端一键唤起全屏远程桌面。遇到扫码登录、复杂验证码或敏感确认页时，用户可直接在网页内鼠标键盘接管沙箱 Chrome，完成后无缝交还 Agent 继续执行。

3. **会话级可观测性面板（Session Debug Panel）**
   - 面向产品调优与成本核算，支持查看单次会话的总输入/输出 Token、缓存命中 Token（Cached Tokens）、总耗时、单轮调用明细、子任务工具链分布以及 `planner` / `react` 实时上下文栈。

---

## 四、标杆垂直场景：A 股财报智能分析闭环

除通用搜索、行程规划与代码处理外，项目内置了一套完整的 **金融投研多智能体协同样板**，无需用户指定工具或外部 Agent 名称，即可全自动完成闭环：

```text
用户提问：“查询贵州茅台最近 4 期的核心财务摘要和现金流量表数据，做三大表拆解与风险排查并生成简报”
   │
   ├─► Step 1 [主控 Planner] 识别财报分析意图，自动匹配已注册的外部 A2A「中文财报分析专家 Agent」并生成 5 步计划
   ├─► Step 2 [MCP 取数] ReAct 调用 a-share-finance MCP (AkShare) 检索证券代码 600519，拉取近 4 期真实核心指标与三大表明细
   ├─► Step 3 [A2A 委派] ReAct 通过标准 A2A 协议将真实财务数据委派给「中文财报分析专家 Agent」，完成净现比、ROE 驱动与勾稽排雷
   └─► Step 4 [汇总交付] 主控整合原始财务表格与专家排雷结论，在沙箱生成 Markdown 深度简报并同步至 COS 挂载交付卡片
```

---

## 五、生产级稳定性与容错策略

针对真实线上环境中高频出现的异常边界，系统实现了多层工程兜底：

1. **搜索源纯净度与降级架构**：内置 `TavilySearchEngine`（对接 Tavily 官方搜索 API）替代易受机房 IP 反爬污染的裸网页爬虫，完整保留前端原生搜索结果卡片体验；当 API 不可用时平滑回退至 `BingSearchEngine`。
2. **大模型限流韧性（429 指数退避）**：针对上游模型服务商 QPM/TPM 限流（`429 RateLimitExceeded`），自动启用 `8s → 16s → 32s → 35s` 指数退避重试机制，避免瞬时并发导致长链路任务功亏一篑。
3. **非严格结构化输出自愈**：集成 `RepairJSONParser` 修复残缺 JSON；当模型在步骤收尾或最终总结时偶发输出纯文本，自动降级封装为合法的 `Step` / `Message` 对象，杜绝 Pydantic 校验崩溃。
4. **跨沙箱重建交付物持久化兜底**：当任务因长时间挂起等待（`WAITING`）或服务重启导致沙箱容器重建时，附件同步模块自动回退复用已上传至对象存储（COS）的历史文件记录，确保最终交付物卡片不丢失。

---

## 六、AI 产品评估指标体系与演进路线图

### 6.1 核心评估指标（Evaluation Metrics）

- **效果质量指标**
  - **端到端任务完成率（Task Success Rate）**：无需人工干预（或正常响应 HITL 后）成功交付完整结果的会话占比。
  - **数据事实忠实度（Faithfulness / 0 编造率）**：垂直场景（如财报简报）中引用的财务数值与 MCP 原始返回数据的一致率。
  - **关键风险召回率**：测试集（如存在“增收不增利”“净现比持续低于 0.5”“高应收高存货”样本）中核心风险点的检出比例。
- **体验与成本效率指标**
  - **单任务平均 Token 消耗与缓存命中率**：衡量 `compact_memory` 压缩策略与 Prompt 前缀缓存的降本效果。
  - **端到端交付耗时（P50 / P90）与单步工具调用成功率**。
  - **交付物采纳率**：最终生成的报告文件被用户预览/下载的比率。

### 6.2 后续产品演进规划（Roadmap）

1. **跨会话长期记忆（Long-term Memory）**：引入类 Mem0 向量+图谱混合记忆层，跨会话沉淀用户的关注标的、报告排版偏好与关注风险维度。
2. **渐进式领域技能库（Progressive Skills）**：在外部垂直 A2A Agent 内部按行业（消费品、重资产制造、银行金融）拆分标准 `SKILL.md` SOP，按需加载以进一步提升行业分析深度并节约 Token。
3. **无依赖子步骤受控并行（DAG 混合调度）**：在 `Planner` 生成的步骤中支持标注依赖关系，对互不依赖的信息采集步骤（如多公司对比取数）实施并行执行以缩短总耗时。
4. **自动化离线评测流水线（LLM-as-a-Judge）**：基于标准 Golden Dataset 构建回归评测脚本，每次调整 Prompt 或切换底层模型后自动输出准确率、Token 成本与耗时对比报告。

---

## 七、项目结构与一键部署指南

### 7.1 目录结构

```text
waka/
├── api/                          # 后端核心服务（FastAPI + DDD 分层架构）
│   ├── app/domain/               # 领域层：Planner/ReAct 智能体、状态机、Memory、MCP/A2A 工具抽象
│   ├── app/application/          # 应用层：会话管理、异步任务调度、配置管理服务
│   ├── app/infrastructure/       # 基础设施层：LLM 适配、Tavily/Bing 搜索、Docker 沙箱、COS、PG/Redis
│   └── app/interfaces/           # 接口层：RESTful API 与 SSE 流式事件映射
├── ui/                           # 前端交互工作台（Next.js 16 + React + Tailwind + noVNC）
├── sandbox/                      # 独立沙箱镜像（Ubuntu 22.04 + Chromium + Playwright + Xvfb/x11vnc）
├── examples/
│   ├── financial-mcp-server/     # A 股财报数据 MCP 服务（基于 AkShare，Streamable HTTP）
│   └── financial-a2a-agent/      # 中文财报分析专家 A2A 服务（遵循 AgentCard + JSON-RPC 2.0）
├── nginx/                        # Nginx 统一网关配置
├── docker-compose.yml            # 全栈 8 容器编排配置
└── .env                          # 环境变量配置
```

### 7.2 容器清单

| 容器名称 | 服务组件 | 核心职责 |
| :--- | :--- | :--- |
| `waka-nginx` | Nginx | 唯一对外暴露网关，路由前端页面、后端 API/SSE 与沙箱 VNC WebSocket |
| `waka-ui` | Next.js | 双栏智能体工作台、设置中心与可观测调试面板 |
| `waka-api` | FastAPI | 多智能体编排核心、工具/A2A 管理器与会话生命周期控制 |
| `waka-sandbox` | Ubuntu Sandbox | 隔离执行 Shell、Python 代码、文件读写及可视化 Chromium 浏览器 |
| `waka-financial-mcp` | FastMCP + AkShare | 提供 A 股代码检索、多期核心财务摘要及三大财务报表明细查询 |
| `waka-financial-a2a` | FastAPI A2A Server | 独立远程财报分析专家智能体，负责三大表勾稽拆解与财务风险排查 |
| `waka-postgres` | PostgreSQL 16 | 持久化会话元数据、事件流与分角色 `JSONB` 记忆栈 |
| `waka-redis` | Redis 7 | 基于 Redis Stream 的异步任务输入/输出流与状态同步 |

### 7.3 快速私有化部署

1. **前置要求**：Docker >= 20.10，Docker Compose >= 2.0（2核4G 云服务器建议开启 4GB Swap）。
2. **配置环境变量（`.env`）与模型/工具配置（`api/config.yaml`）**：
   - 在 `.env` 中配置 `NGINX_PORT`（如 `80` 或 `8088`）、数据库密码与腾讯云 COS 存储桶密钥；
   - 在 `api/config.yaml` 中配置 OpenAI 兼容大模型接口（`base_url`、`api_key`、`model_name`）及所需 MCP / A2A 服务开关。
3. **一键构建并启动全栈服务**：
   ```bash
   docker compose up -d --build
   docker compose ps
   ```
4. **访问系统**：浏览器打开 `http://<服务器IP>`（或 `http://localhost:8088`）即可使用。
