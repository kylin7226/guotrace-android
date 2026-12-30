"""Parse uiautomator XML window dumps into a flat node list."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

_ZERO_WIDTH = re.compile(r"[\u200b-\u200f\ufeff\u202a-\u202e\u2060]")
_SPACES = re.compile(r"\s+")


def clean_text(value: str) -> str:
    """Strip invisible chars and collapse whitespace before matching."""
    return _SPACES.sub(" ", _ZERO_WIDTH.sub("", str(value or ""))).strip()


@dataclass
class UiNode:
    cls: str
    resource_id: str
    text: str
    content_desc: str
    bounds: tuple[int, int, int, int]
    children: list["UiNode"]
    parent: "UiNode | None" = None

    @property
    def center(self) -> tuple[int, int]:
        left, top, right, bottom = self.bounds
        return ((left + right) // 2, (top + bottom) // 2)

    def subtree(self) -> list["UiNode"]:
        out: list[UiNode] = [self]
        for child in self.children:
            out.extend(child.subtree())
        return out

    def row_container(self) -> "UiNode":
        """Nearest ancestor that looks like a list row; falls back to parent."""
        node = self.parent
        best = self.parent
        while node is not None:
            if "_item" in node.resource_id or "item" in node.resource_id:
                return node
            best = node
            node = node.parent
        return best or self


def _parse_bounds(value: str) -> tuple[int, int, int, int]:
    # "[0,0][1080,1920]"
    parts = value.replace("][", ",").strip("[]").split(",")
    try:
        return (int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]))
    except (IndexError, ValueError):
        return (0, 0, 0, 0)


def _short_id(value: str) -> str:
    # "com.cainiao.wireless:id/tab_package" -> "tab_package"
    return value.split("/", 1)[1] if "/" in value else value


def parse_dump(xml_text: str) -> list[UiNode]:
    """Parse a uiautomator dump; returns a flat list, document order."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    nodes: list[UiNode] = []

    def walk(element: ET.Element, parent: "UiNode | None" = None) -> "UiNode":
        node = UiNode(
            cls=element.get("class", ""),
            resource_id=_short_id(element.get("resource-id", "")),
            text=clean_text(element.get("text", "")),
            content_desc=clean_text(element.get("content-desc", "")),
            bounds=_parse_bounds(element.get("bounds", "")),
            children=[],
            parent=parent,
        )
        nodes.append(node)
        for child in list(element):
            node.children.append(walk(child, node))
        return node

    walk(root)
    return nodes


def find_by_resource_id(nodes: list[UiNode], resource_id: str) -> list[UiNode]:
    return [node for node in nodes if node.resource_id == resource_id]


def find_by_text(nodes: list[UiNode], text: str, *, contains: bool = False) -> list[UiNode]:
    text = clean_text(text)
    if contains:
        return [node for node in nodes if text and text in node.text]
    return [node for node in nodes if node.text == text]


def find_by_desc(nodes: list[UiNode], desc: str, *, contains: bool = False) -> list[UiNode]:
    desc = clean_text(desc)
    if contains:
        return [node for node in nodes if desc and desc in node.content_desc]
    return [node for node in nodes if node.content_desc == desc]


def find_any(nodes: list[UiNode], selector: dict[str, str]) -> list[UiNode]:
    """Resolve one selector spec: resource_id > text > content_desc > text_contains."""
    if selector.get("resource_id"):
        found = find_by_resource_id(nodes, selector["resource_id"])
        if found:
            return found
    if selector.get("text"):
        found = find_by_text(nodes, selector["text"])
        if found:
            return found
    if selector.get("content_desc"):
        found = find_by_desc(nodes, selector["content_desc"])
        if found:
            return found
    if selector.get("text_contains"):
        return find_by_text(nodes, selector["text_contains"], contains=True)
    return []

