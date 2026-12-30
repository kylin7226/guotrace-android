"""Diagnostics payload: redacted settings, sync health, counts."""

import pytest
from homeassistant.core import HomeAssistant

from custom_components.guotrace_android import diagnostics
from custom_components.guotrace_android.const import (
    CONF_APPS,
    CONF_HOST,
    CONF_PORT,
    DATA_COORDINATORS,
    DOMAIN,
)
from custom_components.guotrace_android.models import Parcel, ParcelSnapshot, ParcelStatus


class _Entry:
    entry_id = "e1"
    version = 1
    data = {CONF_HOST: "core-redroid", CONF_PORT: 5555, CONF_APPS: ["cainiao"]}
    options = {"poll_interval": 15}


class _Coordinator:
    last_update_success = True
    last_exception = ConnectionError("reset")

    class engine:
        sync_log = [{"at": "2026-01-01", "outcome": "success", "total": 2,
                     "failed": []}]

    data = ParcelSnapshot(
        app="cainiao",
        parcels=[Parcel(parcel_id="a", source="cainiao", tracking_number="SF1",
                        canonical_status=ParcelStatus.IN_TRANSIT, pickup_code="3-2"),
                 Parcel(parcel_id="b", source="cainiao", tracking_number="YT2",
                        canonical_status=ParcelStatus.DELIVERED)],
        updated_at="2026-01-01",
    )


@pytest.fixture
async def hass(tmp_path):
    instance = HomeAssistant(str(tmp_path))
    instance.data.setdefault(DOMAIN, {})[DATA_COORDINATORS] = {"e1": _Coordinator()}
    return instance


async def test_diagnostics(hass):
    result = await diagnostics.async_get_config_entry_diagnostics(hass, _Entry())
    assert result["entry"]["host"] == "core-redroid"
    assert result["entry"]["apps"] == ["菜鸟"]
    assert result["entry"]["courier_service"] == "off"
    assert result["sync"]["success"] is True
    assert result["sync"]["error"] == "connection"
    assert result["snapshot"]["counts"]["total"] == 2
    assert result["snapshot"]["with_pickup_code"] == 1
    assert result["snapshot"]["with_timeline"] == 0


async def test_diagnostics_courier_falls_back_to_options(hass):
    class _EntryWithCourier(_Entry):
        options = {"poll_interval": 15, "courier_service": "kuaidi100"}

    result = await diagnostics.async_get_config_entry_diagnostics(
        hass, _EntryWithCourier())
    assert result["entry"]["courier_service"] == "kuaidi100"
