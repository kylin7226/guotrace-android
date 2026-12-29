"""APK deployment: download a source URL, push over ADB, install with -r."""

from __future__ import annotations

import tempfile

from aiohttp import ClientSession, ClientTimeout, DummyCookieJar
from homeassistant.core import HomeAssistant

from .adb import AdbTransport
from .const import APK_SOURCES, APPS, CONF_APK_SOURCES, MAX_APK_BYTES


async def download_apk(url: str) -> bytes:
    async with ClientSession(
        cookie_jar=DummyCookieJar(), timeout=ClientTimeout(total=120)
    ) as session:
        async with session.get(url, allow_redirects=True) as response:
            if response.status != 200:
                raise OSError(f"APK 下载失败: HTTP {response.status}")
            raw = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                raw.extend(chunk)
                if len(raw) > MAX_APK_BYTES:
                    break
            return bytes(raw)


async def async_install(
    hass: HomeAssistant,
    transport: AdbTransport,
    app: str,
    sources: dict[str, str] | None = None,
) -> dict[str, str]:
    """Install one app; returns {state, version} (version from a fresh dump)."""
    url = (sources or {}).get(app) or APK_SOURCES.get(app, "")
    package = APPS.get(app, {}).get("package", "")
    if not url or not package:
        return {"state": "no_source"}
    try:
        payload = await download_apk(url)
    except (OSError, TimeoutError) as err:
        return {"state": "download_failed", "message": str(err)}
    suffix = ".apk"
    with tempfile.NamedTemporaryFile(suffix=suffix) as handle:
        handle.write(payload)
        handle.flush()
        await transport.push(handle.name, f"/data/local/tmp/{package}.apk")
    out = await transport.shell(
        f"pm install -r /data/local/tmp/{package}.apk")
    if "Success" not in out:
        return {"state": "install_failed", "message": out.strip()[:200]}
    return {"state": "installed", "package": package}


async def async_install_apps(
    hass: HomeAssistant,
    transport: AdbTransport,
    apps: list[str],
    sources: dict[str, str] | None = None,
) -> dict[str, dict[str, str]]:
    """Install every requested app, one at a time (ADB is serial)."""
    results: dict[str, dict[str, str]] = {}
    for app in apps:
        results[app] = await async_install(hass, transport, app, sources)
    return results
