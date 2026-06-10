from __future__ import annotations

import time
from typing import Any

from .state import StateStore


class TodoStore:
    def __init__(self, state: StateStore) -> None:
        self.state = state

    def list(self, session_id: str) -> list[dict[str, Any]]:
        rows = self.state.conn.execute(
            "SELECT * FROM todos WHERE session_id=? ORDER BY status, priority DESC, id",
            (session_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def add(self, session_id: str, content: str, priority: int = 0) -> int:
        now = time.time()
        cur = self.state.conn.execute(
            "INSERT INTO todos(session_id, content, priority, created_at, updated_at) VALUES(?, ?, ?, ?, ?)",
            (session_id, content, priority, now, now),
        )
        self.state.conn.commit()
        return int(cur.lastrowid)

    def update(self, session_id: str, todo_id: int, status: str | None = None, content: str | None = None, priority: int | None = None) -> bool:
        current = self.state.conn.execute("SELECT * FROM todos WHERE id=? AND session_id=?", (todo_id, session_id)).fetchone()
        if not current:
            return False
        next_status = status if status is not None else current["status"]
        completed_at = time.time() if next_status == "done" else current["completed_at"]
        self.state.conn.execute(
            """
            UPDATE todos SET status=?, content=?, priority=?, updated_at=?, completed_at=?
            WHERE id=? AND session_id=?
            """,
            (
                next_status,
                content if content is not None else current["content"],
                priority if priority is not None else current["priority"],
                time.time(),
                completed_at,
                todo_id,
                session_id,
            ),
        )
        self.state.conn.commit()
        return True

    def review_note(self, session_id: str) -> str:
        todos = self.list(session_id)
        active = [t for t in todos if t["status"] in {"pending", "in_progress"}]
        if not active:
            return ""
        lines = ["Current todo list. Review it before continuing:"]
        for item in active:
            lines.append(f"- #{item['id']} [{item['status']}] {item['content']}")
        return "\n".join(lines)
