"""Generic App collector: launch, dismiss popups, tap tab, scroll, parse rows.

Rows are grouped by the tracking-number anchor node; sibling fields
(carrier/status/time/title) are matched by the same row band (bounds.top).
"""

from __future__ import annotations

import asyncio
import re

from . import uixml
from .adb import AdbTransport
from .models import Parcel, pickup_code_from_text
from .selectors import app_selectors

_PHONE = re.compile(r"(1[3-9]\d{9})")


def _courier_parts(text: str) -> tuple[str, str]:
    """Split a courier line like "快递员 张三 13812345678" into (name, phone)."""
    phone = _PHONE.search(text or "")
    name = (text or "").replace(phone.group(1) if phone else "", "")
    name = re.sub(r"^快递员[:：]?\s*", "", name).strip()
    return name, (phone.group(1) if phone else "")


def _row_band(nodes: list[uixml.UiNode], anchor: uixml.UiNode, selector: dict[str, str]) -> str:
    """Read a sibling field from the anchor's row container subtree."""
    for node in anchor.row_container().subtree():
        if node is anchor:
            continue
        found = uixml.find_any([node], selector)
        if found:
            return found[0].text
    return ""


def parse_rows(nodes: list[uixml.UiNode], selectors: dict) -> list[Parcel]:
    """Turn a dump's node list into parcels, deduplicated by tracking number."""
    row = selectors.get("row") or {}
    tracking_selector = row.get("tracking") or {}
    if not tracking_selector:
        return []
    parcels: dict[str, Parcel] = {}
    for anchor in uixml.find_any(nodes, tracking_selector):
        number = anchor.text.strip()
        if not number:
            continue
        existing = parcels.get(number)
        carrier = _row_band(nodes, anchor, row.get("carrier") or {})
        status = _row_band(nodes, anchor, row.get("status") or {})
        when = _row_band(nodes, anchor, row.get("time") or {})
        title = _row_band(nodes, anchor, row.get("title") or {})
        eta = _row_band(nodes, anchor, row.get("eta") or {})
        courier_name, courier_phone = _courier_parts(
            _row_band(nodes, anchor, row.get("courier") or {}))
        code = pickup_code_from_text(status) or pickup_code_from_text(_row_band(
            nodes, anchor, {"text_contains": "取件码"}))
        station = ""
        for node in anchor.row_container().subtree():
            if "柜" in node.text or "驿站" in node.text:
                station = node.text
                break
        if existing:
            # A later page can carry a fresher status for the same waybill.
            if status and not existing.raw_status:
                existing.raw_status = status
            if code and not existing.pickup_code:
                existing.pickup_code = code
            continue
        parcels[number] = Parcel(
            parcel_id=number.lower(),
            source="",  # set by the engine
            carrier=carrier,
            tracking_number=number,
            raw_status=status,
            latest_time=when,
            title=title,
            eta=eta,
            courier_name=courier_name,
            courier_phone=courier_phone,
            pickup_code=code,
            pickup_station=station,
        )
    return list(parcels.values())


class AppCollector:
    """Collect one app's parcel list over an ADB transport."""

    def __init__(self, app: str) -> None:
        self.app = app

    @property
    def selectors(self) -> dict:
        return app_selectors(self.app)

    async def _tap(self, transport: AdbTransport, node: uixml.UiNode) -> None:
        x, y = node.center
        await transport.shell(f"input tap {x} {y}")

    async def _swipe_up(self, transport: AdbTransport) -> None:
        await transport.shell("input swipe 540 1400 540 600 300")

    async def _dismiss_popups(self, transport: AdbTransport) -> None:
        dismiss = self.selectors.get("dismiss") or []
        nodes = uixml.parse_dump(await transport.dump_ui())
        for selector in dismiss:
            for node in uixml.find_any(nodes, selector)[:1]:
                await self._tap(transport, node)

    async def collect(self, transport: AdbTransport) -> list[Parcel]:
        selectors = self.selectors
        launch = selectors.get("launch", "")
        if launch:
            await transport.shell(f"am start -n {launch}")
        await self._dismiss_popups(transport)
        nodes = uixml.parse_dump(await transport.dump_ui())
        tab = selectors.get("tab") or {}
        tab_nodes = uixml.find_any(nodes, tab)
        if tab_nodes:
            await self._tap(transport, tab_nodes[0])
            nodes = uixml.parse_dump(await transport.dump_ui())

        parcels: dict[str, Parcel] = {}
        pages = 0
        previous_count = -1
        while pages < 3 and len(parcels) != previous_count:
            previous_count = len(parcels)
            for parcel in parse_rows(nodes, selectors):
                parcel.source = self.app
                parcel.sources = [self.app]
                parcels.setdefault(parcel.tracking_number, parcel)
            pages += 1
            if pages < 3:
                await self._swipe_up(transport)
                await asyncio.sleep(0.2)
                nodes = uixml.parse_dump(await transport.dump_ui())
        return list(parcels.values())

    async def is_login_page(self, transport: AdbTransport) -> bool:
        selector = self.selectors.get("login") or {}
        nodes = uixml.parse_dump(await transport.dump_ui())
        return bool(uixml.find_any(nodes, selector))
