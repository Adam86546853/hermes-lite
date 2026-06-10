from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from types import MappingProxyType

from .registry import Tool, ToolRegistry
from ..sandbox import Sandbox
from ..state import StateStore


def register_execute_code_tool(registry: ToolRegistry, sandbox: Sandbox, state: StateStore, session_id: str, timeout_seconds: int = 120) -> None:
    def execute_code(args: dict) -> str:
        code = str(args["code"])
        stdout = io.StringIO()

        def read_file(path: str) -> str:
            target = sandbox.assert_inside_root(path)
            return target.read_text(encoding="utf-8", errors="replace")

        def write_file(path: str, content: str) -> None:
            target = sandbox.assert_inside_root(path)
            old = target.read_text(encoding="utf-8", errors="replace") if target.exists() else ""
            state.add_checkpoint(session_id, str(target), old, "execute_code")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        def search_files(query: str, path: str = ".") -> list[str]:
            root = sandbox.assert_inside_root(path)
            matches: list[str] = []
            for item in root.rglob("*"):
                if len(matches) >= 100 or not item.is_file():
                    continue
                try:
                    text = item.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                if query.lower() in item.name.lower() or query.lower() in text.lower():
                    matches.append(str(item.relative_to(sandbox.root)))
            return matches

        def run_shell(command: str, timeout: int = timeout_seconds) -> dict:
            result = sandbox.run(command, timeout=timeout)
            return result.__dict__

        allowed_imports = {
            "calendar",
            "collections",
            "datetime",
            "decimal",
            "fractions",
            "functools",
            "itertools",
            "json",
            "math",
            "operator",
            "re",
            "statistics",
            "time",
            "zoneinfo",
        }

        def safe_import(name: str, globals=None, locals=None, fromlist=(), level: int = 0):
            if level != 0:
                raise ImportError("relative imports are not allowed")
            root_name = name.split(".", 1)[0]
            if root_name not in allowed_imports:
                raise ImportError(f"Import not allowed: {name}")
            return __import__(name, globals, locals, fromlist, level)

        safe_builtins = {
            "__import__": safe_import,
            "len": len,
            "range": range,
            "enumerate": enumerate,
            "str": str,
            "int": int,
            "float": float,
            "dict": dict,
            "list": list,
            "set": set,
            "tuple": tuple,
            "print": print,
            "min": min,
            "max": max,
            "sum": sum,
            "sorted": sorted,
        }
        globals_dict = {
            "__builtins__": MappingProxyType(safe_builtins),
            "Path": Path,
            "read_file": read_file,
            "write_file": write_file,
            "search_files": search_files,
            "run_shell": run_shell,
        }
        try:
            with contextlib.redirect_stdout(stdout):
                exec(compile(code, "<execute_code>", "exec"), globals_dict, {})
            return json.dumps({"success": True, "stdout": stdout.getvalue()}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"success": False, "stdout": stdout.getvalue(), "error": str(exc)}, ensure_ascii=False)

    registry.register(
        Tool(
            "execute_code",
            "Execute a small Python script with controlled helpers inside the workspace.",
            {"type": "object", "properties": {"code": {"type": "string"}, "timeout": {"type": "integer"}}, "required": ["code"]},
            execute_code,
            True,
        )
    )
