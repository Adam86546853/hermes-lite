from __future__ import annotations

from typing import Any


def usage_to_dict(usage: Any) -> dict[str, int]:
    if not usage:
        return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    return {
        "input_tokens": int(getattr(usage, "prompt_tokens", 0) or 0),
        "output_tokens": int(getattr(usage, "completion_tokens", 0) or 0),
        "total_tokens": int(getattr(usage, "total_tokens", 0) or 0),
    }


def merge_usage(left: dict[str, int], right: Any) -> dict[str, int]:
    r = usage_to_dict(right)
    return {
        "input_tokens": int(left.get("input_tokens", 0)) + r["input_tokens"],
        "output_tokens": int(left.get("output_tokens", 0)) + r["output_tokens"],
        "total_tokens": int(left.get("total_tokens", 0)) + r["total_tokens"],
    }
