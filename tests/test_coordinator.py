"""Coordinator wiring: options-driven interval, courier config, change events."""

from datetime import timedelta

from homeassistant.core import HomeAssistant

from custom_components.guotrace_android.const import (
    CONF_APPS,
    CONF_COURIER_API_KEY,
    CONF_COURIER_CUSTOMER,
    CONF_COURIER_SERVICE,
    CONF_HOST,
    CONF_POLL_INTERVAL,
    CONF_PORT,
    EVENT_PARCEL_CHANGED,
    EVENT_UPDATED,
)
from custom_components.guotrace_android.coordinator import GuoTraceAndroidCoordinator
from custom_components.guotrace_android.models import Parcel, ParcelSnapshot, ParcelStatus


class _Entry:
    entry_id = "e1"
    data = {CONF_HOST: "127.0.0.1", CONF_PORT: 5555, CONF_APPS: ["cainiao"]}

    def __init__(self, options=None):
        self.options = options or {}

    def async_on_unload(self, callback):
        return None


def _snapshot(status):
    return ParcelSnapshot(
        app="cainiao",
        parcels=[Parcel(parcel_id="sf1", source="cainiao",
                        tracking_number="SF1234567890",
                        canonical_status=status)],
        updated_at="2026-01-01T00:00:00+00:00",
    )


async def test_poll_interval_from_options(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    coordinator = GuoTraceAndroidCoordinator(
        hass, _Entry({CONF_POLL_INTERVAL: 30}))
    assert coordinator.update_interval == timedelta(minutes=30)
    await coordinator.async_shutdown()


async def test_change_events_fired_on_refresh_finished(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    coordinator = GuoTraceAndroidCoordinator(hass, _Entry())
    changes = []
    updates = []

    def on_change(event):
        changes.append(event.data)

    def on_update(event):
        updates.append(event.data)

    hass.bus.async_listen(EVENT_PARCEL_CHANGED, on_change)
    hass.bus.async_listen(EVENT_UPDATED, on_update)

    coordinator.data = _snapshot(ParcelStatus.IN_TRANSIT)
    coordinator._async_refresh_finished()  # baseline: no event
    await hass.async_block_till_done()
    assert changes == []
    assert updates == [{"state": "ok"}]

    coordinator.data = _snapshot(ParcelStatus.READY_FOR_PICKUP)
    coordinator._async_refresh_finished()
    await hass.async_block_till_done()
    assert changes == [{"id": "sf1", "status": "ready_for_pickup",
                        "change": "status"}]
    await coordinator.async_shutdown()


async def test_supplement_syncs_courier_options(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    coordinator = GuoTraceAndroidCoordinator(
        hass, _Entry({CONF_COURIER_SERVICE: "kuaidi100",
                      CONF_COURIER_CUSTOMER: "cust",
                      CONF_COURIER_API_KEY: "key"}))
    snapshot = _snapshot(ParcelStatus.DELIVERED)
    await coordinator._async_supplement(snapshot)
    assert hass.data["guotrace_android"]["courier"].service == "kuaidi100"
    await coordinator.async_shutdown()
