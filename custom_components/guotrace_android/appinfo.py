"""App inventory over ADB: installed packages, version and foreground state."""

from __future__ import annotations

import re

from .adb import AdbTransport
from .const import APPS

_PACKAGE_RE = re.compile(r"^package:(\S+)", re.M)
_VERSION_NAME_RE = re.compile(r"versionName=(\S+)")
_VERSION_CODE_RE = re.compile(r"versionCode=(\d+)")
_RESUMED_RE = re.compile(r"mResumedActivity.*?u0\w*\s+([^\s/]+)/")
_FOCUS_RE = re.compile(r"mCurrentFocus=Window\{\S+\s+(?:u\d+\s+)?([^\s/]+)/")


def parse_packages(output: str) -> set[str]:
    return set(_PACKAGE_RE.findall(output or ""))


def parse_version(output: str) -> dict[str, str]:
    name = _VERSION_NAME_RE.search(output or "")
    code = _VERSION_CODE_RE.search(output or "")
    return {"version": name.group(1) if name else "",
            "version_code": code.group(1) if code else ""}


def parse_focus(output: str) -> str:
    for pattern in (_RESUMED_RE, _FOCUS_RE):
        match = pattern.search(output or "")
        if match:
            return match.group(1)
    return ""


async def collect_app_infos(transport: AdbTransport,
                            apps: list[str]) -> dict[str, dict[str, str]]:
    """One inventory pass: installed set, per-app version, foreground package."""
    installed = parse_packages(await transport.shell("pm list packages -3"))
    focus = parse_focus(await transport.shell(
        "dumpsys activity activities | grep -m1 mResumedActivity"))
    infos: dict[str, dict[str, str]] = {}
    for app in apps:
        package = APPS.get(app, {}).get("package", "")
        if not package or package not in installed:
            infos[app] = {"installed": "no", "version": "", "state": "missing"}
            continue
        version = parse_version(await transport.shell(
            f"dumpsys package {package} | grep -E 'versionName|versionCode'"))
        infos[app] = {
            "installed": "yes",
            "version": version["version"],
            "version_code": version["version_code"],
            "state": "foreground" if focus == package else "background",
        }
    return infos
