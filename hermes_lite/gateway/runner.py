from __future__ import annotations

import argparse
import asyncio

from .base import MessageEvent
from .feishu import FeishuAdapter
from ..config import load_config
from ..factory import build_runtime


class GatewayRunner:
    def __init__(self) -> None:
        self.config = load_config()
        self.adapter = FeishuAdapter(self.config.get("gateway.feishu", {}))

    async def run(self) -> None:
        await self.adapter.start(self.on_message)

    async def on_message(self, event: MessageEvent) -> None:
        source_key = f"{event.channel_id}:{event.thread_id or event.channel_id}:{event.user_id}"
        runtime = build_runtime(self.config, source="feishu", source_key=source_key, interactive_approval=False)
        try:
            result = runtime.agent.run(event.text)
            await self.adapter.send(event.channel_id, result["final_response"], event.thread_id)
        finally:
            runtime.state.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hermes-lite-gateway")
    parser.parse_args(argv)
    asyncio.run(GatewayRunner().run())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
