"""WebSocket API: lazy state/organizer loading and per-parcel fields."""

import inspect

from homeassistant.core import HomeAssistant

from custom_components.guotrace_android import websocket
from custom_components.guotrace_android.const import (
    CONF_APPS,
    CONF_HOST,
    CONF_PORT,
    DATA_COORDINATORS,
    DOMAIN,
)
from custom_components.guotrace_android.models import Parcel, ParcelSnapshot, ParcelStatus
from custom_components.guotrace_android.organizer import async_get_organizer
from custom_components.guotrace_android.store import async_get_state


class _Coordinator:
    data = ParcelSnapshot(
        app="cainiao",
        parcels=[Parcel(parcel_id="sf1", source="cainiao",
                        tracking_number="SF1234567890",
                        canonical_status=ParcelStatus.READY_FOR_PICKUP,
                        pickup_code="8-3-2145")],
        updated_at="2026-01-01T00:00:00+00:00",
    )
    login_state = {"cainiao": "logged_in"}

    class engine:
        apps = ["cainiao"]

    class config_entry:
        options = {}

    def async_set_updated_data(self, data):
        self.data = data


class _Connection:
    def __init__(self):
        self.result = None

    def send_result(self, msg_id, result):
        self.result = result


async def test_packages_loads_state_and_organizer_lazily(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    hass.data.setdefault(DOMAIN, {})[DATA_COORDINATORS] = {"e1": _Coordinator()}
    state = await async_get_state(hass)
    await state.async_set_note("sf1", "放门口")
    await state.async_set_follow("sf1", True)
    organizer = await async_get_organizer(hass)
    await organizer.async_set_alias("sf1", "给爸妈")
    await organizer.async_set_collected("sf1", False)
    # Simulate a fresh process: only the persisted stores remain.
    hass.data[DOMAIN].pop("state")
    hass.data[DOMAIN].pop("organizer")

    conn = _Connection()
    await websocket.websocket_packages.__wrapped__(
        hass, conn, {"id": 1})
    item = conn.result["accounts"][0]["items"][0]
    assert item["note"] == "放门口"
    assert item["followed"] is True
    assert item["hidden"] is False
    assert item["alias"] == "给爸妈"
    assert item["title"] == "给爸妈"
    assert item["collected"] is True
    assert item["canonical_status"] == "picked_up"


def test_async_handlers_use_async_response():
    for handler in (websocket.websocket_packages, websocket.websocket_note,
                    websocket.websocket_follow, websocket.websocket_hide,
                    websocket.websocket_organizer, websocket.websocket_supplement,
                    websocket.websocket_install):
        assert not inspect.iscoroutinefunction(handler)
        assert hasattr(handler, "__wrapped__")
