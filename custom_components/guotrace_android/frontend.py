"""Expose the card assets and register the Lovelace resource."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

STATIC_URL = f"/{DOMAIN}"
CARD_URL = f"{STATIC_URL}/guotrace-android-card.js"

LOVELACE_DATA = "lovelace"


async def async_register_frontend(hass: HomeAssistant) -> None:
    frontend_path = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(frontend_path), False)]
    )
    await _async_register_resource(hass)


async def _async_register_resource(hass: HomeAssistant) -> None:
    """Feature-detect storage mode; YAML mode keeps manual registration."""
    try:
        lovelace_data: Any = hass.data.get(LOVELACE_DATA)
        resources: Any = getattr(lovelace_data, "resources", None)
        if resources is None and isinstance(lovelace_data, dict):
            resources = lovelace_data.get("resources")
        if resources is None:
            return
        load = getattr(resources, "async_load", None)
        if load is not None:
            await load()
        items_method = getattr(resources, "async_items", None)
        items = items_method() if items_method is not None else []
        card_path = CARD_URL.split("?", 1)[0]
        existing = next(
            (item for item in items
             if str(item.get("url", "")).split("?", 1)[0] == card_path),
            None,
        )
        if existing is not None:
            return
        create = getattr(resources, "async_create_item", None)
        if create is not None:
            await create({"res_type": "module", "url": CARD_URL})
    except Exception:  # manual registration remains a documented fallback
        pass
