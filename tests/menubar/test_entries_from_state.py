"""Menus whose entries come from a State: the model, and the in-app bar that follows it."""

from __future__ import annotations

import logging
import time
from typing import Any, List, Optional, Sequence, cast

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.material.buttons import Button
from nuiitivet.material.menu import Menu
from nuiitivet.material.text import Text
from nuiitivet.menubar.bar import MenuBarWidget
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menubar.slots import MenuBarArea
from nuiitivet.menus.model import MenuEntry
from nuiitivet.modifiers.visible import visible
from nuiitivet.observable import State


def _entry(label: str, record: Optional[List[str]] = None, **kwargs: Any) -> MenuEntry:
    return MenuEntry(label, on_select=lambda: record.append(label) if record is not None else None, **kwargs)


def _entries(labels: Sequence[str], record: Optional[List[str]] = None) -> List[MenuEntry]:
    return [_entry(label, record) for label in labels]


def _recent(names: State[List[str]], record: Optional[List[str]] = None) -> Any:
    """The entries of an Open Recent menu: new objects at each change of ``names``."""
    return names.map(lambda current: _entries(current, record))


def _bar(app: Any) -> MenuBarWidget:
    bar = app.window._menubar_controller.active_slot().bar
    assert isinstance(bar, MenuBarWidget)
    return bar


def _focused_label(app: Any) -> Optional[str]:
    node = app.window._focused_node
    if node is None:
        return None
    label = getattr(node.owner, "label", None)
    return label if label is not None else node.owner._item.resolved_label()


def _let_submenus_tick(app: Any) -> None:
    """Pass the time in which a submenu notices that nothing designates it, and closes."""
    for _ in range(4):
        time.sleep(0.04)
        app.clock.pump()
        app.settle()


# ---- Model --------------------------------------------------------------------


def test_the_entries_are_read_from_the_state() -> None:
    names = State(["a"])
    recent = MenuEntry("Recent", submenu=_recent(names))
    model = MenuBar(State([recent]))

    names.value = ["a", "b"]

    assert model.resolved_items() == (recent,)
    assert [entry.resolved_label() for entry in recent.resolved_submenu()] == ["a", "b"]


def test_an_entry_with_an_empty_submenu_is_disabled() -> None:
    names: State[List[str]] = State([])
    recent = MenuEntry("Recent", submenu=_recent(names))
    assert not recent.resolved_enabled()

    names.value = ["a"]
    assert recent.resolved_enabled()

    assert not MenuEntry("Recent", submenu=[]).resolved_enabled()


@pytest.mark.parametrize("wrap", [list, State])
def test_a_list_of_something_else_is_refused(wrap: Any) -> None:
    with pytest.raises(TypeError, match="MenuEntry"):
        MenuBar(wrap(["File"]))
    with pytest.raises(TypeError, match="MenuEntry"):
        MenuEntry("Recent", submenu=wrap(["a.txt"]))


def test_the_window_menu_cannot_be_assigned(nuiitivet_app: Any) -> None:
    model = MenuBar([MenuEntry("File", submenu=_entries(["Open"]))])
    app = nuiitivet_app(Text("content"), size=(400, 300), menu=model)

    with pytest.raises(AttributeError):
        app.window.menu = MenuBar([])

    assert app.window.menu is model


# ---- The bar follows ------------------------------------------------------------


async def test_titles_are_added_and_removed(nuiitivet_app: Any) -> None:
    file, edit = MenuEntry("File", submenu=_entries(["Open"])), MenuEntry("Edit", submenu=_entries(["Undo"]))
    items = State([file])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar(items))

    items.value = [file, edit]
    app.settle()
    app.click(label="Edit")
    assert app.query(label="Undo") is not None
    app.key("escape")
    await app.idle()

    items.value = [edit]
    app.settle()
    assert app.query(label="File") is None
    app.click(label="Edit")
    assert app.query(label="Undo") is not None


def test_a_menu_holds_the_entries_of_the_moment_it_opens(nuiitivet_app: Any) -> None:
    record: List[str] = []
    names = State(["a"])
    model = MenuBar([MenuEntry("Recent", submenu=_recent(names, record))])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)

    names.value = ["b"]
    app.settle()
    app.click(label="Recent")
    assert app.query(label="a") is None
    app.click(label="b")

    assert record == ["b"]


def test_a_shortcut_comes_and_goes_with_its_entry(nuiitivet_app: Any) -> None:
    record: List[str] = []
    save = _entry("Save", record, shortcut="Accel+S")
    commands: State[List[MenuEntry]] = State([_entry("Open", record)])
    more = MenuEntry("More", submenu=commands)
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar([MenuEntry("File", submenu=[more])]))
    app.key("s", ["accel"], require_handled=False)
    assert record == []

    commands.value = [save]
    app.settle()
    app.key("s", ["accel"])
    assert record == ["Save"]

    commands.value = []
    app.settle()
    app.key("s", ["accel"], require_handled=False)
    assert record == ["Save"]


def test_a_bar_with_no_entries_takes_no_space(nuiitivet_app: Any) -> None:
    items: State[List[MenuEntry]] = State([])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar(items))
    top = app.get(label="content").rect[1]
    assert _bar(app).preferred_size()[1] == 0

    items.value = [MenuEntry("File", submenu=_entries(["Open"]))]
    app.settle()
    assert app.get(label="content").rect[1] > top

    items.value = []
    app.settle()
    assert app.get(label="content").rect[1] == top


def test_a_title_with_an_empty_menu_does_not_open(nuiitivet_app: Any) -> None:
    names: State[List[str]] = State([])
    model = MenuBar([MenuEntry("Recent", submenu=_recent(names))])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    app.click(label="Recent")
    assert _bar(app)._popup is None

    names.value = ["a"]
    app.settle()
    app.click(label="Recent")
    assert app.query(label="a") is not None


def test_a_bar_back_in_the_tree_shows_the_entries_of_now(nuiitivet_app: Any) -> None:
    items = State([MenuEntry("File", submenu=_entries(["Open"]))])
    shown = State(True)
    content = Column([MenuBarArea().modifier(visible(shown)), Text("content")])
    app = nuiitivet_app(content, size=(800, 600), menu=MenuBar(items))

    shown.value = False
    app.settle()
    items.value = [MenuEntry("View", submenu=_entries(["Zoom"]))]
    shown.value = True
    app.settle()

    assert app.query(label="File") is None
    app.click(label="View")
    assert app.query(label="Zoom") is not None


def test_entries_that_left_the_menu_are_followed_no_more(nuiitivet_app: Any) -> None:
    names = State(["a"])
    recent = MenuEntry("Recent", submenu=names.map(_entries))
    items = State([recent])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar(items))
    states = MenuEntry.tree_entry_lists(items)
    assert len(states) == 2 and all(cast(Any, state)._subs for state in states)

    items.value = [MenuEntry("File", submenu=_entries(["Open"]))]
    app.settle()

    assert len(_bar(app)._entry_subscriptions) == 1
    assert not cast(Any, states[1])._subs


def test_a_wrong_entry_leaves_the_bar_as_it_was(nuiitivet_app: Any, caplog: pytest.LogCaptureFixture) -> None:
    items: State[Any] = State([MenuEntry("File", submenu=_entries(["Open"]))])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar(items))

    with caplog.at_level(logging.ERROR):
        items.value = ["View"]
        app.settle()
    assert "menu bar" in caplog.text
    assert app.query(label="File") is not None

    items.value = [MenuEntry("View", submenu=_entries(["Zoom"]))]
    app.settle()
    assert app.query(label="View") is not None


# ---- An open menu follows -------------------------------------------------------


def _open_recent(app: Any, downs: int) -> None:
    """Open the only menu from the keyboard and walk ``downs`` items below the first."""
    app.key("tab")
    app.key("down")
    for _ in range(downs):
        app.key("down")
    app.settle()


@pytest.mark.parametrize(
    "after, expected",
    [
        (["new", "a", "b", "c"], "b"),
        (["a", "c", "d"], "c"),  # Gone: the one in its place.
        (["a"], "a"),
    ],
)
def test_an_open_menu_keeps_its_focus(nuiitivet_app: Any, after: List[str], expected: str) -> None:
    names = State(["a", "b", "c"])
    model = MenuBar([MenuEntry("Recent", submenu=_recent(names))])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    _open_recent(app, 1)
    assert _focused_label(app) == "b"

    names.value = after
    app.settle()

    popup = _bar(app)._popup
    assert isinstance(popup, Menu)
    assert [item.label for item in popup._focusable_items] == after
    assert _focused_label(app) == expected


def test_an_open_menu_stays_with_its_title(nuiitivet_app: Any) -> None:
    file, edit = MenuEntry("File", submenu=_entries(["Open"])), MenuEntry("Edit", submenu=_entries(["Undo"]))
    items = State([edit])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar(items))
    app.click(label="Edit")

    items.value = [file, edit]
    app.settle()

    popup = _bar(app)._popup
    assert popup is not None and popup.global_layout_rect is not None
    title = _bar(app)._top_widgets[1].global_layout_rect
    assert title is not None and title[0] > app.get(label="File").rect[0]
    assert popup.global_layout_rect[0] == title[0]


@pytest.mark.parametrize("how", ["gone", "empty", "disabled", "action"])
def test_an_open_menu_closes_when_there_is_nothing_to_show(nuiitivet_app: Any, how: str) -> None:
    record: List[str] = []
    replacement = {
        "gone": [],
        "empty": [MenuEntry("Edit", submenu=[])],
        "disabled": [MenuEntry("Edit", submenu=_entries(["Undo"]), enabled=False)],
        "action": [_entry("Edit", record)],
    }[how]
    file = MenuEntry("File", submenu=_entries(["Open"]))
    items = State([file, MenuEntry("Edit", submenu=_entries(["Undo"]))])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar(items))
    app.click(label="Edit")

    items.value = [file, *replacement]
    app.settle()

    assert app.query(label="Undo") is None
    assert _bar(app)._popup is None
    assert app.open_overlays == ()
    assert record == []


def test_a_focused_title_keeps_the_focus(nuiitivet_app: Any) -> None:
    file, edit = MenuEntry("File", submenu=_entries(["Open"])), MenuEntry("Edit", submenu=_entries(["Undo"]))
    items = State([file, edit])
    app = nuiitivet_app(Column([Button("Below")]), size=(800, 600), menu=MenuBar(items))
    app.key("tab")
    app.key("tab")
    assert _focused_label(app) == "Edit"

    items.value = [edit]
    app.settle()
    assert _focused_label(app) == "Edit"

    items.value = [file]
    app.settle()
    assert _focused_label(app) == "File"


def _with_submenu(enabled: State[bool], names: State[List[str]]) -> MenuBar:
    file = [_entry("Open", enabled=enabled), MenuEntry.separator(), MenuEntry("Recent", submenu=_recent(names))]
    return MenuBar([MenuEntry("File", submenu=file)])


@pytest.mark.parametrize("change", ["property", "entries"])
def test_an_open_submenu_stays_open_with_its_focus(nuiitivet_app: Any, change: str) -> None:
    enabled, names = State(True), State(["a", "b"])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_with_submenu(enabled, names))
    _open_recent(app, 1)
    app.key("right")
    app.key("down")
    app.settle()
    assert _focused_label(app) == "b"

    if change == "property":
        enabled.value = False
    else:
        names.value = ["new", "a", "b"]
    _let_submenus_tick(app)

    assert _focused_label(app) == "b"
    assert app.query(label="a") is not None
    app.key("left")
    assert _focused_label(app) == "Recent"


def test_a_submenu_that_empties_gives_the_focus_to_the_menu(nuiitivet_app: Any) -> None:
    enabled, names = State(True), State(["a", "b"])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_with_submenu(enabled, names))
    _open_recent(app, 1)
    app.key("right")
    app.settle()

    names.value = []
    _let_submenus_tick(app)

    assert app.query(label="a") is None
    assert _focused_label(app) == "Open"


def test_a_submenu_under_the_pointer_stays_open(nuiitivet_app: Any) -> None:
    enabled, names = State(True), State(["a", "b"])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_with_submenu(enabled, names))
    app.click(label="File")
    app.hover(label="Recent")
    _let_submenus_tick(app)
    assert app.query(label="a") is not None

    names.value = ["a", "b", "c"]
    _let_submenus_tick(app)

    assert app.query(label="c") is not None

    app.hover(label="Open")
    _let_submenus_tick(app)
    assert app.query(label="c") is None


def test_two_levels_of_submenus_stay_open_with_their_focus(nuiitivet_app: Any) -> None:
    names = State(["a", "b"])
    older = MenuEntry("Older", submenu=_recent(names))
    model = MenuBar([MenuEntry("File", submenu=[MenuEntry("Recent", submenu=[older])])])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    _open_recent(app, 0)
    for key in ("right", "right", "down"):
        app.key(key)
        app.settle()
    _let_submenus_tick(app)
    assert _focused_label(app) == "b"

    names.value = ["new", "a", "b"]
    _let_submenus_tick(app)

    assert _focused_label(app) == "b"
    assert app.query(label="Older") is not None


@pytest.mark.parametrize("how", ["empty", "gone"])
def test_a_closing_menu_gives_its_keyboard_focus_to_a_title(nuiitivet_app: Any, how: str) -> None:
    names = State(["a", "b"])
    recent, file = MenuEntry("Recent", submenu=_recent(names)), MenuEntry("File", submenu=_entries(["Open"]))
    items = State([recent, file])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar(items))
    _open_recent(app, 1)

    if how == "empty":
        names.value = []
    else:
        items.value = [file]
    app.settle()

    assert _bar(app)._popup is None
    assert _focused_label(app) == "File"


def test_a_submenu_under_the_pointer_stays_open_beside_a_focused_item(nuiitivet_app: Any) -> None:
    enabled, names = State(True), State(["a", "b"])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_with_submenu(enabled, names))
    _open_recent(app, 0)
    app.hover(label="Recent")
    _let_submenus_tick(app)
    assert app.query(label="a") is not None and _focused_label(app) == "Open"

    names.value = ["a", "b", "c"]
    _let_submenus_tick(app)

    assert app.query(label="c") is not None


def test_a_mapped_entry_outlives_a_change_of_its_submenu() -> None:
    recent = State(_entries(["a"]))
    names = State(["File"])
    menus = names.map(lambda now: [MenuEntry(name, submenu=recent) for name in now])
    before = menus.value

    recent.value = _entries(["b"])

    assert menus.value is before
