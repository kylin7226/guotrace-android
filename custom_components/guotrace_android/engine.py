"""HA-free sync engine: serial app collection, login detection, sync log."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone

from .adb import AdbTransport
from .appinfo import collect_app_infos
from .apps import AppCollector
from .const import APP_TIMEOUT, DEFAULT_APPS
from .merge import merge_parcels
from .models import ParcelSnapshot
from .notify import apply_notifications, parse_notifications


class SyncEngine:
    """Collect enabled apps over one ADB transport, serially."""

    def __init__(self, transport: AdbTransport, apps: list[str] | None = None) -> None:
        self.transport = transport
        self.apps = list(apps or DEFAULT_APPS)
        self.collectors = {app: AppCollector(app) for app in self.apps}
        self.login_state: dict[str, str] = {app: "ok" for app in self.apps}
        self.sync_log: deque[dict] = deque(maxlen=16)

    async def collect_app(self, app: str) -> list:
        collector = self.collectors[app]
        parcels = await collector.collect(self.transport)
        if parcels:
            self.login_state[app] = "logged_in"
        elif await collector.is_login_page(self.transport):
            self.login_state[app] = "expired"
        else:
            self.login_state[app] = "ok"
        return parcels

    async def _crashed(self) -> bool:
        try:
            out = await self.transport.shell("logcat -d -t 200")
        except Exception:
            return False
        return "FATAL EXCEPTION" in out or "ANR in" in out

    async def sync(self) -> ParcelSnapshot:
        """One full pass; a failed app keeps its previous rows via the caller."""
        started = datetime.now(timezone.utc)
        groups: list[list] = []
        failures: list[str] = []
        for app in self.apps:
            try:
                async with asyncio.timeout(APP_TIMEOUT):
                    groups.append(await self.collect_app(app))
            except Exception:  # noqa: BLE001 - one bad app must not abort the pass
                failures.append(app)
        crashed = bool(failures) and await self._crashed()
        parcels = merge_parcels(groups)
        try:
            notifications = parse_notifications(await self.transport.shell(
                "dumpsys notification --noredact"))
            parcels = apply_notifications(parcels, notifications)
        except Exception:  # noqa: BLE001 - notifications are best-effort
            pass
        try:
            app_infos = await collect_app_infos(self.transport, self.apps)
        except Exception:  # noqa: BLE001 - inventory is best-effort
            app_infos = {}
        outcome = "success" if not failures else "partial"
        self.sync_log.appendleft({
            "at": started.isoformat(),
            "outcome": outcome,
            "total": len(parcels),
            "failed": failures,
            "crash": crashed,
        })
        return ParcelSnapshot(
            app=",".join(self.apps),
            parcels=parcels,
            updated_at=started.isoformat(),
            state=outcome,
            message=("失败: " + ",".join(failures)
                     + ("（检测到崩溃/ANR）" if crashed else "")) if failures else "",
            app_infos=app_infos,
        )
