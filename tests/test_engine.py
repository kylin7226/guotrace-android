import pytest

from custom_components.guotrace_android.adb import FakeTransport
from custom_components.guotrace_android.engine import SyncEngine
from custom_components.guotrace_android.models import ParcelStatus


@pytest.mark.asyncio
async def test_sync_single_app(cainiao_xml):
    # 4 pages for the scroll loop + 1 for the login check.
    transport = FakeTransport([cainiao_xml] * 5)
    engine = SyncEngine(transport, ["cainiao"])
    snapshot = await engine.sync()
    assert snapshot.state == "success"
    counts = snapshot.counts
    assert counts["total"] == 2
    assert counts["ready_for_pickup"] == 1
    assert counts["in_transit"] == 1
    assert engine.login_state["cainiao"] == "logged_in"
    assert engine.sync_log[0]["outcome"] == "success"


@pytest.mark.asyncio
async def test_sync_login_expired(login_xml):
    transport = FakeTransport([login_xml] * 5)
    engine = SyncEngine(transport, ["cainiao"])
    snapshot = await engine.sync()
    assert engine.login_state["cainiao"] == "expired"


@pytest.mark.asyncio
async def test_sync_two_apps_and_notify(cainiao_xml, pdd_xml, notify_text):
    # cainiao consumes 5 pages, pdd consumes 5, then notifications.
    transport = FakeTransport([cainiao_xml] * 5 + [pdd_xml] * 5,
                              notifications=notify_text)
    engine = SyncEngine(transport, ["cainiao", "pdd"])
    snapshot = await engine.sync()
    assert snapshot.state == "success"
    # cainiao 2 parcels + pdd 1 parcel, no overlap.
    assert snapshot.counts["total"] == 3
    by_id = {p.tracking_number: p for p in snapshot.parcels}
    # Notification adds a fresh locker code to the pdd parcel.
    assert by_id["YT9876543210987"].pickup_code == "3-2-1188"
    assert by_id["YT9876543210987"].canonical_status == ParcelStatus.READY_FOR_PICKUP
