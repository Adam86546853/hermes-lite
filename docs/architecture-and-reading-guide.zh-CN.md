# Hermes Lite 架构与源码阅读指南

本文用于快速理解当前项目已有架构，并给出一条适合从零阅读源码的路径。

## 当前架构概览

Hermes Lite 是一个轻量级 OpenAI-compatible coding agent。核心结构可以分成以下几层：

### 1. CLI 入口层

相关文件：

- `hermes_lite/cli.py`

职责：

- 启动 REPL。
- 读取用户输入。
- 调用 `runtime.agent.run()`。
- 打印模型输出和工具执行进度。
- 捕获单轮 Agent 异常，避免整个 CLI 崩溃。

### 2. Runtime 组装层

相关文件：

- `hermes_lite/factory.py`

职责：

- 根据配置创建运行时对象。
- 初始化 `StateStore`、`ModelClient`、`Sandbox`、`ApprovalManager`、`ToolRegistry`、`MemoryStore`、`TodoStore`。
- 最终组装出 `Agent`。

### 3. 配置层

相关文件：

- `hermes_lite/config.py`
- `hermes_lite/paths.py`

职责：

- 定义 `DEFAULT_CONFIG`。
- 加载 `~/.hermes-lite/.env`。
- 加载 `~/.hermes-lite/config.yaml`。
- 将默认配置和用户配置递归合并。
- 解析模型 API key 对应的环境变量。

配置读取顺序：

1. 读取 `HERMES_LITE_HOME`，没有则使用 `~/.hermes-lite`。
2. 加载 `~/.hermes-lite/.env`。
3. 加载 `~/.hermes-lite/config.yaml`。
4. 用 `config.yaml` 覆盖 `DEFAULT_CONFIG`。
5. 运行时通过配置里的 env 名读取真实 key。

### 4. Agent 主循环层

相关文件：

- `hermes_lite/agent.py`

职责：

- 组装 system prompt。
- 注入项目上下文、长期记忆、todo/plan 状态、历史消息。
- 调用模型。
- 解析模型返回的 tool calls。
- 执行审批。
- 分发工具调用。
- 把工具结果回填给模型。
- 保存消息、工具输出、usage、memory。
- 输出工具执行进度。

当前 Agent 还会注入 planning workflow，引导复杂任务使用 `update_plan` 拆解任务，并持续更新 todo 状态。

### 5. 模型调用层

相关文件：

- `hermes_lite/model.py`

职责：

- 封装 OpenAI-compatible Chat Completions。
- 处理温度、max tokens、base URL、timeout。
- 对 transient rate limit 做重试。
- 在非工具最终回复时通过 callback 输出内容。

### 6. 工具注册与分发层

相关文件：

- `hermes_lite/tools/registry.py`
- `hermes_lite/tools/__init__.py`

职责：

- 定义 `Tool`。
- 生成 OpenAI tool schema。
- 根据配置注册启用的工具。
- 根据模型 tool call 分发到具体 handler。
- 捕获工具异常并返回 JSON 错误。

### 7. 文件与代码工具层

相关文件：

- `hermes_lite/tools/file.py`

已有能力：

- `read_file`
- `read_many_files`
- `write_file`
- `patch_file`
- `apply_patch`
- `restore_checkpoint`
- `search_files`
- `rg_search`
- `count_files`

特点：

- 文件读写被限制在 workspace 内。
- 写入、补丁、恢复 checkpoint 需要审批。
- `rg_search` 优先使用 `rg`。
- `count_files` 默认排除常见依赖、缓存和生成目录。

### 8. Web 与外部信息工具层

相关文件：

- `hermes_lite/tools/web.py`

已有能力：

- `web_search`
- `web_fetch`
- `weather_lookup`

搜索优先级：

1. 有 `BRAVE_SEARCH_API_KEY` 时使用 Brave Search API。
2. 有 `TAVILY_API_KEY` 时使用 Tavily。
3. 都没有时使用 DuckDuckGo HTML fallback。

`web_fetch` 会做 URL 安全检查，拒绝明确的 localhost、私有 IP、loopback IP、link-local IP。

### 9. Todo / Plan 工具层

相关文件：

- `hermes_lite/tools/todo.py`
- `hermes_lite/todo.py`

已有能力：

- `todo_list`
- `todo_add`
- `todo_update`
- `todo_review`
- `update_plan`

特点：

- 支持 pending、in_progress、done。
- `update_plan` 和 `todo_update` 都限制最多一个 `in_progress`。
- Agent 会把 active todo 注入上下文。

### 10. 长期记忆层

相关文件：

- `hermes_lite/tools/memory.py`
- `hermes_lite/memory.py`
- `hermes_lite/state.py`

已有能力：

- `memory_add`
- `memory_search`
- `memory_clear`

特点：

- 使用 SQLite 表保存长期记忆。
- 使用 FTS5 做全文索引。
- 对中文和多词查询提供 fallback：FTS -> 整句 LIKE -> 关键词重叠召回。
- `memory_clear` 需要审批，并会同步重建 FTS 索引。

### 11. Shell 与受限代码执行层

相关文件：

- `hermes_lite/tools/shell.py`
- `hermes_lite/tools/execute_code.py`

已有能力：

- `shell`
- `execute_code`

特点：

- 两者都需要审批。
- `shell` 在 workspace 内执行。
- `execute_code` 提供受限 Python 环境和少量 helper。
- `execute_code` 允许安全标准库导入，如 `datetime`、`json`、`math`、`re`。
- `execute_code` 仍需要进一步增强进程级 timeout。

### 12. 状态存储层

相关文件：

- `hermes_lite/state.py`

职责：

- 管理 SQLite schema。
- 保存 sessions、messages、memories、todos、checkpoints、tool_outputs、usage_events。
- 提供消息搜索、记忆搜索、checkpoint、usage 记录等能力。

### 13. 上下文压缩与历史清理层

相关文件：

- `hermes_lite/compression.py`

职责：

- 读取最近历史消息。
- 注入 conversation summary。
- 清理 orphan tool messages，避免上游出现 “No tool call found” 类错误。
- 在消息量较大时生成简单 extractive summary。

### 14. 审批与沙箱层

相关文件：

- `hermes_lite/approval.py`
- `hermes_lite/sandbox.py`

职责：

- 判断工具是否需要审批。
- 支持 once、always this tool、always all tools this session。
- 拒绝 shell 里伪造 `apply_patch`。
- 限制文件路径在 workspace 内。
- 限制 shell cwd 在 workspace 内。

### 15. Skills 与 MCP 层

相关文件：

- `hermes_lite/tools/skills.py`
- `hermes_lite/tools/mcp.py`

已有能力：

- `skills_list`
- `skill_view`
- `mcp_list`

当前状态：

- Skills 目前主要支持列出和读取。
- MCP 目前主要支持列出配置，完整 MCP tool calling 仍可继续补齐。

## 推荐源码阅读顺序

### 第一步：先看入口

阅读：

- `hermes_lite/cli.py`

重点问题：

- 用户输入从哪里进入？
- REPL 如何处理 `/help`、`/todo`、`/memory` 等命令？
- 普通自然语言输入如何进入 `agent.run()`？
- 工具进度如何打印？
- Agent 异常如何兜底？

### 第二步：看 Runtime 如何组装

阅读：

- `hermes_lite/factory.py`

重点问题：

- `build_runtime()` 创建了哪些组件？
- workspace 如何确定？
- session 如何创建？
- model、state、sandbox、tools 如何传给 Agent？

### 第三步：看配置系统

阅读：

- `hermes_lite/config.py`
- `hermes_lite/paths.py`

重点问题：

- 默认配置在哪里？
- `~/.hermes-lite/config.yaml` 如何覆盖默认配置？
- `.env` 什么时候加载？
- `OPENAI_API_KEY`、`BRAVE_SEARCH_API_KEY`、`TAVILY_API_KEY` 这种 key 是如何解析的？

### 第四步：重点读 Agent 主循环

阅读：

- `hermes_lite/agent.py`

重点问题：

- system prompt 由哪些部分组成？
- 记忆、todo、历史上下文如何注入？
- 模型返回 tool calls 后如何处理？
- 审批和工具分发在哪里发生？
- 工具结果如何回填给模型？
- 最终消息如何持久化？

这是最核心的文件，建议多读几遍。

### 第五步：看模型封装

阅读：

- `hermes_lite/model.py`

重点问题：

- OpenAI-compatible 请求参数有哪些？
- 429 rate limit 如何重试？
- 当前 streaming 是如何模拟的？
- 工具调用和最终文本输出有什么区别？

### 第六步：看工具系统骨架

阅读：

- `hermes_lite/tools/registry.py`
- `hermes_lite/tools/__init__.py`

重点问题：

- Tool schema 如何生成？
- 工具如何注册？
- 配置里的 `tools.enabled` 如何影响最终工具列表？
- 工具异常如何转成 JSON？

### 第七步：按工具类别阅读

建议顺序：

1. `hermes_lite/tools/file.py`
2. `hermes_lite/tools/web.py`
3. `hermes_lite/tools/todo.py`
4. `hermes_lite/tools/memory.py`
5. `hermes_lite/tools/shell.py`
6. `hermes_lite/tools/execute_code.py`
7. `hermes_lite/tools/skills.py`
8. `hermes_lite/tools/mcp.py`

重点问题：

- 每个工具的输入 schema 是什么？
- 哪些工具需要审批？
- 工具返回 JSON 的结构是什么？
- 工具失败时如何表达错误？

### 第八步：看状态存储

阅读：

- `hermes_lite/state.py`

重点问题：

- SQLite 有哪些表？
- messages 如何保存？
- tool outputs 如何保存？
- memory 如何写入和检索？
- todo 如何存储？
- checkpoint 如何恢复？

### 第九步：看上下文压缩与历史清理

阅读：

- `hermes_lite/compression.py`

重点问题：

- 最近历史如何加载？
- orphan tool message 为什么要清理？
- summary 什么时候生成？

### 第十步：看审批和沙箱

阅读：

- `hermes_lite/approval.py`
- `hermes_lite/sandbox.py`

重点问题：

- 哪些工具需要审批？
- `y`、`t`、`a` 分别代表什么？
- shell 和文件路径如何限制在 workspace 内？
- 哪些 URL 或路径会被拒绝？

### 第十一步：最后看测试

阅读：

- `tests/test_state_and_tools.py`
- `tests/test_web_tools.py`
- `tests/test_memory_search.py`
- `tests/test_plan_tool.py`
- `tests/test_execute_code.py`
- `tests/test_agent_progress.py`
- `tests/test_context_sanitizer.py`
- `tests/test_cli.py`
- `tests/test_planning_guidance.py`

测试基本就是当前行为的验收说明。建议边读源码边对照测试。

## 最短阅读路径

如果只想快速掌握主链路，按下面顺序即可：

```text
cli.py
-> factory.py
-> agent.py
-> model.py
-> tools/registry.py
-> tools/__init__.py
-> tools/file.py
-> tools/web.py
-> tools/todo.py
-> tools/memory.py
-> state.py
```

## 一次用户输入的完整链路

以普通自然语言请求为例：

```text
用户输入
-> cli.repl()
-> runtime.agent.run()
-> Agent 组装 system/context/history/memory/todo
-> ModelClient.chat()
-> 模型返回文本或 tool_calls
-> ApprovalManager 判断是否需要审批
-> ToolRegistry.dispatch()
-> 具体工具执行
-> tool result 追加到 messages
-> 模型继续生成最终回答
-> StateStore 保存消息、工具输出、usage
-> CLI 打印最终回复
```

## 建议重点关注的后续优化点

1. `execute_code` 增加真正的进程级 timeout。
2. MCP 从 `mcp_list` 扩展到完整 tool calling。
3. `apply_patch` 支持更完整的 patch 语法。
4. Web 搜索增加 provider 健康检查和 `/doctor` 诊断。
5. 股票行情/基本面增加专用工具，减少网页抓取的不稳定性。
6. approval 规则持久化，让 `persist_rules` 真正生效。
