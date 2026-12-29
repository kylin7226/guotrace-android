from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def cainiao_xml() -> str:
    return (FIXTURES / "cainiao.xml").read_text("utf-8")


@pytest.fixture
def pdd_xml() -> str:
    return (FIXTURES / "pdd.xml").read_text("utf-8")


@pytest.fixture
def jd_xml() -> str:
    return (FIXTURES / "jd.xml").read_text("utf-8")


@pytest.fixture
def sf_xml() -> str:
    return (FIXTURES / "sf.xml").read_text("utf-8")


@pytest.fixture
def login_xml() -> str:
    return (FIXTURES / "login.xml").read_text("utf-8")


@pytest.fixture
def notify_text() -> str:
    return (FIXTURES / "notify.txt").read_text("utf-8")
