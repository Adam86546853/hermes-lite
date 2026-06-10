from __future__ import annotations

import os
from pathlib import Path


def get_home() -> Path:
    value = os.getenv("HERMES_LITE_HOME")
    if value:
        return Path(value).expanduser()
    return Path.home() / ".hermes-lite"


def ensure_home() -> Path:
    home = get_home()
    home.mkdir(parents=True, exist_ok=True)
    return home
