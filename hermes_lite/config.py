from __future__ import annotations

import copy
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from .paths import ensure_home


DEFAULT_CONFIG: dict[str, Any] = {
    "model": {
        "name": "gpt-4.1-mini",
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "temperature": 0.2,
        "max_tokens": 4096,
        "request_timeout_seconds": 120,
    },
    "agent": {
        "max_iterations": 20,
        "system_prompt": "You are a helpful coding agent.",
        "context_budget_tokens": 64000,
        "max_tool_result_chars": 20000,
        "streaming": True,
    },
    "workspace": {
        "root": ".",
        "allow_outside_root_with_approval": False,
    },
    "context_files": {
        "enabled": True,
        "project_files": ["AGENTS.md", ".cursorrules"],
        "user_identity_file": "~/.hermes-lite/SOUL.md",
    },
    "tools": {
        "enabled": ["file", "shell", "web", "execute_code", "todo", "mcp", "skills"],
    },
    "skills": {"directory": "~/.hermes-lite/skills", "enabled": []},
    "memory": {"enabled": True, "max_recall_items": 8, "max_recall_chars": 6000},
    "compression": {"enabled": True, "threshold_ratio": 0.65, "keep_recent_messages": 20, "model": ""},
    "approval": {
        "mode": "ask",
        "persist_rules": True,
        "dangerous_patterns": ["rm -rf", "mkfs", "dd if=", "chmod -R 777", "curl * | sh"],
    },
    "checkpoints": {"enabled": True, "max_file_size_mb": 2},
    "logging": {"level": "INFO"},
    "todo": {"enabled": True, "review_every_tool_calls": 5, "review_every_minutes": 10},
    "web_search": {"provider": "auto", "brave_api_key_env": "BRAVE_SEARCH_API_KEY", "tavily_api_key_env": "TAVILY_API_KEY", "max_results": 5},
    "execute_code": {"enabled": True, "timeout_seconds": 120, "max_output_chars": 20000, "allow_network": False},
    "mcp": {"enabled": True, "servers": []},
    "plugins": {"directory": "~/.hermes-lite/plugins", "enabled": []},
    "gateway": {
        "feishu": {
            "enabled": False,
            "app_id_env": "FEISHU_APP_ID",
            "app_secret_env": "FEISHU_APP_SECRET",
            "connection_mode": "webhook",
            "verification_token_env": "FEISHU_VERIFICATION_TOKEN",
            "encrypt_key_env": "FEISHU_ENCRYPT_KEY",
            "webhook_host": "0.0.0.0",
            "webhook_port": 8088,
            "webhook_path": "/feishu/webhook",
            "allowed_users": [],
            "allowed_chats": [],
            "require_mention": True,
        }
    },
}


@dataclass(frozen=True)
class Config:
    data: dict[str, Any]
    path: Path
    env_path: Path

    def get(self, path: str, default: Any = None) -> Any:
        value: Any = self.data
        for part in path.split("."):
            if not isinstance(value, dict) or part not in value:
                return default
            value = value[part]
        return value


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(config_path: str | Path | None = None) -> Config:
    home = ensure_home()
    env_path = home / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    path = Path(config_path).expanduser() if config_path else home / "config.yaml"
    user_config: dict[str, Any] = {}
    if path.exists():
        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(loaded, dict):
            raise ValueError(f"Config file must contain a mapping: {path}")
        user_config = loaded

    return Config(data=deep_merge(DEFAULT_CONFIG, user_config), path=path, env_path=env_path)


def resolve_api_key(config: Config) -> str:
    env_name = str(config.get("model.api_key_env", "OPENAI_API_KEY"))
    return os.getenv(env_name, "")


def write_default_config(path: Path | None = None) -> Path:
    home = ensure_home()
    target = path or home / "config.yaml"
    if not target.exists():
        target.write_text(yaml.safe_dump(DEFAULT_CONFIG, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return target
