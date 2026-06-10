from __future__ import annotations

import fnmatch
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CommandResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False


class SandboxError(Exception):
    pass


class Sandbox:
    def __init__(self, root: str | Path, max_output_chars: int = 20000) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_output_chars = max_output_chars

    def resolve_path(self, path: str | Path) -> Path:
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = self.root / candidate
        return candidate.resolve()

    def assert_inside_root(self, path: str | Path) -> Path:
        resolved = self.resolve_path(path)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise SandboxError(f"Path outside workspace root: {resolved}") from exc
        return resolved

    def is_secret_path(self, path: str | Path) -> bool:
        resolved = self.resolve_path(path)
        patterns = ["*/.ssh/*", "*/.aws/*", "*/.config/gcloud/*", "*/.env", "*/.npmrc", "*/.pypirc"]
        return any(fnmatch.fnmatch(str(resolved), pattern) for pattern in patterns)

    def run(self, command: str, cwd: str | Path | None = None, timeout: int = 120) -> CommandResult:
        run_cwd = self.assert_inside_root(cwd or self.root)
        try:
            completed = subprocess.run(
                command,
                cwd=run_cwd,
                shell=True,
                text=True,
                capture_output=True,
                timeout=timeout,
                env=os.environ.copy(),
            )
            stdout = (completed.stdout or "")[: self.max_output_chars]
            stderr = (completed.stderr or "")[: self.max_output_chars]
            return CommandResult(completed.returncode, stdout, stderr)
        except subprocess.TimeoutExpired as exc:
            return CommandResult(124, (exc.stdout or "")[: self.max_output_chars], (exc.stderr or "")[: self.max_output_chars], True)
