"""Parse `dumpsys notification` output for locker pickup codes."""

from __future__ import annotations

import re

from .const import APPS
from .models import Parcel, ParcelStatus, pickup_code_from_text

_PACKAGE_BY_APP = {app: spec["package"] for app, spec in APPS.items()}
_CODE = re.compile(r"取件码[:：]?\s*([A-Za-z0-9][A-Za-z0-9 -]{2,30}[A-Za-z0-9])")
_TRACKING = re.compile(r"(?:运单号|单号|快递单号)[:：]?\s*([A-Za-z0-9-]{8,48})")


def parse_notifications(dumpsys_text: str) -> list[dict]:
    """Return {app, code, tracking, text} rows from a notification dump."""
    rows: list[dict] = []
    for block in re.split(r"NotificationRecord", dumpsys_text):
        package = re.search(r"pkg=([A-Za-z0-9.]+)", block)
        if not package:
            continue
        app = next((name for name, pkg in _PACKAGE_BY_APP.items()
                    if package.group(1) == pkg), None)
        if app is None:
            continue
        code = _CODE.search(block)
        if not code:
            continue
        tracking = _TRACKING.search(block)
        rows.append({
            "app": app,
            "code": code.group(1).strip(),
            "tracking": tracking.group(1) if tracking else "",
            "text": "入柜通知",
        })
    return rows


def apply_notifications(parcels: list[Parcel], rows: list[dict]) -> list[Parcel]:
    """Attach a fresh locker code to a matching (or newest) parcel."""
    if not rows:
        return parcels
    by_tracking = {p.tracking_number.upper(): p for p in parcels}
    for row in rows:
        target: Parcel | None = None
        if row.get("tracking"):
            target = by_tracking.get(row["tracking"].upper())
        if target is None and row.get("app"):
            candidates = [p for p in parcels
                          if p.source == row["app"]
                          and p.canonical_status in (ParcelStatus.IN_TRANSIT,
                                                     ParcelStatus.OUT_FOR_DELIVERY,
                                                     ParcelStatus.READY_FOR_PICKUP)]
            target = candidates[0] if candidates else None
        if target is not None:
            target.pickup_code = row["code"]
            target.canonical_status = ParcelStatus.READY_FOR_PICKUP
            if not target.pickup_station:
                target.pickup_station = "快递柜"
    return parcels
