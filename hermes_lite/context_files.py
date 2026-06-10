from __future__ import annotations

from pathlib import Path
from typing import Any


def load_context_files(config: dict[str, Any], workspace: Path) -> str:
    if not config.get("enabled", True):
        return ""
    chunks: list[str] = []
    for name in config.get("project_files", []):
        path = (workspace / name).resolve()
        if path.exists() and path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            chunks.append(f"Project context from {name}:\n{text}")
    identity = config.get("user_identity_file")
    if identity:
        path = Path(str(identity)).expanduser()
        if path.exists() and path.is_file():
            chunks.append(f"User identity context:\n{path.read_text(encoding='utf-8', errors='replace')}")
    return "\n\n".join(chunks)
