from custom_components.guotrace_android.models import (
    Parcel, ParcelStatus, count_statuses, mask_tracking_number,
    normalize_status, pickup_code_from_text,
)


def test_normalize_locker_code():
    assert normalize_status("", "已放入顺丰快递柜，取件码 8-3-2145") == ParcelStatus.READY_FOR_PICKUP


def test_normalize_sign_beats_stale_code():
    # A signed event wins over a leftover pickup code (the old Android bug).
    assert normalize_status("已签收", "", "8-3-2145") == ParcelStatus.DELIVERED


def test_normalize_transit_and_pending():
    assert normalize_status("运输中") == ParcelStatus.IN_TRANSIT
    assert normalize_status("待发货") == ParcelStatus.PENDING_SHIPMENT
    assert normalize_status("派送中") == ParcelStatus.OUT_FOR_DELIVERY


def test_normalize_terminal():
    assert normalize_status("退回") == ParcelStatus.RETURNED
    assert normalize_status("已取消") == ParcelStatus.CANCELLED
    assert normalize_status("异常") == ParcelStatus.EXCEPTION
    assert normalize_status("已取件") == ParcelStatus.PICKED_UP


def test_normalize_courier_pickup_is_transit():
    assert normalize_status("", "快递员已取件") == ParcelStatus.IN_TRANSIT


def test_pickup_code_extraction():
    assert pickup_code_from_text("已入柜，取件码：8-3-2145") == "8-3-2145"
    assert pickup_code_from_text("无码") == ""


def test_mask_tracking():
    assert mask_tracking_number("SF1234567890") == "SF1****890"


def test_count_statuses():
    parcels = [
        Parcel(parcel_id="a", source="cainiao", tracking_number="A1", raw_status="运输中"),
        Parcel(parcel_id="b", source="cainiao", tracking_number="B2", raw_status="已签收"),
    ]
    counts = count_statuses(parcels)
    assert counts["total"] == 2
    assert counts["in_transit"] == 1
    assert counts["delivered"] == 1
