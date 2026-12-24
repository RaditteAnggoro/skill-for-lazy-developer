"""Settings: built-in defaults, then the TOML file, then environment variables."""

import os
import tomllib
from pathlib import Path

DEFAULT_PATH = "feedsync.toml"

DEFAULTS = {
    "timeout": 10,
    "workers": 4,
    "max_items": 20,
    "output_dir": "digests",
    "database": "feedsync.db",
    "user_agent": "feedsync/0.4",
}

ENV_OVERRIDES = {
    "FEEDSYNC_TIMEOUT": ("timeout", int),
    "FEEDSYNC_DATABASE": ("database", str),
}


def load(path=None):
    path = Path(path or os.environ.get("FEEDSYNC_CONFIG", DEFAULT_PATH))
    settings = dict(DEFAULTS)
    if path.exists():
        with path.open("rb") as handle:
            data = tomllib.load(handle)
        unknown = sorted(set(data) - set(DEFAULTS))
        if unknown:
            raise ValueError(f"unknown settings in {path}: {', '.join(unknown)}")
        settings.update(data)
    for variable, (key, convert) in ENV_OVERRIDES.items():
        if variable in os.environ:
            settings[key] = convert(os.environ[variable])
    return settings


def write_default(path=DEFAULT_PATH, force=False):
    target = Path(path)
    if target.exists() and not force:
        raise FileExistsError(f"{target} already exists")
    lines = []
    for key, value in DEFAULTS.items():
        text = f'"{value}"' if isinstance(value, str) else str(value)
        lines.append(f"{key} = {text}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
