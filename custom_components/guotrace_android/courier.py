"""Optional courier-API supplement for parcels with a sparse timeline.

The App list page usually shows only the latest tracking event; a signed
kuaidi100 / kdniao query keyed by the waybill fills in the full trace.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
from time import monotonic

from aiohttp import ClientSession, ClientTimeout, DummyCookieJar
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import (
    CONF_COURIER_API_KEY,
    CONF_COURIER_CUSTOMER,
    CONF_COURIER_SERVICE,
    COURIER_SERVICES,
    DATA_COURIER,
    DOMAIN,
)
from .models import Parcel

CARRIERS = {
    "zhongtong": ("中通快递", "ZTO"),
    "yuantong": ("圆通速递", "YTO"),
    "shentong": ("申通快递", "STO"),
    "yunda": ("韵达快递", "YD"),
    "shunfeng": ("顺丰速运", "SF"),
    "jtexpress": ("极兔速递", "JTSD"),
    "jd": ("京东物流", "JD"),
    "debangwuliu": ("德邦快递", "DBL"),
    "youzhengguonei": ("邮政快递包裹", "YZPY"),
    "ems": ("EMS", "EMS"),
    "danniao": ("丹鸟物流", "DNWL"),
}
K100 = "https://poll.kuaidi100.com/poll/query.do"
BIRD = "https://api.kdniao.com/Ebusiness/EbusinessOrderHandle.aspx"

_PREFIX = re.compile(r"^(SF|JT|JD|YT|ZTO|STO)\d{8,}$")
_PREFIX_MAP = {
    "SF": "shunfeng", "JT": "jtexpress", "JD": "jd",
    "YT": "yuantong", "ZTO": "zhongtong", "STO": "shentong",
}


def carrier_for(parcel: Parcel) -> str:
    """Resolve a carrier code from the UI carrier text, else the waybill prefix."""
    carrier = (parcel.carrier or "").strip()
    for code, (name, bird) in CARRIERS.items():
        if carrier and (carrier.upper() in (code, bird)
                        or name[:2] in carrier or carrier in name):
            return code
    prefix = _PREFIX.match((parcel.tracking_number or "").upper())
    return _PREFIX_MAP[prefix[1]] if prefix else ""


def _form(service, account, key, carrier, number):
    def encode(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    def digest(text):
        return hashlib.md5(text.encode("utf-8"), usedforsecurity=False).hexdigest()

    if service == "kuaidi100":
        param = encode({"com": carrier, "num": number})
        return K100, {
            "customer": account,
            "param": param,
            "sign": digest(param + key + account).upper(),
        }
    param = encode({"ShipperCode": CARRIERS[carrier][1], "LogisticCode": number})
    signature = base64.b64encode(digest(param + key).encode("ascii")).decode("ascii")
    return BIRD, {
        "RequestType": "8001" if service == "kdniao_8001" else "1002",
        "EBusinessID": account,
        "RequestData": param,
        "DataSign": signature,
        "DataType": "2",
    }


def _parse(service, payload, carrier, number):
    if not isinstance(payload, dict):
        return None
    if service == "kuaidi100":
        if str(payload.get("status")) != "200" or payload.get("com", carrier) != carrier:
            return None
        waybill, rows = payload.get("nu"), payload.get("data", [])
    else:
        if payload.get("Success") is not True:
            return None
        waybill, rows = payload.get("LogisticCode"), payload.get("Traces", [])
    if str(waybill or "").upper() != number.upper() or not isinstance(rows, list):
        return None
    events = []
    for row in rows[:150]:
        if not isinstance(row, dict):
            continue
        if service == "kuaidi100":
            text, stamp = row.get("context"), row.get("ftime") or row.get("time")
        else:
            text, stamp = row.get("AcceptStation"), row.get("AcceptTime")
        if isinstance(text, str) and text.strip():
            events.append({"time": str(stamp or "")[:40].replace("/", "-"),
                           "text": text.strip()[:1000]})
    return events


async def query(service, account, key, carrier, number):
    url, fields = _form(service, account, key, carrier, number)
    async with ClientSession(
        cookie_jar=DummyCookieJar(), timeout=ClientTimeout(total=10)
    ) as session:
        async with session.post(url, data=fields, allow_redirects=False) as response:
            if response.status != 200:
                return None
            raw = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                raw.extend(chunk)
                if len(raw) > 1024 * 1024:
                    return None
    return _parse(service, json.loads(raw.decode("utf-8-sig")), carrier, number)


class CourierSupplement:
    """One disabled-by-default provider, shared request budget, per-waybill cache."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = Store(hass, 1, f"{DOMAIN}.courier", private=True)
        self.settings: dict = {}
        self.cache: dict[str, tuple[float, list[dict]]] = {}
        self.lock = asyncio.Lock()
        self.next_request = 0.0

    @property
    def service(self) -> str:
        value = self.settings.get(CONF_COURIER_SERVICE)
        return value if value in COURIER_SERVICES else "off"

    async def async_load(self) -> None:
        self.settings = await self._store.async_load() or {}

    async def async_configure(self, data: dict) -> bool:
        service = data.get(CONF_COURIER_SERVICE, "off")
        saved: dict = {}
        if service != "off":
            if service not in COURIER_SERVICES:
                return False
            previous = self.settings if self.service == service else {}
            account = (data.get(CONF_COURIER_CUSTOMER) or "").strip() \
                or previous.get(CONF_COURIER_CUSTOMER, "")
            key = (data.get(CONF_COURIER_API_KEY) or "").strip() \
                or previous.get(CONF_COURIER_API_KEY, "")
            if not account or not key or len(account) > 128 or len(key) > 256:
                return False
            saved = {CONF_COURIER_SERVICE: service,
                     CONF_COURIER_CUSTOMER: account, CONF_COURIER_API_KEY: key}
        await self._store.async_save(saved)
        self.settings = saved
        self.cache.clear()
        return True

    def cached(self, parcel: Parcel):
        cached = self.cache.get(parcel.parcel_id)
        if cached and cached[0] > monotonic():
            return cached[1]
        self.cache.pop(parcel.parcel_id, None)
        return None

    async def async_supplement(self, parcel: Parcel) -> list[dict]:
        """Fetch the full trace for one parcel; empty list when unavailable."""
        if self.service == "off":
            return []
        number = (parcel.tracking_number or "").upper()
        if not re.fullmatch(r"(?=[A-Z0-9-]*[0-9])[A-Z0-9-]{8,40}", number):
            return []
        carrier = carrier_for(parcel)
        if carrier not in CARRIERS:
            return []
        if cached := self.cached(parcel):
            return cached
        async with self.lock:
            if cached := self.cached(parcel):
                return cached
            if self.next_request > monotonic():
                return []
            self.next_request = monotonic() + 2
            try:
                events = await query(self.service,
                                     self.settings[CONF_COURIER_CUSTOMER],
                                     self.settings[CONF_COURIER_API_KEY],
                                     carrier, number)
            except Exception:
                events = None
            if not events:
                self.next_request = monotonic() + 60
                return []
            ttl = 86400 if parcel.canonical_status.value in (
                "delivered", "picked_up", "returned", "cancelled") else 3600
            if len(self.cache) >= 512:
                self.cache.pop(next(iter(self.cache)))
            self.cache[parcel.parcel_id] = (monotonic() + ttl, events)
            return events


async def async_get_courier(hass: HomeAssistant) -> CourierSupplement:
    domain = hass.data.setdefault(DOMAIN, {})
    courier = domain.get(DATA_COURIER)
    if courier is None:
        courier = domain[DATA_COURIER] = CourierSupplement(hass)
        await courier.async_load()
    return courier


async def async_sync_courier(hass: HomeAssistant, options: dict) -> CourierSupplement:
    """Apply integration options to the shared courier provider when changed."""
    courier = await async_get_courier(hass)
    service = options.get(CONF_COURIER_SERVICE, "off")
    if service not in COURIER_SERVICES:
        service = "off"
    target = {
        CONF_COURIER_SERVICE: service,
        CONF_COURIER_CUSTOMER: (options.get(CONF_COURIER_CUSTOMER) or "").strip(),
        CONF_COURIER_API_KEY: (options.get(CONF_COURIER_API_KEY) or "").strip(),
    }
    if service == "off":
        if courier.settings:
            await courier.async_configure({CONF_COURIER_SERVICE: "off"})
        return courier
    if courier.settings != target:
        await courier.async_configure(target)
    return courier
