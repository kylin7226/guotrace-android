"""ETA, courier contact and received-at fields."""

from custom_components.guotrace_android.apps import _courier_parts, parse_rows
from custom_components.guotrace_android.models import Parcel, ParcelStatus
from custom_components.guotrace_android.selectors import app_selectors


def test_courier_parts():
    assert _courier_parts("快递员 张三 13812345678") == ("张三", "13812345678")
    assert _courier_parts("快递员：13900001111") == ("", "13900001111")
    assert _courier_parts("") == ("", "")


def test_received_at_from_status():
    parcel = Parcel(parcel_id="sf1", source="sf", tracking_number="SF1",
                    canonical_status=ParcelStatus.DELIVERED,
                    latest_time="2026-01-05 12:00")
    assert parcel.received_at == "2026-01-05 12:00"
    transit = Parcel(parcel_id="sf2", source="sf", tracking_number="SF2",
                     canonical_status=ParcelStatus.IN_TRANSIT,
                     latest_time="2026-01-05 12:00")
    assert transit.received_at == ""


def test_parse_rows_reads_eta_and_courier(cainiao_xml):
    parcels = parse_rows(_nodes(cainiao_xml), app_selectors("cainiao"))
    assert parcels  # fixture rows still parse
    assert all(p.eta == "" for p in parcels)  # fixture has no 预计 nodes


ROW_XML = """<hierarchy>
  <node bounds="[0,0][1080,400]">
    <node resource-id="com.x:id/tv_waybill" text="SF1234567890" bounds="[0,0][400,60]"/>
    <node resource-id="com.x:id/tv_company" text="顺丰速运" bounds="[0,60][400,120]"/>
    <node resource-id="com.x:id/tv_status" text="运输中" bounds="[0,120][400,180]"/>
    <node text="预计明天送达" bounds="[0,180][400,240]"/>
    <node text="快递员 王五 13900001111" bounds="[0,240][400,300]"/>
    <node resource-id="com.x:id/tv_time" text="10:20" bounds="[0,300][400,360]"/>
  </node>
</hierarchy>"""


def test_parse_rows_extracts_eta_and_courier():
    parcels = parse_rows(_nodes(ROW_XML), app_selectors("sf"))
    assert len(parcels) == 1
    parcel = parcels[0]
    assert parcel.eta == "预计明天送达"
    assert parcel.courier_name == "王五"
    assert parcel.courier_phone == "13900001111"


def _nodes(xml):
    from custom_components.guotrace_android import uixml
    return uixml.parse_dump(xml)
