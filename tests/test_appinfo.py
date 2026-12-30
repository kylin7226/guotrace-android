"""App inventory parsing."""

from custom_components.guotrace_android.appinfo import (
    parse_focus,
    parse_packages,
    parse_version,
)


def test_parse_packages():
    out = "package:com.cainiao.wireless\npackage:com.kuaidi100.manager\n"
    assert parse_packages(out) == {"com.cainiao.wireless", "com.kuaidi100.manager"}
    assert parse_packages("") == set()


def test_parse_version():
    out = "    versionCode=123 minSdk=21\n    versionName=8.9.0"
    assert parse_version(out) == {"version": "8.9.0", "version_code": "123"}


def test_parse_focus():
    assert parse_focus(
        "mResumedActivity: ActivityRecord{u0s0 com.sf.sjpi/.MainActivity}") \
        == "com.sf.sjpi"
    assert parse_focus("mCurrentFocus=Window{abc u0 com.jd.mall/com.jd.mall.Main}") \
        == "com.jd.mall"
    assert parse_focus("mCurrentFocus=Window{abc com.jd.mall/com.jd.mall.Main}") \
        == "com.jd.mall"
    assert parse_focus("no focus") == ""


async def test_collect_app_infos_reports_version_and_state():
    from custom_components.guotrace_android.adb import FakeTransport
    from custom_components.guotrace_android.appinfo import collect_app_infos

    transport = FakeTransport([])
    transport.foreground = "com.cainiao.wireless"
    infos = await collect_app_infos(transport, ["cainiao", "jd", "unknown"])
    assert infos["cainiao"]["state"] == "foreground"
    assert infos["cainiao"]["version"] == "8.9.0"
    assert infos["cainiao"]["version_code"] == "123"
    assert infos["jd"]["state"] == "background"
    assert infos["unknown"]["state"] == "missing"
    assert any("grep -E 'versionName|versionCode'" in c for c in transport.commands)
