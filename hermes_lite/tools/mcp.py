from __future__ import annotations

import json

from .registry import Tool, ToolRegistry


def register_mcp_tools(registry: ToolRegistry, servers: list[dict]) -> None:
    # Placeholder bridge for the first Core skeleton. It makes MCP config visible
    # without pulling in a heavy async client lifecycle yet.
    def mcp_list(args: dict) -> str:
        visible = [{"name": s.get("name"), "enabled": bool(s.get("enabled")), "command": s.get("command")} for s in servers]
        return json.dumps({"success": True, "servers": visible}, ensure_ascii=False)

    registry.register(Tool("mcp_list", "List configured MCP servers.", {"type": "object", "properties": {}}, mcp_list))
