# WAKA 优化方案

依据代码：`api/app/domain/services/agents/base.py`、`api/app/domain/models/memory.py`、`api/app/domain/services/flows/planner_react.py`、`api/app/domain/services/agent_task_runner.py`、`api/app/infrastructure/external/llm/openai_llm.py`。

按优先级分三档：**P0 先保稳定，P1 提效率，P2 是长期能力**。

---

## P0：稳定性和安全（建议先做）

### 1. 工具调用出错时报给 LLM，不让任务崩
**问题**：`base.py` 的 `invoke()` 里，`_get_tool()` 碰到模型编造的工具名会直接 `raise ValueError`；参数 JSON 解析失败也会抛异常。两种情况都会打断整个任务。

**改法**：把错误当作工具结果返回，让模型自己修正。

```python
try:
    function_args = await self._json_parser.invoke(tool_call["function"]["arguments"])
    tool = self._get_tool(function_name)
    result = await self._invoke_tool(tool, function_name, function_args)
except Exception as e:
    result = ToolResult(success=False, message=f"工具调用无效: {e}，请检查工具名和参数后重试")
```

### 2. 结构化输出校验失败时带着错误重试
**问题**：`create_plan`、`update_plan`、`execute_step`、`summarize` 都直接调 `Model.model_validate(parsed_obj)`，模型少一个字段就抛 `ValidationError`，流程中断。

**改法**：在 `BaseAgent` 里封装 `_invoke_structured(query, schema)`。校验失败时把 pydantic 错误信息作为 user 消息发回，最多重试 2 次；仍失败则降级为 `ErrorEvent`，不抛异常。

### 3. 工具重试区分是否幂等
**问题**：`_invoke_tool` 对所有工具都重试 `max_retries=3` 次。`shell_exec`、`file_write` 这类有副作用的操作重试可能导致重复执行。

**改法**：`BaseTool` 加 `idempotent: bool` 标记。只有搜索、读文件、浏览器查看等只读工具才重试，其它工具失败一次就把结果交给 LLM 判断。

### 4. 安全加固
| 项 | 现状 | 改法 |
|---|---|---|
| 密钥 | `config.yaml` 明文写着高德 key 和 Jina token | 改成 `${ENV_VAR}` 占位，加载时替换；`config.yaml` 加进 `.gitignore`，只提交 `config.example.yaml`；轮换已暴露的 key |
| docker.sock | api 容器挂载宿主机 Docker Socket | 等同宿主机 root。改用 docker-socket-proxy，只开放 containers create/start/stop |
| 沙箱资源 | 没有资源限制 | 创建沙箱时设置 `mem_limit`、`cpu_quota`、`pids_limit`，出网走代理白名单 |
| Prompt 注入 | 网页和搜索结果原样进入上下文 | 工具结果用 `<tool_output>` 包裹，system prompt 声明其中指令不执行；`rm -rf`、`curl \| sh` 等高危命令先经 `message_ask_user` 确认 |

### 5. 超时
**问题**：`openai_llm.py` 里 `self._timeout = 3600`，模型卡住会挂一小时。

**改法**：改成 120~300 秒并可配置；整个任务另设墙钟超时（如 30 分钟）。

---

## P1：效率和成本

### 6. 支持并行工具调用
**问题**：三处串行限制：`tool_calls[:1]`、`parallel_tool_calls=False`、`invoke()` 里 for 循环逐个 await。

**改法**：
- 做成可配置：`agent_config.parallel_tool_calls: true`，模型不支持时自动关闭。
- 只读工具用 `asyncio.gather` 并发，有副作用的保持串行：

```python
readonly = [c for c in calls if self._get_tool(name(c)).idempotent]
results = await asyncio.gather(*[self._invoke_tool(...) for c in readonly])
```

- 事件仍按 CALLING → CALLED 顺序 yield，前端不用改。
- `roll_back` 现在只处理 `tool_calls[0]`，要改成给所有未响应的 tool_call 补 tool 消息。

### 7. 上下文按 token 预算管理
**问题**：`Memory.compact()` 只清理 `browser_view`、`browser_navigate` 的结果；搜索、shell、`file_read` 的大段内容一直留在上下文，也没有 token 上限。

**改法**（三层）：
1. **写入时截断**：单条工具结果超过 N 字符（如 8k）时保留头尾，完整内容写进沙箱文件，上下文只放路径。
2. **步骤结束后压缩**：除最近 K 轮外，工具结果替换为一句摘要。
3. **调用前检查预算**：用 `tiktoken` 估算，超过模型窗口 70% 时触发 LLM 摘要，把中段历史压成一条 `system` 记忆。

### 8. 减少 Planner 调用次数
**问题**：每步执行完都调一次 `update_plan`，且每次重新生成整个计划。

**改法**：
- 仅在步骤 `success=False`、结果出现新信息等情况下才更新计划，成功的简单步骤直接进入下一步。
- 让 Planner 输出增量操作，如 `{"op":"replace","from_step":3,"steps":[...]}`。

### 9. Planner 不发送工具 schema
**问题**：`PlannerAgent` 设了 `tool_choice="none"`，但 `_get_available_tools()` 仍发送全部工具 schema（含 MCP），每次白白多几千 token。

**改法**：Planner 只把工具名和一句话描述写进 prompt，不传 `tools` 参数。

### 10. 流式输出和用量统计
- `openai_llm.py` 改用 `stream=True`，前端逐字显示最终总结。
- 记录每次调用的 `usage`，按 session 汇总入库。
- 服务商支持前缀缓存时，把 system prompt 和工具 schema 固定放在最前面。

### 11. 降低持久化开销
**问题**：`_add_to_memory` 每加一条消息就把整个 Memory 重写到数据库一次。

**改法**：改成追加写或按步骤批量写，保留“工具调用前后必须落盘”的一致性点。另外 `self._uow` 是共享实例，被多个 `async with` 反复进入，建议每次用 `self._uow_factory()` 新建。

---

## P2：能力增强

| 方向 | 方案 |
|---|---|
| 可观测性 | 接入 Langfuse 或 OpenTelemetry，记录每次 LLM 和工具调用的 trace（输入、输出、耗时、token） |
| 评测体系 | 准备 30~50 个固定任务，每次改动后跑回归，统计成功率、步数、token |
| 步骤级失败恢复 | 步骤失败后交给 Planner 重规划，设单步最大重试次数；任务中断后从最后完成的 step 继续 |
| 子 Agent 分工 | step 加 `agent_type`（researcher / coder / browser），每类只加载需要的工具和 prompt |
| 长期记忆 / RAG | 任务结束后提取经验存入向量库，下次规划时检索注入 |
| MCP 管理 | 工具懒加载、按需检索 Top-K；MCP 连接失败要降级，不影响启动 |

---

## 建议排期

| 阶段 | 内容 | 预估 |
|---|---|---|
| 第 1 周 | P0 第 1~5 条 | 2~3 天 |
| 第 2 周 | 可观测性 + 评测集（先建基线） | 2~3 天 |
| 第 3 周 | P1 第 6~9 条 | 3~4 天 |
| 之后 | 流式输出、子 Agent、长期记忆 | 按需 |

先做可观测性和评测集，否则 P1 的优化无法量化验证。
