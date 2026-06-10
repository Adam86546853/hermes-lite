from __future__ import annotations

from .state import StateStore


class ConversationCompressor:
    def __init__(self, state: StateStore, keep_recent_messages: int = 20) -> None:
        self.state = state
        self.keep_recent_messages = keep_recent_messages

    def prepare_context(self, session_id: str) -> list[dict]:
        messages = self._sanitize_tool_messages(self.state.load_recent_messages(session_id, self.keep_recent_messages))
        summary = self.state.get_summary(session_id)
        if summary:
            return [{"role": "system", "content": f"Conversation summary so far:\n{summary}"}] + messages
        return messages

    def _sanitize_tool_messages(self, messages: list[dict]) -> list[dict]:
        available_tool_results = {msg.get("tool_call_id") for msg in messages if msg.get("role") == "tool" and msg.get("tool_call_id")}
        sanitized: list[dict] = []
        pending_tool_call_ids: set[str] = set()
        for message in messages:
            role = message.get("role")
            if role == "assistant" and message.get("tool_calls"):
                call_ids = {call.get("id") for call in message.get("tool_calls", []) if call.get("id")}
                if not call_ids or not call_ids.issubset(available_tool_results):
                    continue
                pending_tool_call_ids = set(call_ids)
                sanitized.append(message)
                continue
            if role == "tool":
                call_id = message.get("tool_call_id")
                if call_id in pending_tool_call_ids:
                    sanitized.append(message)
                    pending_tool_call_ids.remove(call_id)
                continue
            pending_tool_call_ids.clear()
            sanitized.append(message)
        return sanitized

    def maybe_update_summary(self, session_id: str) -> None:
        # First version keeps original history and only creates a simple extractive
        # summary when the message count grows. A model-based summarizer can plug in later.
        messages = self.state.load_recent_messages(session_id, self.keep_recent_messages * 3)
        if len(messages) < self.keep_recent_messages * 2:
            return
        older = messages[: -self.keep_recent_messages]
        lines = []
        for msg in older[-20:]:
            content = (msg.get("content") or "").strip().replace("\n", " ")
            if content:
                lines.append(f"{msg.get('role')}: {content[:300]}")
        if lines:
            self.state.save_summary(session_id, "\n".join(lines))
