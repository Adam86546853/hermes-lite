from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from .sandbox import Sandbox


@dataclass
class ApprovalDecision:
    allowed: bool
    requires_user: bool
    reason: str = ""
    scope_options: list[str] = field(default_factory=lambda: ["once", "session", "workspace"])


class ApprovalManager:
    def __init__(self, mode: str = "ask", dangerous_patterns: list[str] | None = None, interactive: bool = True) -> None:
        self.mode = mode
        self.dangerous_patterns = dangerous_patterns or []
        self.interactive = interactive
        self.session_allowed_tools: set[str] = set()
        self.session_allows_approval_tools = False

    def check(self, tool_name: str, args: dict[str, Any], sandbox: Sandbox) -> ApprovalDecision:
        if tool_name == "shell" and self._looks_like_apply_patch_shell(args):
            return ApprovalDecision(False, False, "Use the apply_patch tool instead of running apply_patch through shell")
        if self.session_allows_approval_tools and self._requires_approval(tool_name, args):
            return ApprovalDecision(True, False, "Approval-required tools allowed for this session")
        if tool_name in self.session_allowed_tools:
            return ApprovalDecision(True, False, f"{tool_name} allowed for this session")
        if self.mode == "yolo":
            return ApprovalDecision(True, False)
        if self.mode == "strict":
            if self._requires_approval(tool_name, args):
                return ApprovalDecision(False, False, f"Strict mode denied {tool_name}")
            return ApprovalDecision(True, False)
        if self._requires_approval(tool_name, args):
            return ApprovalDecision(False, True, f"{tool_name} requires approval")
        return ApprovalDecision(True, False)

    def ask_user(self, decision: ApprovalDecision, tool_name: str, args: dict[str, Any]) -> ApprovalDecision:
        if not self.interactive:
            return ApprovalDecision(False, False, "Approval required but interactive approval is unavailable")
        print("\nApproval required:")
        print(f"  tool: {tool_name}")
        print(f"  reason: {decision.reason}")
        print(f"  args: {json.dumps(args, ensure_ascii=False)[:1000]}")
        answer = input("Allow? [y] once / [t] always this tool / [a] always all tools this session / [N] no: ").strip().lower()
        if answer in {"a", "all", "always"}:
            self.session_allows_approval_tools = True
            return ApprovalDecision(True, False, "User approved all approval-required tools for this session")
        if answer in {"t", "tool", "session"}:
            self.session_allowed_tools.add(tool_name)
            return ApprovalDecision(True, False, "User approved this tool for this session")
        if answer in {"y", "yes", "o", "once", "one"}:
            return ApprovalDecision(True, False, "User approved once")
        return ApprovalDecision(False, False, "User denied")

    def denied_result(self, decision: ApprovalDecision) -> str:
        return json.dumps({"success": False, "error": decision.reason or "Denied by approval policy"}, ensure_ascii=False)

    def _requires_approval(self, tool_name: str, args: dict[str, Any]) -> bool:
        if tool_name in {"write_file", "patch_file", "apply_patch", "shell", "execute_code", "memory_clear"}:
            return True
        command = str(args.get("command", "") or args.get("code", ""))
        if command:
            return any(re.search(re.escape(pattern).replace("\\*", ".*"), command) for pattern in self.dangerous_patterns)
        return False

    def _looks_like_apply_patch_shell(self, args: dict[str, Any]) -> bool:
        command = str(args.get("command", ""))
        return bool(re.search(r"(^|\s)apply_patch(\s|$|<)", command))
