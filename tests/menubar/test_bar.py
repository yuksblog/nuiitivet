"""In-app menu bar behavior, driven through the AppHarness."""

from __future__ import annotations

import gc
from typing import Any, List

import pytest

from nuiitivet.input.codes import BUTTON_LEFT, BUTTON_RIGHT
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.input.shortcut import Shortcut
from nuiitivet.layout.column import Column
from nuiitivet.material.buttons import Button
from nuiitivet.material.menu import Menu, MenuItem
from nuiitivet.material.text import Text
from nuiitivet.menubar.bar import MenuBarWidget
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menus import MenuEntry
from nuiitivet.menubar.slots import MenuBarArea
from nuiitivet.menubar.style import MenuBarStyle
from nuiitivet.observable import State
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.interaction import FocusNode, FocusSource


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


def test_a_shortcut_under_a_disabled_menu_does_not_fire(nuiitivet_app) -> None:
    record: List[str] = []
    file_enabled, more_enabled = State(True), State(False)
    save = MenuEntry("Save", on_select=lambda: record.append("save"), shortcut="Accel+S")
    more = MenuEntry("More", submenu=[save], enabled=more_enabled)
    model = MenuBar([MenuEntry("File", submenu=[more], enabled=file_enabled)])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)

    app.key("s", ["accel"])
    file_enabled.value, more_enabled.value = False, True
    app.key("s", ["accel"])
    assert record == []

    file_enabled.value = True
    app.key("s", ["accel"])
    assert record == ["save"]


def test_a_shortcut_works_while_a_wrong_submenu_is_refused(nuiitivet_app) -> None:
    record: List[str] = []
    submenu: State[Any] = State(
        [MenuEntry("Save", on_select=lambda: record.append("save"), shortcut="Accel+S")]
    )
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar([MenuEntry("File", submenu=submenu)]))

    submenu.value = ["wrong"]
    app.key("s", ["accel"])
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


def _checked_labels(app) -> list[str]:
    """The labels of the open popup that show a check."""
    app.settle()
    popup = _find_bar(app.window.root)._popup
    assert isinstance(popup, Menu)
    return [item.label for item in popup.items if isinstance(item, MenuItem) and item.leading_icon is not None]


def test_radio_entries_keep_exactly_one_check(nuiitivet_app) -> None:
    size = State("small")
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_view_model(size))

    for pick, expected in [("Large", "large"), ("Large", "large"), ("Small", "small"), ("Small", "small")]:
        app.click(label="View")
        app.click(label=pick)
        assert size.value == expected
        app.click(label="View")
        assert _checked_labels(app) == [pick]
        app.click(label="View")


def test_radio_entry_runs_on_select_after_writing_the_group(nuiitivet_app) -> None:
    size = State("small")
    seen: List[str] = []
    model = MenuBar(
        [
            MenuEntry(
                "View",
                submenu=[MenuEntry("Large", group=size, option="large", on_select=lambda: seen.append(size.value))],
            )
        ]
    )
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    app.click(label="View")
    app.click(label="Large")
    assert seen == ["large"]


def test_open_popup_follows_the_group(nuiitivet_app) -> None:
    size = State("small")
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_view_model(size))
    app.click(label="View")
    assert _checked_labels(app) == ["Small"]
    size.value = "large"
    assert _checked_labels(app) == ["Large"]


def test_menu_bar_area_takes_over_from_default_slot(nuiitivet_app) -> None:
    record: List[str] = []
    content = Column(children=[MenuBarArea(), Text("content")])
    app = nuiitivet_app(content, size=(800, 600), menu=_simple_model(record))
    # Exactly one bar renders: the area's; the default slot stays empty.
    assert len(app.get_all(label="File")) == 1
    app.click(label="File")
    app.click(label="Open...")
    assert record == ["open"]


def test_an_unmounted_title_holds_no_subscription_to_its_entry(nuiitivet_app) -> None:
    enabled = State(True)
    items = State([MenuEntry("File", submenu=[MenuEntry("Open", on_select=_noop)], enabled=enabled)])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=MenuBar(items))
    assert enabled._subs

    # A cycle collector run would hide a subscription left to the title's garbage.
    gc.disable()
    try:
        items.value = [MenuEntry("View", submenu=[MenuEntry("Zoom", on_select=_noop)])]
        app.settle()
        assert app.query(label="File") is None
        assert enabled._subs == []
    finally:
        gc.enable()


def test_a_title_follows_its_entry_enabled_state(nuiitivet_app) -> None:
    enabled = State(False)
    model = MenuBar([MenuEntry("File", submenu=[MenuEntry("Open", on_select=_noop)], enabled=enabled)])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    top = _find_bar(app.window.root)._top_widgets[0]
    assert top.disabled is True

    enabled.value = True
    app.settle()

    assert top.disabled is False
    app.click(label="File")
    assert app.get(label="Open") is not None


def _title(app, label: str) -> Any:
    bar = _find_bar(app.window.root)
    return next(top for top in bar._top_widgets.values() if top._item.resolved_label() == label)


def _edit_model(enabled: Any, record: List[str], **style: Any) -> MenuBar:
    return MenuBar(
        [
            MenuEntry("File", submenu=[MenuEntry("Open", on_select=lambda: record.append("open"))]),
            MenuEntry("Edit", submenu=[MenuEntry("Undo", on_select=lambda: record.append("undo"))], enabled=enabled),
        ],
        style=MenuBarStyle(**style),
    )


@pytest.mark.parametrize("style", [{}, {"bar_disabled_foreground": "#FF0000"}], ids=["theme", "style"])
def test_a_disabled_title_draws_in_the_disabled_color(nuiitivet_app, style: dict[str, Any]) -> None:
    enabled = State(False)
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_edit_model(enabled, [], **style))
    palette = _find_bar(app.window.root)._palette
    assert palette.bar_disabled_foreground != palette.bar_foreground
    if style:
        assert palette.bar_disabled_foreground == "#FF0000"

    def color(label: str) -> Any:
        found: List[Widget] = [_title(app, label)]
        while not isinstance(found[0], Text):
            found = found[0].children_snapshot()
        return found[0].style.color

    for now in (False, True, False):
        enabled.value = now
        app.settle()
        assert color("Edit") == (palette.bar_foreground if now else palette.bar_disabled_foreground)
        assert color("File") == palette.bar_foreground


def test_a_disabled_title_does_not_answer_the_pointer(nuiitivet_app) -> None:
    enabled = State(False)
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_edit_model(enabled, []))
    x, y = _center(app, "Edit")

    def pixels() -> bytes:
        app.settle()
        return app.window._render_to_png_bytes()

    away = pixels()
    app.window._dispatch_mouse_motion(int(x), int(y))
    assert app.window._mouse_cursor is MouseCursor.DEFAULT
    assert pixels() == away
    app.window._dispatch_mouse_press(int(x), int(y), button=BUTTON_LEFT)
    assert pixels() == away
    app.window._dispatch_mouse_release(int(x), int(y), button=BUTTON_LEFT)

    enabled.value = True
    app.window._dispatch_mouse_motion(int(x) + 1, int(y))
    assert app.window._mouse_cursor is MouseCursor.POINTER


def test_rebuilding_the_bar_leaves_no_extra_subscriber(nuiitivet_app) -> None:
    enabled = State(True)
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_edit_model(enabled, []))
    before = len(enabled._subs)

    # A cycle collector run would hide a subscription left to a title's garbage.
    gc.disable()
    try:
        for _ in range(3):
            _find_bar(app.window.root).rebuild()
            app.settle()
        assert len(enabled._subs) == before
    finally:
        gc.enable()


@pytest.mark.parametrize("keyboard", [False, True], ids=["pointer", "keyboard"])
def test_disabling_a_title_closes_its_open_menu(nuiitivet_app, keyboard: bool) -> None:
    enabled = State(True)
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_edit_model(enabled, record))
    if keyboard:
        _title(app, "Edit").get_node(FocusNode).request_focus(FocusSource.KEYBOARD)
        app.key("down")
    else:
        app.click(label="Edit")
    assert app.get(label="Undo") is not None

    enabled.value = False
    app.settle()
    assert app.query(label="Undo") is None
    assert _title(app, "Edit").bgcolor is None
    # The title beside it takes the focus of a menu the keyboard opened.
    assert _title(app, "File").state.focused is keyboard

    enabled.value = True
    app.settle()
    app.click(label="Edit")
    app.click(label="Undo")
    assert record == ["undo"]


@pytest.mark.parametrize("derived", [False, True], ids=["one State", "derived States"])
def test_the_focus_skips_a_title_disabled_by_the_same_change(nuiitivet_app, derived: bool) -> None:
    opened = State(True)

    def menu(label: str, **kwargs: Any) -> MenuEntry:
        return MenuEntry(label, submenu=[MenuEntry(f"{label} item", on_select=_noop)], **kwargs)

    def enabled() -> Any:
        return opened.map(bool) if derived else opened

    model = MenuBar([menu("File", enabled=enabled()), menu("Edit", enabled=enabled()), menu("Help")])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    _title(app, "File").get_node(FocusNode).request_focus(FocusSource.KEYBOARD)
    app.key("down")

    opened.value = False
    app.settle()
    assert app.query(label="File item") is None
    assert _title(app, "Help").state.focused


def test_submenu_survives_overlay_restack(nuiitivet_app) -> None:
    # Opening a nested submenu adds an overlay entry; the bar must not read
    # that as the end of the popup under it.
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


def _noop() -> None:
    return None


def _popup_label_lefts(app) -> dict[str, int]:
    """Left edge of each label in the open popup, relative to the popup."""
    app.settle()
    popup = _find_bar(app.window.root)._popup
    assert isinstance(popup, Menu)
    popup_rect = popup.global_layout_rect
    assert popup_rect is not None
    lefts: dict[str, int] = {}
    for item in popup.items:
        if not isinstance(item, MenuItem):
            continue
        label = item._label_widget
        assert label is not None
        rect = label.global_layout_rect
        assert rect is not None
        lefts[item.label] = rect[0] - popup_rect[0]
    return lefts


def _view_model(size: State[str]) -> MenuBar:
    return MenuBar(
        [
            MenuEntry(
                "View",
                submenu=[
                    MenuEntry("Small", group=size, option="small"),
                    MenuEntry("Large", group=size, option="large"),
                    MenuEntry.separator(),
                    MenuEntry("Reset", on_select=_noop),
                    MenuEntry("More", submenu=[MenuEntry("Zoom", on_select=_noop)]),
                ],
            ),
            MenuEntry("File", submenu=[MenuEntry("Open", on_select=_noop)]),
        ]
    )


def test_popup_labels_line_up_checked_or_not(nuiitivet_app) -> None:
    model = _view_model(State("small"))
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    app.click(label="View")

    lefts = _popup_label_lefts(app)
    assert list(lefts) == ["Small", "Large", "Reset", "More"]
    assert len(set(lefts.values())) == 1


def test_popup_labels_stay_put_when_the_check_moves(nuiitivet_app) -> None:
    size = State("small")
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_view_model(size))
    app.click(label="View")
    before = _popup_label_lefts(app)

    size.value = "large"

    assert _popup_label_lefts(app) == before


def test_popup_labels_stay_put_when_the_only_check_toggles(nuiitivet_app) -> None:
    wrap = State(False)
    model = MenuBar(
        [
            MenuEntry(
                "View",
                submenu=[
                    MenuEntry("Word Wrap", on_select=_noop, checked=wrap),
                    MenuEntry("Reset", on_select=_noop),
                ],
            )
        ]
    )
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    app.click(label="View")
    before = _popup_label_lefts(app)

    wrap.value = True

    assert _popup_label_lefts(app) == before


def test_popup_without_a_checkable_entry_reserves_no_leading_space(nuiitivet_app) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_view_model(State("small")))
    style = _find_bar(app.window.root).popup_style()

    app.click(label="File")
    plain = _popup_label_lefts(app)["Open"]
    app.click(label="View")
    reserved = _popup_label_lefts(app)["Reset"]

    assert reserved - plain == style.icon_size + style.item_spacing


def test_each_popup_level_decides_its_own_leading_space(nuiitivet_app) -> None:
    view_entries = [
        MenuEntry("Word Wrap", on_select=_noop, checked=State(False)),
        MenuEntry("More", submenu=[MenuEntry("Zoom", on_select=_noop)]),
    ]
    edit_entries = [
        MenuEntry("Undo", on_select=_noop),
        MenuEntry(
            "Mode",
            submenu=[
                MenuEntry("Fast", on_select=_noop, checked=State(True)),
                MenuEntry("Slow", on_select=_noop),
            ],
        ),
    ]
    model = MenuBar([MenuEntry("View", submenu=view_entries), MenuEntry("Edit", submenu=edit_entries)])
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=model)
    bar = _find_bar(app.window.root)

    def reserved(entries: list) -> dict[str, bool]:
        return {entry.label: entry._reserve_leading_icon for entry in entries}

    view = bar._build_popup_entries(view_entries, MenuEntry.resolved_state)
    assert reserved(view) == {"Word Wrap": True, "More": True}
    assert reserved(view[1]._submenu_items) == {"Zoom": False}

    edit = bar._build_popup_entries(edit_entries, MenuEntry.resolved_state)
    assert reserved(edit) == {"Undo": False, "Mode": False}
    assert reserved(edit[1]._submenu_items) == {"Fast": True, "Slow": True}


def test_a_group_change_rebuilds_the_open_popup_once(nuiitivet_app, monkeypatch: pytest.MonkeyPatch) -> None:
    size = State("small")
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_view_model(size))
    app.click(label="View")
    bar = _find_bar(app.window.root)
    opened: List[int] = []
    original = bar._open

    def counting_open(index: int, **kwargs) -> None:
        opened.append(index)
        original(index, **kwargs)

    monkeypatch.setattr(bar, "_open", counting_open)
    size.value = "large"
    assert opened == [0]


# --- the focus a closing menu leaves ----------------------------------------------


def _focused_title(app) -> str | None:
    """The label of the bar title that holds the window's focus, else ``None``."""
    node = app.window._focused_node
    for top in _find_bar(app.window.root)._top_widgets.values():
        if node is not None and top.get_node(FocusNode) is node:
            return str(top._item.resolved_label())
    return None


def _open_file_from_the_keyboard(app) -> None:
    app.key("tab")
    assert _focused_title(app) == "File"
    app.key("down")
    assert app.get(label="Open...") is not None
    assert _focused_title(app) is None


async def test_escape_returns_the_focus_to_the_title(nuiitivet_app) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model([]))
    _open_file_from_the_keyboard(app)

    app.key("escape")
    await app.idle()

    assert app.query(label="Open...") is None
    assert _focused_title(app) == "File"
    assert _find_bar(app.window.root)._top_widgets[0].should_show_focus_ring is True
    # The next Down opens the same menu again.
    app.key("down")
    assert app.get(label="Open...") is not None


async def test_enter_on_an_item_returns_the_focus_to_the_title(nuiitivet_app) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    _open_file_from_the_keyboard(app)

    app.key("enter")
    await app.idle()

    assert record == ["open"]
    assert app.query(label="Open...") is None
    assert _focused_title(app) == "File"


def test_tab_past_the_last_item_returns_the_focus_to_the_title(nuiitivet_app) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model([]))
    _open_file_from_the_keyboard(app)

    app.key("tab")  # Save
    app.key("tab")  # past the end: the menu dismisses itself

    assert app.query(label="Open...") is None
    assert _focused_title(app) == "File"


async def test_escape_after_a_switch_returns_the_focus_to_the_new_title(nuiitivet_app) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model([]))
    _open_file_from_the_keyboard(app)
    app.key("right")
    assert app.get(label="Undo") is not None

    app.key("escape")
    await app.idle()

    assert app.query(label="Undo") is None
    assert _focused_title(app) == "Edit"


@pytest.mark.parametrize("target", ["item", "outside"])
def test_a_click_closing_a_keyboard_opened_menu_returns_the_focus(nuiitivet_app, target: str) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    _open_file_from_the_keyboard(app)

    if target == "item":
        app.click(label="Open...")
        assert record == ["open"]
    else:
        app.click(x=400, y=400)

    assert app.query(label="Open...") is None
    assert _focused_title(app) == "File"
    top = _find_bar(app.window.root)._top_widgets[0]
    # A pointer closed the menu: the title takes the focus with no ring.
    assert top.should_show_focus_ring is False


def test_a_menu_rebuilt_while_open_still_returns_the_focus(nuiitivet_app) -> None:
    size = State("small")
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_view_model(size))
    app.key("tab")
    app.key("down")
    size.value = "large"
    app.settle()

    app.click(x=400, y=400)

    assert app.query(label="Small") is None
    assert _focused_title(app) == "View"


def test_a_menu_rebuilt_while_open_keeps_the_focused_item(nuiitivet_app) -> None:
    size = State("small")
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_view_model(size))
    app.key("tab")
    app.key("down")
    app.key("down")  # Large

    size.value = "large"
    app.settle()

    popup = _find_bar(app.window.root)._popup
    assert isinstance(popup, Menu)
    focused = popup._focused_item()
    assert focused is not None and focused.state.focused
    assert focused.label == "Large"


def test_a_menu_rebuilt_after_a_press_keeps_the_focused_item(nuiitivet_app) -> None:
    size = State("small")
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_view_model(size))
    app.key("tab")
    app.key("down")
    app.key("down")  # Large
    # A press that closes nothing, such as one on a divider, leaves the pointer as the last input.
    app.window._last_input_source = FocusSource.POINTER

    size.value = "large"
    app.settle()

    popup = _find_bar(app.window.root)._popup
    assert isinstance(popup, Menu)
    focused = popup._focused_item()
    assert focused is not None and focused.state.focused
    assert focused.label == "Large"


def test_a_menu_rebuilt_keeps_a_pointer_focus_without_a_ring(nuiitivet_app) -> None:
    size = State("small")
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_view_model(size))
    app.key("tab")
    app.key("down")
    app.key("down")  # Large
    node = app.window._focused_node
    assert isinstance(node, FocusNode)
    node.request_focus(FocusSource.POINTER)

    size.value = "large"
    app.settle()

    popup = _find_bar(app.window.root)._popup
    assert isinstance(popup, Menu)
    focused = popup._focused_item()
    assert focused is not None and focused.state.focused
    assert focused.label == "Large"
    assert not focused.should_show_focus_ring


def test_a_menu_rebuilt_with_the_focus_elsewhere_focuses_no_item(nuiitivet_app) -> None:
    size = State("small")
    button = Button("Go", key="go")
    app = nuiitivet_app(button, size=(800, 600), menu=_view_model(size))
    app.key("tab")
    app.key("down")
    node = button.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    node.request_focus()

    size.value = "large"
    app.settle()

    popup = _find_bar(app.window.root)._popup
    assert isinstance(popup, Menu)
    assert not popup._holds_item_focus()


def test_a_closing_menu_leaves_a_focus_taken_while_it_was_open(nuiitivet_app) -> None:
    record: List[str] = []
    button = Button("Go", key="go")
    app = nuiitivet_app(button, size=(800, 600), menu=_simple_model(record))
    app.key("tab")
    app.key("down")
    node = button.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    node.request_focus()

    # A shortcut activates its entry, which closes the open menu first.
    app.key("s", modifiers=["accel"])

    assert record == ["save"]
    assert app.query(label="Open...") is None
    assert app.window._focused_node is node


async def test_escape_returns_the_focus_from_a_pointer_opened_menu(nuiitivet_app) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model([]))
    app.click(label="File")
    assert app.get(label="Open...") is not None

    app.key("escape")
    await app.idle()

    assert app.query(label="Open...") is None
    assert _focused_title(app) == "File"


@pytest.mark.parametrize("target", ["item", "outside"])
def test_a_click_closing_a_pointer_opened_menu_leaves_no_focus(nuiitivet_app, target: str) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model([]))
    app.click(label="File")

    if target == "item":
        app.click(label="Open...")
    else:
        app.click(x=400, y=400)

    assert app.query(label="Open...") is None
    assert app.window._focused_node is None


def test_a_shortcut_with_no_menu_open_leaves_the_focus(nuiitivet_app) -> None:
    record: List[str] = []
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_simple_model(record))
    app.key("tab")
    app.key("tab", modifiers=["shift"], require_handled=False)
    before = app.window._focused_node

    app.key("s", modifiers=["accel"])

    assert record == ["save"]
    assert app.window._focused_node is before


def _file_model(enabled: dict[str, State[bool]]) -> MenuBar:
    labels = ("New", "Open...", "Save", "Exit")
    return MenuBar(
        [
            MenuEntry(
                "File",
                submenu=[
                    MenuEntry(label, on_select=lambda: None, enabled=enabled.get(label, True)) for label in labels
                ],
            ),
        ]
    )


@pytest.mark.parametrize(("downs", "disabled", "expected"), [(2, "Save", "Exit"), (3, "Exit", "Save")])
def test_a_focused_item_disabled_hands_the_focus_on(nuiitivet_app, downs: int, disabled: str, expected: str) -> None:
    # The popup is rebuilt from the model: the focus goes on as it does off an item disabled in place.
    enabled = State(True)
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_file_model({disabled: enabled}))
    app.key("tab")
    app.key("down")
    for _ in range(downs):
        app.key("down")

    enabled.value = False
    app.settle()

    popup = _find_bar(app.window.root)._popup
    assert isinstance(popup, Menu)
    focused = popup._focused_item()
    assert focused is not None and focused.state.focused
    assert focused.label == expected
