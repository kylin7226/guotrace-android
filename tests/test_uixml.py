from custom_components.guotrace_android.uixml import (
    find_any, find_by_resource_id, parse_dump,
)


def test_parse_dump(cainiao_xml):
    nodes = parse_dump(cainiao_xml)
    assert len(nodes) > 5
    assert find_by_resource_id(nodes, "tab_package")[0].text == "包裹"


def test_find_any_priority(cainiao_xml):
    nodes = parse_dump(cainiao_xml)
    found = find_any(nodes, {"resource_id": "tv_mail_no"})
    assert found and found[0].text == "75123456789012"
    found = find_any(nodes, {"text_contains": "取件码"})
    assert found and "8-3-2145" in found[0].text


def test_parse_dump_broken():
    assert parse_dump("<not-xml") == []
