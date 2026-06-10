from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import time
from typing import Any

from openai import OpenAI, RateLimitError


StreamCallback = Callable[[str], None]


@dataclass
class ModelClient:
    model: str
    api_key: str
    base_url: str
    temperature: float = 0.2
    max_tokens: int = 4096
    request_timeout_seconds: float = 120
    rate_limit_retry_attempts: int = 3
    rate_limit_retry_base_seconds: float = 1.0

    def __post_init__(self) -> None:
        self._client = OpenAI(api_key=self.api_key, base_url=self.base_url, timeout=self.request_timeout_seconds)

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], stream_callback: StreamCallback | None = None) -> Any:
        if stream_callback:
            return self._chat_stream(messages, tools, stream_callback)
        return self._create_chat_completion(messages, tools)

    def _create_chat_completion(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        attempts = max(1, self.rate_limit_retry_attempts)
        for attempt in range(attempts):
            try:
                return self._client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    tools=tools or None,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                )
            except RateLimitError:
                if attempt == attempts - 1:
                    raise
                time.sleep(self.rate_limit_retry_base_seconds * (2**attempt))
        raise RuntimeError("unreachable chat completion retry state")

    def _chat_stream(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], stream_callback: StreamCallback) -> Any:
        # Tool calls are easier and more reliable with non-streaming responses
        # across OpenAI-compatible providers. Stream only final text turns.
        response = self._create_chat_completion(messages, tools)
        content = response.choices[0].message.content or ""
        if content and not getattr(response.choices[0].message, "tool_calls", None):
            stream_callback(content)
        return response
