"""裹迹 Android · redroid Home Assistant integration."""

from __future__ import annotations

import asyncio

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DATA_COORDINATORS, DATA_WEBSOCKET_REGISTERED, PLATFORMS
from .coordinator import GuoTraceAndroidCoordinator
from .frontend import async_register_frontend
from .websocket import async_register_websocket


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    domain_data = hass.data.setdefault("guotrace_android", {})
    domain_data.setdefault(DATA_COORDINATORS, {})
    if not domain_data.get(DATA_WEBSOCKET_REGISTERED):
        async_register_websocket(hass)
        domain_data[DATA_WEBSOCKET_REGISTERED] = True
    await async_register_frontend(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = GuoTraceAndroidCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault("guotrace_android", {}).setdefault(
        DATA_COORDINATORS, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data.get("guotrace_android", {}).get(DATA_COORDINATORS, {}).pop(
            entry.entry_id, None)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Clean up the helper service we deployed; never touch user apps."""
    from .adb import AdbShellTransport
    from .const import CONF_HOST, CONF_PORT, DEFAULT_HOST, DEFAULT_PORT

    transport = AdbShellTransport(
        entry.data.get(CONF_HOST, DEFAULT_HOST),
        int(entry.data.get(CONF_PORT, DEFAULT_PORT)),
        use_u2=False,
    )
    try:
        async with asyncio.timeout(10):
            await transport.shell(
                "pkill -f com.wetest.uia2.Main; rm -f /data/local/tmp/u2.jar")
    except Exception:
        pass
    finally:
        try:
            await transport.close()
        except Exception:
            pass
