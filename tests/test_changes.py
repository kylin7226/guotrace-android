"""Change detection between consecutive snapshots."""

from custom_components.guotrace_android.changes import ParcelChanges
from custom_components.guotrace_android.models import (
    Parcel,
    ParcelSnapshot,
    ParcelStatus,
    TrackingEvent,
)


def _snapshot(parcels):
    return ParcelSnapshot(app="cainiao", parcels=parcels, updated_at="2026-01-01")


def _parcel(tracking, status, code="", timeline=()):
    return Parcel(parcel_id=tracking.lower(), source="cainiao",
                  tracking_number=tracking, canonical_status=ParcelStatus(status),
                  pickup_code=code,
                  timeline=[TrackingEvent(text=t) for t in timeline])


def test_new_then_status_then_progress():
    changes = ParcelChanges()
    first = _snapshot([_parcel("SF1", "in_transit")])
    assert changes.compare(first) == []  # baseline pass
    second = _snapshot([_parcel("SF1", "ready_for_pickup", code="3-2-1")])
    assert changes.compare(second) == [
        {"id": "sf1", "status": "ready_for_pickup", "change": "status"}]
    third = _snapshot([_parcel("SF1", "ready_for_pickup", code="3-2-1",
                               timeline=["入柜"])]);
    assert changes.compare(third)[0]["change"] == "progress"


def test_new_parcel_reported():
    changes = ParcelChanges()
    changes.compare(_snapshot([]))
    out = changes.compare(_snapshot([_parcel("YT2", "in_transit")]))
    assert out == [{"id": "yt2", "status": "in_transit", "change": "new"}]


def test_stale_snapshot_ignored():
    changes = ParcelChanges()
    changes.compare(_snapshot([]))
    stale = ParcelSnapshot(app="cainiao", parcels=[], updated_at="x", state="stale")
    assert changes.compare(stale) == []
