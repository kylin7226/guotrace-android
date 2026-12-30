"""Per-app count sensors."""

from __future__ import annotations

from dataclasses import replace

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import APPS, DOMAIN
from .coordinator import GuoTraceAndroidCoordinator
from .models import ParcelSnapshot

GROUPS: tuple[tuple[str, str, str], ...] = (
    ("total", "全部包裹", "mdi:package-variant"),
    ("ready_for_pickup", "待取件", "mdi:package-variant-closed-check"),
    ("in_transit", "运输中", "mdi:truck-delivery-outline"),
    ("out_for_delivery", "派送中", "mdi:truck-check-outline"),
    ("delivered", "已完成", "mdi:package-check"),
    ("exception", "异常", "mdi:package-variant-closed-remove"),
    ("last_update", "最近更新", "mdi:update"),
)


def app_snapshot(snapshot: ParcelSnapshot | None, app: str) -> ParcelSnapshot | None:
    """Restrict a merged snapshot to parcels that appeared in this app."""
    if snapshot is None:
        return None
    parcels = [p for p in snapshot.parcels
               if app in (p.sources or [p.source])]
    return replace(snapshot, parcels=parcels)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data if hasattr(entry, "runtime_data") else \
        hass.data[DOMAIN]["coordinators"][entry.entry_id]
    apps = list(entry.data.get("apps", list(APPS)))
    async_add_entities(
        [AppInfoSensor(coordinator, entry, app) for app in apps]
        + [AppCountSensor(coordinator, entry, app, key, name, icon)
           for app in apps
           for key, name, icon in GROUPS]
    )


class AppInfoSensor(CoordinatorEntity[GuoTraceAndroidCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_icon = "mdi:android"

    def __init__(self, coordinator, entry: ConfigEntry, app: str) -> None:
        super().__init__(coordinator)
        self.app = app
        self._attr_name = f"{APPS.get(app, {}).get('name', app)} 应用信息"
        self._attr_unique_id = f"{entry.entry_id}_{app}_app_info"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{app}")},
            name=APPS.get(app, {}).get("name", app),
            manufacturer="GuoTrace Android",
            model="redroid ADB",
        )

    @property
    def native_value(self):
        info = (self.coordinator.data.app_infos or {}).get(self.app) \
            if self.coordinator.data else None
        if not info:
            return None
        return info.get("state") or "background"

    @property
    def extra_state_attributes(self):
        return (self.coordinator.data.app_infos or {}).get(self.app, {}) \
            if self.coordinator.data else {}


class AppCountSensor(CoordinatorEntity[GuoTraceAndroidCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = "件"
    _unrecorded_attributes = frozenset({"parcels"})

    def __init__(self, coordinator, entry: ConfigEntry, app: str,
                 group: str, name: str, icon: str) -> None:
        super().__init__(coordinator)
        self.app = app
        self.group = group
        self._attr_name = f"{APPS.get(app, {}).get('name', app)} {name}"
        self._attr_icon = icon
        self._attr_unique_id = f"{entry.entry_id}_{app}_{group}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{app}")},
            name=APPS.get(app, {}).get("name", app),
            manufacturer="GuoTrace Android",
            model="redroid ADB",
        )

    @property
    def snapshot(self) -> ParcelSnapshot | None:
        return app_snapshot(self.coordinator.data, self.app)

    @property
    def native_value(self):
        snapshot = self.snapshot
        if snapshot is None:
            return None
        if self.group == "last_update":
            return snapshot.updated_at
        return snapshot.counts.get(self.group, 0)

    @property
    def extra_state_attributes(self):
        snapshot = self.snapshot
        if snapshot is None:
            return {}
        attrs = {"state": snapshot.state, "message": snapshot.message}
        if self.group == "total":
            attrs["parcels"] = [p.as_dict(include_sensitive=True)
                                 for p in snapshot.parcels]
        return attrs
