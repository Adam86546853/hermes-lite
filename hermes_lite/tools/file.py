from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .registry import Tool, ToolRegistry
from ..sandbox import Sandbox
from ..state import StateStore


def register_file_tools(registry: ToolRegistry, sandbox: Sandbox, state: StateStore, session_id: str) -> None:
    generated_dir_names = {".git", ".hg", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", ".venv", "build", "dist", "node_modules", "__pycache__"}

    def is_generated_path(relative_path: str) -> bool:
        parts = Path(relative_path).parts
        return any(part in generated_dir_names or part.endswith(".egg-info") for part in parts)

    def project_file_paths(root: Path, include_generated: bool) -> tuple[list[str], str]:
        rg = shutil.which("rg")
        if rg:
            completed = subprocess.run([rg, "--files"], cwd=root, text=True, capture_output=True, timeout=20)
            if completed.returncode in {0, 1}:
                paths = [line for line in completed.stdout.splitlines() if line]
                if not include_generated:
                    paths = [path for path in paths if not is_generated_path(path)]
                return sorted(paths), "rg"

        paths = []
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            if include_generated or not is_generated_path(relative):
                paths.append(relative)
        return sorted(paths), "python"

    def read_file_content(path: Path, max_chars: int) -> dict:
        if sandbox.is_secret_path(path):
            return {"success": False, "path": str(path), "error": f"Refusing to read secret-like path: {path}"}
        text = path.read_text(encoding="utf-8", errors="replace")
        return {"success": True, "path": str(path), "content": text[:max_chars], "truncated": len(text) > max_chars}

    def read_file(args: dict) -> str:
        path = sandbox.assert_inside_root(args["path"])
        if sandbox.is_secret_path(path):
            raise PermissionError(f"Refusing to read secret-like path: {path}")
        return json.dumps({"success": True, "path": str(path), "content": path.read_text(encoding="utf-8", errors="replace")}, ensure_ascii=False)

    def write_file(args: dict) -> str:
        path = sandbox.assert_inside_root(args["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        old = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
        state.add_checkpoint(session_id, str(path), old, "write_file")
        path.write_text(str(args.get("content", "")), encoding="utf-8")
        return json.dumps({"success": True, "path": str(path)}, ensure_ascii=False)

    def patch_file(args: dict) -> str:
        path = sandbox.assert_inside_root(args["path"])
        text = path.read_text(encoding="utf-8", errors="replace")
        old = str(args.get("old", ""))
        new = str(args.get("new", ""))
        if old not in text:
            return json.dumps({"success": False, "error": "old text not found"}, ensure_ascii=False)
        state.add_checkpoint(session_id, str(path), text, "patch_file")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        return json.dumps({"success": True, "path": str(path)}, ensure_ascii=False)

    def search_files(args: dict) -> str:
        query = str(args.get("query", ""))
        root = sandbox.assert_inside_root(args.get("path", "."))
        matches: list[dict] = []
        for path in root.rglob("*"):
            if not path.is_file() or len(matches) >= 50:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            if query.lower() in text.lower() or query.lower() in path.name.lower():
                matches.append({"path": str(path.relative_to(sandbox.root)), "preview": text[:300]})
        return json.dumps({"success": True, "matches": matches}, ensure_ascii=False)

    def rg_search(args: dict) -> str:
        query = str(args["query"])
        root = sandbox.assert_inside_root(args.get("path", "."))
        max_results = min(max(int(args.get("max_results", 50)), 1), 200)
        matches: list[dict] = []
        rg = shutil.which("rg")
        if rg:
            completed = subprocess.run(
                [rg, "-n", "--color", "never", "-F", query],
                cwd=root,
                text=True,
                capture_output=True,
                timeout=20,
            )
            if completed.returncode in {0, 1}:
                for line in completed.stdout.splitlines():
                    if len(matches) >= max_results:
                        break
                    parts = line.split(":", 2)
                    if len(parts) != 3 or is_generated_path(parts[0]):
                        continue
                    matches.append({"path": parts[0], "line": int(parts[1]), "preview": parts[2]})
                return json.dumps({"success": True, "query": query, "matches": matches, "engine": "rg"}, ensure_ascii=False)

        for path in root.rglob("*"):
            if len(matches) >= max_results or not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            if is_generated_path(relative):
                continue
            try:
                lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
            except Exception:
                continue
            for line_no, line in enumerate(lines, start=1):
                if query in line:
                    matches.append({"path": relative, "line": line_no, "preview": line})
                    if len(matches) >= max_results:
                        break
        return json.dumps({"success": True, "query": query, "matches": matches, "engine": "python"}, ensure_ascii=False)

    def read_many_files(args: dict) -> str:
        paths = list(args.get("paths", []))[:20]
        max_chars = min(max(int(args.get("max_chars_per_file", 20000)), 1), 100000)
        files = []
        success = True
        for raw_path in paths:
            path = sandbox.assert_inside_root(str(raw_path))
            try:
                item = read_file_content(path, max_chars)
            except Exception as exc:
                item = {"success": False, "path": str(path), "error": str(exc)}
            success = success and bool(item.get("success"))
            files.append(item)
        return json.dumps({"success": success, "files": files}, ensure_ascii=False)

    def count_files(args: dict) -> str:
        root = sandbox.assert_inside_root(args.get("path", "."))
        include_generated = bool(args.get("include_generated", False))
        paths, engine = project_file_paths(root, include_generated)
        return json.dumps(
            {
                "success": True,
                "path": str(root),
                "file_count": len(paths),
                "include_generated": include_generated,
                "engine": engine,
            },
            ensure_ascii=False,
        )

    def apply_patch(args: dict) -> str:
        patch = str(args["patch"])
        changed: list[str] = []
        lines = patch.splitlines()
        if not lines or lines[0] != "*** Begin Patch" or lines[-1] != "*** End Patch":
            return json.dumps({"success": False, "error": "Patch must start with *** Begin Patch and end with *** End Patch"}, ensure_ascii=False)

        index = 1
        while index < len(lines) - 1:
            line = lines[index]
            if line.startswith("*** Add File: "):
                rel_path = line.removeprefix("*** Add File: ").strip()
                path = sandbox.assert_inside_root(rel_path)
                index += 1
                content_lines = []
                while index < len(lines) - 1 and not lines[index].startswith("*** "):
                    if not lines[index].startswith("+"):
                        return json.dumps({"success": False, "error": f"Add File lines must start with +: {rel_path}"}, ensure_ascii=False)
                    content_lines.append(lines[index][1:])
                    index += 1
                path.parent.mkdir(parents=True, exist_ok=True)
                old = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
                state.add_checkpoint(session_id, str(path), old, "apply_patch")
                path.write_text("\n".join(content_lines) + ("\n" if content_lines else ""), encoding="utf-8")
                changed.append(str(path))
                continue

            if line.startswith("*** Delete File: "):
                rel_path = line.removeprefix("*** Delete File: ").strip()
                path = sandbox.assert_inside_root(rel_path)
                old = path.read_text(encoding="utf-8", errors="replace")
                state.add_checkpoint(session_id, str(path), old, "apply_patch")
                path.unlink()
                changed.append(str(path))
                index += 1
                continue

            if line.startswith("*** Update File: "):
                rel_path = line.removeprefix("*** Update File: ").strip()
                path = sandbox.assert_inside_root(rel_path)
                text = path.read_text(encoding="utf-8", errors="replace")
                original = text
                index += 1
                while index < len(lines) - 1 and not lines[index].startswith("*** "):
                    if lines[index].startswith("@@"):
                        index += 1
                        continue
                    old_lines = []
                    new_lines = []
                    while index < len(lines) - 1 and not lines[index].startswith("*** ") and not lines[index].startswith("@@"):
                        prefix = lines[index][:1]
                        value = lines[index][1:]
                        if prefix == " ":
                            old_lines.append(value)
                            new_lines.append(value)
                        elif prefix == "-":
                            old_lines.append(value)
                        elif prefix == "+":
                            new_lines.append(value)
                        else:
                            return json.dumps({"success": False, "error": f"Unsupported patch line: {lines[index]}"}, ensure_ascii=False)
                        index += 1
                    old_block = "\n".join(old_lines) + ("\n" if old_lines else "")
                    new_block = "\n".join(new_lines) + ("\n" if new_lines else "")
                    if old_block not in text:
                        return json.dumps({"success": False, "error": f"Patch context not found in {rel_path}"}, ensure_ascii=False)
                    text = text.replace(old_block, new_block, 1)
                state.add_checkpoint(session_id, str(path), original, "apply_patch")
                path.write_text(text, encoding="utf-8")
                changed.append(str(path))
                continue

            return json.dumps({"success": False, "error": f"Unsupported patch directive: {line}"}, ensure_ascii=False)

        return json.dumps({"success": True, "changed": changed}, ensure_ascii=False)

    def restore_checkpoint(args: dict) -> str:
        target = args.get("path")
        checkpoint = state.latest_checkpoint(str(sandbox.resolve_path(target)) if target else None)
        if not checkpoint:
            return json.dumps({"success": False, "error": "No checkpoint found"}, ensure_ascii=False)
        path = Path(checkpoint["path"])
        sandbox.assert_inside_root(path)
        path.write_text(checkpoint["old_content"] or "", encoding="utf-8")
        return json.dumps({"success": True, "path": str(path), "checkpoint_id": checkpoint["id"]}, ensure_ascii=False)

    registry.register(Tool("read_file", "Read a UTF-8 text file inside the workspace.", {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}, read_file))
    registry.register(Tool("write_file", "Write a UTF-8 text file inside the workspace.", {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}, write_file, True))
    registry.register(Tool("patch_file", "Replace exact text in a file inside the workspace.", {"type": "object", "properties": {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}}, "required": ["path", "old", "new"]}, patch_file, True))
    registry.register(Tool("search_files", "Search files by path or text content inside the workspace.", {"type": "object", "properties": {"query": {"type": "string"}, "path": {"type": "string"}}, "required": ["query"]}, search_files))
    registry.register(Tool("rg_search", "Search project files quickly using rg when available, falling back to Python text search. Use this instead of shell grep/find for code search.", {"type": "object", "properties": {"query": {"type": "string"}, "path": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}, rg_search))
    registry.register(Tool("read_many_files", "Read several UTF-8 workspace files in one tool call. Use this instead of repeated read_file calls when gathering context.", {"type": "object", "properties": {"paths": {"type": "array", "items": {"type": "string"}}, "max_chars_per_file": {"type": "integer"}}, "required": ["paths"]}, read_many_files))
    registry.register(Tool("count_files", "Count project files inside the workspace. Uses rg --files when available and excludes generated/cache/dependency directories by default; use this instead of shell find/wc for file-count questions.", {"type": "object", "properties": {"path": {"type": "string"}, "include_generated": {"type": "boolean", "description": "Include generated/cache/dependency directories such as .venv, __pycache__, node_modules, and *.egg-info."}}}, count_files))
    registry.register(Tool("apply_patch", "Apply a Codex-style patch inside the workspace with checkpoints. Supports *** Add File, *** Delete File, and *** Update File blocks.", {"type": "object", "properties": {"patch": {"type": "string"}}, "required": ["patch"]}, apply_patch, True))
    registry.register(Tool("restore_checkpoint", "Restore the latest lightweight file checkpoint.", {"type": "object", "properties": {"path": {"type": "string"}}}, restore_checkpoint, True))
