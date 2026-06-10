from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable, Protocol


@dataclass
class MessageEvent:
    platform: str
    channel_id: str
    user_id: str
    text: str
    thread_id: str | None = None


MessageHandler = Callable[[MessageEvent], Awaitable[None]]


class PlatformAdapter(Protocol):
    async def start(self, on_message: MessageHandler) -> None: ...
    async def stop(self) -> None: ...
    async def send(self, channel_id: str, text: str, thread_id: str | None = None) -> None: ...
