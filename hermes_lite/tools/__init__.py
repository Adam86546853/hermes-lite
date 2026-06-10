from __future__ import annotations

from pathlib import Path
from typing import Any

from .execute_code import register_execute_code_tool
from .file import register_file_tools
from .mcp import register_mcp_tools
from .memory import register_memory_tools
from .registry import ToolRegistry
from .shell import register_shell_tools
from .skills import register_skill_tools
from .todo import register_todo_tools
from .web import register_web_tools
from ..sandbox import Sandbox
from ..state import StateStore
from ..todo import TodoStore


def build_registry(config: dict[str, Any], state: StateStore, sandbox: Sandbox, session_id: str) -> ToolRegistry:
    registry = ToolRegistry()
    enabled = set(config.get("tools", {}).get("enabled", []))
    if "file" in enabled:
        register_file_tools(registry, sandbox, state, session_id)
    if "shell" in enabled:
        register_shell_tools(registry, sandbox)
    if "web" in enabled:
        web_cfg = config.get("web_search", {})
        register_web_tools(
            registry,
            str(web_cfg.get("tavily_api_key_env", "TAVILY_API_KEY")),
            int(web_cfg.get("max_results", 5)),
            str(web_cfg.get("brave_api_key_env", "BRAVE_SEARCH_API_KEY")),
        )
    if "todo" in enabled:
        register_todo_tools(registry, TodoStore(state), session_id)
    if "execute_code" in enabled:
        exec_cfg = config.get("execute_code", {})
        register_execute_code_tool(registry, sandbox, state, session_id, int(exec_cfg.get("timeout_seconds", 120)))
    if "skills" in enabled:
        skills_dir = Path(str(config.get("skills", {}).get("directory", "~/.hermes-lite/skills"))).expanduser()
        register_skill_tools(registry, skills_dir)
    if config.get("memory", {}).get("enabled", True):
        register_memory_tools(registry, state, session_id)
    if "mcp" in enabled:
        register_mcp_tools(registry, list(config.get("mcp", {}).get("servers", [])))
    return registry
