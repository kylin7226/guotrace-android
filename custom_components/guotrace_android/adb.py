"""ADB transport: real adb-shell connection plus an injectable fake for tests."""

from __future__ import annotations

import asyncio
import json
from typing import Protocol

from .const import APPS as _ALL_APPS
from .u2 import U2Service, extract_xml


class AdbTransport(Protocol):
    """Minimal ADB surface needed for parcel collection."""

    async def shell(self, command: str) -> str: ...

    async def dump_ui(self) -> str:
        """Return a uiautomator XML window dump."""
        ...

    async def push(self, local_path: str, remote_path: str) -> None:
        """Copy a local file to the device."""
        ...

    async def u2_http(self, port: int, method: str, path: str, body: bytes) -> str:
        """HTTP round-trip to a device-local TCP service over ADB."""
        ...


class AdbShellTransport:
    """Real transport over TCP 5555 using adb-shell (lazy import)."""

    def __init__(self, host: str, port: int = 5555, use_u2: bool = True) -> None:
        self.host = host
        self.port = port
        self.use_u2 = use_u2
        self._device = None
        self._lock = asyncio.Lock()
        self._u2 = U2Service(self) if use_u2 else None

    def _connect(self):
        from adb_shell.adb_device import AdbDeviceTcp

        if self._device is None:
            device = AdbDeviceTcp(self.host, self.port, default_transport_timeout_s=10.0)
            device.connect()
            self._device = device
        return self._device

    def _shell_sync(self, command: str) -> str:
        try:
            return self._connect().shell(command).decode("utf-8", "replace").strip()
        except Exception:
            self._device = None
            raise

    async def shell(self, command: str) -> str:
        async with self._lock:
            return await asyncio.to_thread(self._shell_sync, command)

    def _u2_http_sync(self, port: int, method: str, path: str, body: bytes) -> str:
        from adb_shell import constants
        from adb_shell.adb_message import AdbMessage

        try:
            device = self._connect()
            info = device._open(f"tcp:{port}".encode(), None, 8.0, 8.0)
            try:
                request = (
                    f"{method} {path} HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\n"
                    f"Content-Type: application/json\r\n"
                    f"Content-Length: {len(body)}\r\n"
                    f"Connection: close\r\n\r\n"
                ).encode() + body
                device._io_manager.send(
                    AdbMessage(constants.WRTE, info.local_id, info.remote_id,
                               request), info)
                chunks: list[bytes] = []
                while True:
                    cmd, data = device._read_until(
                        [constants.WRTE, constants.CLSE], info)
                    if data:
                        chunks.append(data)
                    if cmd == constants.CLSE:
                        break
                raw = b"".join(chunks)
            finally:
                device._io_manager.send(
                    AdbMessage(constants.CLSE, info.local_id, info.remote_id,
                               b""), info)
            _, _, payload = raw.partition(b"\r\n\r\n")
            return payload.decode("utf-8", "replace")
        except Exception:
            self._device = None
            raise

    async def u2_http(self, port: int, method: str, path: str, body: bytes) -> str:
        async with self._lock:
            return await asyncio.to_thread(
                self._u2_http_sync, port, method, path, body)

    async def dump_ui(self) -> str:
        # Fast path: persistent uiautomator2 service (single JSON-RPC call).
        if self._u2 is not None:
            try:
                xml = await self._u2.dump()
                if xml:
                    return xml
            except Exception:
                pass
        # Fallback: single CLI round-trip to /dev/tty (no file write/cat).
        raw = await self.shell("uiautomator dump /dev/tty 2>/dev/null")
        return extract_xml(raw) or raw

    def _push_sync(self, local_path: str, remote_path: str) -> None:
        try:
            self._connect().push(local_path, remote_path)
        except Exception:
            self._device = None
            raise

    async def push(self, local_path: str, remote_path: str) -> None:
        async with self._lock:
            await asyncio.to_thread(self._push_sync, local_path, remote_path)

    async def close(self) -> None:
        async with self._lock:
            device, self._device = self._device, None
            if device is not None:
                await asyncio.to_thread(device.close)


class FakeTransport:
    """Scripted transport for tests: queue of (command pattern, response)."""

    def __init__(self, ui_pages: list[str], notifications: str = "") -> None:
        self.ui_pages = list(ui_pages)
        self.notifications = notifications
        self.commands: list[str] = []
        self.u2_enabled = False
        self.foreground = "com.cainiao.wireless"

    async def shell(self, command: str) -> str:
        self.commands.append(command)
        if command.startswith("am start -n "):
            component = command[len("am start -n "):].strip()
            if "/" in component:
                self.foreground = component.split("/", 1)[0]
            return "Starting"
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
            return f"mResumedActivity: ActivityRecord{{u0s0 {self.foreground}/.Main}}"
        if command.startswith("logcat"):
            return self.logcat
        if command.startswith("wm size"):
            return "Physical size: 1080x1920"
        if command.startswith("uiautomator dump") or command == "cat /sdcard/window_dump.xml":
            if self.ui_pages:
                return self.ui_pages.pop(0)
            return ""
        return ""

    logcat = ""

    async def dump_ui(self) -> str:
        if self.u2_enabled:
            return await self._u2_dump()
        if self.ui_pages:
            return self.ui_pages.pop(0)
        return ""

    async def _u2_dump(self) -> str:
        xml = await self.u2_http(9008, "POST", "/jsonrpc/0", b"")
        return extract_xml(xml)

    async def u2_http(self, port: int, method: str, path: str, body: bytes) -> str:
        if path == "/ping":
            return "pong"
        if self.ui_pages:
            xml = self.ui_pages.pop(0)
            return json.dumps({"result": xml})
        return json.dumps({"result": ""})

    async def push(self, local_path: str, remote_path: str) -> None:
        self.commands.append(f"push {local_path} {remote_path}")

    async def close(self) -> None:
        return None
