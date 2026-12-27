"""Menu entries that name an intent: who handles it, and what the bar shows for it."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, List, Optional

import pytest

from nuiitivet.input.shortcut import ShortcutScope
from nuiitivet.layout.column import Column
from nuiitivet.layout.row import Row
from nuiitivet.material.buttons import Button
from nuiitivet.material.menu import Menu, MenuItem
from nuiitivet.material.text import Text
from nuiitivet.material.text_fields import TextField
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menus import MenuEntry
from nuiitivet.modifiers.on_intent import on_intent
from nuiitivet.modifiers.visible import visible
from nuiitivet.navigation.navigator import Navigator
from nuiitivet.observable import State
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.platform.tray import TrayIcon
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.interaction import FocusNode


@dataclass(frozen=True)
class Save:
    pass


@dataclass(frozen=True)
class OpenRecent:
    path: str


def _menu(enabled: Any = True) -> MenuBar:
    return MenuBar(
        [
            MenuEntry(
                "File",
                submenu=[
                    MenuEntry("Save", intent=Save(), shortcut="Accel+S", enabled=enabled),
                    MenuEntry("Recent", submenu=[MenuEntry("a.txt", intent=OpenRecent("a.txt"))]),
                ],
            )
        ]
    )


def _open_items(app: Any) -> List[MenuItem]:
    app.settle()
    popup = app.window._menubar_controller.active_slot().bar._popup
    assert isinstance(popup, Menu)
    return [item for item in popup.items if isinstance(item, MenuItem)]


def _focus_menu_title(app: Any) -> None:
    node = app.window._menubar_controller.active_slot().bar._top_widgets[0].get_node(FocusNode)
    assert isinstance(node, FocusNode)
    node.request_focus()


def _save_item(app: Any) -> MenuItem:
    """Open File and return its first item, the one with the Save intent."""
    app.click(label="File")
    item = _open_items(app)[0]
    app.click(label="File")
    return item


def _press_save(app: Any) -> None:
    app.key("s", modifiers=["accel"], require_handled=False)


def test_choosing_an_entry_runs_the_screens_handler(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[object] = []
    app = nuiitivet_app(Text("content").modifier(on_intent(Save, seen.append)), size=(800, 600), menu=_menu())

    app.click(label="File")
    app.click(label="Save")
    assert seen == [Save()]
    assert app.query(label="Save") is None  # The menu closed.

    _press_save(app)
    assert seen == [Save(), Save()]


def test_the_handler_receives_the_entrys_intent(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[OpenRecent] = []
    app = nuiitivet_app(Text("content").modifier(on_intent(OpenRecent, seen.append)), size=(800, 600), menu=_menu())
    app.click(label="File")
    app.click(label="Recent")
    app.click(label="a.txt")
    assert [intent.path for intent in seen] == ["a.txt"]


async def test_an_async_handler_runs(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[Save] = []

    async def save(intent: Save) -> None:
        seen.append(intent)

    app = nuiitivet_app(Text("content").modifier(on_intent(Save, save)), size=(800, 600), menu=_menu())
    _press_save(app)
    await app.idle()
    assert seen == [Save()]


def test_an_entry_with_no_handler_is_disabled(nuiitivet_app: Callable[..., Any]) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_menu())
    assert _save_item(app).disabled
    _press_save(app)  # Nothing to run, and nothing raises.


@pytest.mark.parametrize("entry, handler, expected", [(True, True, True), (True, False, False), (False, True, False)])
def test_the_entry_and_the_handler_must_both_be_enabled(
    nuiitivet_app: Callable[..., Any], entry: bool, handler: bool, expected: bool
) -> None:
    seen: List[Save] = []
    content = Text("content").modifier(on_intent(Save, seen.append, enabled=State(handler)))
    app = nuiitivet_app(content, size=(800, 600), menu=_menu(enabled=State(entry)))
    assert _save_item(app).disabled is not expected
    _press_save(app)
    assert len(seen) == int(expected)


def test_the_open_menu_follows_the_handlers_states(nuiitivet_app: Callable[..., Any]) -> None:
    enabled, checked, label = State(False), State(False), State("Save a.txt")
    content = Text("content").modifier(
        on_intent(Save, lambda _: None, enabled=enabled, checked=checked, label=label)
    )
    app = nuiitivet_app(content, size=(800, 600), menu=_menu())
    app.click(label="File")

    def shown() -> tuple[str, bool, bool]:
        item = _open_items(app)[0]
        return str(item.label), not item.disabled, item.leading_icon is not None

    assert shown() == ("Save a.txt", False, False)
    enabled.value = True
    assert shown() == ("Save a.txt", True, False)
    checked.value = True
    assert shown() == ("Save a.txt", True, True)
    label.value = "Save b.txt"
    assert shown() == ("Save b.txt", True, True)


def test_choosing_a_checked_entry_leaves_the_check_to_the_handler(nuiitivet_app: Callable[..., Any]) -> None:
    checked = State(False)
    seen: List[Save] = []
    content = Text("content").modifier(on_intent(Save, seen.append, checked=checked))
    app = nuiitivet_app(content, size=(800, 600), menu=_menu())
    _press_save(app)
    assert seen == [Save()]
    assert checked.value is False


# ---- Which handler ----------------------------------------------------------


class _Pane(ComposableWidget):
    def __init__(self, name: str, seen: List[str], enabled: bool = True) -> None:
        super().__init__()
        self._name, self._seen, self._enabled = name, seen, enabled

    def build(self) -> Widget:
        return TextField(value="", label=self._name).modifier(
            on_intent(
                Save,
                lambda _: self._seen.append(self._name),
                enabled=self._enabled,
                label=f"Save {self._name}",
                scope=ShortcutScope.FOCUS,
            )
        )


def _panes(seen: List[str], **right: Any) -> Widget:
    return Column([Row([_Pane("left", seen), _Pane("right", seen, **right)]), Button("Other")])


def test_a_menu_opened_by_pointer_acts_on_the_pane_focused_before(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[str] = []
    app = nuiitivet_app(_panes(seen), size=(800, 600), menu=_menu())
    assert _save_item(app).disabled  # No pane has been focused.

    for pane in ("left", "right"):
        app.click(label=pane)
        app.click(label="File")
        assert str(_open_items(app)[0].label) == f"Save {pane}"
        app.click(label=f"Save {pane}")
    assert seen == ["left", "right"]


def test_a_menu_opened_by_keyboard_acts_on_the_pane_focused_before(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[str] = []
    app = nuiitivet_app(_panes(seen), size=(800, 600), menu=_menu())
    app.click(label="right")
    _focus_menu_title(app)
    app.key("down")
    app.settle()
    app.key("enter")
    app.settle()
    assert seen == ["right"]
    # The focus is back on the menu's title, and the shortcut still goes to the pane.
    _press_save(app)
    assert seen == ["right", "right"]


def test_the_focus_in_a_submenu_is_not_the_users_place(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[str] = []
    app = nuiitivet_app(_panes(seen), size=(800, 600), menu=_menu())
    app.click(label="left")
    origin = app.window._intent_origin()
    assert origin is not None
    _focus_menu_title(app)
    for key in ("down", "down", "right", "down"):
        app.key(key, require_handled=False)
        app.settle()
    assert app.window._intent_origin() is origin


def test_a_focused_button_that_gets_disabled_keeps_its_pane(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[Save] = []
    disabled = State(False)
    button = Button("Go", disabled=disabled)
    pane = Column([button]).modifier(
        on_intent(Save, seen.append, scope=ShortcutScope.FOCUS)
    )
    app = nuiitivet_app(pane, size=(800, 600), menu=_menu())
    node = button.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    node.request_focus()
    disabled.value = True
    app.settle()
    _press_save(app)
    assert seen == [Save()]


def test_a_disabled_inner_handler_hides_the_outer_one(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[str] = []
    outer: List[Save] = []
    content = _panes(seen, enabled=False).modifier(on_intent(Save, outer.append))
    app = nuiitivet_app(content, size=(800, 600), menu=_menu())
    _press_save(app)
    assert outer == [Save()]
    app.click(label="right")
    assert _save_item(app).disabled
    _press_save(app)
    assert (seen, outer) == ([], [Save()])


def test_a_pane_that_left_the_screen_is_no_target(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[str] = []
    shown = State(True)
    app = nuiitivet_app(_Pane("left", seen).modifier(visible(shown)), size=(800, 600), menu=_menu())
    app.click(label="left")
    assert not _save_item(app).disabled
    shown.value = False
    app.settle()
    assert _save_item(app).disabled


def test_a_widget_hidden_by_a_visible_applied_before_the_handler_is_no_target(
    nuiitivet_app: Callable[..., Any],
) -> None:
    seen: List[object] = []
    shown = State(True)
    content = Text("content").modifier(visible(shown) | on_intent(Save, seen.append))
    app = nuiitivet_app(content, size=(800, 600), menu=_menu())
    assert not _save_item(app).disabled
    shown.value = False
    app.settle()
    assert _save_item(app).disabled
    _press_save(app)
    assert seen == []


async def test_the_target_follows_the_route_and_a_dialog(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[str] = []

    def screen(name: str) -> Widget:
        return Text(name).modifier(on_intent(Save, lambda _: seen.append(name), label=f"Save {name}"))

    app = nuiitivet_app(Navigator(screen("home")), size=(800, 600), menu=_menu())
    assert str(_save_item(app).label) == "Save home"

    navigator = app.window.root and _find(app.window.root, Navigator)
    assert navigator is not None
    navigator.push(screen("next"))
    app.settle()
    assert str(_save_item(app).label) == "Save next"
    navigator.pop()
    await app.idle()
    assert str(_save_item(app).label) == "Save home"

    handle = Overlay.of(navigator, root=True).show(Text("dialog"))
    app.settle()
    _press_save(app)
    assert seen == []
    handle.close()
    app.settle()
    _press_save(app)
    assert seen == ["home"]


def _find(root: Widget, kind: type) -> Optional[Any]:
    stack: List[Widget] = [root]
    while stack:
        widget = stack.pop()
        if isinstance(widget, kind):
            return widget
        stack.extend(widget.children_snapshot())
        built = getattr(widget, "built_child", None)
        if built is not None:
            stack.append(built)
    return None


def test_a_mount_handler_answers_when_the_screen_does_not(nuiitivet_app: Callable[..., Any]) -> None:
    seen: List[str] = []
    inner = Text("inner").modifier(on_intent(Save, lambda _: seen.append("screen")))
    shown = State(True)
    root = Column([inner.modifier(visible(shown))]).modifier(
        on_intent(Save, lambda _: seen.append("app"), scope=ShortcutScope.MOUNT)
    )
    app = nuiitivet_app(root, size=(800, 600), menu=_menu())
    _press_save(app)
    shown.value = False
    app.settle()
    _press_save(app)
    assert seen == ["screen", "app"]


def test_two_foreground_handlers_run_neither_and_warn(
    nuiitivet_app: Callable[..., Any], caplog: pytest.LogCaptureFixture
) -> None:
    seen: List[Save] = []
    content = Column([Text(name).modifier(on_intent(Save, seen.append)) for name in ("a", "b")])
    app = nuiitivet_app(content, size=(800, 600), menu=_menu())
    with caplog.at_level(logging.WARNING):
        assert _save_item(app).disabled
        _press_save(app)
    assert seen == []
    assert any("Ambiguous foreground intent" in message for message in caplog.messages)


def test_one_menu_walks_the_tree_once(nuiitivet_app: Callable[..., Any], monkeypatch: pytest.MonkeyPatch) -> None:
    entries = [MenuEntry(str(i), intent=OpenRecent(str(i))) for i in range(20)]
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar([MenuEntry("File", submenu=entries)]))
    controller = app.window._menubar_controller
    walks: List[type] = []
    collect = app.window._collect_nodes

    def counted(node_type: type) -> Any:
        walks.append(node_type)
        return collect(node_type)

    monkeypatch.setattr(app.window, "_collect_nodes", counted)
    read = controller.entry_reader()
    for entry in entries:
        read(entry)
    assert len(walks) == 1


# ---- Declaring --------------------------------------------------------------


@pytest.mark.parametrize(
    "extra",
    [
        {"on_select": lambda: None},
        {"submenu": [MenuEntry("x", on_select=lambda: None)]},
        {"checked": State(False)},
        {"group": State("a"), "option": "a"},
    ],
    ids=["on_select", "submenu", "checked", "group"],
)
def test_an_intent_excludes_the_other_actions(extra: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="takes no on_select"):
        MenuEntry("Save", intent=Save(), **extra)


def test_the_class_in_place_of_the_intent_is_refused() -> None:
    with pytest.raises(TypeError, match=r"write Save\(\)"):
        MenuEntry("Save", intent=Save)


def test_a_top_level_entry_takes_no_intent() -> None:
    with pytest.raises(ValueError, match="put it in a submenu"):
        MenuBar([MenuEntry("Save", intent=Save())])


def test_a_tray_menu_takes_no_intent() -> None:
    nested = MenuEntry("More", submenu=[MenuEntry("Save", intent=Save())])
    with pytest.raises(ValueError, match="belongs to no window"):
        TrayIcon(menu=[nested])
