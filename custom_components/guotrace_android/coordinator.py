"""Home Assistant coordinator wrapping the HA-free SyncEngine."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .adb import AdbShellTransport
from .changes import ParcelChanges
from .const import (
    CONF_APPS,
    CONF_HOST,
    CONF_PORT,
    DEFAULT_APPS,
    DEFAULT_PORT,
    EVENT_PARCEL_CHANGED,
    EVENT_UPDATED,
    UPDATE_INTERVAL,
)
from .courier import async_get_courier
from .engine import SyncEngine
from .models import ParcelSnapshot, ParcelStatus, TrackingEvent
from .organizer import projected

_ACTIVE = (ParcelStatus.IN_TRANSIT, ParcelStatus.OUT_FOR_DELIVERY,
           ParcelStatus.READY_FOR_PICKUP, ParcelStatus.EXCEPTION,
           ParcelStatus.PENDING_SHIPMENT)


class GuoTraceAndroidCoordinator(DataUpdateCoordinator[ParcelSnapshot]):
    """Poll the redroid device and publish merged parcel snapshots."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            logger=logging.getLogger(__name__),
            name="裹迹 Android",
            update_interval=UPDATE_INTERVAL,
            always_update=True,
            config_entry=entry,
        )
        self.transport = AdbShellTransport(
            entry.data.get(CONF_HOST, "core-redroid"),
            int(entry.data.get(CONF_PORT, DEFAULT_PORT)),
        )
        self.engine = SyncEngine(
            self.transport, list(entry.data.get(CONF_APPS, DEFAULT_APPS))
        )
        self.changes = ParcelChanges()
        self._previous: ParcelSnapshot | None = None

    async def _async_update_data(self) -> ParcelSnapshot:
        try:
            snapshot = await self.engine.sync()
        except OSError as err:
            if self._previous is not None:
                return ParcelSnapshot(
                    app=self._previous.app, parcels=self._previous.parcels,
                    updated_at=self._previous.updated_at, state="stale",
                    message="redroid 连接失败，保留上次结果",
                )
            raise UpdateFailed("redroid 连接失败") from err
        await self._async_supplement(snapshot)
        self._previous = snapshot
        return snapshot

    async def _async_supplement(self, snapshot: ParcelSnapshot) -> None:
        """Fill sparse timelines from the courier API, one lookup per pass."""
        courier = await async_get_courier(self.hass)
        if courier.service == "off":
            return
        for parcel in snapshot.parcels:
            if parcel.canonical_status not in _ACTIVE:
                continue
            if len(parcel.timeline) >= 2:
                continue
            events = await courier.async_supplement(parcel)
            if events:
                parcel.timeline = [
                    TrackingEvent(time=e.get("time", ""), text=e.get("text", ""))
                    for e in events
                ]
                break

    async def _async_refresh_done(self, event) -> None:
        await super()._async_refresh_done(event)
        if self.last_update_success and self.data is not None:
            self.hass.bus.async_fire(EVENT_UPDATED, {"state": self.data.state})

    async def async_refresh_now(self) -> None:
        await self.async_refresh()
        if self.data is not None:
            for change in self.changes.compare(self.data):
                self.hass.bus.async_fire(EVENT_PARCEL_CHANGED, change)

    @property
    def login_state(self) -> dict[str, str]:
        return self.engine.login_state

    async def _async_shutdown(self, event=None) -> None:
        await self.transport.close()
        await super()._async_shutdown(event)
