"""Installer: APK download stub, push and pm install over the transport."""

import pytest

from custom_components.guotrace_android import installer
from custom_components.guotrace_android.adb import FakeTransport
from custom_components.guotrace_android.const import APK_SOURCES, APPS


@pytest.fixture
def transport():
    return FakeTransport([])


@pytest.fixture
def fake_download(monkeypatch):
    async def fake(url):
        return b"PK\x03\x04fake-apk"
    monkeypatch.setattr(installer, "download_apk", fake)
    return fake


async def test_install_pushes_and_installs(transport, fake_download):
    result = await installer.async_install(None, transport, "cainiao")
    assert result["state"] == "installed"
    assert result["package"] == "com.cainiao.wireless"
    assert any(cmd.startswith("push") for cmd in transport.commands)
    assert any(cmd.startswith("pm install -r") for cmd in transport.commands)


async def test_install_all_apps(transport, fake_download):
    results = await installer.async_install_apps(None, transport, ["cainiao", "sf"])
    assert results["cainiao"]["state"] == "installed"
    assert results["sf"]["state"] == "installed"


async def test_install_download_failure(transport, monkeypatch):
    async def boom(url):
        raise OSError("timeout")
    monkeypatch.setattr(installer, "download_apk", boom)
    result = await installer.async_install(None, transport, "jd")
    assert result["state"] == "download_failed"


def test_every_app_has_source():
    for app in APPS:
        assert app in APK_SOURCES


def test_parse_apk_sources():
    assert installer.parse_apk_sources('{"cainiao": "https://x/a.apk", "bad": "ftp://x"}') \
        == {"cainiao": "https://x/a.apk"}
    assert installer.parse_apk_sources({"sf": "http://x/s.apk", "jd": "javascript:1"}) \
        == {"sf": "http://x/s.apk"}
    assert installer.parse_apk_sources("not json") == {}
    assert installer.parse_apk_sources("") == {}


async def test_install_uses_override_source(transport, monkeypatch):
    seen = {}

    async def fake(url):
        seen["url"] = url
        return b"PK\x03\x04apk"
    monkeypatch.setattr(installer, "download_apk", fake)
    result = await installer.async_install(
        None, transport, "cainiao", {"cainiao": "https://mirror/a.apk"})
    assert result["state"] == "installed"
    assert seen["url"] == "https://mirror/a.apk"
    assert any(cmd.startswith("rm -f /data/local/tmp/") for cmd in transport.commands)
