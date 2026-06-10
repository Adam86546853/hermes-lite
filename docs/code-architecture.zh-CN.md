# Hermes Lite 代码简要架构

Hermes Lite 是一个轻量级 OpenAI-compatible coding agent。它的核心不是 Web MVC 分层，而是一条 Agent 运行链路：

```text
用户输入
  -> CLI / Gateway
  -> Runtime Factory
  -> Agent 主循环
  -> ModelClient 调用模型
  -> ToolRegistry 分发工具
  -> StateStore 持久化状态
  -> CLI / Gateway 输出回复
```

## 1. 入口层

相关文件：

- `hermes_lite/cli.py`
- `hermes_lite/gateway/runner.py`
- `hermes_lite/gateway/feishu.py`

职责：

- `cli.py` 提供本地 REPL。
- `gateway/*` 提供飞书 webhook 接入。
- 两者最终都会调用同一个 `Agent.run()`。

## 2. Runtime 组装层

相关文件：

- `hermes_lite/factory.py`

职责：

- 读取配置。
- 创建 `StateStore`、`Sandbox`、`ModelClient`、`ApprovalManager`。
- 注册工具。
- 创建 `MemoryStore`、`TodoStore`、`ConversationCompressor`。
- 组装最终的 `Agent`。

可以把 `factory.py` 理解成项目的依赖注入中心。

## 3. 配置层

相关文件：

- `hermes_lite/config.py`
- `hermes_lite/paths.py`

配置读取顺序：

1. 使用 `HERMES_LITE_HOME`，没有则使用 `~/.hermes-lite`。
2. 加载 `~/.hermes-lite/.env`。
3. 加载 `~/.hermes-lite/config.yaml`。
4. 将用户配置递归覆盖 `DEFAULT_CONFIG`。
5. 通过配置里的 env name 读取真实 API key。

典型 key：

```text
model.api_key_env -> CCSWITH_API_KEY / OPENAI_API_KEY
web_search.brave_api_key_env -> BRAVE_SEARCH_API_KEY
web_search.tavily_api_key_env -> TAVILY_API_KEY
```

## 4. Agent 主循环

相关文件：

- `hermes_lite/agent.py`

职责：

- 组装 system prompt。
- 注入项目上下文、长期记忆、todo 状态、历史消息。
- 调用模型。
- 解析模型返回的 tool calls。
- 执行审批。
- 调用工具。
- 将工具结果回填给模型。
- 保存消息、工具输出、usage。
- 输出工具执行进度。

当前 Agent 会注入 planning workflow，引导复杂任务使用 `update_plan` 拆解、更新和汇总。

## 5. 模型适配层

相关文件：

- `hermes_lite/model.py`

职责：

- 封装 OpenAI-compatible Chat Completions。
- 支持自定义 `base_url`、model、temperature、max_tokens。
- 对 transient 429 rate limit 做重试。
- 工具调用阶段使用非流式请求，最终文本通过 callback 输出。

## 6. 工具系统

相关文件：

- `hermes_lite/tools/registry.py`
- `hermes_lite/tools/__init__.py`

职责：

- `Tool` 定义工具 schema、handler、审批标记。
- `ToolRegistry.schemas()` 生成模型可见工具。
- `ToolRegistry.dispatch()` 执行具体工具。
- `tools/__init__.py` 根据配置注册启用工具。

## 7. 当前主要工具

文件与代码：

```text
read_file
read_many_files
write_file
patch_file
apply_patch
restore_checkpoint
search_files
rg_search
count_files
```

Web：

```text
web_search
web_fetch
weather_lookup
```

`web_search` 优先级：

```text
BRAVE_SEARCH_API_KEY -> TAVILY_API_KEY -> DuckDuckGo HTML fallback
```

Todo / Plan：

```text
todo_list
todo_add
todo_update
todo_review
update_plan
```

长期记忆：

```text
memory_search
memory_add
memory_clear
```

Shell / 代码执行：

```text
shell
execute_code
```

Skills / MCP：

```text
skills_list
skill_view
mcp_list
```

## 8. 状态存储层

相关文件：

- `hermes_lite/state.py`

使用 SQLite，默认位置：

```text
~/.hermes-lite/state.db
```

核心表：

```text
sessions
messages
messages_fts
conversation_summaries
memories
memories_fts
todos
approval_rules
checkpoints
tool_outputs
usage_events
meta
```

状态层负责保存会话、消息、工具输出、长期记忆、todo、checkpoint 和 usage。

## 9. 记忆与上下文

相关文件：

- `hermes_lite/memory.py`
- `hermes_lite/compression.py`
- `hermes_lite/context_files.py`
- `hermes_lite/todo.py`

职责：

- `memory.py` 负责 recall 和自动记忆。
- `compression.py` 负责加载历史、summary，并清理 orphan tool messages。
- `context_files.py` 负责加载 `AGENTS.md`、`.cursorrules`、`SOUL.md`。
- `todo.py` 负责 session 级 todo 存储。

记忆搜索流程：

```text
FTS5 MATCH
  -> 整句 LIKE fallback
  -> 关键词重叠 fallback
```

这个设计主要是为了兼容中文短语和多词查询。

## 10. 审批与沙箱

相关文件：

- `hermes_lite/approval.py`
- `hermes_lite/sandbox.py`

审批交互：

```text
y -> 仅本次允许
t -> 本会话始终允许当前工具
a -> 本会话始终允许所有需审批工具
N -> 拒绝
```

默认需要审批的工具：

```text
write_file
patch_file
apply_patch
shell
execute_code
memory_clear
restore_checkpoint
```

沙箱负责：

- 限制文件路径在 workspace 内。
- 限制 shell cwd 在 workspace 内。
- 拒绝 secret-like 文件读取。
- 拦截明确的 localhost、私有 IP、loopback IP、link-local IP。

## 11. 一次请求的完整链路

```text
用户输入
  -> cli.repl()
  -> runtime.agent.run()
  -> Agent 组装 system/context/memory/todo/history
  -> ModelClient.chat()
  -> 模型返回文本或 tool_calls
  -> ApprovalManager 判断是否审批
  -> ToolRegistry.dispatch()
  -> 具体工具执行
  -> 工具结果追加到 messages
  -> 模型继续生成最终回复
  -> StateStore 持久化本轮状态
  -> CLI 打印回复
```

## 12. 推荐源码阅读顺序

快速路径：

```text
hermes_lite/cli.py
hermes_lite/factory.py
hermes_lite/agent.py
hermes_lite/model.py
hermes_lite/tools/registry.py
hermes_lite/tools/__init__.py
hermes_lite/tools/file.py
hermes_lite/tools/web.py
hermes_lite/tools/todo.py
hermes_lite/tools/memory.py
hermes_lite/state.py
```

再补充阅读：

```text
hermes_lite/approval.py
hermes_lite/sandbox.py
hermes_lite/compression.py
hermes_lite/tools/execute_code.py
hermes_lite/gateway/
tests/
```

## 13. 关键测试

测试目录：

```text
tests/
```

重点测试文件：

```text
tests/test_state_and_tools.py
tests/test_web_tools.py
tests/test_memory_search.py
tests/test_plan_tool.py
tests/test_execute_code.py
tests/test_agent_progress.py
tests/test_context_sanitizer.py
tests/test_cli.py
tests/test_planning_guidance.py
```

这些测试基本就是当前功能的行为说明书。

## 14. 当前可继续优化的方向

1. `execute_code` 增加真正的进程级 timeout。
2. MCP 从 `mcp_list` 扩展到完整 tool calling。
3. `apply_patch` 支持更完整的 patch 语法。
4. `approval.persist_rules` 真正持久化。
5. 增加 `doctor` 检查搜索 provider、网络和 key。
6. 增加股票行情 / 基本面专用工具，减少网页抓取不稳定性。
