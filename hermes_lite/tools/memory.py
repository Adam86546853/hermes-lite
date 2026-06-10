from __future__ import annotations

import json

from .registry import Tool, ToolRegistry
from ..state import StateStore


def register_memory_tools(registry: ToolRegistry, state: StateStore, session_id: str) -> None:
    def memory_search(args: dict) -> str:
        return json.dumps({"success": True, "memories": state.search_memories(str(args["query"]))}, ensure_ascii=False)

    def memory_add(args: dict) -> str:
        memory_id = state.add_memory(str(args["content"]), tags=str(args.get("tags", "")), session_id=session_id)
        return json.dumps({"success": True, "id": memory_id}, ensure_ascii=False)

    def memory_clear(args: dict) -> str:
        scope = str(args.get("scope", "all"))
        deleted = state.clear_memories(scope=scope, session_id=session_id)
        return json.dumps({"success": True, "scope": scope, "deleted": deleted}, ensure_ascii=False)

    registry.register(Tool("memory_search", "Search long-term memory.", {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}, memory_search))
    registry.register(Tool("memory_add", "Add an explicit long-term memory. Preserve the user's original language and key terms so future searches in that language can find it.", {"type": "object", "properties": {"content": {"type": "string"}, "tags": {"type": "string"}}, "required": ["content"]}, memory_add))
    registry.register(Tool("memory_clear", "Clear long-term memory. Use scope='all' to clear all memories or scope='session' to clear memories from the current session.", {"type": "object", "properties": {"scope": {"type": "string", "enum": ["all", "session"]}}}, memory_clear, True))
