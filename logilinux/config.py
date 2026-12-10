"""Saved settings (~/.config/logilinux/settings.json), re-applied on reconnect."""
from __future__ import annotations

import json
import os
import tempfile
import threading

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "logilinux")
CONFIG_FILE = os.path.join(CONFIG_DIR, "settings.json")

_lock = threading.Lock()


def load() -> dict:
    try:
        with open(CONFIG_FILE) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data: dict) -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=CONFIG_DIR, prefix=".settings-")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    os.replace(tmp, CONFIG_FILE)


def device_settings(key: str) -> dict:
    return dict(load().get("devices", {}).get(key, {}))


def update_device(key: str, **values) -> None:
    """Merge values into a device's saved settings (None removes a value)."""
    with _lock:
        data = load()
        dev = data.setdefault("devices", {}).setdefault(key, {})
        for k, v in values.items():
            if v is None:
                dev.pop(k, None)
            elif isinstance(v, dict) and isinstance(dev.get(k), dict):
                dev[k].update(v)
            else:
                dev[k] = v
        save(data)


def app_settings() -> dict:
    return dict(load().get("app", {}))


def update_app(**values) -> None:
    with _lock:
        data = load()
        data.setdefault("app", {}).update(values)
        save(data)
