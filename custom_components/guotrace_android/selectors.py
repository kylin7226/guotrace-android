"""Load the per-app selector map (YAML, hot-reloadable)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .const import APPS

_PATH = Path(__file__).parent / "selectors.yaml"
_cache: tuple[float, dict[str, Any]] | None = None


def load_selectors(refresh: bool = False) -> dict[str, Any]:
    """Read selectors.yaml; mtime-cached so edits apply without a reload."""
    global _cache
    stamp = _PATH.stat().st_mtime
    if _cache is not None and _cache[0] == stamp and not refresh:
        return _cache[1]
    data = yaml.safe_load(_PATH.read_text("utf-8")) or {}
    for app in APPS:
        data.setdefault(app, {})
    _cache = (stamp, data)
    return data


def app_selectors(app: str) -> dict[str, Any]:
    return load_selectors().get(app) or {}
