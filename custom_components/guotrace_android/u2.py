"""uiautomator2 persistent service (fast path) with CLI fallback.

u2.jar runs as a device-side app_process JSON-RPC server. A single
dumpWindowHierarchy call returns the XML for all visible windows in
~100ms instead of a cold uiautomator CLI start (~350ms+).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

U2_PORT = 9008
U2_JAR = "/data/local/tmp/u2.jar"
U2_VENDOR_JAR = Path(__file__).parent / "vendor" / "u2.jar"


def extract_xml(raw: str) -> str:
    """Pull the <hierarchy>...</hierarchy> block out of CLI/u2 output."""
    start = raw.find("<hierarchy")
    end = raw.rfind("</hierarchy>")
    if start < 0 or end < 0:
        return ""
    return raw[start:end + len("</hierarchy>")]


class U2Service:
    """Lazily start the device-side u2 service and call it over ADB."""

    def __init__(self, transport, port: int = U2_PORT) -> None:
        self.transport = transport
        self.port = port
        self._ready = False
        self._lock = asyncio.Lock()

    async def ping(self) -> bool:
        try:
            raw = await self.transport.u2_http(self.port, "GET", "/ping", b"")
            return raw.strip() == "pong"
        except Exception:
            return False

    async def ensure(self) -> bool:
        if self._ready and await self.ping():
            return True
        async with self._lock:
            if await self.ping():
                self._ready = True
                return True
            if not U2_VENDOR_JAR.exists():
                return False
            try:
                await self.transport.push(str(U2_VENDOR_JAR), U2_JAR)
                await self.transport.shell(
                    "nohup sh -c 'CLASSPATH=" + U2_JAR +
                    " app_process / com.wetest.uia2.Main -p " +
                    f"{self.port}' >/dev/null 2>&1 &")
            except Exception:
                return False
            for _ in range(40):
                await asyncio.sleep(0.15)
                if await self.ping():
                    self._ready = True
                    return True
            return False

    async def dump(self) -> str:
        if not await self.ensure():
            return ""
        body = json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "dumpWindowHierarchy",
            "params": [False, 50],
        }).encode()
        raw = await self.transport.u2_http(self.port, "POST", "/jsonrpc/0", body)
        data = json.loads(raw)
        if data.get("error"):
            return ""
        return extract_xml(str(data.get("result") or ""))
