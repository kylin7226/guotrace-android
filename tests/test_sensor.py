"""Per-app sensor snapshots are isolated when several apps are enabled."""

from custom_components.guotrace_android.models import Parcel, ParcelSnapshot, ParcelStatus
from custom_components.guotrace_android.sensor import app_snapshot


def _snapshot():
    return ParcelSnapshot(
        app="cainiao,sf",
        parcels=[
            Parcel(parcel_id="a", source="cainiao", tracking_number="A1",
                   canonical_status=ParcelStatus.IN_TRANSIT, sources=["cainiao"]),
            Parcel(parcel_id="b", source="sf", tracking_number="B2",
                   canonical_status=ParcelStatus.READY_FOR_PICKUP,
                   pickup_code="8-1", sources=["sf"]),
            Parcel(parcel_id="c", source="sf", tracking_number="C3",
                   canonical_status=ParcelStatus.DELIVERED,
                   sources=["cainiao", "sf"]),
        ],
        updated_at="2026-01-01",
    )


def test_app_snapshot_filters_counts_and_parcels():
    snapshot = _snapshot()
    cainiao = app_snapshot(snapshot, "cainiao")
    assert [p.parcel_id for p in cainiao.parcels] == ["a", "c"]
    assert cainiao.counts["total"] == 2
    assert cainiao.counts["in_transit"] == 1
    sf = app_snapshot(snapshot, "sf")
    assert [p.parcel_id for p in sf.parcels] == ["b", "c"]
    assert sf.counts["total"] == 2
    assert sf.counts["ready_for_pickup"] == 1
    assert app_snapshot(None, "sf") is None
