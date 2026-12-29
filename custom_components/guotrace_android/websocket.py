"""WebSocket API for the dashboard card."""

from __future__ import annotations

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .const import (
    DATA_COORDINATORS,
    DOMAIN,
    WS_TYPE_ORGANIZER,
    WS_TYPE_PACKAGES,
    WS_TYPE_SUPPLEMENT,
)
from .courier import async_get_courier
from .installer import async_install_apps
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
    state = hass.data.get(DOMAIN, {}).get("state")
    organizer = hass.data.get(DOMAIN, {}).get("organizer")
    summary_only = bool(msg.get("summary_only"))
    accounts = []
    for entry_id, coordinator in coordinators.items():
        snapshot = projected(coordinator.data, organizer)
        if snapshot is None:
            continue
        items = []
        for parcel in snapshot.parcels:
            row = parcel.as_dict(include_sensitive=not summary_only)
            if state is not None:
                row["followed"] = state.follows.get(parcel.parcel_id, False)
                row["hidden"] = state.hidden.get(parcel.parcel_id, False)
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
async def websocket_supplement(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    courier = await async_get_courier(hass)
    coordinators = hass.data.get(DOMAIN, {}).get(DATA_COORDINATORS, {})
    parcel_id = msg["parcel_id"]
    parcel = next((p for coord in coordinators.values() if coord.data
                   for p in coord.data.parcels if p.parcel_id == parcel_id), None)
    if parcel is None:
        connection.send_result(msg["id"], {"state": "missing"})
        return
    events = await courier.async_supplement(parcel)
    if events:
        parcel.timeline = [
            {"time": e.get("time", ""), "text": e.get("text", "")}
            for e in events
        ]
        for coord in coordinators.values():
            if coord.data is not None:
                coord.async_set_updated_data(coord.data)
                break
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
        results.update(await async_install_apps(
            hass, coordinator.transport, apps))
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
