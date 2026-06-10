from __future__ import annotations

import json

from .registry import Tool, ToolRegistry
from ..todo import TodoStore


def register_todo_tools(registry: ToolRegistry, todos: TodoStore, session_id: str) -> None:
    def todo_list(args: dict) -> str:
        return json.dumps({"success": True, "todos": todos.list(session_id)}, ensure_ascii=False)

    def todo_add(args: dict) -> str:
        todo_id = todos.add(session_id, str(args["content"]), int(args.get("priority", 0)))
        return json.dumps({"success": True, "id": todo_id}, ensure_ascii=False)

    def todo_update(args: dict) -> str:
        todo_id = int(args["id"])
        if args.get("status") == "in_progress":
            active = [item for item in todos.list(session_id) if item["status"] == "in_progress" and int(item["id"]) != todo_id]
            if active:
                return json.dumps({"success": False, "error": "Only one todo can be in_progress"}, ensure_ascii=False)
        ok = todos.update(
            session_id,
            todo_id,
            status=args.get("status"),
            content=args.get("content"),
            priority=args.get("priority"),
        )
        return json.dumps({"success": ok}, ensure_ascii=False)

    def todo_review(args: dict) -> str:
        return json.dumps({"success": True, "review": todos.review_note(session_id)}, ensure_ascii=False)

    def update_plan(args: dict) -> str:
        items = list(args.get("items", []))
        allowed_statuses = {"pending", "in_progress", "done"}
        if sum(1 for item in items if item.get("status", "pending") == "in_progress") > 1:
            return json.dumps({"success": False, "error": "Only one plan item can be in_progress"}, ensure_ascii=False)

        existing_by_content = {item["content"]: item for item in todos.list(session_id)}
        for item in items:
            content = str(item["content"])
            status = str(item.get("status", "pending"))
            priority = int(item.get("priority", 0))
            if status not in allowed_statuses:
                return json.dumps({"success": False, "error": f"Unsupported status: {status}"}, ensure_ascii=False)
            existing = existing_by_content.get(content)
            if existing:
                todos.update(session_id, int(existing["id"]), status=status, priority=priority)
            else:
                todo_id = todos.add(session_id, content, priority)
                if status != "pending":
                    todos.update(session_id, todo_id, status=status)

        return json.dumps({"success": True, "plan": todos.list(session_id), "explanation": args.get("explanation", "")}, ensure_ascii=False)

    registry.register(Tool("todo_list", "List todos for the current session.", {"type": "object", "properties": {}}, todo_list))
    registry.register(Tool("todo_add", "Add a todo for the current session.", {"type": "object", "properties": {"content": {"type": "string"}, "priority": {"type": "integer"}}, "required": ["content"]}, todo_add))
    registry.register(Tool("todo_update", "Update a todo status/content/priority.", {"type": "object", "properties": {"id": {"type": "integer"}, "status": {"type": "string"}, "content": {"type": "string"}, "priority": {"type": "integer"}}, "required": ["id"]}, todo_update))
    registry.register(Tool("todo_review", "Review active todos for the current session.", {"type": "object", "properties": {}}, todo_review))
    registry.register(Tool("update_plan", "Create or update a concise step plan for the current session. Use statuses pending, in_progress, or done; keep at most one item in_progress.", {"type": "object", "properties": {"explanation": {"type": "string"}, "items": {"type": "array", "items": {"type": "object", "properties": {"content": {"type": "string"}, "status": {"type": "string", "enum": ["pending", "in_progress", "done"]}, "priority": {"type": "integer"}}, "required": ["content", "status"]}}}, "required": ["items"]}, update_plan))
