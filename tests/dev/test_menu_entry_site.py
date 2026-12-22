"""A menu bar's widgets point at the ``MenuEntry(...)`` that declared them, through edits made since."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Iterator, List, Optional

import pytest

from nuiitivet._interaction.perception import ancestors
from nuiitivet.dev import source
from nuiitivet.dev.reloader import Reloader
from nuiitivet.material.menu import MenuItem
from nuiitivet.material.text import Text
from nuiitivet.menubar.bar import MenuBarWidget, _MenuBarTopItem
from nuiitivet.testing.harness import AppHarness

_MODULE = "menu_site_app"

_APP = '''\
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menus.model import MenuEntry


def menu() -> MenuBar:
    return MenuBar([
        MenuEntry("File", submenu=[
            MenuEntry("Open...", on_select=lambda: None),
        ]),
    ])
'''

_OPEN = 'MenuEntry("Open...", on_select=lambda: None)'
_FILE = 'MenuEntry("File", submenu=['


class _Project:
    """The app's module on disk, imported with capture on, and the reloader watching it."""

    def __init__(self, root: Path) -> None:
        self.path = root / f"{_MODULE}.py"
        self.path.write_text(_APP, encoding="utf-8")
        self.reloader = Reloader(root)
        self.harnesses: List[AppHarness] = []

    def load(self) -> ModuleType:
        module = importlib.import_module(_MODULE)
        self.reloader.track()
        return module

    def open(self, model: Any) -> AppHarness:
        """Show ``model`` in a window and open its "File" menu."""
        harness = AppHarness(Text("content"), size=(800, 600), menu=model)
        self.harnesses.append(harness)
        harness.click(label="File")
        return harness

    def edit(self, old: str, new: str) -> None:
        text = self.path.read_text(encoding="utf-8")
        assert old in text
        self.path.write_text(text.replace(old, new), encoding="utf-8")

    def line_of(self, snippet: str) -> int:
        """The 1-based line of the file that holds ``snippet``."""
        lines = self.path.read_text(encoding="utf-8").splitlines()
        (found,) = [index + 1 for index, line in enumerate(lines) if snippet in line]
        return found


@pytest.fixture
def project(tmp_path: Path) -> Iterator[_Project]:
    made = _Project(tmp_path)
    sys.path.insert(0, str(tmp_path))
    source.install(tmp_path)
    try:
        yield made
    finally:
        for harness in reversed(made.harnesses):
            harness.close()
        source.uninstall()
        sys.path.remove(str(tmp_path))
        sys.modules.pop(_MODULE, None)


def _enclosing(node: Any, kind: type) -> Any:
    for candidate in (node, *ancestors(node)):
        if isinstance(candidate, kind):
            return candidate
    raise AssertionError(f"no {kind.__name__} above {node!r}")


def _item(harness: AppHarness, label: str) -> MenuItem:
    return _enclosing(harness.get(label=label).widget, MenuItem)


def _title(harness: AppHarness, label: str) -> _MenuBarTopItem:
    bar = next(node for node in ancestors(harness.get(label=label).widget) if isinstance(node, MenuBarWidget))
    return next(top for top in bar._top_widgets.values() if top._item.resolved_label() == label)


def _direct_line(node: Any, file: Path) -> Optional[int]:
    """The line of the first frame of ``node``'s site, when it is a direct frame in ``file``."""
    site = source.site_of(node)
    if not site or not site[0].direct or Path(site[0].file).resolve() != file.resolve():
        return None
    return site[0].line


def test_a_popup_item_names_the_entry_that_declared_it(project: _Project) -> None:
    harness = project.open(project.load().menu())

    assert _direct_line(_item(harness, "Open..."), project.path) == project.line_of(_OPEN)


def test_a_jump_from_a_popup_items_label_opens_the_entry(project: _Project) -> None:
    harness = project.open(project.load().menu())

    targets = source.jump_targets(harness.get(label="Open...").widget)

    assert project.line_of(_OPEN) in [target.line for target in targets]


def test_a_top_level_title_names_the_entry_that_declared_it(project: _Project) -> None:
    harness = project.open(project.load().menu())

    assert _direct_line(_title(harness, "File"), project.path) == project.line_of(_FILE)


def test_an_entry_is_a_place_to_jump_to_and_no_call_a_layout_edit_rewrites(project: _Project) -> None:
    """The ``MenuEntry(...)`` call builds no widget: an edit of the item's padding must not land on it."""
    harness = project.open(project.load().menu())
    item = _item(harness, "Open...")

    assert _direct_line(item, project.path) == project.line_of(_OPEN)
    assert source.construction_frame(item) is None


def test_a_body_edit_above_the_menu_moves_the_sites_with_it(project: _Project) -> None:
    harness = project.open(project.load().menu())

    project.edit("    return MenuBar([", "    note = 1\n    note += 1\n    return MenuBar([")
    result = project.reloader.reload()

    assert result.patched == [_MODULE]
    assert _direct_line(_item(harness, "Open..."), project.path) == project.line_of(_OPEN)
    assert _direct_line(_title(harness, "File"), project.path) == project.line_of(_FILE)


def test_an_edit_that_reexecutes_the_module_moves_the_sites_with_it(project: _Project) -> None:
    harness = project.open(project.load().menu())

    project.edit("from nuiitivet.menubar", "import os\nimport sys\nfrom nuiitivet.menubar")
    result = project.reloader.reload()

    assert result.reloaded == [_MODULE]
    assert _direct_line(_item(harness, "Open..."), project.path) == project.line_of(_OPEN)


def test_an_edit_of_the_entrys_line_drops_its_frame(project: _Project) -> None:
    harness = project.open(project.load().menu())
    item = _item(harness, "Open...")
    old_line = project.line_of(_OPEN)
    assert _direct_line(item, project.path) == old_line

    project.edit(_OPEN, 'MenuEntry("Open a file...", on_select=lambda: None)')
    project.reloader.reload()

    site = source.site_of(item)
    assert all(not frame.direct for frame in site)
    assert old_line not in [frame.line for frame in site if Path(frame.file).resolve() == project.path.resolve()]
    assert _direct_line(_title(harness, "File"), project.path) == project.line_of(_FILE)


def test_a_deleted_entry_line_drops_its_frame(project: _Project) -> None:
    harness = project.open(project.load().menu())
    item = _item(harness, "Open...")
    assert _direct_line(item, project.path) == project.line_of(_OPEN)

    project.edit(f"            {_OPEN},\n", "")
    project.reloader.reload()

    assert all(not frame.direct for frame in source.site_of(item))


def test_a_site_captured_while_the_new_text_runs_is_not_moved_again(project: _Project) -> None:
    """A module-level entry is made anew while its module re-executes, on the new text."""
    project.path.write_text(_APP + '\nTOP = MenuEntry("Top", on_select=lambda: None)\n', encoding="utf-8")
    project.load()

    project.edit("from nuiitivet.menubar", "import os\nfrom nuiitivet.menubar")
    project.edit('"Top"', '"Top!"')
    project.reloader.reload()

    entry = sys.modules[_MODULE].TOP
    assert _direct_line(entry, project.path) == project.line_of('TOP = MenuEntry("Top!"')


_LATE = '''
X = 1


def late() -> MenuEntry:
    return MenuEntry("Late", on_select=lambda: None)
'''


def test_a_function_a_failed_reload_left_on_the_old_text_is_read_through_the_edit(project: _Project) -> None:
    """The re-execution stops before ``def late``, so ``late`` still runs the code of the old text."""
    project.path.write_text(_APP + _LATE, encoding="utf-8")
    module = project.load()

    project.edit("from nuiitivet.menubar", "import os\nimport sys\nfrom nuiitivet.menubar")
    project.edit("X = 1", "X = undefined_name")
    with pytest.raises(NameError):
        project.reloader.reload()

    entry = module.late()
    assert _direct_line(entry, project.path) == project.line_of('MenuEntry("Late"')
