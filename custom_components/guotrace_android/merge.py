"""Cross-app dedup: one waybill, best data, all sources kept."""

from __future__ import annotations

import re

from .models import Parcel, status_weight


def _key(parcel: Parcel) -> str:
    number = re.sub(r"[^A-Z0-9]", "", parcel.tracking_number.upper())
    return number or parcel.parcel_id


def _rank(parcel: Parcel) -> tuple:
    return (
        status_weight(parcel),
        parcel.canonical_status.value == "ready_for_pickup" and bool(parcel.pickup_code),
        len(parcel.timeline),
        bool(parcel.carrier) + bool(parcel.title) + bool(parcel.latest_time),
    )


def merge_parcels(groups: list[list[Parcel]]) -> list[Parcel]:
    """Merge parcels from multiple apps, keeping the most complete row."""
    merged: dict[str, Parcel] = {}
    for group in groups:
        for parcel in group:
            key = _key(parcel)
            existing = merged.get(key)
            if existing is None:
                merged[key] = parcel
                continue
            if _rank(parcel) > _rank(existing):
                for attr in ("carrier", "title", "pickup_code", "pickup_station",
                             "eta", "courier_name", "courier_phone",
                             "latest_event", "latest_time", "received_at"):
                    if not getattr(parcel, attr) and getattr(existing, attr):
                        setattr(parcel, attr, getattr(existing, attr))
                sources = list(dict.fromkeys([*existing.sources, *parcel.sources]))
                parcel.sources = sources
                merged[key] = parcel
            else:
                existing.sources = list(dict.fromkeys(
                    [*existing.sources, *parcel.sources]))
                if parcel.pickup_code and not existing.pickup_code:
                    existing.pickup_code = parcel.pickup_code
                    existing.pickup_station = parcel.pickup_station or existing.pickup_station
    return list(merged.values())
