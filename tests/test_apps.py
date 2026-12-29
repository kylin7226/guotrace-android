import pytest

from custom_components.guotrace_android.adb import FakeTransport
from custom_components.guotrace_android.apps import AppCollector, parse_rows
from custom_components.guotrace_android.models import ParcelStatus
from custom_components.guotrace_android.selectors import app_selectors


def test_parse_rows_cainiao(cainiao_xml):
    from custom_components.guotrace_android.uixml import parse_dump
    parcels = parse_rows(parse_dump(cainiao_xml), app_selectors("cainiao"))
    assert len(parcels) == 2
    by_id = {p.tracking_number: p for p in parcels}
    assert by_id["75123456789012"].carrier == "中通快递"
    assert by_id["75123456789012"].canonical_status == ParcelStatus.IN_TRANSIT
    locker = by_id["461234567890"]
    assert locker.canonical_status == ParcelStatus.READY_FOR_PICKUP
    assert locker.pickup_code == "8-3-2145"


def test_parse_rows_sf_locker(sf_xml):
    from custom_components.guotrace_android.uixml import parse_dump
    parcels = parse_rows(parse_dump(sf_xml), app_selectors("sf"))
    assert len(parcels) == 1
    parcel = parcels[0]
    assert parcel.carrier == "顺丰速运"
    assert parcel.pickup_code == "8-3-2145"
    assert parcel.canonical_status == ParcelStatus.READY_FOR_PICKUP


@pytest.mark.asyncio
async def test_collector_scrolls_and_dedupes(cainiao_xml):
    # Page 1 (dismiss), page 2 (tab), pages 3-4 (scroll) all carry the same rows.
    transport = FakeTransport([cainiao_xml] * 4)
    parcels = await AppCollector("cainiao").collect(transport)
    assert len(parcels) == 2
    assert parcels[0].source == "cainiao"
    assert any(cmd.startswith("am start") for cmd in transport.commands)
    assert any(cmd.startswith("input swipe") for cmd in transport.commands)


@pytest.mark.asyncio
async def test_login_page(login_xml):
    transport = FakeTransport([login_xml])
    assert await AppCollector("cainiao").is_login_page(transport) is True
