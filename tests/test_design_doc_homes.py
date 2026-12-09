"""A module is drawn as a box of its own on its home design doc only.

``.claude/skills/design-creator/homes.md`` names the one design doc each module
is drawn in with its parts and all its relations; every other page draws it
as an endpoint, styled with ``classDef endpoint``. Two pages that both draw
a module as their own describe it twice, and the two drift apart.

Only the pages written to the current skill are checked: a page with a
``### Rules`` section and no ``### Promises``. The pages still in the older
form style no endpoints, so their own boxes cannot be told apart.
"""

from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DESIGN_ROOT = PROJECT_ROOT / "docs" / "design"
HOMES = PROJECT_ROOT / ".claude" / "skills" / "design-creator" / "homes.md"

_FENCE = re.compile(r"^```mermaid\n(.*?)^```", re.S | re.M)
_HOME_ROW = re.compile(r"^\| `([^`]+)` \| ([^|]*) \|", re.M)
_NODE = re.compile(r"^\s*(\w+)\[\"?(.*?)\"?\]\s*$")
_ENDPOINT_CLASS = re.compile(r"^\s*class\s+([\w,\s]+?)\s+endpoint\s*$")
# A box labelled with a module path: "widgeting/<br>widget.py" or "menus/model.py".
_MODULE_LABEL = re.compile(r"^[\w/]+\.py$")


def _homes() -> dict[str, str]:
    return {module: home.strip() for module, home in _HOME_ROW.findall(HOMES.read_text(encoding="utf-8"))}


def _migrated_pages() -> list[Path]:
    pages = []
    for path in sorted(DESIGN_ROOT.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        if "\n### Rules\n" in text and "\n### Promises\n" not in text:
            pages.append(path)
    return pages


def _own_modules(text: str) -> set[str]:
    own: set[str] = set()
    for block in _FENCE.findall(text):
        lines = block.splitlines()
        if not lines or not lines[0].startswith("flowchart"):
            continue
        labels: dict[str, str] = {}
        endpoints: set[str] = set()
        for line in lines[1:]:
            node = _NODE.match(line)
            if node:
                labels[node.group(1)] = node.group(2).replace("<br>", "")
            styled = _ENDPOINT_CLASS.match(line)
            if styled:
                endpoints.update(name.strip() for name in styled.group(1).split(","))
        for node_id, label in labels.items():
            if node_id not in endpoints and _MODULE_LABEL.match(label):
                own.add(label)
    return own


def test_homes_table_is_found() -> None:
    assert _homes(), f"no rows read from {HOMES}"
    assert _migrated_pages(), f"no design doc in the current form under {DESIGN_ROOT}"


def test_each_own_box_is_drawn_on_its_home() -> None:
    homes = _homes()
    wrong: list[str] = []
    for page in _migrated_pages():
        for module in sorted(_own_modules(page.read_text(encoding="utf-8"))):
            home = homes.get(module)
            if home != page.stem:
                wrong.append(f"{page.name}: {module} is drawn as its own box; its home is {home or 'none'}")
    assert not wrong, "\n".join(wrong)
