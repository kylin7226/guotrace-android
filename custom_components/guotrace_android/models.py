"""Provider-agnostic parcel model, ported from GuoTrace.

Keeps the 10-state normalization and pickup-code handling that the
original integration proved out against Chinese parcel platforms.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Iterable


class ParcelStatus(StrEnum):
    PENDING_SHIPMENT = "pending_shipment"
    IN_TRANSIT = "in_transit"
    OUT_FOR_DELIVERY = "out_for_delivery"
    READY_FOR_PICKUP = "ready_for_pickup"
    DELIVERED = "delivered"
    PICKED_UP = "picked_up"
    RETURNED = "returned"
    CANCELLED = "cancelled"
    EXCEPTION = "exception"
    UNKNOWN = "unknown"


_PICKED_UP_TERMS = ("已取件", "取件成功", "已领取", "PICKED_UP")
_RETURN_TERMS = ("退回", "已退货", "退货返回", "RETURN")
_CANCEL_TERMS = ("取消", "已关闭", "CANCEL", "CLOSED")
_EXCEPTION_TERMS = ("异常", "丢件", "破损", "EXCEPTION", "LOST", "FAIL")
_STATION_TERMS = ("驿站", "代收点", "快递柜", "自提点", "自提柜", "取件点",
                  "菜鸟驿站", "丰巢", "兔喜", "熊猫快收")
_PERSONAL_DELIVERY_TERMS = ("已签收", "已送达", "本人签收", "收件人签收",
                            "已放在家门口", "门口签收", "投递至")
_OUT_FOR_DELIVERY_TERMS = ("派送中", "配送中", "派件中", "DELIVERING", "DISPATCH")
_TRANSIT_TERMS = ("运输中", "在途", "已揽收", "揽收成功", "已发往", "已到达",
                 "运输", "IN_TRANSIT")
_PENDING_SHIPMENT_TERMS = ("待发货", "待出库", "等待发货", "商家备货", "已下单")
_PICKUP_EXCLUSIONS = ("快递员已取件", "商家已取件", "商家完成取件")
_DELIVERY_CODE = re.compile(r"(?<![A-Z0-9_])(?:SIGN|SIGNED|DELIVERED)(?![A-Z0-9_])", re.I)
_PICKUP_CODE = re.compile(r"取件码[:：]?\s*([A-Za-z0-9][A-Za-z0-9 -]{2,30}[A-Za-z0-9])")
_MAIL_RE = re.compile(r"^[A-Za-z0-9-]{8,48}$")


def _evidence(text: str) -> str:
    return str(text or "").strip()


def _contains(text: str, terms: Iterable[str]) -> bool:
    return any(term in text for term in terms)


def normalize_status(
    raw_status: str,
    latest_event: str = "",
    pickup_code: str = "",
    pickup_station: str = "",
) -> ParcelStatus:
    """Map provider wording to one mutually exclusive lifecycle state."""
    status = _evidence(raw_status)
    event = _evidence(latest_event)
    text = " ".join(part for part in (status, event) if part)
    upper_status = status.upper()

    if _contains(text, _PICKUP_EXCLUSIONS):
        return ParcelStatus.IN_TRANSIT
    if _contains(text, _PICKED_UP_TERMS):
        return ParcelStatus.PICKED_UP
    if upper_status in {"RETURN", "REJECT"} or _contains(text, _RETURN_TERMS):
        return ParcelStatus.RETURNED
    if upper_status in {"CANCEL", "CLOSED"} or _contains(text, _CANCEL_TERMS):
        return ParcelStatus.CANCELLED
    if upper_status in {"LOST", "EXCEPTION", "FAIL"} or _contains(text, _EXCEPTION_TERMS):
        return ParcelStatus.EXCEPTION
    if _contains(text, _PERSONAL_DELIVERY_TERMS) or _DELIVERY_CODE.search(text):
        return ParcelStatus.DELIVERED
    if is_station_arrival(event) or is_station_arrival(status):
        return ParcelStatus.READY_FOR_PICKUP
    if _contains(text, _OUT_FOR_DELIVERY_TERMS):
        return ParcelStatus.OUT_FOR_DELIVERY
    if _contains(text, _TRANSIT_TERMS):
        return ParcelStatus.IN_TRANSIT
    if _contains(text, _PENDING_SHIPMENT_TERMS):
        return ParcelStatus.PENDING_SHIPMENT
    clean_code = pickup_code.strip()
    if clean_code and clean_code.casefold() not in {"0", "-1", "null", "none"}:
        return ParcelStatus.READY_FOR_PICKUP
    if pickup_station.strip() and _contains(text, ("已到达", "已入库", "待取", "已放入")):
        return ParcelStatus.READY_FOR_PICKUP
    return ParcelStatus.UNKNOWN


def is_station_arrival(text: str) -> bool:
    text = _evidence(text)
    if not text:
        return False
    return _contains(text, _STATION_TERMS) and _contains(
        text, ("已放入", "已到达", "已入库", "待取", "存放", "投递至", "入柜")
    )


def pickup_code_from_text(text: str) -> str:
    match = _PICKUP_CODE.search(str(text or ""))
    return match.group(1).strip() if match else ""


def mask_tracking_number(value: str) -> str:
    text = str(value or "")
    if len(text) <= 6:
        return text
    return f"{text[:3]}****{text[-3:]}"


@dataclass
class TrackingEvent:
    time: str = ""
    text: str = ""
    location: str = ""
    status_code: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"time": self.time, "text": self.text,
                "location": self.location, "status_code": self.status_code}


@dataclass
class Parcel:
    parcel_id: str
    source: str
    carrier: str = ""
    tracking_number: str = ""
    canonical_status: ParcelStatus = ParcelStatus.UNKNOWN
    raw_status: str = ""
    latest_event: str = ""
    latest_time: str = ""
    pickup_station: str = ""
    pickup_code: str = ""
    title: str = ""
    eta: str = ""
    courier_name: str = ""
    courier_phone: str = ""
    received_at: str = ""
    timeline: list[TrackingEvent] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    first_seen_at: str = ""
    last_seen_at: str = ""

    def __post_init__(self) -> None:
        if not self.canonical_status or self.canonical_status == ParcelStatus.UNKNOWN:
            self.canonical_status = normalize_status(
                self.raw_status, self.latest_event, self.pickup_code, self.pickup_station
            )
        if not self.parcel_id:
            self.parcel_id = self.tracking_number.lower()
        if not self.received_at and self.canonical_status in (
                ParcelStatus.DELIVERED, ParcelStatus.PICKED_UP):
            self.received_at = self.latest_time

    def as_dict(self, include_sensitive: bool = False) -> dict[str, Any]:
        row: dict[str, Any] = {
            "parcel_id": self.parcel_id,
            "source": self.source,
            "carrier": self.carrier,
            "masked_tracking_number": mask_tracking_number(self.tracking_number),
            "canonical_status": self.canonical_status.value,
            "latest_time": self.latest_time,
            "latest_event": self.latest_event,
            "sources": self.sources,
        }
        if include_sensitive:
            row.update({
                "tracking_number": self.tracking_number,
                "title": self.title,
                "pickup_station": self.pickup_station,
                "pickup_code": self.pickup_code,
                "raw_status": self.raw_status,
                "eta": self.eta,
                "courier_name": self.courier_name,
                "courier_phone": self.courier_phone,
                "received_at": self.received_at,
                "timeline": [event.as_dict() for event in self.timeline],
            })
        return row


@dataclass
class ParcelSnapshot:
    app: str
    parcels: list[Parcel]
    updated_at: str
    state: str = "ok"
    message: str = ""
    revision: int = 0
    partial: bool = False
    warning: str = ""
    app_infos: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def counts(self) -> dict[str, int]:
        return count_statuses(self.parcels)


_STATUS_WEIGHT = {
    ParcelStatus.PICKED_UP: 9,
    ParcelStatus.DELIVERED: 8,
    ParcelStatus.RETURNED: 8,
    ParcelStatus.CANCELLED: 8,
    ParcelStatus.EXCEPTION: 7,
    ParcelStatus.READY_FOR_PICKUP: 6,
    ParcelStatus.OUT_FOR_DELIVERY: 5,
    ParcelStatus.IN_TRANSIT: 4,
    ParcelStatus.PENDING_SHIPMENT: 3,
    ParcelStatus.UNKNOWN: 0,
}


def status_weight(parcel: Parcel) -> int:
    return _STATUS_WEIGHT.get(parcel.canonical_status, 0)


def count_statuses(parcels: Iterable[Parcel]) -> dict[str, int]:
    counts = {status.value: 0 for status in ParcelStatus}
    counts["total"] = 0
    for parcel in parcels:
        counts[parcel.canonical_status.value] += 1
        counts["total"] += 1
    return counts
