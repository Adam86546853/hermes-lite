from __future__ import annotations

from .state import StateStore


class MemoryStore:
    def __init__(self, state: StateStore, max_items: int = 8, max_chars: int = 6000) -> None:
        self.state = state
        self.max_items = max_items
        self.max_chars = max_chars

    def recall(self, query: str) -> str:
        if not query.strip():
            return ""
        try:
            rows = self.state.search_memories(query, self.max_items)
        except Exception:
            return ""
        if not rows:
            return ""
        chunks: list[str] = []
        total = 0
        for row in rows:
            text = str(row["content"])
            if total + len(text) > self.max_chars:
                break
            chunks.append(f"- {text}")
            total += len(text)
        return "Relevant long-term memories:\n" + "\n".join(chunks)

    def maybe_store_turn(self, session_id: str, user_message: str, final_response: str) -> None:
        text = user_message.strip()
        triggers = ("记住", "以后都", "remember")
        if any(t in text.lower() for t in triggers):
            self.state.add_memory(text, tags="explicit", session_id=session_id)
