"""In-app menu bar behavior, driven through the AppHarness."""

from __future__ import annotations

from typing import List

import pytest

from nuiitivet.input.codes import BUTTON_RIGHT
from nuiitivet.input.shortcut import Shortcut
from nuiitivet.layout.column import Column
from nuiitivet.material.text import Text
from nuiitivet.menubar.bar import MenuBarWidget
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menus import MenuEntry
from nuiitivet.menubar.slots import MenuBarArea
from nuiitivet.menubar.style import MenuBarStyle
from nuiitivet.observable import State


def _find_bar(root) -> MenuBarWidget:
    found: List[MenuBarWidget] = []

    def walk(widget) -> None:
        if isinstance(widget, MenuBarWidget):
            found.append(widget)
        for child in widget.children_snapshot():
            walk(child)
        built = getattr(widget, "built_child", None)
        if built is not None and built is not widget:
            walk(built)

    walk(root)
    assert found, "no MenuBarWidget in the tree"
    return found[0]


def _simple_model(record: List[str], *, save_enabled=True) -> MenuBar:
    return MenuBar(
        [
            MenuEntry(
                "File",
                submenu=[
                    MenuEntry("Open...", on_select=lambda: record.append("open")),
                    MenuEntry.separator(),
                    MenuEntry(
                        "Save",
                        on_select=lambda: record.append("save"),
                        shortcut="Accel+S",
                        enabled=save_enabled,
                    ),
                ],
            ),
            MenuEntry(
                "Edit",
                submenu=[MenuEntry("Undo", on_select=lambda: record.append("undo"))],
            ),
        ]
    )


def test_menu_param_renders_bar(nuiitivet_app) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    assert app.get(label="File") is not None
    assert app.get(label="Edit") is not None


def test_no_menu_means_no_bar(nuiitivet_app) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600))
    assert app.query(label="File") is None


def test_click_opens_popup_and_activates_item(nuiitivet_app) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))

    assert app.query(label="Open...") is None
    app.click(label="File")
    assert app.get(label="Open...") is not None

    app.click(label="Open...")
    assert record == ["open"]
    # Activation closes the whole popup.
    assert app.query(label="Open...") is None


def test_click_again_closes_popup(nuiitivet_app) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    app.click(label="File")
    assert app.get(label="Open...") is not None
    app.click(label="File")
    assert app.query(label="Open...") is None


async def test_escape_closes_popup(nuiitivet_app) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    app.click(label="File")
    assert app.get(label="Open...") is not None
    # The release half of Escape also feeds App back-navigation, which is
    # async work; run on a real loop as production does.
    app.key("escape")
    await app.idle()
    assert app.query(label="Open...") is None


def test_accelerator_is_displayed(nuiitivet_app) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    app.click(label="File")
    expected = Shortcut.parse("Accel+S").display
    assert app.get(label=expected) is not None


def test_shortcut_fires_without_opening_menu(nuiitivet_app) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    app.key("s", modifiers=["accel"])
    assert record == ["save"]
    assert app.query(label="Open...") is None


def test_shortcut_respects_enabled(nuiitivet_app) -> None:
    record: List[str] = []
    enabled = State(False)
    app = nuiitivet_app(
        Text("content"),
        size=(800, 600),
        menu=_simple_model(record, save_enabled=enabled),
    )
    app.key("s", modifiers=["accel"], require_handled=False)
    assert record == []
    enabled.value = True
    app.key("s", modifiers=["accel"])
    assert record == ["save"]


def test_checked_item_toggles_before_on_select(nuiitivet_app) -> None:
    checked = State(False)
    seen: List[bool] = []
    model = MenuBar(
        [
            MenuEntry(
                "View",
                submenu=[
                    MenuEntry(
                        "Word Wrap",
                        on_select=lambda: seen.append(checked.value),
                        checked=checked,
                    )
                ],
            )
        ]
    )
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    app.click(label="View")
    app.click(label="Word Wrap")
    assert checked.value is True
    assert seen == [True]


def test_menu_bar_area_takes_over_from_default_slot(nuiitivet_app) -> None:
    record: List[str] = []
    content = Column(children=[MenuBarArea(), Text("content")])
    app = nuiitivet_app(content, size=(800, 600), menu=_simple_model(record))
    # Exactly one bar renders: the area's; the default slot stays empty.
    assert len(app.get_all(label="File")) == 1
    app.click(label="File")
    app.click(label="Open...")
    assert record == ["open"]


def test_menu_replacement_rebuilds_bar(nuiitivet_app) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    assert app.get(label="File") is not None

    app.window.menu = MenuBar(
        [MenuEntry("View", submenu=[MenuEntry("Zoom", on_select=lambda: None)])]
    )
    app.settle()
    assert app.query(label="File") is None
    assert app.get(label="View") is not None


def test_submenu_survives_overlay_restack(nuiitivet_app) -> None:
    # Opening a nested submenu adds an overlay entry, which restacks and
    # transiently remounts the open popup; the bar must not read that as a
    # dismissal (popup_gone checks handle.done()).
    record: List[str] = []
    model = MenuBar(
        [
            MenuEntry(
                "Edit",
                submenu=[
                    MenuEntry("Undo", on_select=lambda: record.append("undo")),
                    MenuEntry(
                        "Advanced",
                        submenu=[MenuEntry("Sort", on_select=lambda: record.append("sort"))],
                    ),
                ],
            )
        ]
    )
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    app.click(label="Edit")
    app.key("down")  # focus Undo
    app.key("down")  # focus Advanced
    app.key("right")  # enter the submenu
    assert app.get(label="Sort") is not None
    # The top-level popup is still open and the bar still tracks it.
    assert app.get(label="Undo") is not None
    app.click(label="Sort")
    assert record == ["sort"]
    assert app.query(label="Undo") is None


def test_outside_click_closes_and_next_click_reopens(nuiitivet_app) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    app.click(label="File")
    assert app.get(label="Open...") is not None
    app.click(x=400, y=400)
    assert app.query(label="Open...") is None
    # The bar state was reconciled, so one click reopens.
    app.click(label="File")
    assert app.get(label="Open...") is not None


def _area_app(nuiitivet_app):
    # A user area sits under the root overlay, so the popup's blocking layer covers it.
    content = Column(children=[MenuBarArea(), Text("content")])
    return nuiitivet_app(content, size=(800, 600), menu=_simple_model([]))


def _center(app, label: str) -> tuple[float, float]:
    x, y, w, h = app.get(label=label).rect
    return x + w / 2, y + h / 2


def test_hover_switches_open_menu_in_user_area(nuiitivet_app) -> None:
    app = _area_app(nuiitivet_app)
    app.click(label="File")
    assert app.get(label="Open...") is not None

    x, y = _center(app, "Edit")
    app.window._dispatch_mouse_motion(int(x), int(y))
    app.settle()

    assert app.query(label="Open...") is None
    assert app.get(label="Undo") is not None


def test_click_on_other_title_switches_in_one_click_in_user_area(nuiitivet_app) -> None:
    app = _area_app(nuiitivet_app)
    app.click(label="File")
    app.click(label="Edit")
    assert app.query(label="Open...") is None
    assert app.get(label="Undo") is not None

    app.click(label="Edit")
    assert app.query(label="Undo") is None


@pytest.mark.parametrize("area", [False, True])
def test_click_on_empty_bar_closes_menu(nuiitivet_app, area: bool) -> None:
    if area:
        app = _area_app(nuiitivet_app)
    else:
        app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model([]))
    app.click(label="File")
    _x, y = _center(app, "File")
    app.click(x=700, y=y)
    assert app.query(label="Open...") is None
    # The bar state was reconciled, so one click reopens.
    app.click(label="File")
    assert app.get(label="Open...") is not None


@pytest.mark.parametrize("edit_enabled, button", [(False, None), (True, BUTTON_RIGHT)])
def test_click_no_title_takes_closes_menu(nuiitivet_app, edit_enabled: bool, button) -> None:
    model = MenuBar(
        [
            MenuEntry("File", submenu=[MenuEntry("Open...", on_select=lambda: None)]),
            MenuEntry("Edit", submenu=[MenuEntry("Undo", on_select=lambda: None)], enabled=edit_enabled),
        ]
    )
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    app.click(label="File")
    x, y = _center(app, "Edit")
    app.click(x=x, y=y, button=button)
    assert app.query(label="Open...") is None
    assert app.query(label="Undo") is None


def test_popup_opens_flush_below_the_bar(nuiitivet_app) -> None:
    # The anchor rect is global but the overlay starts below the bar; a
    # popup must not inherit that offset as a gap (seen on Windows/Linux).
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    app.click(label="File")
    app.settle()
    bar = _find_bar(app.window.root)
    popup = bar._popup
    assert popup is not None
    rect = popup.global_layout_rect
    assert rect is not None
    assert rect[1] == MenuBarStyle().bar_height


def test_standard_item_calls_role_method(nuiitivet_app) -> None:
    model = MenuBar([MenuEntry("Window", submenu=[MenuEntry.restore()])])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    seen: List[str] = []
    app.window.restore = lambda: seen.append("restore")  # type: ignore[method-assign]
    app.click(label="Window")
    app.click(label="Restore")
    assert seen == ["restore"]


def test_top_level_label_updates_live(nuiitivet_app) -> None:
    label = State("File")
    model = MenuBar(
        [MenuEntry(label, submenu=[MenuEntry("Open", on_select=lambda: None)])]
    )
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    assert app.get(label="File") is not None
    label.value = "Datei"
    app.settle()
    assert app.query(label="File") is None
    assert app.get(label="Datei") is not None
