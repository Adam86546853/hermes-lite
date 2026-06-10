from __future__ import annotations

import json

from .registry import Tool, ToolRegistry
from ..sandbox import Sandbox

MAX_TIMEOUT_SECONDS = 120


def register_shell_tools(registry: ToolRegistry, sandbox: Sandbox) -> None:
    def shell(args: dict) -> str:
        timeout = min(max(int(args.get("timeout", MAX_TIMEOUT_SECONDS)), 1), MAX_TIMEOUT_SECONDS)
        result = sandbox.run(str(args["command"]), cwd=args.get("cwd"), timeout=timeout)
        return json.dumps(
            {
                "success": result.exit_code == 0,
                "exit_code": result.exit_code,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "timed_out": result.timed_out,
                "timeout_seconds": timeout,
            },
            ensure_ascii=False,
        )

    registry.register(
        Tool(
            "shell",
            "Run a local shell command inside the workspace. Do not use shell for file edits or apply_patch; use write_file, patch_file, or apply_patch tools instead.",
            {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "cwd": {"type": "string"},
                    "timeout": {"type": "integer", "description": "Timeout in seconds, clamped to 120 seconds."},
                },
                "required": ["command"],
            },
            shell,
            True,
        )
    )
