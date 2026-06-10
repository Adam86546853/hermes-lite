from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .agent import Agent
from .approval import ApprovalManager
from .compression import ConversationCompressor
from .config import Config, resolve_api_key
from .memory import MemoryStore
from .model import ModelClient
from .sandbox import Sandbox
from .state import StateStore
from .todo import TodoStore
from .tools import build_registry


@dataclass
class Runtime:
    agent: Agent
    state: StateStore
    session_id: str


def build_runtime(config: Config, source: str = "cli", source_key: str | None = None, interactive_approval: bool = True) -> Runtime:
    workspace = Path(str(config.get("workspace.root", "."))).expanduser().resolve()
    state = StateStore()
    session_id = state.get_or_create_session(source, source_key, model=str(config.get("model.name")))
    sandbox = Sandbox(workspace, max_output_chars=int(config.get("agent.max_tool_result_chars", 20000)))
    model = ModelClient(
        model=str(config.get("model.name")),
        api_key=resolve_api_key(config),
        base_url=str(config.get("model.base_url")),
        temperature=float(config.get("model.temperature", 0.2)),
        max_tokens=int(config.get("model.max_tokens", 4096)),
        request_timeout_seconds=float(config.get("model.request_timeout_seconds", 120)),
    )
    approval = ApprovalManager(
        mode=str(config.get("approval.mode", "ask")),
        dangerous_patterns=list(config.get("approval.dangerous_patterns", [])),
        interactive=interactive_approval,
    )
    memory = MemoryStore(
        state,
        max_items=int(config.get("memory.max_recall_items", 8)),
        max_chars=int(config.get("memory.max_recall_chars", 6000)),
    )
    compressor = ConversationCompressor(state, keep_recent_messages=int(config.get("compression.keep_recent_messages", 20)))
    todos = TodoStore(state)
    registry = build_registry(config.data, state, sandbox, session_id)
    agent = Agent(
        model=model,
        registry=registry,
        state=state,
        approval=approval,
        sandbox=sandbox,
        memory=memory,
        compressor=compressor,
        todo_store=todos,
        session_id=session_id,
        workspace=workspace,
        config=config.data,
    )
    return Runtime(agent=agent, state=state, session_id=session_id)
