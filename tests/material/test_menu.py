"""Tests for Menu widgets and MenuStyle."""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from unittest.mock import patch

from nuiitivet.layout import layout_utils
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.row import Row
from nuiitivet.material import Menu, MenuDivider, MenuItem, SubMenuItem
from nuiitivet.material.dropdown_field import DropdownField, DropdownOption
from nuiitivet.material.icon import Icon
from nuiitivet.material.symbols import Symbols
from typing import TYPE_CHECKING, Any, Callable, cast
import pytest

if TYPE_CHECKING:
    from nuiitivet.overlay.overlay_handle import OverlayHandle
from nuiitivet.material.styles.menu_style import MenuStyle
from nuiitivet.material.text import Text
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.elevation import elevation_shadows
from nuiitivet.material.theme.material_theme import MaterialThemeFactory
from nuiitivet.material.theme.theme_data import MaterialThemeData
from nuiitivet.modifiers.popup import popup
from nuiitivet.observable import State, runtime
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.rendering.skia import make_raster_surface
from nuiitivet.testing import mount
from nuiitivet.theme.theme import Theme
from nuiitivet.theme.type_scale import TypeScale
from nuiitivet.theme.types import ColorSpec
from nuiitivet.widgets import text as text_module
from nuiitivet.widgets.interaction import FocusNode, FocusSource
from nuiitivet.widgets.semantics import SemanticsRole

# The assertions below are the MD3 baseline geometry.
pytestmark = pytest.mark.usefixtures("mobile_form_factor")


def test_menu_style_defaults() -> None:
    style = MenuStyle.standard()
    assert style.background == ColorRole.SURFACE
    assert style.corner_radius == 16
    assert style.item_horizontal_inset == 4
    assert style.state_layer_corner_radius == 8
    assert style.elevation == 2
    assert style.min_width == 112
    assert style.max_width == 280
    assert style.item_height == 44
    assert style.icon_size == 20
    assert style.pressed_alpha == 0.1


def test_menu_style_vibrant() -> None:
    style = MenuStyle.vibrant()
    assert style.background == ColorRole.TERTIARY_CONTAINER
    assert style.label_color == ColorRole.ON_TERTIARY_CONTAINER
    assert style.selected_background == ColorRole.TERTIARY
    assert style.selected_foreground == ColorRole.ON_TERTIARY


def test_menu_style_from_theme_returns_the_theme_slot() -> None:
    custom = MenuStyle.vibrant().copy_with(min_width=144)
    theme = Theme(mode="light", extensions=[MaterialThemeData(roles={}, _menu_style=custom)])

    assert MenuStyle.from_theme(theme) is custom


def test_menu_style_from_theme_falls_back_to_standard_without_material_theme() -> None:
    assert MenuStyle.from_theme(Theme(mode="light", extensions=[])) == MenuStyle.standard()


def test_menu_style_copy_with() -> None:
    style = MenuStyle().copy_with(min_width=144)
    assert style.min_width == 144
    assert style.max_width == 280


def test_menu_item_layout_with_trailing_text() -> None:
    item = MenuItem("Save As...", trailing_text="Shift+Ctrl+S")
    container = item.children_snapshot()[0]
    assert isinstance(container, Container)

    row = container.children_snapshot()[0]
    assert isinstance(row, Row)
    children = row.children_snapshot()

    assert isinstance(children[0], Text)
    assert isinstance(children[-1], Text)


def test_menu_item_layout_with_icon_trailing() -> None:
    item = MenuItem("Open", trailing_icon=Symbols.chevron_right)
    container = item.children_snapshot()[0]
    assert isinstance(container, Container)
    row = container.children_snapshot()[0]
    children = row.children_snapshot()
    assert any(isinstance(child, Icon) for child in children)


def test_menu_item_trailing_icon_name_draws_the_icon() -> None:
    item = MenuItem("Open", trailing_icon="chevron_right")
    trailing = item._content_row.children_snapshot()[-1]  # type: ignore[union-attr]
    assert isinstance(trailing, Icon)
    assert trailing.name == "chevron_right"


def test_menu_item_trailing_text_uses_the_md3_trailing_supporting_text_scale() -> None:
    item = MenuItem("Save", trailing_text="Ctrl+S")
    trailing = item._content_row.children_snapshot()[-1]  # type: ignore[union-attr]
    assert isinstance(trailing, Text)
    assert trailing.type_scale == TypeScale.LABEL_LARGE


def test_menu_item_rejects_trailing_icon_with_trailing_text() -> None:
    with pytest.raises(TypeError):
        MenuItem("Save", trailing_icon="save", trailing_text="Ctrl+S")


def test_menu_item_rejects_the_removed_trailing_parameter() -> None:
    with pytest.raises(TypeError):
        MenuItem("Save", trailing="Ctrl+S")  # type: ignore[call-arg]


def test_menu_item_trailing_icon_state_follows_after_remount() -> None:
    name: State[str] = State("chevron_right")
    item = MenuItem("Open", trailing_icon=name)
    item.mount(None)
    item.unmount()
    item.mount(None)
    try:
        name.value = "check"
        icon = item._trailing_icon_widget
        assert icon is not None
        assert icon.name == "check"
    finally:
        item.unmount()


def test_menu_materializes_divider_entries() -> None:
    menu = Menu(items=[MenuItem("Cut"), MenuDivider(), MenuItem("Paste")])
    column = menu.children_snapshot()[0]
    children = column.children_snapshot()
    assert len(children) == 3
    assert isinstance(children[1], Container)
    assert isinstance(children[0], Container)
    assert children[0].padding == (4, 0, 4, 0)


def test_menu_keyboard_navigation_and_activation() -> None:
    clicked: list[str] = []

    menu = Menu(
        items=[
            MenuItem("A", on_click=lambda: clicked.append("A")),
            MenuItem("B", disabled=True, on_click=lambda: clicked.append("B")),
            MenuItem("C", on_click=lambda: clicked.append("C")),
        ]
    )

    assert menu.on_key_event("down") is True
    assert menu.on_key_event("enter") is True
    assert clicked == ["A"]

    assert menu.on_key_event("down") is True
    assert menu.on_key_event("enter") is True
    assert clicked == ["A", "C"]


def test_menu_escape_calls_on_dismiss() -> None:
    dismissed = False

    def _dismiss() -> None:
        nonlocal dismissed
        dismissed = True

    menu = Menu(items=[MenuItem("A")], on_dismiss=_dismiss)
    assert menu.on_key_event("escape") is True
    assert dismissed is True


async def test_escape_in_a_popup_menu_reaches_on_dismiss(nuiitivet_app) -> None:
    # The window takes Escape as a back action before any key handler: the
    # menu has to claim it, or the overlay closes the popup behind on_dismiss's back.
    is_open: State[bool] = State(False)
    dismissed: list[str] = []
    menu = Menu(items=[MenuItem("A"), MenuItem("B")], on_dismiss=lambda: dismissed.append("menu"))
    anchor = Container(width=120, height=40, child=Text("Open")).modifier(popup(menu, is_open=is_open))
    app = nuiitivet_app(Container(padding=16, child=anchor), size=(600, 400))

    is_open.value = True
    await app.idle()
    app.key("down")
    app.key("escape")
    await app.idle()

    assert dismissed == ["menu"]


def test_a_latched_focus_first_item_focuses_the_first_item_not_the_open_one(nuiitivet_app) -> None:
    # A dropdown names the item its keyboard-opened menu starts on; an explicit
    # request for the first item, latched before the items mount, still means the first.
    items = [MenuItem("A"), MenuItem("B"), MenuItem("C")]
    menu = Menu(items=list(items), autofocus=False)
    menu._open_at(2)
    assert menu.focus_first_item() is False

    nuiitivet_app(Container(padding=16, child=menu), size=(400, 300))

    assert items[0].state.focused
    assert not items[2].state.focused


async def test_escape_in_a_popup_menu_without_on_dismiss_closes_it(nuiitivet_app) -> None:
    is_open: State[bool] = State(False)
    menu = Menu(items=[MenuItem("A")])
    anchor = Container(width=120, height=40, child=Text("Open")).modifier(popup(menu, is_open=is_open))
    app = nuiitivet_app(Container(padding=16, child=anchor), size=(600, 400))

    is_open.value = True
    await app.idle()
    app.key("escape")
    await app.idle()

    assert app.query(label="A") is None


def test_popup_menu_keeps_keyboard_focus_when_a_submenu_opens(nuiitivet_app) -> None:
    is_open: State[bool] = State(False)
    export = SubMenuItem("Export", items=[MenuItem("PNG"), MenuItem("SVG")])
    exit_item = MenuItem("Exit")
    menu = Menu(items=[MenuItem("New"), export, exit_item])
    anchor = Container(width=120, height=40, child=Text("Open")).modifier(popup(menu, is_open=is_open))
    app = nuiitivet_app(Container(padding=16, child=anchor), size=(600, 400))

    is_open.value = True
    app.settle()
    assert app.get(label="New") is not None

    app.key("down")  # New -> Export: the focused row opens its submenu on the next poll
    time.sleep(0.05)
    app.clock.pump()
    app.settle()
    assert app.get(label="PNG") is not None
    assert export.state.focused is True

    # The parent menu still roves with the submenu open.
    app.key("down")
    assert menu._focused_item() is exit_item


def test_submenu_item_has_focus_node() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    assert item.get_node(FocusNode) is not None


def test_menu_importable_from_material() -> None:
    from nuiitivet.material import Menu as ImportedMenu
    from nuiitivet.material import MenuDivider as ImportedMenuDivider
    from nuiitivet.material import MenuItem as ImportedMenuItem
    from nuiitivet.material import SubMenuItem as ImportedSubMenuItem

    assert ImportedMenu is Menu
    assert ImportedMenuItem is MenuItem
    assert ImportedSubMenuItem is SubMenuItem
    assert ImportedMenuDivider is MenuDivider


def test_menu_item_uses_style_disabled_color() -> None:
    item = MenuItem("Disabled", disabled=True)
    style = MenuStyle().copy_with(disabled_color=ColorRole.ERROR)
    item._bind_menu_style(style)

    container = item.children_snapshot()[0]
    row = container.children_snapshot()[0]
    label = row.children_snapshot()[0]
    assert isinstance(label, Text)
    assert label.style.color == (ColorRole.ERROR, 0.38)


def test_a_menu_item_disabled_after_it_is_built_takes_the_disabled_color() -> None:
    item = MenuItem("Save")
    style = MenuStyle().copy_with(disabled_color=ColorRole.ERROR)
    item._bind_menu_style(style)
    container = item.children_snapshot()[0]
    row = container.children_snapshot()[0]
    label = row.children_snapshot()[0]
    assert isinstance(label, Text)
    painted = label._paint_generation

    item.disabled = True

    assert label.style.color == (ColorRole.ERROR, 0.38)
    # The label records itself again, so the screen shows the new color.
    assert label._paint_generation > painted

    item.disabled = False

    assert label.style.color == style.label_color


def test_menu_item_selected_disabled_uses_selected_foreground_opacity() -> None:
    item = MenuItem("Selected", disabled=True)
    style = MenuStyle.standard()
    item._bind_menu_style(style)
    item._set_selected(True)

    container = item.children_snapshot()[0]
    row = container.children_snapshot()[0]
    label = row.children_snapshot()[0]
    assert isinstance(label, Text)
    assert label.style.color == (style.selected_foreground, style.disabled_opacity)
    assert item.bgcolor == (style.selected_background, style.selected_disabled_background_opacity)


def test_a_disabled_item_of_a_vibrant_menu_fades_the_text_color_of_that_menu() -> None:
    item = MenuItem("Disabled", disabled=True, leading_icon=Symbols.close)
    item._bind_menu_style(MenuStyle.vibrant())

    row = item.children_snapshot()[0].children_snapshot()[0]
    icon, label = row.children_snapshot()[:2]
    assert isinstance(icon, Icon) and isinstance(label, Text)
    assert icon.style.color == label.style.color == (ColorRole.ON_TERTIARY_CONTAINER, 0.38)


@pytest.mark.parametrize(
    ("style", "plain", "selected"),
    [
        (MenuStyle.standard(), ColorRole.ON_SURFACE, ColorRole.ON_TERTIARY_CONTAINER),
        (MenuStyle.vibrant(), ColorRole.ON_TERTIARY_CONTAINER, ColorRole.ON_TERTIARY),
    ],
    ids=["standard", "vibrant"],
)
def test_the_state_layer_of_a_menu_item_takes_its_text_color(
    style: MenuStyle, plain: ColorRole, selected: ColorRole
) -> None:
    item = MenuItem("Open")
    item._bind_menu_style(style)
    assert item.state_layer_color == plain

    item._set_selected(True)
    assert item.state_layer_color == selected

    item._set_selected(False)
    assert item.state_layer_color == plain


@pytest.mark.parametrize("color", ["#ff0000", ColorRole.ON_SURFACE])
def test_a_state_layer_color_the_app_sets_stays_on_a_selected_menu_item(color: ColorSpec) -> None:
    for style in (MenuStyle.standard(), MenuStyle.vibrant()):
        item = MenuItem("Open")
        item._bind_menu_style(style.copy_with(state_layer_color=color))
        item._set_selected(True)
        assert item.state_layer_color == color


def test_menu_item_vibrant_hover_uses_interactive_icon_color() -> None:
    item = MenuItem("Vibrant", leading_icon=Symbols.close)
    style = MenuStyle.vibrant()
    item.state.hovered = True
    item._bind_menu_style(style)

    container = item.children_snapshot()[0]
    row = container.children_snapshot()[0]
    icon = row.children_snapshot()[0]
    assert isinstance(icon, Icon)
    assert icon.style.color == style.interactive_icon_color


def test_menu_item_hover_callback_updates_interactive_icon_color() -> None:
    item = MenuItem("Vibrant", leading_icon=Symbols.close)
    style = MenuStyle.vibrant()
    item._bind_menu_style(style)

    item.state.hovered = True
    item._handle_hover_change(True)

    container = item.children_snapshot()[0]
    row = container.children_snapshot()[0]
    icon = row.children_snapshot()[0]
    assert isinstance(icon, Icon)
    assert icon.style.color == style.interactive_icon_color


@pytest.mark.parametrize(
    ("source", "interactive"),
    [(FocusSource.KEYBOARD, True), (FocusSource.POINTER, False)],
    ids=["keyboard", "pointer"],
)
def test_menu_item_focus_uses_interactive_icon_color_only_with_the_focus_ring(
    source: FocusSource, interactive: bool
) -> None:
    item = MenuItem("Vibrant", leading_icon=Symbols.close)
    style = MenuStyle.vibrant()
    item._bind_menu_style(style)

    node = item.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    node.request_focus(source)

    icon = item._leading_icon_widget
    assert isinstance(icon, Icon)
    assert item.state.focused
    expected = style.interactive_icon_color if interactive else style.icon_color
    assert icon.style.color == expected


def _menu_item_frames(replay: bool) -> list[str]:
    # Painted as the root, the item is not recorded whole: its row records the label and the icons.
    item = MenuItem("Open", leading_icon=Symbols.close, trailing_text="Ctrl+O")
    item._bind_menu_style(MenuStyle.standard())
    surface = make_raster_surface(240, 60)
    canvas = surface.getCanvas()
    out: list[str] = []

    with patch.object(layout_utils, "_REPLAY", replay):
        with mount(item, theme=MaterialThemeFactory.light("#6750A4"), leak_check="off") as host:
            host.layout(240, 60)

            def frame() -> None:
                canvas.clear(0xFFFFFFFF)
                item.paint(canvas, 0, 0, 240, 60)
                out.append(hashlib.sha256(bytes(surface.makeImageSnapshot().tobytes())).hexdigest())

            frame()
            frame()
            item._set_selected(True)
            frame()
            frame()
    return out


def test_a_replayed_menu_item_paints_its_selected_colours() -> None:
    direct = _menu_item_frames(replay=False)
    replayed = _menu_item_frames(replay=True)

    assert direct[1] != direct[2]
    assert replayed == direct


def test_menu_item_hover_does_not_replace_content_container() -> None:
    item = MenuItem("Vibrant", leading_icon=Symbols.close)
    style = MenuStyle.vibrant()
    item._bind_menu_style(style)

    before = item.children_snapshot()[0]
    item.state.hovered = True
    item._handle_hover_change(True)
    after = item.children_snapshot()[0]

    assert before is after


def test_menu_item_style_change_with_icon_size_rebuilds_content_container() -> None:
    item = MenuItem("Open", leading_icon=Symbols.close)
    before = item.children_snapshot()[0]

    style = MenuStyle.standard().copy_with(icon_size=28)
    item._bind_menu_style(style)
    after = item.children_snapshot()[0]

    assert before is not after


def test_menu_item_uses_style_item_height_when_not_explicit() -> None:
    item = MenuItem("Height")
    style = MenuStyle().copy_with(item_height=56)
    item._bind_menu_style(style)

    assert item.height_sizing == Sizing.fixed(56)


def test_menu_item_uses_state_layer_corner_radius() -> None:
    item = MenuItem("Radius")
    style = MenuStyle().copy_with(state_layer_corner_radius=10)
    item._bind_menu_style(style)

    assert item.corner_radius == 10.0


def test_menu_uses_style_elevation() -> None:
    style = MenuStyle().copy_with(elevation=3)
    menu = Menu(items=[MenuItem("One")], style=style)
    shadow = elevation_shadows(3)

    assert menu.shadows == shadow


def test_menu_preferred_size_passes_effective_max_width_to_measurement() -> None:
    class _ProbeContainer(Container):
        def __init__(self) -> None:
            super().__init__(child=Text("probe"))
            self.last_constraints: tuple[int | None, int | None] | None = None

        def preferred_size(self, max_width: int | None = None, max_height: int | None = None) -> tuple[int, int]:
            self.last_constraints = (max_width, max_height)
            return (10, 10)

    probe = _ProbeContainer()
    menu = Menu(items=[MenuItem("One")])
    menu._column = Row(children=[probe])  # type: ignore[assignment]

    menu.preferred_size(max_width=120)

    assert probe.last_constraints is not None
    assert probe.last_constraints[0] == 120


def test_submenu_item_click_pins_submenu() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    opened = False

    def _open() -> None:
        nonlocal opened
        opened = True

    item._open_submenu = _open  # type: ignore[method-assign]
    item._on_self_click()

    assert opened is True
    assert item._submenu_pinned is True


def test_submenu_item_second_click_unpins_and_closes() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    closes = 0

    def _close(*, suppress_reopen: bool = False) -> None:
        nonlocal closes
        closes += 1
        item._submenu_pinned = False
        item._suppress_reopen = suppress_reopen

    item._submenu_pinned = True
    item._close_submenu = _close  # type: ignore[method-assign]
    item._on_self_click()

    assert closes == 1
    assert item._submenu_pinned is False


def test_submenu_item_second_click_suppresses_reopen() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    item._submenu_pinned = True
    item.state.hovered = True

    item._on_self_click()

    assert item._submenu_pinned is False
    assert item._suppress_reopen is True


def test_submenu_chained_dismiss_suppresses_reopen() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])

    item._chained_dismiss()

    assert item._suppress_reopen is True


def test_submenu_item_click_pins_when_handle_exists() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    closes = 0

    class _Handle:
        def close(self) -> None:
            nonlocal closes
            closes += 1

    item._submenu_handle = cast("OverlayHandle[object]", _Handle())
    item._submenu_pinned = False

    item._on_self_click()

    assert closes == 0
    assert item._submenu_handle is not None
    assert item._submenu_pinned is True


def test_submenu_suppress_reopen_clears_without_pointer_even_if_focused_from_pointer() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    opened = False

    def _open() -> None:
        nonlocal opened
        opened = True

    item._open_submenu = _open  # type: ignore[method-assign]
    item._suppress_reopen = True
    item.state.focused = True
    item._focus_from_pointer = True
    item.state.hovered = False

    item._update_submenu_visibility()

    assert item._suppress_reopen is False
    assert opened is False


def test_submenu_hover_opens_again_after_suppress_cleared() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    opens = 0

    def _open() -> None:
        nonlocal opens
        opens += 1

    item._open_submenu = _open  # type: ignore[method-assign]
    item._suppress_reopen = True
    item.state.focused = True
    item._focus_from_pointer = True

    item.state.hovered = False
    item._update_submenu_visibility()
    item.state.hovered = True
    item._update_submenu_visibility()

    assert opens == 1


def test_submenu_pin_released_when_pointer_leaves() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    closes = 0

    class _Handle:
        def close(self) -> None:
            nonlocal closes
            closes += 1

    item._submenu_handle = cast("OverlayHandle[object]", _Handle())
    item._submenu_pinned = True
    item.state.hovered = False
    item.state.focused = False
    item._focus_from_pointer = True

    item._update_submenu_visibility()

    assert closes == 1
    assert item._submenu_pinned is False


def test_submenu_item_detects_submenu_child_interaction() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    submenu = Menu(items=[MenuItem("PNG")])
    submenu._focusable_items[0].state.hovered = True
    item._submenu = submenu

    assert item._is_submenu_interacting() is True


class _RecordingClock:
    """Records what is armed on it. Fires nothing on its own."""

    def __init__(self) -> None:
        self.armed: list[tuple[Callable[[float], None], float]] = []

    def schedule_once(self, fn: Callable[[float], None], delay: float) -> None:
        self.armed.append((fn, delay))

    def schedule_interval(self, fn: Callable[[float], None], interval: float) -> None:
        self.armed.append((fn, interval))

    def unschedule(self, fn: Callable[[float], None]) -> None:
        self.armed = [entry for entry in self.armed if entry[0] != fn]


def test_submenu_item_arms_no_clock_callback_at_mount(monkeypatch) -> None:
    """on_mount runs before the backend installs a UI clock.

    A menu built into the App's widget tree mounts while ``App()`` is still being
    constructed, so anything armed there lands on the fallback thread clock and
    opens the submenu off the UI thread for the life of the process.
    """
    clock = _RecordingClock()
    monkeypatch.setattr(runtime, "clock", clock)
    item = SubMenuItem("Export", items=[MenuItem("PNG")])

    item.mount(None)

    assert clock.armed == []
    assert item._submenu_tick is None


def test_submenu_item_arms_the_tick_on_hover(monkeypatch) -> None:
    clock = _RecordingClock()
    monkeypatch.setattr(runtime, "clock", clock)
    item = SubMenuItem("Export", items=[MenuItem("PNG")])

    item._handle_hover_change(True)

    assert len(clock.armed) == 1
    assert item._submenu_tick is not None


def test_submenu_item_arms_the_tick_once_while_hovering(monkeypatch) -> None:
    clock = _RecordingClock()
    monkeypatch.setattr(runtime, "clock", clock)
    item = SubMenuItem("Export", items=[MenuItem("PNG")])

    item._handle_hover_change(True)
    item._handle_hover_change(True)
    item._on_self_click()

    assert len(clock.armed) == 1


def test_submenu_tick_stops_once_the_interaction_is_over(monkeypatch) -> None:
    """The poll only exists to notice an interaction ending; then it costs nothing."""
    clock = _RecordingClock()
    monkeypatch.setattr(runtime, "clock", clock)
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    item._handle_hover_change(True)
    item.state.hovered = False

    item._tick_submenu_visibility(0.0)

    assert clock.armed == []
    assert item._submenu_tick is None


def test_submenu_tick_keeps_running_while_the_submenu_is_open(monkeypatch) -> None:
    clock = _RecordingClock()
    monkeypatch.setattr(runtime, "clock", clock)
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    item._handle_hover_change(True)
    item.state.hovered = True

    item._tick_submenu_visibility(0.0)

    assert len(clock.armed) == 1
    assert item._submenu_tick is not None


def test_submenu_suppress_reopen_holds_while_the_item_keeps_keyboard_focus() -> None:
    """Left walks out of the submenu and leaves the item focused.

    The close must survive the next tick: a deliberate walk-out that reopens a
    frame later is no walk-out at all. Right re-enters by clearing the flag.
    """
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    opened = False

    def _open() -> None:
        nonlocal opened
        opened = True

    item._open_submenu = _open  # type: ignore[method-assign]
    item._suppress_reopen = True
    item.state.focused = True
    item._focus_from_pointer = False
    item.state.hovered = False

    item._update_submenu_visibility()

    assert opened is False
    assert item._suppress_reopen is True


def test_submenu_suppress_reopen_clears_once_the_focus_leaves() -> None:
    item = SubMenuItem("Export", items=[MenuItem("PNG")])
    item._suppress_reopen = True
    item.state.focused = True
    item._focus_from_pointer = False

    item._update_submenu_visibility()
    item.state.focused = False
    item._update_submenu_visibility()

    assert item._suppress_reopen is False


def _label_left(item: MenuItem) -> int:
    label = item._label_widget
    assert label is not None
    rect = label.global_layout_rect
    assert rect is not None
    return rect[0]


def test_reserved_leading_icon_lines_the_label_up_with_an_icon(nuiitivet_app) -> None:
    with_icon = MenuItem("Save", leading_icon=Symbols.check)
    reserved = MenuItem("Open", reserve_leading_icon=True)
    submenu = SubMenuItem("More", items=[MenuItem("Zoom")], reserve_leading_icon=True)
    plain = MenuItem("Close")
    app = nuiitivet_app(Menu(items=[with_icon, reserved, submenu, plain]), size=(600, 400))
    app.settle()

    assert _label_left(reserved) == _label_left(with_icon)
    assert _label_left(submenu) == _label_left(with_icon)
    assert _label_left(plain) < _label_left(with_icon)


def test_reserved_leading_icon_follows_the_style_icon_size(nuiitivet_app) -> None:
    style = MenuStyle.standard().copy_with(icon_size=28)
    with_icon = MenuItem("Save", leading_icon=Symbols.check)
    reserved = MenuItem("Open", reserve_leading_icon=True)
    app = nuiitivet_app(Menu(items=[with_icon, reserved], style=style), size=(600, 400))
    app.settle()

    assert _label_left(reserved) == _label_left(with_icon)


def test_reserved_leading_icon_adds_no_space_beside_an_icon() -> None:
    item = MenuItem("Save", leading_icon=Symbols.check, reserve_leading_icon=True)
    row = item.children_snapshot()[0].children_snapshot()[0]
    children = row.children_snapshot()

    assert isinstance(children[0], Icon)
    assert isinstance(children[1], Text)


_LONG_LABEL = "Show all of the hidden windows of this app again"


@pytest.fixture
def drawn_texts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The lines of text drawn since the test began."""
    drawn: list[str] = []
    make_text_blob = text_module.make_text_blob

    def record(line: str, *args: Any) -> object:
        drawn.append(line)
        return make_text_blob(line, *args)

    monkeypatch.setattr(text_module, "make_text_blob", record)
    return drawn


def _paint(app: Any, tmp_path: Path) -> None:
    app.app.render_to_png(str(tmp_path / "menu.png"))


def _rect(widget: Any) -> tuple[int, int, int, int]:
    rect = widget.global_layout_rect
    assert rect is not None
    return rect


def _right(widget: Any) -> int:
    x, _, width, _ = _rect(widget)
    return x + width


def _content_right(menu: Menu) -> int:
    """Where the padding of an item of ``menu`` begins on the right."""
    style = menu.style
    return _right(menu) - style.item_horizontal_inset - style.item_horizontal_padding


def _trailing(item: MenuItem) -> Text | Icon:
    trailing = item._trailing_text_widget or item._trailing_icon_widget
    assert trailing is not None
    return trailing


def _assert_label_gave_way(menu: Menu, item: MenuItem, drawn: list[str]) -> None:
    trailing = _trailing(item)
    assert _right(trailing) == _content_right(menu)
    assert _rect(trailing)[2] == trailing.preferred_size()[0]
    assert _right(item._label_widget) <= _rect(trailing)[0] - menu.style.item_spacing
    _assert_cut(item, drawn)


def _assert_cut(item: MenuItem, drawn: list[str]) -> None:
    assert item.label not in drawn
    assert any(line.endswith("…") and item.label.startswith(line[:-1]) and len(line) > 1 for line in drawn)


_LONG_ITEMS: list[Any] = [
    pytest.param(lambda: MenuItem(_LONG_LABEL, trailing_text="Ctrl+Shift+X"), id="trailing_text"),
    pytest.param(lambda: MenuItem(_LONG_LABEL, trailing_icon="check"), id="trailing_icon"),
    pytest.param(lambda: MenuItem(_LONG_LABEL, leading_icon="save", trailing_text="Ctrl+X"), id="leading_icon"),
    pytest.param(lambda: SubMenuItem(_LONG_LABEL, items=[MenuItem("Zoom")]), id="submenu"),
]


@pytest.mark.parametrize("make_item", _LONG_ITEMS)
def test_a_long_label_gives_way_to_what_stands_after_it(
    nuiitivet_app, tmp_path: Path, drawn_texts: list[str], make_item: Callable[[], MenuItem]
) -> None:
    item = make_item()
    menu = Menu(items=[item])
    app = nuiitivet_app(Column([menu]), size=(600, 400))
    app.settle()
    _paint(app, tmp_path)

    assert _rect(menu)[2] == menu.style.max_width
    _assert_label_gave_way(menu, item, drawn_texts)


@pytest.mark.parametrize("make_item", _LONG_ITEMS)
def test_a_long_label_gives_way_in_a_popup_in_a_narrow_window(
    nuiitivet_app, tmp_path: Path, drawn_texts: list[str], make_item: Callable[[], MenuItem]
) -> None:
    item = make_item()
    menu = Menu(items=[item])
    app = nuiitivet_app(Text("File").modifier(popup(menu, is_open=State(True))), size=(220, 400))
    app.settle()
    _paint(app, tmp_path)

    assert _rect(menu)[2] < menu.style.max_width
    assert _right(menu) <= 220
    _assert_label_gave_way(menu, item, drawn_texts)


@pytest.mark.parametrize("make_item", _LONG_ITEMS)
def test_a_long_label_gives_way_in_a_menu_given_its_width(
    nuiitivet_app, tmp_path: Path, drawn_texts: list[str], make_item: Callable[[], MenuItem]
) -> None:
    item = make_item()
    menu = Menu(items=[item])
    menu._match_width(lambda: 200)
    app = nuiitivet_app(Column([menu]), size=(600, 400))
    app.settle()
    _paint(app, tmp_path)

    assert _rect(menu)[2] == 200
    _assert_label_gave_way(menu, item, drawn_texts)


def test_a_long_dropdown_option_is_cut_at_the_width_of_the_field(
    nuiitivet_app, tmp_path: Path, drawn_texts: list[str]
) -> None:
    options = [DropdownOption(_LONG_LABEL, 1), DropdownOption("Cut", 2)]
    dropdown = DropdownField(options, value=2, width=160, key="field")
    app = nuiitivet_app(Column([dropdown], padding=16), size=(600, 400))
    app.settle()
    app.click(key="field")
    app.settle()
    _paint(app, tmp_path)

    item = dropdown._items[0]
    assert _right(item._label_widget) == _content_right(dropdown._menu)
    _assert_cut(item, drawn_texts)


def test_a_label_left_no_room_is_not_drawn_over_the_trailing_text(
    nuiitivet_app, tmp_path: Path, drawn_texts: list[str]
) -> None:
    item = MenuItem(_LONG_LABEL, trailing_text="Ctrl+Shift+X")
    menu = Menu(items=[item])
    style = menu.style
    trailing_width = _trailing(item).preferred_size()[0]
    menu._match_width(
        lambda: trailing_width
        + style.item_spacing
        + 2 * (style.item_horizontal_inset + style.item_horizontal_padding)
    )
    app = nuiitivet_app(Column([menu]), size=(600, 400))
    app.settle()
    _paint(app, tmp_path)

    assert _right(_trailing(item)) == _content_right(menu)
    assert _LONG_LABEL not in drawn_texts


def test_labels_that_fit_keep_the_menu_width_and_the_trailing_text_place(
    nuiitivet_app, tmp_path: Path, drawn_texts: list[str]
) -> None:
    widest = MenuItem("Close Window", trailing_text="Ctrl+W")
    short = MenuItem("Cut", trailing_text="Ctrl+X")
    menu = Menu(items=[widest, short, SubMenuItem("More", items=[MenuItem("Zoom")])])
    app = nuiitivet_app(Column([menu]), size=(600, 400))
    app.settle()
    _paint(app, tmp_path)

    style = menu.style
    assert widest._label_widget is not None
    label_width = widest._label_widget.preferred_size()[0]
    trailing_width = _trailing(widest).preferred_size()[0]
    insets = 2 * (style.item_horizontal_inset + style.item_horizontal_padding)
    assert _rect(menu)[2] == insets + label_width + 2 * style.item_spacing + trailing_width
    assert _rect(menu)[2] < style.max_width
    assert [_right(_trailing(item)) for item in menu._focusable_items] == [_content_right(menu)] * 3
    assert {"Close Window", "Cut", "More"} <= set(drawn_texts)


def test_a_label_alone_keeps_the_menu_width_and_may_fill_the_item(
    nuiitivet_app, tmp_path: Path, drawn_texts: list[str]
) -> None:
    item = MenuItem("Close every window")
    label = item._label_widget
    assert label is not None
    label_width = label.preferred_size()[0]
    style = MenuStyle.standard()
    insets = 2 * (style.item_horizontal_inset + style.item_horizontal_padding)
    free = Menu(items=[MenuItem("Close every window")])
    full = Menu(items=[item], style=style.copy_with(max_width=insets + label_width))
    app = nuiitivet_app(Column([free, full]), size=(600, 400))
    app.settle()
    _paint(app, tmp_path)

    assert _rect(free)[2] == insets + label_width + style.item_spacing
    assert _rect(full)[2] == insets + label_width
    assert set(drawn_texts) == {"Close every window"}


def test_a_screen_reader_gets_the_whole_label_of_a_cut_item(nuiitivet_app) -> None:
    menu = Menu(items=[MenuItem(_LONG_LABEL, trailing_text="Ctrl+Shift+X"), MenuItem("Cut")])
    app = nuiitivet_app(Column([menu]), size=(600, 400))
    app.settle()

    entries = app.window.semantics_tree().entries.values()
    names = [entry.semantics.label for entry in entries if entry.semantics.role is SemanticsRole.MENU_ITEM]
    assert len(names) == 2
    assert _LONG_LABEL in names[0]
