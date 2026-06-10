from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


Message = dict[str, Any]


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


def tool_result_message(call_id: str, name: str, result: str) -> Message:
    return {"role": "tool", "tool_call_id": call_id, "name": name, "content": result}


def parse_tool_calls(message: Any) -> list[ToolCall]:
    calls = getattr(message, "tool_calls", None) or []
    parsed: list[ToolCall] = []
    for call in calls:
        fn = getattr(call, "function", None)
        if not fn:
            continue
        raw_args = getattr(fn, "arguments", "") or "{}"
        try:
            args = json.loads(raw_args)
        except json.JSONDecodeError:
            args = {"_raw": raw_args}
        parsed.append(ToolCall(id=getattr(call, "id", ""), name=getattr(fn, "name", ""), arguments=args))
    return parsed


def assistant_message_from_openai(message: Any) -> Message:
    output: Message = {"role": "assistant", "content": getattr(message, "content", None) or ""}
    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        output["tool_calls"] = [
            {
                "id": getattr(call, "id", ""),
                "type": "function",
                "function": {
                    "name": getattr(getattr(call, "function", None), "name", ""),
                    "arguments": getattr(getattr(call, "function", None), "arguments", "{}"),
                },
            }
            for call in tool_calls
        ]
    return output
