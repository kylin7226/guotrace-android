"""Generic App collector: launch, dismiss popups, tap tab, scroll, parse rows.

Rows are grouped by the tracking-number anchor node; sibling fields
(carrier/status/time/title) are matched by the same row band (bounds.top).
Navigation polls with backoff instead of fixed sleeps, and popups are
dismissed repeatedly until the target page is visible.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable

from . import uixml
from .adb import AdbTransport
from .appinfo import parse_focus
from .const import APPS, MAX_PAGES
from .models import Parcel, normalize_status, pickup_code_from_text
from .selectors import app_selectors

_PHONE = re.compile(r"(1[3-9]\d{9})")
_FOREGROUND_CMD = "dumpsys activity activities | grep -m1 mResumedActivity"
_SIZE_RE = re.compile(r"(?:Override|Physical) size:\s*(\d+)x(\d+)")


def parse_screen_size(output: str) -> tuple[int, int]:
    """Parse `wm size`; prefers the override size when both are present."""
    matches = _SIZE_RE.findall(output or "")
    if not matches:
        return (1080, 1920)
    width, height = matches[-1]
    return (int(width), int(height))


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
            if status or code:
                existing.canonical_status = normalize_status(
                    existing.raw_status, existing.latest_event,
                    existing.pickup_code, existing.pickup_station)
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
        self._size: tuple[int, int] | None = None

    @property
    def selectors(self) -> dict:
        return app_selectors(self.app)

    @property
    def package(self) -> str:
        return APPS.get(self.app, {}).get("package", "")

    async def _tap(self, transport: AdbTransport, node: uixml.UiNode) -> None:
        x, y = node.center
        await transport.shell(f"input tap {x} {y}")

    async def _screen_size(self, transport: AdbTransport) -> tuple[int, int]:
        if self._size is None:
            self._size = parse_screen_size(
                await transport.shell("wm size"))
        return self._size

    async def _swipe_up(self, transport: AdbTransport) -> None:
        width, height = await self._screen_size(transport)
        x = width // 2
        y1, y2 = int(height * 0.72), int(height * 0.30)
        await transport.shell(f"input swipe {x} {y1} {x} {y2} 300")

    async def foreground(self, transport: AdbTransport) -> str:
        """Current resumed package via dumpsys activity (~80ms, no dump)."""
        return parse_focus(await transport.shell(_FOREGROUND_CMD))

    async def _wait_for(
        self,
        transport: AdbTransport,
        predicate: Callable[[list[uixml.UiNode]], bool],
        timeout: float = 4.0,
    ) -> list[uixml.UiNode]:
        """Poll dumps with backoff until predicate holds or timeout."""
        deadline = asyncio.get_running_loop().time() + timeout
        delay = 0.12
        nodes: list[uixml.UiNode] = []
        while True:
            nodes = uixml.parse_dump(await transport.dump_ui())
            if predicate(nodes):
                return nodes
            if asyncio.get_running_loop().time() >= deadline:
                return nodes
            await asyncio.sleep(delay)
            delay = min(0.6, delay * 2) if delay >= 0.24 else 0.24

    async def _dismiss_popups(self, transport: AdbTransport,
                              nodes: list[uixml.UiNode]) -> list[uixml.UiNode]:
        """Tap away blocking popups, up to two rounds, reusing the dump."""
        dismiss = self.selectors.get("dismiss") or []
        for _ in range(2):
            tapped = False
            for selector in dismiss:
                for node in uixml.find_any(nodes, selector)[:1]:
                    await self._tap(transport, node)
                    tapped = True
            if not tapped:
                return nodes
            nodes = uixml.parse_dump(await transport.dump_ui())
        return nodes

    async def collect(self, transport: AdbTransport) -> list[Parcel]:
        selectors = self.selectors
        launch = selectors.get("launch", "")
        if launch:
            await transport.shell(f"am start -n {launch}")
            if self.package:
                # Wait until the app is actually foreground (cheap dumpsys).
                for _ in range(15):
                    if await self.foreground(transport) == self.package:
                        break
                    await asyncio.sleep(0.2)
        nodes = await self._wait_for(transport, lambda n: bool(n), timeout=3.0)
        nodes = await self._dismiss_popups(transport, nodes)
        if uixml.find_any(nodes, selectors.get("login") or {}):
            return []

        row = selectors.get("row") or {}
        tracking_selector = row.get("tracking") or {}
        tab = selectors.get("tab") or {}
        tab_nodes = uixml.find_any(nodes, tab)
        if tab_nodes and not uixml.find_any(nodes, tracking_selector):
            await self._tap(transport, tab_nodes[0])
            nodes = await self._wait_for(
                transport,
                lambda n: bool(uixml.find_any(n, tracking_selector)),
                timeout=3.0)
            nodes = await self._dismiss_popups(transport, nodes)

        parcels: dict[str, Parcel] = {}
        page_keys: set[str] = set()
        for pages in range(MAX_PAGES):
            rows = parse_rows(nodes, selectors)
            page_keys = {parcel.tracking_number for parcel in rows}
            for parcel in rows:
                parcel.source = self.app
                parcel.sources = [self.app]
                parcels.setdefault(parcel.tracking_number, parcel)
            if pages + 1 >= MAX_PAGES:
                break
            await self._swipe_up(transport)
            nodes = await self._wait_for(
                transport,
                lambda n: bool(
                    {p.tracking_number for p in parse_rows(n, selectors)}
                    - page_keys),
                timeout=1.5)
            next_keys = {p.tracking_number for p in parse_rows(nodes, selectors)}
            if not next_keys or next_keys <= page_keys:
                break
        return list(parcels.values())

    async def is_login_page(self, transport: AdbTransport) -> bool:
        if self.package and await self.foreground(transport) != self.package:
            return False
        selector = self.selectors.get("login") or {}
        nodes = uixml.parse_dump(await transport.dump_ui())
        return bool(uixml.find_any(nodes, selector))
