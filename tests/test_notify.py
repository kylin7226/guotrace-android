from custom_components.guotrace_android.models import Parcel, ParcelStatus
from custom_components.guotrace_android.notify import (
    apply_notifications, parse_notifications,
)


def test_parse_notifications(notify_text):
    rows = parse_notifications(notify_text)
    assert len(rows) == 2
    sf = next(row for row in rows if row["app"] == "sf")
    assert sf["code"] == "8-3-2145"
    assert sf["tracking"] == "SF1234567890"


def test_apply_by_tracking():
    parcels = [Parcel(parcel_id="sf1", source="sf", tracking_number="SF1234567890",
                      canonical_status=ParcelStatus.IN_TRANSIT)]
    rows = [{"app": "sf", "code": "8-3-2145", "tracking": "SF1234567890", "text": ""}]
    updated = apply_notifications(parcels, rows)
    assert updated[0].pickup_code == "8-3-2145"
    assert updated[0].canonical_status == ParcelStatus.READY_FOR_PICKUP


def test_apply_without_tracking_falls_back_to_source():
    parcels = [Parcel(parcel_id="sf1", source="sf", tracking_number="SF9",
                      canonical_status=ParcelStatus.OUT_FOR_DELIVERY)]
    rows = [{"app": "sf", "code": "1-2-3", "tracking": "", "text": ""}]
    updated = apply_notifications(parcels, rows)
    assert updated[0].pickup_code == "1-2-3"
