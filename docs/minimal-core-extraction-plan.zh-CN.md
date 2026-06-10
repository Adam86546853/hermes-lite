# Hermes Agent 最小可运行框架抽取方案

生成日期：2026-05-28

## 1. 结论

可行，但建议把目标定义为“抽取 Hermes 的核心思想，重新组装一个轻量可运行框架”，而不是在当前代码库里直接删除大量模块。

原因很直接：当前仓库已经是完整产品形态，单个入口和运行时文件就很大。例如当前源码中：

```text
cli.py                         15088 行
gateway/run.py                 18589 行
run_agent.py                    4438 行
agent/conversation_loop.py      4350 行
hermes_cli/config.py            5734 行
hermes_state.py                 3279 行
gateway/platforms/feishu.py     5120 行
gateway/platforms/base.py       4241 行
```

所以目标不应机械限定为“1 万行以内”，而应是：参考现有 Hermes 的核心逻辑，重新组织出一个边界清晰、无冗余、可维护的 Core。代码量可以为了安全边界、SQLite 状态、会话压缩和本地记忆适当增加，但仍要避免把完整 Hermes 的历史兼容分支、多 provider、多平台和 UI 复杂度带进去。

建议产物定位：

```text
Hermes Lite / Hermes Core

一个小型 OpenAI-compatible Agent 框架：
- CLI 入口
- OpenAI-compatible Chat Completions 模型调用
- 最小工具注册和工具调用循环
- 常用本地工具
- local 执行环境 + 明确 sandbox 边界
- SQLite 会话、压缩摘要和本地记忆
- 权限审批
- 用户级插件
- 用户 skills
- 一个简化飞书 gateway
- 清晰扩展接口
```

## 2. 目标边界

### 2.1 保留目标

1. 保留 Agent 核心循环：模型响应、tool calls、工具执行、结果回填、继续模型调用。
2. 保留 OpenAI-compatible API：`base_url`、`api_key`、`model`、`chat.completions.create()`。
3. 保留最小 CLI：一问一答、交互 REPL、少量 slash command。
4. 保留飞书 gateway：只保留一个平台实现，并提供平台扩展接口。
5. 保留常用工具：文件、搜索、终端、简单 Web、skills。
6. 保留用户插件：只加载用户目录插件，不加载内置复杂插件生态。
7. 保留用户 skills：从用户安装/创建目录读取。
8. 保留 local 执行环境：不支持 Docker、SSH、Modal、Daytona 等，但要有 `Sandbox` 抽象和 local sandbox 边界。
9. 状态存储使用 SQLite：会话、消息、摘要、记忆、审批策略都落在 SQLite。
10. 保留权限审批：文件写入、shell、潜在危险命令、越界路径等都必须走审批策略。
11. 保留会话压缩：上下文超过阈值时压缩旧消息，降低长会话成本和延迟。
12. 保留本地记忆：SQLite + FTS5 的轻量记忆，不引入外部 memory provider。
13. 保留基础日志和配置。

### 2.2 明确裁剪

建议第一版不要保留：

- Ink TUI。
- Dashboard / Web UI。
- ACP 编辑器适配器。
- 多 provider profile 系统。
- Anthropic / Bedrock / Gemini / Codex Responses 专用适配。
- Credential pool / OAuth provider。
- 多平台 Gateway。
- 复杂飞书卡片、文件/图片/音频上传下载、飞书文档/评论自动化等增强能力。
- 复杂多模型 context compression 策略。
- Prompt caching 特化逻辑。
- 外部 Memory provider 插件体系。
- Kanban 多 agent 协作。
- Cron scheduler。
- Browser automation。
- 图像、视频、TTS、STT。
- 轨迹采样和训练数据生成。
- 多执行环境。
- 完整 checkpoint/rollback 系统。

这些能力不是不能加，而是不应进入第一版 Core。第一版要优先保证主链路、状态、安全边界、压缩和本地记忆稳定。

## 3. 建议目录结构

建议新建独立目录，例如 `lite/` 或新仓库：

```text
hermes-lite/
├── pyproject.toml
├── README.md
├── hermes_lite/
│   ├── __init__.py
│   ├── cli.py                 # CLI 入口
│   ├── agent.py               # Agent 核心循环
│   ├── model.py               # OpenAI-compatible client wrapper
│   ├── messages.py            # message/tool_call 数据转换
│   ├── config.py              # YAML + env 配置
│   ├── state.py               # SQLite 会话、消息、摘要、记忆
│   ├── compression.py         # 会话压缩
│   ├── memory.py              # SQLite + FTS5 本地记忆
│   ├── approval.py            # 权限审批与策略
│   ├── sandbox.py             # local sandbox 边界
│   ├── checkpoints.py         # 轻量文件回滚
│   ├── context_files.py       # AGENTS.md / 用户身份文件
│   ├── setup.py               # setup / doctor
│   ├── usage.py               # token usage / logs helpers
│   ├── todo.py                # agent todo list + periodic review
│   ├── mcp.py                 # MCP client / server config / tool bridge
│   ├── skills.py              # 用户 skills 加载
│   ├── plugins.py             # 用户插件加载
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── registry.py        # ToolRegistry
│   │   ├── file.py            # read/write/search/patch
│   │   ├── shell.py           # local terminal
│   │   ├── web.py             # web_fetch + Tavily web_search
│   │   ├── execute_code.py    # sandboxed Python code execution
│   │   ├── todo.py            # todo_list / todo_update / todo_review
│   │   ├── mcp.py             # MCP-discovered tools
│   │   └── skills.py          # skills list/view
│   └── gateway/
│       ├── __init__.py
│       ├── base.py            # PlatformAdapter 接口
│       ├── feishu.py          # 简化飞书 adapter
│       └── runner.py          # gateway runner
└── tests/
    ├── test_agent_loop.py
    ├── test_tools.py
    ├── test_approval.py
    ├── test_compression.py
    ├── test_memory.py
    ├── test_checkpoints.py
    ├── test_context_files.py
    ├── test_todo.py
    ├── test_execute_code.py
    ├── test_mcp.py
    ├── test_plugins.py
    └── test_config.py
```

## 4. 代码规模策略

不再把 1 万行作为硬限制。新的原则是：

1. 代码围绕核心运行链路组织，不复制历史兼容层。
2. 安全边界、SQLite、压缩和记忆属于核心能力，允许占用必要代码量。
3. Gateway、飞书、CLI、工具实现必须降级到“可用但不豪华”。
4. 每个模块有单一职责，不把所有分支堆回一个巨型 `run_agent.py` 或 `gateway/run.py`。
5. 第一版目标建议控制在 1.5 万 - 2.5 万行左右；加入 SQLite、审批、压缩、记忆、todo、execute_code、MCP、飞书后，继续用 1.2 万以内作为硬目标不现实。

建议规模预算：

```text
agent.py                    1200 - 1800 行
model.py                    250 - 450 行
messages.py                 200 - 350 行
compression.py              400 - 800 行
memory.py                   500 - 900 行
approval.py                 400 - 800 行
sandbox.py                  300 - 600 行
checkpoints.py              250 - 500 行
context_files.py            200 - 400 行
setup.py                    250 - 500 行
usage.py                    200 - 400 行
todo.py                     250 - 500 行
mcp.py                      500 - 1000 行
tools/registry.py           250 - 400 行
tools/file.py               600 - 900 行
tools/shell.py              300 - 500 行
tools/web.py                500 - 900 行
tools/execute_code.py       500 - 900 行
tools/todo.py               250 - 500 行
tools/mcp.py                300 - 600 行
tools/skills.py             200 - 350 行
cli.py                      600 - 1000 行
config.py                   300 - 500 行
state.py                    700 - 1200 行
skills.py                   250 - 500 行
plugins.py                  300 - 600 行
gateway/base.py             300 - 500 行
gateway/feishu.py           800 - 1400 行
gateway/runner.py           400 - 800 行
tests                       1500 - 2500 行
```

要控制规模，关键不是砍掉安全和状态，而是不要把多 provider、多平台、多 UI、多执行环境和历史迁移逻辑带入 Core。

## 5. 最小 Agent 设计

### 5.1 Agent 类

建议只保留一个简单 `Agent`：

```python
class Agent:
    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str,
        tools: ToolRegistry,
        state: StateStore,
        approval: ApprovalManager,
        sandbox: Sandbox,
        memory: MemoryStore,
        compressor: ConversationCompressor,
        cancellation: CancellationToken | None = None,
        system_prompt: str = "",
        max_iterations: int = 20,
    ): ...

    def run(
        self,
        user_message: str,
        history: list[dict] | None = None,
        stream_callback: callable | None = None,
    ) -> dict: ...
```

返回结构：

```python
{
    "final_response": "...",
    "messages": [...],
    "tool_calls": [...],
    "usage": {...},
}
```

### 5.2 Agent Loop

保留最小循环：

```text
cancellation.raise_if_cancelled()
tool_calls = []
usage_total = {}
memory_context = memory.recall(user_message)
history = compressor.prepare_context(session_id, history)
project_context = context_files.load(workspace)
messages = system + project_context + skills + memory_context + compressed_history + user
for i in range(max_iterations):
    cancellation.raise_if_cancelled()
    response = model.chat(messages, tools=registry.schemas(), stream_callback=stream_callback)
    usage_total = usage.merge(usage_total, response.usage)
    assistant = response.message
    messages.append(assistant)

    if not assistant.tool_calls:
        final_response = assistant.content
        break

    for call in assistant.tool_calls:
        cancellation.raise_if_cancelled()
        tool_calls.append(call)
        decision = approval.check(call.name, call.arguments, sandbox)
        if decision.requires_user:
            decision = approval.ask_user(decision)
        if not decision.allowed:
            result = approval.denied_result(decision)
        else:
            sandbox.validate_tool_call(call.name, call.arguments)
            result = registry.dispatch(call.name, call.arguments)
        messages.append(tool_result_message(call.id, call.name, result))

else:
    final_response = iteration_limit_response(messages)

new_messages = state.extract_new_turn_messages(messages)
state.persist_turn(session_id, new_messages, tool_outputs, usage=usage_total)
compressor.maybe_update_summary(session_id)
memory.maybe_store_turn(session_id, user_message, final_response)
usage.record(session_id, usage_total)
return {
    "final_response": final_response,
    "messages": messages,
    "tool_calls": tool_calls,
    "usage": usage_total,
}
```

第一版建议保留：

- 工具调用先顺序执行。
- 不做并发工具执行。
- 不做复杂 fallback。
- 不做 provider 专属消息修复。
- 做阈值触发的会话压缩。
- 做 SQLite 本地记忆召回和写入。
- 做工具执行前的审批与 sandbox 校验。
- 做 cancellation token，中断模型循环和工具执行。
- 注入项目上下文文件。
- 记录 token usage。
- 只持久化本轮新增消息和工具输出，避免恢复历史后重复写入。
- 不做 trajectory 保存。

这样仍能保持代码简洁，同时避免长上下文成本失控，也避免 shell/file 工具没有安全闸门。

### 5.3 会话压缩

会话压缩建议作为 Agent 核心能力保留，但实现要简单：

```text
触发条件：
  - 估算 token 超过 context_budget * compression_threshold
  - 或消息数量超过 max_history_messages

输入：
  - 旧摘要 summary
  - 即将被裁剪的旧消息

输出：
  - 新 summary
  - 保留最近 N 轮原始消息
```

压缩结果存入 SQLite：

```sql
conversation_summaries(
  session_id TEXT PRIMARY KEY,
  summary TEXT NOT NULL,
  covered_message_id INTEGER,
  updated_at REAL NOT NULL
)
```

第一版不需要复杂多模型压缩。可以复用主模型，或者配置一个 `compression.model`，仍走 OpenAI-compatible chat completions。

### 5.4 本地记忆

记忆可以保留，但不引入外部 memory provider。建议实现成 SQLite + FTS5 的本地记忆：

```text
memory.recall(query):
  - 用 FTS5 搜索相关记忆
  - 控制条数和总字符数
  - 作为 system/context block 注入

memory.maybe_store_turn(user, assistant):
  - 简单规则或 LLM 判断是否值得存
  - 存储偏好、长期事实、项目约定、用户明确要求记住的内容
```

表结构：

```sql
memories(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  content TEXT NOT NULL,
  source_session_id TEXT,
  source_message_id INTEGER,
  tags TEXT,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);

CREATE VIRTUAL TABLE memories_fts USING fts5(content, tags);
```

第一版可以先用明确触发规则：

- 用户说“记住……”
- 用户说“以后都……”
- CLI 命令 `/memory add ...`

后续再加 LLM 自动提取，避免第一版引入太多误记忆风险。

## 6. 模型层

只保留 OpenAI-compatible Chat Completions：

```python
from openai import OpenAI

client = OpenAI(api_key=api_key, base_url=base_url)
client.chat.completions.create(
    model=model,
    messages=messages,
    tools=tools,
)
```

配置项建议：

```yaml
model:
  name: "gpt-4.1-mini"
  base_url: "https://api.openai.com/v1"
  api_key_env: "OPENAI_API_KEY"
  temperature: 0.2
  max_tokens: 4096
agent:
  max_iterations: 20
```

不保留：

- provider registry。
- provider aliases。
- OAuth。
- credential pool。
- Responses API。
- provider-specific headers。
- context length probing。
- pricing/cost 估算。

如需兼容 OpenRouter、LiteLLM、vLLM、Ollama，只要它们提供 OpenAI-compatible `/chat/completions` 即可通过 `base_url` 使用。

## 7. CLI 入口

### 7.1 功能范围

保留一个简单 REPL：

```text
hermes-lite
> 你好
assistant...
> /help
> /tools
> /skills
> /model gpt-4.1-mini
> /reset
> /quit
```

建议 slash command：

```text
/help       显示帮助
/tools      列出工具
/skills     列出用户 skills
/model      查看或切换当前模型
/config     显示配置路径和当前模型配置
/reset      清空当前会话
/history    显示最近消息
/quit       退出
```

不保留：

- prompt_toolkit 高级 UI。
- Rich 大量装饰。
- TUI。
- 复杂 autocomplete。
- voice、image paste、checkpoint rollback。
- background/queue/steer/goal/subgoal。

### 7.2 CLI 实现建议

第一版可以从标准库 `input()` 起步，避免一开始引入复杂终端状态：

```python
while True:
    text = input("> ").strip()
    if text.startswith("/"):
        handle_command(text)
    else:
        result = agent.run(text, history)
        print(result["final_response"])
        history = result["messages"]
```

但如果同时要求 streaming、`Ctrl+C` 中断和审批交互，CLI 需要额外约束：

- streaming 打印与审批 prompt 不能同时写 stdout，避免输出交错。
- `Ctrl+C` 第一次应取消当前模型/工具调用，第二次再退出 REPL。
- 审批时暂停 token streaming，用户选择后再继续工具执行。
- 如果标准库实现开始变复杂，可以只引入很薄的 prompt/input 抽象，不需要完整 prompt_toolkit UI。

## 8. Gateway：保留飞书 + 扩展接口

### 8.1 平台接口

定义最小 adapter 抽象：

```python
class MessageEvent:
    platform: str
    channel_id: str
    user_id: str
    text: str
    thread_id: str | None

class PlatformAdapter:
    async def start(self, on_message): ...
    async def stop(self): ...
    async def send(self, channel_id: str, text: str, thread_id: str | None = None): ...
```

### 8.2 Gateway Runner

Runner 保留：

- adapter 启动和停止。
- session key 生成。
- 每个飞书 chat/thread 一份 SQLite session。
- 调用 Agent。
- 回复最终文本。
- 基础错误处理。

暂不保留：

- 多平台统一复杂事件模型。
- delivery router。
- handoff。
- per-platform display config。
- 复杂 approval button；第一版可用文本确认或 CLI/飞书简单确认。
- clarify prompt 可暂缓。
- long-running progress。
- attachment/media cache。
- agent cache LRU。
- gateway graceful restart。

### 8.3 飞书 Adapter

保留飞书最小能力：

- Webhook 或 WebSocket 二选一；第一版实现先用 Webhook，代码更小，部署时通过反向代理暴露回调地址。WebSocket 可作为后续增强。
- 接收私聊消息或群聊 @bot。
- 文本消息提取。
- 按 chat/thread 维持会话。
- 简单 slash command 可选。
- 发送长消息时分段。

不保留：

- 飞书卡片交互。
- 文件上传/下载。
- 图片/音频/视频附件。
- 飞书文档/云空间/评论自动化。
- 富文本深度解析。
- approval buttons。
- slash-confirm buttons。
- 历史 thread context 拉取。
- reaction 状态。
- 多租户/多 app 复杂路由。

依赖：

```toml
lark-oapi
websockets
aiohttp  # 仅 webhook 模式需要
```

当前仓库已有 `gateway/platforms/feishu.py`，但它是完整产品级 adapter，包含 WebSocket/Webhook、文件媒体、卡片、评论事件、reaction、去重等大量能力。Core 只建议参考其中的认证、文本消息解析、发送消息和 mention gating 逻辑，不建议直接复制。

## 9. 工具集

建议第一版保留这些工具。

### 9.1 文件工具

```text
read_file(path)
write_file(path, content)
search_files(query, path=".")
patch_file(path, old, new)
```

说明：

- `search_files` 可以优先调用 `rg`，没有则用 Python fallback。
- `patch_file` 第一版用精确替换即可，不做复杂 fuzzy patch。
- 所有路径限制在 workspace 根目录内，避免越权。

### 9.2 Local Shell 工具

```text
shell(command, cwd=None, timeout=120)
```

第一版安全策略建议：

- 默认只允许在 workspace 内运行。
- 超时杀进程。
- 捕获 stdout/stderr/exit_code。
- 可配置危险命令拒绝列表。
- 命中危险命令或写操作时走 `ApprovalManager`。
- 不做 sudo。
- 不做后台进程 registry。
- 不做 Docker/SSH/Modal。

### 9.3 Sandbox 抽象

虽然第一版只保留 local 执行环境，也需要一个明确的 sandbox 抽象，否则后续很难补 Docker 或远程环境。

```python
class Sandbox:
    root: Path

    def resolve_path(self, path: str) -> Path: ...
    def assert_inside_root(self, path: Path) -> None: ...
    def validate_command(self, command: str) -> SandboxDecision: ...
    def run(self, command: str, cwd: str | None, timeout: int) -> CommandResult: ...
```

local sandbox 边界：

- 所有相对路径基于 `workspace.root`。
- 默认拒绝访问 root 外路径，除非用户显式批准本次操作。
- shell 命令默认工作目录在 workspace 内。
- 禁止或要求审批的命令模式包括：删除大量文件、格式化磁盘、修改 shell/profile、启动持久后台服务、写系统目录、读取常见密钥路径。
- 输出有长度上限，超长结果写入 SQLite 或临时文件，并返回摘要。

### 9.4 简单 Web 工具

```text
web_fetch(url)
web_search(query)
```

第一版保留一个固定搜索后端，推荐 Tavily，避免把 web provider 插件系统做重。

- `web_fetch` 用 `httpx` 拉 HTML，然后做简单文本清理。
- `web_search` 只内置 Tavily provider。
- `TAVILY_API_KEY` 不存在时，`web_search` 不暴露给模型或返回明确配置错误。
- 搜索结果统一压缩成 `{title, url, snippet}`，不把大页面全文塞回上下文。
- 对“最近/当前/今天/股价/新闻/政策”等时效性问题，Agent 必须优先调用 `web_search` / `web_fetch`，回答中标注信息时间和来源链接。
- `web_search` 可以回答“最近紫金矿业股价怎么样”这类问题，但第一版只做网页检索和摘要，不内置证券行情 API；如果需要可靠行情、K 线、复权、港股/A 股/美股统一代码映射，应二期增加 finance quote 工具或 MCP。
- 后续如需 Brave/Exa/SearXNG，再通过轻量插件注册同名后端或新增工具。

这样既保留真实联网检索能力，又不把完整 Hermes 的多后端 web 插件体系搬进 Core。

### 9.5 Skills 工具

```text
skills_list()
skill_view(name)
```

可选：

```text
skill_create(name, content)
```

Skills 只从用户目录读取：

```text
~/.hermes-lite/skills/
```

不保留内置 skills、optional-skills、Skills Hub、skill curator。

### 9.6 记忆工具

建议保留一个显式记忆工具或 CLI 命令，避免只依赖自动提取：

```text
memory_search(query)
memory_add(content, tags=None)
memory_delete(id)
```

如果担心工具面过大，第一版至少保留 CLI `/memory`，Agent 自动召回由 `MemoryStore` 内部完成。

### 9.7 Todo 工具

`todo` 应进入第一版。原因是 coding agent 长任务很容易目标漂移，todo list 是低成本、高收益的运行时护栏。

工具建议：

```text
todo_list()
todo_add(content, priority=0)
todo_update(id, status=None, content=None, priority=None)
todo_review()
```

Agent 运行策略：

- 每个 session 一份 todo list，存 SQLite。
- 当用户提出多步骤任务时，模型应先创建 todo。
- 每执行 N 次工具调用或经过 N 分钟，系统注入一次内部 todo review 提示。
- todo review 应作为 system/developer runtime note 注入，不应伪装成用户消息，也不应写入用户历史。
- turn 结束前如果仍有 pending/in_progress todo，final response 要说明当前进度和下一步。
- CLI 提供 `/todo` 查看当前会话 todo。

不建议第一版做复杂项目管理，只做 session-scoped todo。

### 9.8 Execute Code 工具

`execute_code` 应进入第一版，因为目标包含“用这个 agent 编写代码”。它能让模型把一串本地检查、解析和小批量文件操作收敛成一次受控脚本，减少长任务 round trip。

工具形态：

```text
execute_code(code, timeout=120)
```

安全边界：

- 只执行 Python。
- 默认无网络；在纯 local/current-user 进程里这只能做到“策略层限制”，真正强隔离需要 Docker、子进程 seccomp、macOS sandbox-exec 或其他 OS/container sandbox，建议作为二期增强。
- 工作目录限制在 sandbox root。
- 通过受控 helper 暴露文件读写、搜索、shell 子集，而不是给无限制系统权限。
- 输出长度限制，超长写入 `tool_outputs`。
- 涉及文件写入、shell、越界路径时仍走 `ApprovalManager`。
- 禁止读取常见 secret 文件，除非用户审批。

第一版不需要实现完整 RPC 工具调用沙箱，但至少要提供：

```python
read_file(path)
write_file(path, content)
search_files(query, path=".")
run_shell(command, timeout=...)
```

### 9.9 建议暂缓工具

第一版不建议保留：

- browser automation。
- image generation。
- vision。
- tts/stt。
- cron。
- delegate_task。

### 9.10 MCP 工具桥接

MCP 应进入第一版，但只保留轻量客户端和工具桥接，不复制完整 Hermes 的 OAuth、catalog、动态刷新复杂度。

MCP 在 Core 中应视为“核心工具桥接层”，不是用户插件系统的一部分。用户插件负责本地 Python 扩展；MCP 负责连接外部 tool server，两者都注册到 `ToolRegistry`，但配置、信任模型和生命周期要分开。

一期范围：

- 从 config 读取 MCP server 列表。
- 支持 stdio MCP server。
- 启动时发现 tools，并注册到 `ToolRegistry`。
- MCP tool 调用统一走 `ApprovalManager`，manifest 可标记危险等级。
- MCP server 默认按 allowlist 启用；每个 server 需要显式配置 `enabled: true`、命令、参数和信任等级。
- MCP 工具名需要加 server 前缀或 namespace，避免和内置工具重名。
- MCP server 启动失败只禁用该 server，不影响主 Agent。
- CLI `/mcp list`、`/mcp reload`。

后置范围：

- MCP OAuth。
- MCP marketplace/catalog。
- 长驻 server 健康检查和自动重连。
- 远程 HTTP MCP。

## 10. 插件系统

### 10.1 只保留用户级插件

插件目录：

```text
~/.hermes-lite/plugins/<plugin_name>/
  plugin.yaml
  __init__.py
```

加载策略：

- 只加载用户目录。
- 不加载仓库内置插件。
- 不加载项目 `.hermes/plugins`。
- 不加载 pip entry points。
- 默认可以 opt-in，也可以第一版全部加载用户目录插件，取决于安全偏好。

### 10.2 插件能力

第一版只提供两个扩展点：

```python
class PluginContext:
    def register_tool(self, name, schema, handler): ...
    def register_hook(self, name, callback): ...
```

Hook 建议只保留：

```text
pre_tool_call
post_tool_call
pre_model_call
post_model_call
```

不保留：

- gateway pre-dispatch hook。
- approval lifecycle hook。
- transform terminal output。
- session lifecycle 大量 hook。
- backend/exclusive/model-provider 等插件 kind。

## 11. Skills 系统

Skills 只保留用户安装或创建的内容。建议格式保持与 Hermes/agentskills 兼容：

```text
~/.hermes-lite/skills/<name>/SKILL.md
```

加载方式：

- CLI `/skills` 列表。
- `/skill <name>` 或自然语言触发可以先不做自动触发。
- Agent system prompt 中只注入用户显式启用的 skill。

配置建议：

```yaml
skills:
  enabled:
    - python-dev
    - code-review
  directory: "~/.hermes-lite/skills"
```

第一版不要做：

- skill marketplace。
- optional skills。
- skill audit。
- curator 自动维护。
- skill command 自动注入复杂上下文。

## 12. 状态存储

状态存储使用 SQLite，不再提供 JSONL 作为第一版方案。JSONL 可以作为 debug export/import 格式，但运行时状态以 SQLite 为准。

### 12.1 SQLite 文件

```text
~/.hermes-lite/state.db
```

设计目标：

- CLI、飞书 gateway 共用同一个状态层。
- 支持会话恢复、列表、标题、来源过滤。
- 支持压缩摘要。
- 支持本地记忆 FTS。
- 支持审批策略持久化。
- 后续可以自然扩展到 session search。

### 12.2 核心表

建议表结构：

```sql
CREATE TABLE sessions (
  id TEXT PRIMARY KEY,
  source TEXT NOT NULL,              -- cli / feishu
  source_key TEXT,                   -- feishu:chat:thread
  title TEXT,
  model TEXT,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  archived INTEGER DEFAULT 0
);

CREATE TABLE messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  role TEXT NOT NULL,
  content TEXT,
  tool_calls TEXT,
  tool_call_id TEXT,
  tool_name TEXT,
  created_at REAL NOT NULL,
  FOREIGN KEY(session_id) REFERENCES sessions(id)
);

CREATE VIRTUAL TABLE messages_fts USING fts5(content);

CREATE TABLE conversation_summaries (
  session_id TEXT PRIMARY KEY,
  summary TEXT NOT NULL,
  covered_message_id INTEGER,
  updated_at REAL NOT NULL,
  FOREIGN KEY(session_id) REFERENCES sessions(id)
);

CREATE TABLE memories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  content TEXT NOT NULL,
  source_session_id TEXT,
  source_message_id INTEGER,
  tags TEXT,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);

CREATE VIRTUAL TABLE memories_fts USING fts5(content, tags);

CREATE TABLE todos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  content TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending', -- pending/in_progress/done/cancelled
  priority INTEGER DEFAULT 0,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  completed_at REAL
);

CREATE TABLE approval_rules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  scope TEXT NOT NULL,               -- once/session/always/workspace
  tool_name TEXT NOT NULL,
  normalized_target TEXT,
  action TEXT,
  pattern TEXT,
  decision TEXT NOT NULL,            -- allow/deny
  session_id TEXT,
  workspace_root TEXT,
  created_at REAL NOT NULL,
  expires_at REAL
);

CREATE TABLE checkpoints (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT,
  path TEXT NOT NULL,
  old_content TEXT,
  created_at REAL NOT NULL,
  reason TEXT
);

CREATE TABLE tool_outputs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT,
  tool_name TEXT NOT NULL,
  content TEXT NOT NULL,
  preview TEXT,
  created_at REAL NOT NULL
);

CREATE TABLE usage_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT,
  model TEXT,
  input_tokens INTEGER DEFAULT 0,
  output_tokens INTEGER DEFAULT 0,
  total_tokens INTEGER DEFAULT 0,
  created_at REAL NOT NULL
);

CREATE TABLE meta (
  key TEXT PRIMARY KEY,
  value TEXT
);
```

FTS 同步建议：

- `messages_fts`、`memories_fts` 可以用 SQLite triggers 自动同步，也可以由 `StateStore` 在同一事务中应用层同步。
- 第一版应明确选择一种方式，不要让 FTS 表只建不写。
- 搜索索引只存可搜索文本和必要 rowid，不存完整 tool output 大文本；大输出走 `tool_outputs`。

审批规则建议避免只用自由文本 pattern。持久化规则至少要绑定：

- `tool_name`
- 规范化后的 path / URL / command digest
- `workspace_root` 或 `session_id`
- scope 和过期时间

否则 `/approve always` 很容易变成过宽授权，后续执行相似但更危险的操作。

优点：

- 会话列表、恢复、搜索更好。
- 飞书 gateway 多 session 更可靠。
- 压缩和记忆可以复用同一事务边界。
- 审批策略可审计。
- 会话搜索、工具输出和 usage 统计有统一持久化入口。
- todo list 可跨 turn 持久化，避免长任务目标漂移。

### 12.3 SQLite 运行策略

- 使用 schema version。
- 默认启用 WAL；如果文件系统不支持，降级 DELETE journal。
- 所有写操作通过短事务完成。
- session turn、tool_outputs、usage、FTS 更新尽量放在同一事务里。
- 提供 `hermes-lite export-session` 导出 JSONL，作为可读备份。
- 不在第一版实现复杂 migration，只做向前兼容的轻量 schema upgrade。

### 12.4 会话恢复与上下文构建

构建上下文时：

1. 读取 session 最近消息。
2. 读取 `conversation_summaries.summary`。
3. 如果摘要存在，只把摘要 + 最近 N 轮消息送入模型。
4. 调用 `MemoryStore.recall()` 加入相关长期记忆。
5. 如果估算 token 仍超限，继续压缩更早的消息或降低召回条数。

## 13. 配置与环境变量

建议配置目录：

```text
~/.hermes-lite/config.yaml
~/.hermes-lite/.env
```

最小配置：

```yaml
model:
  name: "gpt-4.1-mini"
  base_url: "https://api.openai.com/v1"
  api_key_env: "OPENAI_API_KEY"
  temperature: 0.2
  max_tokens: 4096

agent:
  max_iterations: 20
  system_prompt: "You are a helpful coding agent."
  context_budget_tokens: 64000
  max_tool_result_chars: 20000
  streaming: true

workspace:
  root: "."
  allow_outside_root_with_approval: false

context_files:
  enabled: true
  project_files:
    - "AGENTS.md"
    - ".cursorrules"
  user_identity_file: "~/.hermes-lite/SOUL.md"

tools:
  enabled:
    - file
    - shell
    - web
    - execute_code
    - todo
    - mcp
    - skills

skills:
  directory: "~/.hermes-lite/skills"
  enabled: []

memory:
  enabled: true
  max_recall_items: 8
  max_recall_chars: 6000

compression:
  enabled: true
  threshold_ratio: 0.65
  keep_recent_messages: 20
  model: ""  # empty means use main model

approval:
  mode: "ask"       # ask / strict / yolo
  persist_rules: true
  dangerous_patterns:
    - "rm -rf"
    - "mkfs"
    - "dd if="
    - "chmod -R 777"
    - "curl * | sh"

checkpoints:
  enabled: true
  max_file_size_mb: 2

logging:
  level: "INFO"

todo:
  enabled: true
  review_every_tool_calls: 5
  review_every_minutes: 10

web_search:
  provider: "tavily"
  tavily_api_key_env: "TAVILY_API_KEY"
  max_results: 5

execute_code:
  enabled: true
  timeout_seconds: 120
  max_output_chars: 20000
  allow_network: false

mcp:
  enabled: true
  servers: []

plugins:
  directory: "~/.hermes-lite/plugins"
  enabled: []

gateway:
  feishu:
    enabled: false
    app_id_env: "FEISHU_APP_ID"
    app_secret_env: "FEISHU_APP_SECRET"
    connection_mode: "webhook"  # webhook / websocket
    webhook_host: "0.0.0.0"
    webhook_port: 8088
    webhook_path: "/feishu/webhook"
    verification_token_env: "FEISHU_VERIFICATION_TOKEN"
    encrypt_key_env: "FEISHU_ENCRYPT_KEY"
    allowed_users: []
    allowed_chats: []
    require_mention: true
```

`.env` 只放秘密：

```text
OPENAI_API_KEY=...
TAVILY_API_KEY=...
FEISHU_APP_ID=...
FEISHU_APP_SECRET=...
FEISHU_VERIFICATION_TOKEN=...
FEISHU_ENCRYPT_KEY=...
```

## 14. 安全边界

安全边界不是可选项。轻量 Core 如果保留 shell/file 工具，就必须有审批和 sandbox，否则它只是 demo，不适合作为可长期运行的 agent。

### 14.1 审批模型

保留 `ApprovalManager`：

```python
class ApprovalDecision:
    allowed: bool
    requires_user: bool
    reason: str
    scope_options: list[str]  # once/session/workspace/always

class ApprovalManager:
    def check(tool_name: str, args: dict, sandbox: Sandbox) -> ApprovalDecision: ...
    def ask_user(decision: ApprovalDecision) -> ApprovalDecision: ...
    def remember(decision: ApprovalDecision, scope: str) -> None: ...
```

审批触发：

- shell 命令。
- 文件写入、patch、删除。
- 访问 workspace root 外路径。
- 命中危险命令 pattern。
- 插件工具声明 `requires_approval=True`。
- MCP 工具声明危险等级、未知 side effect，或来自未完全信任 server。
- Web fetch 访问内网、localhost、metadata IP。

审批结果作用域：

```text
once       只允许本次
session    当前会话
workspace  当前 workspace
always     全局持久规则
deny       拒绝
```

CLI 中可用交互确认；飞书第一版可以用文本确认，例如回复 `/approve once`、`/deny`。按钮式 approval 可后续再加。

持久审批规则必须默认偏保守：

- `always` 默认不推荐出现在飞书文本审批中，除非配置开启。
- `session/workspace` 规则需要绑定 tool、目标和 workspace，不接受纯自然语言描述。
- shell 规则应基于解析后的命令、工作目录和写入意图，而不是只匹配原始字符串。
- 拒绝规则优先于允许规则。

### 14.2 Local Sandbox

local sandbox 至少提供：

1. 工具 handler 返回结构化 JSON。
2. 文件工具限制 workspace root。
3. shell 工具有 timeout。
4. shell 命令执行前走危险模式检测。
5. 默认拒绝 root 外写入。
6. 默认拒绝读取常见秘密路径，例如 `~/.ssh`、`~/.aws`、`.env`，除非用户批准。
7. 输出长度限制，避免把超大日志直接塞回上下文。
8. 进程以当前用户运行，不做 sudo。
9. 不提供 Docker/SSH/Modal，但接口预留 `Sandbox`，后续可扩展。

需要明确：local sandbox 不是强隔离安全容器。它能做路径边界、审批、超时、输出限制和策略拒绝；不能防御同用户权限下的所有 Python/ shell 绕过。需要强隔离时，应在二期接入 Docker/OS sandbox。

### 14.3 插件安全

插件是本机 Python 代码，安全边界是“用户显式安装并启用”。要求：

- 只加载用户插件目录。
- 插件 manifest 声明工具名、描述、是否需要审批。
- 插件注册 shell/file 能力时仍要走 `ApprovalManager` 或明确标记危险。
- 日志中不要输出完整 API key。

### 14.4 网络安全

`base_url` 和 Web 工具需要基本防护：

- Web fetch 默认禁止 metadata IP，例如 `169.254.169.254`。
- 默认禁止 localhost/private network，除非配置允许或用户审批。
- 重定向后也要重新检查目标地址。
- DNS 解析结果也要检查私网/metadata IP，避免域名绕过。
- 下载大小限制。

### 14.5 飞书权限

飞书 gateway 必须支持：

- `allowed_users`
- `allowed_chats`
- 可选 `require_mention`
- thread session 隔离

没有 allowlist 时，启动时应给出明确警告。

飞书 streaming 默认建议用“处理中提示 + final response”。如果启用“编辑同一条消息”的流式体验，必须节流，例如每 1-2 秒或每累计一定字符再更新，避免触发飞书 API rate limit。

## 15. 分阶段路线

### 阶段 0：冻结范围

产出：

- 最终保留/裁剪清单。
- 代码规模预算。
- 最小配置 schema。
- 目录结构。
- SQLite schema。
- 审批策略和 sandbox 边界。

### 阶段 1：CLI + Agent + OpenAI-compatible

产出：

- `Agent.run()` 可调用模型。
- CLI REPL 可对话。
- context files 注入：`AGENTS.md`、用户身份文件。
- streaming 输出：模型 token delta 可实时打印到 CLI，并可转发给 Gateway。
- SQLite session/message 可保存和恢复。
- cancellation token 支持 CLI `Ctrl+C`。
- token usage 记录。
- 基础 setup / doctor：检查 config、API key、SQLite 可写、workspace root。
- 无工具也能跑。

验收：

```text
hermes-lite
> hello
assistant 流式返回正常
doctor 能报告 OPENAI_API_KEY、state.db 和 workspace 状态
```

### 阶段 2：SQLite 状态、压缩与记忆

产出：

- `StateStore`。
- session/message/summaries/memories/approval_rules 表。
- 会话恢复。
- 阈值触发压缩。
- SQLite + FTS5 本地记忆。
- `/memory` CLI 命令。
- messages FTS + `/search`。

验收：

```text
长会话超过阈值后自动生成摘要；重启 CLI 后能恢复会话摘要和最近消息；/memory add 后后续问题可召回。
/search 能搜索历史消息。
```

### 阶段 3：工具注册、审批、Sandbox、Todo

产出：

- ToolRegistry。
- file/shell/skills/web_fetch/Tavily web_search。
- Agent loop 支持 tool calls。
- ApprovalManager。
- LocalSandbox。
- TodoStore + todo 工具。
- 定期 todo review 注入。
- tool_outputs 超长结果持久化。
- 文件写入前轻量 checkpoint。

验收：

```text
让 agent 读取文件、搜索文件、运行 pwd，均可返回工具结果并继续回答。
尝试执行危险 shell 或 workspace 外写入时会要求审批或被拒绝。
	文件写入前会保存单文件 checkpoint，可通过轻量 restore 命令恢复最近一次修改。
复杂任务会创建 todo；多次工具调用后会 review todo，最终回复包含未完成项。
配置 TAVILY_API_KEY 后，web_search 可返回 Tavily 搜索结果。
```

### 阶段 4：Execute Code、MCP + 用户 skills

产出：

- `execute_code` Python 工具。
- 受控 helper：read/write/search/shell。
- execute_code 复用 sandbox、approval、tool_outputs。
- MCP stdio client。
- MCP tools 注册到 ToolRegistry。
- `/mcp list`、`/mcp reload`。
- skills 列表和读取。
- 显式启用 skills 注入 system prompt。

验收：

```text
Agent 可以编写并执行 Python 检查脚本来辅助改代码。
execute_code 中尝试危险 shell 或越界写入时仍要求审批或被拒绝。
配置一个 stdio MCP server 后，/mcp list 可见，模型可调用其工具。
/skills 可以列出 ~/.hermes-lite/skills
启用 skill 后，Agent 回答受该 skill 指导
```

### 阶段 5：用户插件

产出：

- 用户插件发现。
- 插件注册工具。
- pre/post tool/model hook。
- 插件工具可声明 `requires_approval`。

验收：

```text
新增 ~/.hermes-lite/plugins/hello_tool 后，/tools 可见并可被模型调用
```

### 阶段 6：飞书 Gateway

产出：

- 飞书 Webhook adapter。
- Gateway runner。
- 飞书 chat/thread session history。
- 飞书输出第一版采用“处理中提示 + final response”；节流编辑消息可后续补。
- 基础 slash command：help/reset/status/todo/approve/deny。
- 飞书文本审批：/approve once、/approve session、/deny。
- allowed users/chats。

验收：

```text
在飞书私聊或群聊 @bot，Agent 能回复；thread 内保持上下文。
飞书中触发危险操作时，不会直接执行，必须审批。
飞书中可查看当前 todo。
```

## 16. 可复用现有代码与不建议复用的代码

### 16.1 可参考或局部复用

- `tools/registry.py` 的注册中心思想。
- `toolsets.py` 的工具分组思想，但不要复制全部 toolset。
- `tools/file_tools.py` 的部分文件读写逻辑。
- `hermes_constants.py` 的 home/profile 路径思想，可简化。
- `hermes_cli/env_loader.py` 的 `.env` 加载思想，可简化。
- `gateway/platforms/feishu.py` 的认证、文本消息解析、发送消息和 mention gating 逻辑，可按需摘取。
- `agent/conversation_loop.py` 的消息循环思想。

### 16.2 不建议直接复用

- `cli.py`：功能太完整，超过轻量目标。
- `gateway/run.py`：多平台长驻进程复杂度太高。
- `run_agent.py` + `agent/*` 全量：provider、fallback、codex、多平台回调等耦合太多；但可参考 compression、memory、tool execution 的局部设计。
- `hermes_cli/config.py`：配置迁移、安全写入、dashboard 等逻辑过重。
- `gateway/platforms/base.py` 全量：面向多平台统一能力，第一版不需要。
- `tools/terminal_tool.py` 全量：多环境、审批、进程 registry 过重。
- `tools/web_tools.py` 全量：搜索后端和提取逻辑较重。
- `tools/skills_tool.py` / `skill_manager_tool.py` 全量：Hub、管理和兼容逻辑较多。

## 17. 风险与取舍

### 17.1 最大风险：范围膨胀

只要把“顺便保留”变成“保留完整体验”，Core 会迅速重新长成完整 Hermes。尤其是 Gateway、飞书、终端工具、provider 兼容层、审批和压缩。这里的关键不是少写代码，而是每个模块只服务 Core 目标。

建议每个功能都按下面标准判断：

```text
没有它，最小框架是否不能运行？
没有它，是否无法验证核心 Agent loop？
没有它，是否无法展示扩展能力？
```

如果答案是否，就放到后续版本或插件。

### 17.2 飞书的复杂度

当前飞书 adapter 有 5000 多行，因为它处理了大量产品级场景。轻量版如果想控制复杂度，必须接受功能降级：

- 文本优先。
- 私聊/群聊 @bot 回复即可。
- 不做文件、卡片按钮、飞书文档、评论自动回复、复杂 slash command。

### 17.3 Provider 兼容度

只保留 OpenAI-compatible Chat Completions 后，兼容范围仍然很大，但会失去：

- OpenAI Responses API 专属能力。
- Anthropic Messages API。
- Bedrock Converse。
- Gemini 原生差异处理。
- provider-specific reasoning 参数。

这是合理取舍。轻量版目标是可运行、可读、可扩展，不是兼容所有模型后端。

### 17.4 工具安全

审批系统必须保留，但要比 Hermes 正式版简单。第一版不做复杂按钮、目录级快照和完整回滚系统，也不做跨平台 UI 细节；只做统一策略、SQLite 持久规则、CLI/飞书文本确认、sandbox 校验和文件级轻量 checkpoint。

### 17.5 压缩和记忆风险

压缩和记忆能降低长上下文成本，但也会带来两个风险：

- 压缩摘要丢细节，导致后续推理遗漏。
- 记忆误写入，污染长期上下文。

控制策略：

- 压缩时保留最近 N 轮原文。
- 摘要写入 `conversation_summaries`，不要删除原始消息。
- 记忆第一版以显式 `/memory add` 和“记住……”触发为主。
- 自动记忆提取默认关闭或需要配置开启。
- 召回结果限制条数和字符数，作为背景信息而不是新用户指令。

## 18. 建议的最小功能清单

第一版建议最终清单如下：

```text
入口：
  - CLI REPL
  - feishu gateway run

模型：
  - OpenAI-compatible chat completions

Agent：
  - system prompt
  - context files
  - history
  - SQLite session state
  - conversation compression
  - local memory recall
  - tool calls
  - cancellation / interrupt
  - max iterations
  - streaming 输出
  - usage tracking

工具：
  - read_file
  - write_file
  - search_files
  - patch_file
  - shell
  - web_fetch
  - web_search (Tavily)
  - execute_code
  - MCP tools
  - todo_list / todo_add / todo_update / todo_review
  - memory_search / memory_add
  - skills_list
  - skill_view

执行环境：
  - local only
  - Sandbox abstraction
  - workspace root boundary

权限：
  - ApprovalManager
  - dangerous command detection
  - once/session/workspace/always rules
  - lightweight file checkpoints

插件：
  - user plugin directory
  - register_tool
  - pre/post model/tool hooks

Skills：
  - user skills directory
  - explicit enable

状态：
  - SQLite state.db
  - sessions/messages/messages_fts/summaries/memories/todos/approval_rules/checkpoints/tool_outputs/usage_events

配置：
  - config.yaml
  - .env secrets
  - mcp.servers

Gateway：
  - Feishu Webhook
  - PlatformAdapter interface
  - text send/receive
  - chat/thread session
```

## 19. 后续可补充项

这些可以作为第二版或插件实现：

- 多 workspace / profile。
- browser。
- image/vision。
- external memory provider。
- cron。
- Docker 执行环境。
- Slack / Telegram / Discord adapter。
- provider registry。
- additional web search providers (Brave/Exa/SearXNG/Firecrawl)。
- delegate_task。
- MCP OAuth / marketplace / remote HTTP MCP。

## 20. 公司内生产使用评估

### 20.1 结论

当前 Core 方案适合作为“团队内受控试点”或“内部研发助手 MVP”，但还不建议直接开放给全公司生产使用。

可以试点的场景：

- 小团队内部使用。
- 单 workspace 或少量固定项目。
- 明确 allowlist 的飞书群/用户。
- 工具权限默认严格审批。
- 主要用于问答、代码阅读、轻量代码修改、搜索网页、执行受控本地命令。

不建议直接生产开放的场景：

- 公司全员开放。
- 连接生产数据库、生产机器、CI/CD 发布权限。
- 允许 agent 无审批执行 shell/write/delete。
- 处理高度敏感客户数据、财务数据、人事数据。
- 作为 7x24 关键业务自动化入口。

### 20.2 生产化必须补齐

如果要提供给公司的其他人使用，至少需要补齐：

- 用户与租户隔离：按用户、群、workspace、项目隔离 session、memory、approval rules。
- 权限模型：RBAC、工具级权限、路径级权限、MCP server allowlist。
- 强隔离执行环境：Docker/容器或 OS sandbox，local current-user sandbox 只能用于试点。
- 审计日志：谁发起、模型做了什么、调用了什么工具、读写了哪些文件、审批人是谁。
- 密钥治理：API key 只在服务端保存，不能进入模型上下文、日志、tool output。
- 配额与限流：按用户/群/模型限制 token、并发、工具执行时间、web search 次数。
- 数据保留策略：session、memory、tool_outputs、logs 的保留周期和删除机制。
- 管理后台或管理 CLI：禁用用户、撤销审批规则、查看异常、导出审计。
- 错误恢复：gateway 重连、任务中断恢复、SQLite 备份、异常告警。
- 内容与合规边界：敏感信息检测、外部网页访问策略、上传第三方模型的数据范围说明。

### 20.3 推荐落地路径

建议分三档推进：

```text
MVP 试点：
  - CLI + 飞书少量 allowlist 用户
  - strict approval
  - local sandbox
  - Tavily web_search
  - SQLite 审计可查

团队 Beta：
  - Docker/OS sandbox
  - 用户/群/项目隔离
  - 管理 CLI
  - 配额和限流
  - 日志脱敏

公司生产：
  - SSO / 企业身份
  - RBAC
  - 审计后台
  - 集中密钥管理
  - 监控告警
  - 数据保留与合规策略
```

一句话：Core 第一版能验证产品价值，但生产环境要把“agent 能力”外面再套一层企业级运行与治理壳。

## 21. Core 与当前 Hermes 功能缺口对照

本节把 Core 方案与当前完整 Hermes 做能力对照。结论是：Core 已覆盖“可运行、安全工具调用、SQLite、压缩、记忆、CLI、飞书”的主链路，但仍遗漏了一批当前 Hermes 中很重要的生产能力。它们不一定都要进入第一版，但需要明确归属。

### 21.1 对照总表

| 能力域 | 当前 Hermes | Core 方案当前状态 | 建议归属 |
|---|---|---|---|
| CLI/TUI | 经典 CLI + Ink TUI，多行编辑、补全、流式工具输出 | 简单 CLI REPL + streaming 输出 | TUI 后置；CLI 可适当增强 |
| Dashboard | 本地 Web UI，嵌入真实 TUI | 不保留 | 明确不进第一版 |
| Gateway | 20+ 平台，统一 session、slash command、审批、重连 | 仅飞书 + adapter 接口 | 飞书保留，多平台插件化 |
| ACP/IDE | VS Code/Zed/JetBrains ACP | 不保留 | 后置或独立 adapter |
| Provider | 18+ provider、OAuth、credential pool、fallback | 仅 OpenAI-compatible chat completions | Core 保持；provider registry 可插件化 |
| 工具系统 | 40+ 工具、toolsets、MCP、browser、image、tts、cron | 文件、shell、Tavily web_search、execute_code、todo、MCP、skills、memory | 常用 coding 工具保留，其余插件化 |
| 执行环境 | local/Docker/SSH/Singularity/Modal/Daytona | local + Sandbox 抽象 | Docker 可二期，远程后置 |
| 安全 | approval、path/url safety、checkpoint、threat patterns | approval + sandbox + 轻量 checkpoint + 基础 URL 安全 | 完整 checkpoint 后置 |
| 状态 | SQLite + FTS5 session search + insights | SQLite sessions/messages/messages_fts/memory/summary/rules | insights 后置 |
| 记忆 | memory manager + 多 provider + nudges | SQLite 本地记忆 | Core 足够，外部 provider 插件化 |
| 压缩 | 上下文压缩、缓存友好、session splitting | 阈值摘要 + 最近消息 | Core 足够，复杂策略后置 |
| Skills | 内置、optional、Hub、管理、curator、自改进 | 用户 skills + 显式启用 | skill create/manage 建议补轻量版 |
| 子 Agent | delegate_task、kanban、多 agent 协作 | 不保留 | 后置，可能插件化 |
| 自动化 | cron scheduler + 平台投递 | 不保留 | 插件化或二期 |
| 多模态 | vision/image/video/tts/stt/voice | 不保留 | 插件化 |
| 可观测 | logs、usage、insights、debug report、Langfuse | 基础日志 | usage/logs 应补入 Core |
| 更新/安装 | setup、doctor、update、profiles、migration | 不保留 | setup/doctor 轻量版建议补 |
| 研究 | batch runner、trajectory、compression for training | 不保留 | 明确不进 Core |

### 21.2 Core 一期基线能力

以下能力已经纳入前文的一期 Core 设计，不再作为“遗漏”重复展开：

```text
运行与交互：
  - streaming 输出
  - interrupt / cancellation token

状态与上下文：
  - SQLite sessions/messages/messages_fts
  - conversation summaries
  - local memory
  - context files: AGENTS.md / user identity file
  - token usage tracking + logs

工具与安全：
  - file/shell/web_fetch/Tavily web_search
  - execute_code
  - todo list + periodic review
  - MCP stdio tools
  - tool output size limit + SQLite persistence
  - approval + sandbox
  - lightweight checkpoint for file mutations

运维：
  - setup / doctor
```

这些能力是“一期最低可用 coding agent”的基线；后续章节只讨论仍然不纳入一期的功能。

### 21.3 建议作为插件或二期的能力

这些能力很有价值，但不是 Core 第一版必需，适合用插件或二期模块承载。

#### 1. Provider registry

当前 Hermes 的 provider runtime 很强，但也很重。Core 保持 OpenAI-compatible 是合理的。二期可以做用户级 provider 插件：

```text
~/.hermes-lite/plugins/providers/<name>/
```

只提供：

- model alias
- base_url
- api_key_env
- optional headers

不要第一版引入 OAuth 和 credential pool。

#### 2. Additional Web Search Providers

Core 一期内置 Tavily 即可。其他搜索后端建议作为轻量插件：

- Brave
- SearXNG
- Exa
- Firecrawl

#### 3. Browser automation / computer use

当前 Hermes browser 工具非常强，但代码和运行环境重。建议作为插件或独立工具包，不进 Core。

#### 4. Cron scheduler

当前 cron 对“长期代理”很重要，但第一版飞书 + CLI 先跑通即可。二期可加：

- `cron_jobs` 表。
- `hermes-lite cron run/list/add/remove`。
- 飞书投递。

#### 5. Delegate

当前 Hermes 的 `delegate_task` 对复杂任务很关键，但会显著增加调度复杂度。建议：

- `delegate_task` 后置。
- Kanban 不进 Core。

#### 6. 多平台 Gateway

Core 保留 adapter 接口后，Telegram/Discord/Email/Webhook 可以插件化。不要把完整多平台 gateway 带入第一版。

#### 7. 多模态与语音

Vision、image generation、video、TTS/STT、voice memo 转写都适合插件化。Core 只保留文本。

### 21.4 明确不纳入 Core 的能力

这些能力属于完整 Hermes 产品形态，Core 不应追求覆盖：

- Ink TUI 和 Dashboard。
- ACP/IDE server。
- Nous Portal / Tool Gateway OAuth。
- Honcho dialectic user modeling。
- Skills Hub / optional-skills marketplace。
- Skill curator 自动维护和自我改进。
- Batch trajectory generation。
- Research/training trajectory 格式。
- Kanban 多 profile 协作。
- Home Assistant / smart home。
- Microsoft Graph / Google Meet / Teams pipeline。
- Achievement、dashboard 插件、观测平台深集成。
- 完整 update/migration/uninstall 体系。

## 22. 推荐决策

建议采用下面决策：

1. 新建 `hermes-lite/` 或独立仓库。
2. 不直接复制当前 `cli.py`、`gateway/run.py`、`run_agent.py`。
3. 按本文目录结构重写精简 Core。
4. 从当前仓库参考设计，并谨慎摘取小函数或小模块，不复制巨型入口文件。
5. 第一版不要硬卡 1 万行；以无冗余和边界清晰为准，允许 SQLite、审批、sandbox、压缩、记忆占用必要代码。
6. 第一版承诺“能跑、能安全调用工具、能压缩长会话、能本地记忆、能扩展”，不承诺完整 Hermes 体验。

一句话：这个抽取方向可行，而且很适合做一个清爽的 Hermes Core；但它必须是“参考现有逻辑后的精简重组”，不是“原项目瘦身”，也不是牺牲安全边界的 demo。
