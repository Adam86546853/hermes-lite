from __future__ import annotations

import json
from pathlib import Path

from .registry import Tool, ToolRegistry


def register_skill_tools(registry: ToolRegistry, skills_dir: Path) -> None:
    skills_dir = skills_dir.expanduser()

    def skills_list(args: dict) -> str:
        items = []
        if skills_dir.exists():
            for path in sorted(skills_dir.glob("*/SKILL.md")):
                items.append({"name": path.parent.name, "path": str(path)})
        return json.dumps({"success": True, "skills": items}, ensure_ascii=False)

    def skill_view(args: dict) -> str:
        name = str(args["name"])
        path = skills_dir / name / "SKILL.md"
        if not path.exists():
            return json.dumps({"success": False, "error": f"Skill not found: {name}"}, ensure_ascii=False)
        return json.dumps({"success": True, "name": name, "content": path.read_text(encoding="utf-8", errors="replace")}, ensure_ascii=False)

    registry.register(Tool("skills_list", "List installed user skills.", {"type": "object", "properties": {}}, skills_list))
    registry.register(Tool("skill_view", "Read an installed user skill.", {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}, skill_view))
