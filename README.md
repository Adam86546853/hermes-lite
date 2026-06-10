# Hermes Lite

Hermes Lite is a compact OpenAI-compatible agent core extracted from the larger Hermes Agent design.

It focuses on:

- CLI REPL
- OpenAI-compatible Chat Completions
- SQLite sessions, todos, memory, approvals, usage, and tool outputs
- Local sandbox and approval checks
- File, shell, web, todo, memory, execute-code, skills, and MCP bridge tools
- Minimal Feishu webhook gateway

See `docs/minimal-core-extraction-plan.zh-CN.md` for the design plan.

## Quick Start

```bash
cd ~/hermes-lite
python -m venv .venv
source .venv/bin/activate
pip install -e .
export OPENAI_API_KEY=...
hermes-lite doctor
hermes-lite
```

## 本地启动与验收

### 1. 准备 Python 环境

项目要求 Python 3.11+。

```bash
cd ~/hermes-lite
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

如果本机没有 `python3.11`，可以用 `uv` 创建环境：

```bash
cd ~/hermes-lite
uv venv --python 3.11
source .venv/bin/activate
uv pip install -e ".[dev]"
```

### 2. 运行基础测试

```bash
cd ~/hermes-lite
source .venv/bin/activate
pytest
```

当前测试覆盖 SQLite 状态层、工具注册、文件读写和 checkpoint 基础链路。

### 3. 生成配置并检查环境

```bash
hermes-lite doctor
```

首次运行会生成：

```text
~/.hermes-lite/config.yaml
```

建议创建：

```bash
mkdir -p ~/.hermes-lite
cat > ~/.hermes-lite/.env <<'EOF'
OPENAI_API_KEY=你的 OpenAI 或兼容服务 key
TAVILY_API_KEY=你的 Tavily key，可选
EOF
```

如使用 OpenAI-compatible 服务，编辑 `~/.hermes-lite/config.yaml`：

```yaml
model:
  name: "gpt-4.1-mini"
  base_url: "https://api.openai.com/v1"
  api_key_env: "OPENAI_API_KEY"
```

### 4. 启动 CLI Agent

```bash
hermes-lite
```

可先验收内置命令：

```text
/help
/tools
/todo
/history
/memory add 我喜欢简洁直接的技术方案
/search 技术方案
/quit
```

### 5. 验收工具调用

在 REPL 里输入：

```text
请在当前目录创建一个 hello_lite.txt，内容是 hello hermes lite，然后读取它确认内容。
```

预期：

- `write_file` 会触发审批。
- 输入 `y` 后写入文件。
- Agent 再调用 `read_file` 验证内容。
- SQLite 中会保存 message、tool output、usage、checkpoint。

再输入：

```text
帮我列一个三步 todo，然后完成第一步。
```

预期：

- Agent 调用 `todo_add` / `todo_update`。
- `/todo` 可以看到当前 session 的 todo 状态。

### 6. 验收外部网页搜索

需要配置 `TAVILY_API_KEY`。

```text
请搜索外部网页，回答最近紫金矿业的股价表现如何，并给出来源链接和信息时间。
```

预期：

- Agent 调用 `web_search`。
- 回答中包含来源链接和时间说明。
- 注意：第一版是网页搜索摘要，不是专业行情 API。

### 7. 启动飞书 Webhook Gateway

配置 `~/.hermes-lite/.env`：

```bash
FEISHU_APP_ID=你的飞书应用 app_id
FEISHU_APP_SECRET=你的飞书应用 app_secret
FEISHU_VERIFICATION_TOKEN=飞书事件订阅 verification token
```

配置 `~/.hermes-lite/config.yaml`：

```yaml
gateway:
  feishu:
    enabled: true
    connection_mode: "webhook"
    webhook_host: "0.0.0.0"
    webhook_port: 8088
    webhook_path: "/feishu/webhook"
    allowed_users: []
    allowed_chats: []
    require_mention: true
```

启动：

```bash
hermes-lite-gateway
```

本地监听：

```text
http://0.0.0.0:8088/feishu/webhook
```

生产/公网测试时，需要用 nginx、Cloudflare Tunnel、ngrok 等把该地址暴露给飞书事件订阅。
