"""ADB transport: real adb-shell connection plus an injectable fake for tests."""

from __future__ import annotations

import asyncio
from typing import Protocol

from .const import APPS as _ALL_APPS


class AdbTransport(Protocol):
    """Minimal ADB surface needed for parcel collection."""

    async def shell(self, command: str) -> str: ...

    async def dump_ui(self) -> str:
        """Return a uiautomator XML window dump."""
        ...

    async def push(self, local_path: str, remote_path: str) -> None:
        """Copy a local file to the device."""
        ...


class AdbShellTransport:
    """Real transport over TCP 5555 using adb-shell (lazy import)."""

    def __init__(self, host: str, port: int = 5555) -> None:
        self.host = host
        self.port = port
        self._device = None

    def _connect(self):
        from adb_shell.adb_device import AdbDeviceTcp

        if self._device is None:
            self._device = AdbDeviceTcp(self.host, self.port)
            self._device.connect()
        return self._device

    async def shell(self, command: str) -> str:
        def run() -> str:
            device = self._connect()
            return device.shell(command).decode("utf-8", "replace").strip()

        return await asyncio.to_thread(run)

    async def dump_ui(self) -> str:
        # uiautomator writes to a file; cat it back in one shell round-trip.
        return await self.shell(
            "uiautomator dump /sdcard/window_dump.xml >/dev/null 2>&1; "
            "cat /sdcard/window_dump.xml"
        )

    async def push(self, local_path: str, remote_path: str) -> None:
        def run() -> None:
            self._connect().sync.push(local_path, remote_path)

        await asyncio.to_thread(run)

    async def close(self) -> None:
        device, self._device = self._device, None
        if device is not None:
            await asyncio.to_thread(device.close)


class FakeTransport:
    """Scripted transport for tests: queue of (command pattern, response)."""

    def __init__(self, ui_pages: list[str], notifications: str = "") -> None:
        self.ui_pages = list(ui_pages)
        self.notifications = notifications
        self.commands: list[str] = []

    async def shell(self, command: str) -> str:
        self.commands.append(command)
        if command.startswith("dumpsys notification"):
            return self.notifications
        if command.startswith("pm install"):
            return "Success"
        if command.startswith("pm list packages"):
            return "\n".join(
                f"package:{spec['package']}" for spec in _ALL_APPS.values())
        if command.startswith("dumpsys package"):
            return "versionName=8.9.0 versionCode=123"
        if command.startswith("dumpsys activity"):
            return "mResumedActivity: ActivityRecord{u0s0 com.cainiao.wireless/.home}"
        if command.startswith("uiautomator dump") or command == "cat /sdcard/window_dump.xml":
            if self.ui_pages:
                return self.ui_pages.pop(0)
            return ""
        return ""

    async def dump_ui(self) -> str:
        if self.ui_pages:
            return self.ui_pages.pop(0)
        return ""

    async def push(self, local_path: str, remote_path: str) -> None:
        self.commands.append(f"push {local_path} {remote_path}")

    async def close(self) -> None:
        return None
