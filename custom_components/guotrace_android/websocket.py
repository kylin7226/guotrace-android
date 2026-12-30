"""WebSocket API for the dashboard card."""

from __future__ import annotations

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .const import (
    CONF_APK_SOURCES,
    DATA_COORDINATORS,
    DOMAIN,
    WS_TYPE_ORGANIZER,
    WS_TYPE_PACKAGES,
    WS_TYPE_SUPPLEMENT,
)
from .courier import async_sync_courier
from .installer import async_install_apps, parse_apk_sources
from .models import TrackingEvent
from .organizer import async_get_organizer, projected
from .store import async_get_state


@websocket_api.websocket_command({
    "type": WS_TYPE_PACKAGES,
    "required": [],
    "optional": ["refresh", "summary_only"],
})
@websocket_api.async_response
async def websocket_packages(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    coordinators = hass.data.get(DOMAIN, {}).get(DATA_COORDINATORS, {})
    state = await async_get_state(hass)
    organizer = await async_get_organizer(hass)
    summary_only = bool(msg.get("summary_only"))
    accounts = []
    for entry_id, coordinator in coordinators.items():
        snapshot = projected(coordinator.data, organizer)
        if snapshot is None:
            continue
        items = []
        for parcel in snapshot.parcels:
            row = parcel.as_dict(include_sensitive=not summary_only)
            row["followed"] = state.follows.get(parcel.parcel_id, False)
            row["hidden"] = state.hidden.get(parcel.parcel_id, False)
            row["note"] = state.notes.get(parcel.parcel_id, "")
            row["alias"] = organizer.aliases.get(parcel.parcel_id, "")
            row["collected"] = parcel.parcel_id in organizer.collected
            if summary_only:
                row = {key: row.get(key) for key in
                       ("parcel_id", "canonical_status", "latest_time",
                        "tracking_number", "pickup_code", "followed", "hidden")}
            items.append(row)
        accounts.append({
            "entry_id": entry_id,
            "app": snapshot.app,
            "state": snapshot.state,
            "message": snapshot.message,
            "updated_at": snapshot.updated_at,
            "counts": snapshot.counts,
            "login_state": coordinator.login_state,
            "items": items,
        })
    connection.send_result(msg["id"], {"accounts": accounts})


@websocket_api.websocket_command({
    "type": f"{DOMAIN}/refresh",
    "required": [],
    "optional": ["entry_id"],
})
def websocket_refresh(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    coordinators = hass.data.get(DOMAIN, {}).get(DATA_COORDINATORS, {})
    entry_id = msg.get("entry_id")
    targets = [coordinators[entry_id]] if entry_id in coordinators \
        else list(coordinators.values())
    for coordinator in targets:
        hass.async_create_task(coordinator.async_refresh_now())
    connection.send_result(msg["id"], {"started": len(targets)})


@websocket_api.websocket_command({
    "type": f"{DOMAIN}/note",
    "required": ["parcel_id"],
    "optional": ["note"],
})
@websocket_api.async_response
async def websocket_note(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    state = await async_get_state(hass)
    await state.async_set_note(msg["parcel_id"], msg.get("note", ""))
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({
    "type": f"{DOMAIN}/follow",
    "required": ["parcel_id"],
    "optional": ["follow"],
})
@websocket_api.async_response
async def websocket_follow(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    state = await async_get_state(hass)
    await state.async_set_follow(msg["parcel_id"], msg.get("follow"))
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({
    "type": f"{DOMAIN}/hide",
    "required": ["parcel_id"],
    "optional": ["hidden"],
})
@websocket_api.async_response
async def websocket_hide(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    state = await async_get_state(hass)
    await state.async_set_hidden(msg["parcel_id"], msg.get("hidden"))
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({
    "type": WS_TYPE_ORGANIZER,
    "required": ["parcel_id"],
    "optional": ["action", "label", "undo"],
})
@websocket_api.async_response
async def websocket_organizer(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    organizer = await async_get_organizer(hass)
    action = msg.get("action", "get")
    parcel_id = msg["parcel_id"]
    if action in ("alias", "unalias"):
        await organizer.async_set_alias(parcel_id, msg.get("label", ""))
    elif action in ("done", "undo"):
        await organizer.async_set_collected(parcel_id, action == "undo")
    connection.send_result(msg["id"], {
        "ok": True,
        "alias": organizer.aliases.get(parcel_id, ""),
        "collected": bool(organizer.collected.get(parcel_id)),
    })


@websocket_api.websocket_command({
    "type": WS_TYPE_SUPPLEMENT,
    "required": ["parcel_id"],
})
@websocket_api.async_response
async def websocket_supplement(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    coordinators = hass.data.get(DOMAIN, {}).get(DATA_COORDINATORS, {})
    parcel_id = msg["parcel_id"]
    owner = None
    parcel = None
    for coord in coordinators.values():
        if coord.data is None:
            continue
        found = next((p for p in coord.data.parcels
                      if p.parcel_id == parcel_id), None)
        if found is not None:
            owner, parcel = coord, found
            break
    if parcel is None or owner is None:
        connection.send_result(msg["id"], {"state": "missing"})
        return
    options = getattr(owner.config_entry, "options", None) or {}
    courier = await async_sync_courier(hass, options)
    events = await courier.async_supplement(parcel)
    if events:
        parcel.timeline = [
            TrackingEvent(time=e.get("time", ""), text=e.get("text", ""))
            for e in events
        ]
        owner.async_set_updated_data(owner.data)
        connection.send_result(msg["id"], {"state": "ready",
                                           "timeline_source": courier.service})
    else:
        connection.send_result(msg["id"], {"state": "unavailable"})


@websocket_api.websocket_command({
    "type": f"{DOMAIN}/install",
    "required": [],
    "optional": ["entry_id", "apps"],
})
@websocket_api.async_response
async def websocket_install(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    coordinators = hass.data.get(DOMAIN, {}).get(DATA_COORDINATORS, {})
    entry_id = msg.get("entry_id")
    targets = [coordinators[entry_id]] if entry_id in coordinators \
        else list(coordinators.values())
    results: dict[str, dict[str, str]] = {}
    for coordinator in targets:
        apps = msg.get("apps") or coordinator.engine.apps
        options = getattr(coordinator.config_entry, "options", None) or {}
        sources = parse_apk_sources(options.get(CONF_APK_SOURCES))
        results.update(await async_install_apps(
            hass, coordinator.transport, apps, sources or None))
    connection.send_result(msg["id"], {"results": results})


def async_register_websocket(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, websocket_packages)
    websocket_api.async_register_command(hass, websocket_refresh)
    websocket_api.async_register_command(hass, websocket_note)
    websocket_api.async_register_command(hass, websocket_follow)
    websocket_api.async_register_command(hass, websocket_hide)
    websocket_api.async_register_command(hass, websocket_organizer)
    websocket_api.async_register_command(hass, websocket_supplement)
    websocket_api.async_register_command(hass, websocket_install)
