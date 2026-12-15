"""A module is drawn as a box of its own on its home design doc only.

``.claude/skills/design-creator/homes.md`` names the one design doc each module
is drawn in with its parts and all its relations; every other page draws it
as an endpoint, styled with ``classDef endpoint``. Two pages that both draw
a module as their own describe it twice, and the two drift apart. A module
whose home is a page is drawn there, as an own box or named in the row of
one; a rewrite that stops drawing it leaves a home that describes nothing.
A module named in the row of an own box is that box's part, so its home
is that page too. A package row homes every module under it that has no row
of its own, and is drawn where one of those modules is.

A story whose boxes are all homed elsewhere belongs on the page that homes
its central module, so each diagram of a module page draws a module homed
on it. A concept page, listed in ``homes.md``, states a promise kept on paths
through other pages' modules, and is exempt.

Only the pages written to the current skill are checked: a page that styles
its endpoints and has no ``### Promises``. The pages still in the older form
style no endpoints, so their own boxes cannot be told apart.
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
# A box labelled with a module path: "widgeting/<br>widget.py", "menus/model.py" or a page's static file.
_MODULE_LABEL = re.compile(r"^[\w/]+\.(?:py|mjs|html)$")


def _homes() -> dict[str, str]:
    return {module: home.strip() for module, home in _HOME_ROW.findall(HOMES.read_text(encoding="utf-8"))}


def _home_of(module: str, homes: dict[str, str]) -> str | None:
    """The module's own row, else the row of the longest package holding it."""
    if module in homes:
        return homes[module]
    packages = [key for key in homes if key.endswith("/") and module.startswith(key)]
    return homes[max(packages, key=len)] if packages else None


def _is_drawn(key: str, drawn: set[str], homes: dict[str, str]) -> bool:
    if not key.endswith("/"):
        return key in drawn
    return any(module.startswith(key) and _home_of(module, homes) == homes[key] for module in drawn - homes.keys())


_CONCEPT_ITEM = re.compile(r"^- ([A-Z_]+)$", re.M)


def _concept_pages() -> set[str]:
    return set(_CONCEPT_ITEM.findall(HOMES.read_text(encoding="utf-8")))


def _flowchart_modules(text: str) -> list[set[str] | None]:
    """The modules each flowchart's endpoints name, or ``None`` for one with a box of the page's own."""
    rows = {first.strip(): rest for first, rest in _ROW.findall(text)}
    charts: list[set[str] | None] = []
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
        if set(labels) - endpoints:
            charts.append(None)
            continue
        modules: set[str] = set()
        for label in labels.values():
            if _MODULE_LABEL.match(label):
                modules.add(label)
            elif label in rows:
                modules.update(_CODE.findall(rows[label]))
        charts.append(modules)
    return charts


def _migrated_pages() -> list[Path]:
    pages = []
    for path in sorted(DESIGN_ROOT.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        if "classDef endpoint" in text and "\n### Promises\n" not in text:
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


_ROW = re.compile(r"^\| ([^|]+?) \| (.*) \|$", re.M)
_CODE = re.compile(r"`([\w/]+\.(?:py|mjs|html))`")


def _own_role_labels(text: str) -> set[str]:
    """The labels of the subject's own boxes that stand for several modules."""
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
        own.update(label for node_id, label in labels.items() if node_id not in endpoints)
    return {label for label in own if not _MODULE_LABEL.match(label)}


def _drawn_modules(text: str) -> set[str]:
    own = _own_modules(text)
    roles = _own_role_labels(text)
    drawn = set(own)
    for first, rest in _ROW.findall(text):
        cell = first.strip()
        if "|" in rest:
            continue  # a Platforms row, whose cells name other pages' modules
        if cell in roles or cell.strip("`") in own:
            drawn.update(_CODE.findall(rest))
    return drawn


def test_homes_table_is_found() -> None:
    assert _homes(), f"no rows read from {HOMES}"
    assert _migrated_pages(), f"no design doc in the current form under {DESIGN_ROOT}"


def test_each_own_box_is_drawn_on_its_home() -> None:
    homes = _homes()
    wrong: list[str] = []
    for page in _migrated_pages():
        for module in sorted(_own_modules(page.read_text(encoding="utf-8"))):
            home = _home_of(module, homes)
            if home != page.stem:
                wrong.append(f"{page.name}: {module} is drawn as its own box; its home is {home or 'none'}")
    assert not wrong, "\n".join(wrong)


def test_each_module_in_an_own_row_is_homed_there() -> None:
    homes = _homes()
    wrong: list[str] = []
    for page in _migrated_pages():
        for module in sorted(_drawn_modules(page.read_text(encoding="utf-8"))):
            home = _home_of(module, homes)
            if home != page.stem:
                wrong.append(f"{page.name}: {module} is named in the row of an own box; its home is {home or 'none'}")
    assert not wrong, "\n".join(wrong)


def test_each_module_homed_on_a_page_is_drawn_there() -> None:
    homes = _homes()
    pages = {page.stem: page for page in _migrated_pages()}
    missing: list[str] = []
    for module, home in sorted(homes.items()):
        page = pages.get(home)
        if page is None:
            continue
        if not _is_drawn(module, _drawn_modules(page.read_text(encoding="utf-8")), homes):
            missing.append(f"{page.name}: {module} has its home here and is drawn in no own box")
    assert not missing, "\n".join(missing)


def test_concept_pages_are_found() -> None:
    concepts = _concept_pages()
    assert concepts, f"no concept page listed in {HOMES}"
    missing = sorted(name for name in concepts if not (DESIGN_ROOT / f"{name}.md").exists())
    assert not missing, f"concept pages listed in {HOMES.name} with no page: {missing}"


def test_each_diagram_of_a_module_page_draws_a_module_homed_there() -> None:
    homes = _homes()
    concepts = _concept_pages()
    wrong: list[str] = []
    for page in _migrated_pages():
        if page.stem in concepts:
            continue
        for index, modules in enumerate(_flowchart_modules(page.read_text(encoding="utf-8")), start=1):
            if modules is not None and not any(_home_of(module, homes) == page.stem for module in modules):
                wrong.append(f"{page.name}: flowchart {index} draws no module homed on the page")
    assert not wrong, "\n".join(wrong)
