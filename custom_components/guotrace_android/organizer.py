"""Per-parcel aliases and reversible collected (已取) marks, persisted."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .models import Parcel, ParcelStatus

DATA_ORGANIZER = "organizer"
ALIAS_LIMIT = 30
WINDOW = timedelta(days=90)


def _current(stamp: str, now: datetime) -> bool:
    try:
        return datetime.fromisoformat(stamp) > now - WINDOW
    except (TypeError, ValueError):
        return False


def projected(snapshot, organizer):
    """Apply aliases and collected marks without mutating the snapshot."""
    if snapshot is None:
        return snapshot
    aliases = organizer.aliases if organizer else {}
    collected = organizer.collected if organizer else {}
    now = datetime.now(timezone.utc)
    parcels = []
    for parcel in snapshot.parcels:
        alias = aliases.get(parcel.parcel_id, "")
        if parcel.canonical_status == ParcelStatus.READY_FOR_PICKUP and (
                stamp := collected.get(parcel.parcel_id)) and _current(stamp, now):
            parcel = replace(parcel, canonical_status=ParcelStatus.PICKED_UP,
                             pickup_code="")
        if alias:
            parcel = replace(parcel, title=alias)
        parcels.append(parcel)
    return replace(snapshot, parcels=parcels)


class Organizer:
    """Aliases and collected marks keyed by parcel_id."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store(hass, 1, f"{DOMAIN}.organizer", private=True)
        self._lock = asyncio.Lock()
        self.aliases: dict[str, str] = {}
        self.collected: dict[str, str] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.aliases = dict(data.get("aliases", {}))
        self.collected = {k: v for k, v in data.get("collected", {}).items()
                          if _current(v, datetime.now(timezone.utc))}

    async def _save(self) -> None:
        await self._store.async_save({"aliases": self.aliases,
                                      "collected": self.collected})

    async def async_set_alias(self, parcel_id: str, label: str) -> None:
        text = str(label or "").strip()[:ALIAS_LIMIT]
        async with self._lock:
            if text:
                self.aliases[parcel_id] = text
            else:
                self.aliases.pop(parcel_id, None)
            await self._save()

    async def async_set_collected(self, parcel_id: str, undo: bool) -> None:
        async with self._lock:
            if undo:
                self.collected.pop(parcel_id, None)
            else:
                self.collected[parcel_id] = datetime.now(timezone.utc).isoformat()
            await self._save()


async def async_get_organizer(hass: HomeAssistant) -> Organizer:
    domain = hass.data.setdefault(DOMAIN, {})
    organizer = domain.get(DATA_ORGANIZER)
    if organizer is None:
        organizer = domain[DATA_ORGANIZER] = Organizer(hass)
        await organizer.async_load()
    return organizer
