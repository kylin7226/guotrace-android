"""Config-entry diagnostics: settings, sync health and counts, redacted."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    APPS,
    CONF_APPS,
    CONF_COURIER_SERVICE,
    CONF_HOST,
    CONF_PORT,
    DATA_COURIER,
    DATA_COORDINATORS,
    DEFAULT_APPS,
    DOMAIN,
    VERSION,
)


def _error_category(error: BaseException | None) -> str | None:
    if error is None:
        return None
    cause = error.__cause__ or error
    if isinstance(cause, (ConnectionError, TimeoutError, OSError)):
        return "connection"
    return "other"


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict:
    coordinator = hass.data.get(DOMAIN, {}).get(DATA_COORDINATORS, {}).get(entry.entry_id)
    snapshot = getattr(coordinator, "data", None)
    courier = hass.data.get(DOMAIN, {}).get(DATA_COURIER)
    apps = list(entry.data.get(CONF_APPS, DEFAULT_APPS))
    return {
        "integration_version": VERSION,
        "entry": {
            "version": entry.version,
            "host": entry.data.get(CONF_HOST),
            "port": entry.data.get(CONF_PORT),
            "apps": [APPS.get(app, {}).get("name", app) for app in apps],
            "poll_interval": entry.options.get("poll_interval"),
            "courier_service": (
                courier.settings.get(CONF_COURIER_SERVICE, "off")
                if courier and courier.settings
                else entry.options.get(CONF_COURIER_SERVICE, "off")
            ),
        },
        "sync": {
            "success": getattr(coordinator, "last_update_success", None),
            "error": _error_category(getattr(coordinator, "last_exception", None)),
            "log": list(getattr(getattr(coordinator, "engine", None), "sync_log", [])),
        },
        "snapshot": None if snapshot is None else {
            "state": snapshot.state,
            "updated_at": snapshot.updated_at,
            "counts": snapshot.counts,
            "with_pickup_code": sum(bool(p.pickup_code) for p in snapshot.parcels),
            "with_timeline": sum(bool(p.timeline) for p in snapshot.parcels),
        },
    }
