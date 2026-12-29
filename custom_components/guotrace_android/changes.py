"""Per-parcel change detection between consecutive snapshots."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Parcel, ParcelSnapshot, ParcelStatus

_ACTIVE = (ParcelStatus.IN_TRANSIT, ParcelStatus.OUT_FOR_DELIVERY,
           ParcelStatus.READY_FOR_PICKUP, ParcelStatus.EXCEPTION,
           ParcelStatus.PENDING_SHIPMENT)


@dataclass(frozen=True, slots=True)
class _Reading:
    status: ParcelStatus
    pickup_code: str
    timeline_len: int


class ParcelChanges:
    """Keep the last reading per waybill and report new/status/progress deltas."""

    def __init__(self) -> None:
        self._seen: dict[str, _Reading] = {}
        self._initialized = False

    def compare(self, snapshot: ParcelSnapshot) -> list[dict[str, str]]:
        if snapshot.state == "stale":
            return []
        changes: dict[str, dict[str, str]] = {}
        for parcel in snapshot.parcels:
            if not parcel.tracking_number:
                continue
            key = parcel.parcel_id
            status = parcel.canonical_status
            reading = _Reading(status, parcel.pickup_code, len(parcel.timeline))
            previous = self._seen.get(key)
            kind = ""
            if previous is None:
                if status in _ACTIVE:
                    kind = "new"
            elif status != previous.status:
                kind = "status"
            elif status in _ACTIVE and (
                parcel.pickup_code != previous.pickup_code
                or len(parcel.timeline) > previous.timeline_len
            ):
                kind = "progress"
            self._seen[key] = reading
            if kind and self._initialized:
                changes[key] = {"id": key, "status": status.value, "change": kind}
        if len(self._seen) > max(2000, len(snapshot.parcels) * 2):
            current = {p.parcel_id for p in snapshot.parcels}
            self._seen = {k: v for k, v in self._seen.items() if k in current}
        self._initialized = True
        return list(changes.values())
