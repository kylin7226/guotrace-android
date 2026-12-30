from custom_components.guotrace_android.merge import merge_parcels
from custom_components.guotrace_android.models import Parcel, ParcelStatus


def test_merge_same_waybill_keeps_best():
    a = Parcel(parcel_id="sf1", source="cainiao", carrier="顺丰速运",
               tracking_number="SF1234567890",
               canonical_status=ParcelStatus.IN_TRANSIT, sources=["cainiao"])
    b = Parcel(parcel_id="sf1", source="sf", carrier="顺丰速运",
               tracking_number="SF1234567890",
               canonical_status=ParcelStatus.READY_FOR_PICKUP,
               pickup_code="8-3-2145", pickup_station="顺丰快递柜", sources=["sf"])
    merged = merge_parcels([[a], [b]])
    assert len(merged) == 1
    assert merged[0].canonical_status == ParcelStatus.READY_FOR_PICKUP
    assert merged[0].pickup_code == "8-3-2145"
    assert set(merged[0].sources) == {"cainiao", "sf"}


def test_merge_keeps_picked_up_over_stale_code():
    a = Parcel(parcel_id="x", source="cainiao", tracking_number="YT1",
               canonical_status=ParcelStatus.PICKED_UP)
    b = Parcel(parcel_id="x", source="pdd", tracking_number="YT1",
               canonical_status=ParcelStatus.READY_FOR_PICKUP, pickup_code="1-1")
    merged = merge_parcels([[a], [b]])
    assert merged[0].canonical_status == ParcelStatus.PICKED_UP


def test_merge_distinct_waybills():
    a = Parcel(parcel_id="a", source="cainiao", tracking_number="A1")
    b = Parcel(parcel_id="b", source="jd", tracking_number="B2")
    assert len(merge_parcels([[a], [b]])) == 2


def test_merge_preserves_missing_fields_on_replace():
    a = Parcel(parcel_id="sf1", source="cainiao", tracking_number="SF1234567890",
               title="耳机", carrier="顺丰速运", eta="预计明天送达",
               canonical_status=ParcelStatus.READY_FOR_PICKUP,
               pickup_code="8-3-2145", sources=["cainiao"])
    b = Parcel(parcel_id="sf1", source="sf", tracking_number="SF1234567890",
               canonical_status=ParcelStatus.DELIVERED, sources=["sf"])
    merged = merge_parcels([[a], [b]])
    assert len(merged) == 1
    assert merged[0].canonical_status == ParcelStatus.DELIVERED
    assert merged[0].title == "耳机"
    assert merged[0].eta == "预计明天送达"
    assert merged[0].pickup_code == "8-3-2145"
    assert merged[0].sources == ["cainiao", "sf"]
