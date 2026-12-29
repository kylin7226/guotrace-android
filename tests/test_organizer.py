"""Aliases and collected marks, persisted through Store."""

from datetime import datetime, timezone

import pytest
from homeassistant.core import HomeAssistant

from custom_components.guotrace_android.models import Parcel, ParcelSnapshot, ParcelStatus
from custom_components.guotrace_android.organizer import Organizer, projected


@pytest.fixture
async def hass(tmp_path):
    return HomeAssistant(str(tmp_path))


def _snapshot():
    parcel = Parcel(parcel_id="sf1", source="sf", tracking_number="SF1",
                    canonical_status=ParcelStatus.READY_FOR_PICKUP, pickup_code="3-2-1",
                    title="顺丰包裹")
    return ParcelSnapshot(app="sf", parcels=[parcel], updated_at="2026-01-01")


async def test_alias_roundtrip(hass):
    organizer = Organizer(hass)
    await organizer.async_load()
    await organizer.async_set_alias("sf1", "给爸妈买的")
    reloaded = Organizer(hass)
    await reloaded.async_load()
    assert reloaded.aliases["sf1"] == "给爸妈买的"
    await reloaded.async_set_alias("sf1", "")
    assert "sf1" not in reloaded.aliases


async def test_collected_toggle(hass):
    organizer = Organizer(hass)
    await organizer.async_load()
    await organizer.async_set_collected("sf1", undo=False)
    assert organizer.collected.get("sf1")
    await organizer.async_set_collected("sf1", undo=True)
    assert not organizer.collected.get("sf1")


async def test_projection(hass):
    organizer = Organizer(hass)
    organizer.aliases["sf1"] = "年货"
    organizer.collected["sf1"] = datetime.now(timezone.utc).isoformat()
    out = projected(_snapshot(), organizer)
    parcel = out.parcels[0]
    assert parcel.title == "年货"
    assert parcel.canonical_status.value == "picked_up"
    assert parcel.pickup_code == ""


async def test_projection_stale_mark_ignored(hass):
    organizer = Organizer(hass)
    organizer.collected["sf1"] = "2020-01-01T00:00:00+00:00"
    parcel = projected(_snapshot(), organizer).parcels[0]
    assert parcel.canonical_status.value == "ready_for_pickup"
