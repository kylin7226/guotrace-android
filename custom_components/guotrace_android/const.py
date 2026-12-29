"""Constants for the GuoTrace Android integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "guotrace_android"
NAME = "裹迹 Android"
VERSION = "0.1.0"

PLATFORMS = ["sensor"]

CONF_HOST = "host"
CONF_PORT = "port"
CONF_APPS = "apps"
CONF_POLL_INTERVAL = "poll_interval"
CONF_COURIER_SERVICE = "courier_service"
CONF_COURIER_CUSTOMER = "courier_customer"
CONF_COURIER_API_KEY = "courier_api_key"
CONF_APK_SOURCES = "apk_sources"

COURIER_SERVICES = {"kuaidi100": "快递100", "kdniao": "快递鸟 1002",
                    "kdniao_8001": "快递鸟 8001"}

DEFAULT_HOST = "core-redroid"
DEFAULT_PORT = 5555
DEFAULT_POLL_INTERVAL = 15
MIN_POLL_INTERVAL = 5
MAX_POLL_INTERVAL = 1440
UPDATE_INTERVAL = timedelta(minutes=DEFAULT_POLL_INTERVAL)

APP_CAINIAO = "cainiao"
APP_PDD = "pdd"
APP_JD = "jd"
APP_SF = "sf"
APP_FENGCHAO = "fengchao"
APP_KUAIDI100 = "kuaidi100"

APPS: dict[str, dict[str, str]] = {
    APP_CAINIAO: {"name": "菜鸟", "package": "com.cainiao.wireless"},
    APP_PDD: {"name": "拼多多", "package": "com.xunmeng.pinduoduo"},
    APP_JD: {"name": "京东", "package": "com.jingdong.app.mall"},
    APP_SF: {"name": "顺丰速运+", "package": "com.sf.sjpi"},
    APP_FENGCHAO: {"name": "丰巢", "package": "com.fcbox.hiveconsumer"},
    APP_KUAIDI100: {"name": "快递100", "package": "com.kuaidi100.manager"},
}
DEFAULT_APPS = [APP_CAINIAO, APP_PDD, APP_JD, APP_SF]

# Default APK download sources (overridable via options).
APK_SOURCES: dict[str, str] = {
    APP_CAINIAO: "https://www.apkcombo.com/android/app/com.cainiao.wireless",
    APP_PDD: "https://www.apkcombo.com/android/app/com.xunmeng.pinduoduo",
    APP_JD: "https://www.apkcombo.com/android/app/com.jingdong.app.mall",
    APP_SF: "https://www.apkcombo.com/android/app/com.sf.sjpi",
    APP_FENGCHAO: "https://www.apkcombo.com/android/app/com.fcbox.hiveconsumer",
    APP_KUAIDI100: "https://www.apkcombo.com/android/app/com.kuaidi100.manager",
}

DATA_COORDINATORS = "coordinators"
DATA_WEBSOCKET_REGISTERED = "websocket_registered"
DATA_COURIER = "courier"
DATA_ORGANIZER = "organizer"

EVENT_UPDATED = f"{DOMAIN}_updated"
EVENT_PARCEL_CHANGED = f"{DOMAIN}_parcel_changed"
WS_TYPE_PACKAGES = f"{DOMAIN}/packages"
WS_TYPE_ORGANIZER = f"{DOMAIN}/organizer"
WS_TYPE_SUPPLEMENT = f"{DOMAIN}/supplement"

# Per-app shell timeout (seconds) for one full collection pass.
APP_TIMEOUT = 30
# APK download size cap (bytes).
MAX_APK_BYTES = 200 * 1024 * 1024
# Extra pages to scroll beyond the first dump.
MAX_PAGES = 3
# Notification poll interval (seconds).
NOTIFY_INTERVAL = 60
