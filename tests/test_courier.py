"""Courier supplement: carrier resolution, request signing, response parsing."""

from custom_components.guotrace_android.courier import (
    _form,
    _parse,
    carrier_for,
)
from custom_components.guotrace_android.models import Parcel


def _parcel(carrier="", tracking=""):
    return Parcel(parcel_id="p", source="cainiao", carrier=carrier,
                  tracking_number=tracking)


def test_carrier_from_name():
    assert carrier_for(_parcel(carrier="顺丰速运")) == "shunfeng"
    assert carrier_for(_parcel(carrier="中通快递")) == "zhongtong"
    assert carrier_for(_parcel(carrier="极兔速递")) == "jtexpress"


def test_carrier_from_prefix():
    assert carrier_for(_parcel(tracking="SF1234567890")) == "shunfeng"
    assert carrier_for(_parcel(tracking="YT9876543210987")) == "yuantong"
    assert carrier_for(_parcel(tracking="12345678")) == ""


def test_kuaidi100_form():
    url, fields = _form("kuaidi100", "cust", "key", "shunfeng", "SF123")
    assert url.endswith("poll/query.do")
    assert fields["customer"] == "cust"
    assert '"com":"shunfeng"' in fields["param"]
    assert len(fields["sign"]) == 32 and fields["sign"].isupper()


def test_kdniao_form():
    url, fields = _form("kdniao", "eb", "key", "shunfeng", "SF123")
    assert fields["RequestType"] == "1002"
    assert '"ShipperCode":"SF"' in fields["RequestData"]


def test_parse_kuaidi100():
    payload = {"status": "200", "com": "shunfeng", "nu": "SF123",
               "data": [{"context": "已揽收", "ftime": "2026/01/01 10:00:00"},
                        {"context": " 运输中 ", "time": "2026-01-02 08:00"}]}
    events = _parse("kuaidi100", payload, "shunfeng", "sf123")
    assert len(events) == 2
    assert events[0]["time"] == "2026-01-01 10:00:00"
    assert events[1]["text"] == "运输中"


def test_parse_mismatch():
    payload = {"status": "200", "com": "shunfeng", "nu": "SF999", "data": []}
    assert _parse("kuaidi100", payload, "shunfeng", "SF123") is None
    assert _parse("kuaidi100", {"status": "500"}, "shunfeng", "SF123") is None


async def test_sync_courier_from_options(tmp_path):
    from homeassistant.core import HomeAssistant
    from custom_components.guotrace_android.const import (
        CONF_COURIER_API_KEY,
        CONF_COURIER_CUSTOMER,
        CONF_COURIER_SERVICE,
    )
    from custom_components.guotrace_android.courier import async_sync_courier

    hass = HomeAssistant(str(tmp_path))
    courier = await async_sync_courier(hass, {
        CONF_COURIER_SERVICE: "kuaidi100",
        CONF_COURIER_CUSTOMER: "cust",
        CONF_COURIER_API_KEY: "key",
    })
    assert courier.service == "kuaidi100"
    assert courier.settings[CONF_COURIER_CUSTOMER] == "cust"
    off = await async_sync_courier(hass, {CONF_COURIER_SERVICE: "off"})
    assert off.service == "off"
    assert off.settings == {}
