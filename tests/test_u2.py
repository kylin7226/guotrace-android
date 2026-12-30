"""uiautomator2 fast path helpers and CLI XML extraction."""

import pytest

from custom_components.guotrace_android.adb import FakeTransport
from custom_components.guotrace_android.engine import SyncEngine
from custom_components.guotrace_android.u2 import U2Service, extract_xml
from custom_components.guotrace_android.uixml import clean_text, parse_dump


def test_extract_xml_from_tty_output():
    raw = "UI hierchary dumped to: /dev/tty\n<hierarchy><node text='a'/></hierarchy>\n"
    assert extract_xml(raw) == "<hierarchy><node text='a'/></hierarchy>"
    assert extract_xml("no xml here") == ""


def test_clean_text_strips_zero_width():
    assert clean_text("包裹\u200b  \ufeff状态") == "包裹 状态"
    assert clean_text("  a\n\tb  ") == "a b"


def test_parse_dump_cleans_text():
    xml = ('<hierarchy><node text="包\u200b裹" bounds="[0,0][10,10]"/></hierarchy>')
    nodes = parse_dump(xml)
    assert nodes[1].text == "包裹"


async def test_u2_dump_uses_rpc():
    transport = FakeTransport(["<hierarchy><node text='x'/></hierarchy>"])
    service = U2Service(transport)
    assert await service.ping()
    xml = await service.dump()
    assert xml == "<hierarchy><node text='x'/></hierarchy>"


async def test_engine_records_crash(cainiao_xml, monkeypatch):
    transport = FakeTransport([])
    transport.logcat = "FATAL EXCEPTION: main\nProcess: com.cainiao.wireless"

    async def broken(transport, app):
        return []

    engine = SyncEngine(transport, ["cainiao"])

    async def boom(app):
        raise TimeoutError

    monkeypatch.setattr(engine, "collect_app", boom)
    snapshot = await engine.sync()
    assert snapshot.state == "partial"
    assert engine.sync_log[0]["crash"] is True
    assert "崩溃" in snapshot.message


def test_parse_screen_size():
    from custom_components.guotrace_android.apps import parse_screen_size
    assert parse_screen_size("Physical size: 1080x1920") == (1080, 1920)
    assert parse_screen_size(
        "Physical size: 1080x1920\nOverride size: 720x1280") == (720, 1280)
    assert parse_screen_size("") == (1080, 1920)
