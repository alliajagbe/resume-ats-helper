from __future__ import annotations

import os
from pathlib import Path


def load_local_env(env_path: str | Path = ".env", override: bool = False) -> Path | None:
    path = Path(env_path)
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.exists():
        return None

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if value and ((value[0] == value[-1]) and value[0] in {'"', "'"}):
            value = value[1:-1]
        if override or key not in os.environ:
            os.environ[key] = value
    return path
