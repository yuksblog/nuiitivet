"""A popup closes as its widget starts to be hidden, and one asked for meanwhile opens once the widget is shown."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

import pytest

from nuiitivet.animation.motion import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern
from nuiitivet.input.codes import BUTTON_RIGHT
from nuiitivet.layout.collapsible import Collapsible
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.deck import Deck
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.layout.slot import Slot
from nuiitivet.layout.spacer import Spacer
from nuiitivet.material.buttons import Button
from nuiitivet.material.date_picker import DockedDatePicker
from nuiitivet.material.dropdown_field import DropdownField, DropdownOption
from nuiitivet.material.fab_menu import FabMenu, FabMenuItem
from nuiitivet.material.menu import Menu, MenuItem, SubMenuItem
from nuiitivet.material.text import Text
from nuiitivet.modifiers.context_menu import context_menu
from nuiitivet.modifiers.popup import popup
from nuiitivet.modifiers.tooltip import TooltipBox, tooltip
from nuiitivet.modifiers.visible import visible
from nuiitivet.navigation.navigator import Navigator
from nuiitivet.observable import State
from nuiitivet.scrolling import ScrollController
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.shown import is_shown, stays_shown
from nuiitivet.widgeting.widget import Widget

_SIZE = (400, 600)


def _fade(seconds: float = 0.1) -> TransitionDefinition:
    return TransitionDefinition(motion=LinearMotion(seconds), pattern=FadePattern(start_alpha=0.0))


@dataclass(frozen=True)
class _Motions:
    """An enter and an exit transition, of a route or of a popup."""

    enter: TransitionDefinition = field(default_factory=_fade)
    exit_: TransitionDefinition = field(default_factory=_fade)


# A popup's closing motion that outlasts every transition of the page.
_SLOW_EXIT = _Motions(enter=_fade(0.0), exit_=_fade(30.0))


def _panel() -> Widget:
    return Container(Text("panel"), width=80, height=40)


@dataclass
class _Page:
    """A widget in a container that can hide it."""

    root: Widget
    hide: Callable[[], None]
    show: Callable[[], None]


def _hidden_by(kind: str, widget: Widget, *, fades: bool = False, hidden: bool = False) -> _Page:
    """``widget`` in the container ``kind``."""
    transition = _fade() if fades else None
    if kind == "deck":
        index = State(1 if hidden else 0)
        root: Widget = Deck([Column([widget]), Text("page 2")], index=index, transition=transition)
        return _Page(root, lambda: setattr(index, "value", 1), lambda: setattr(index, "value", 0))
    shown = State(not hidden)
    if kind == "collapsible":
        motion = LinearMotion(0.1 if fades else 0.0)
        root = Column([Collapsible(widget, opened=shown, motion=motion)])
    else:
        assert kind == "visible"
        root = Column([widget.modifier(visible(shown, transition=transition))])
    return _Page(root, lambda: setattr(shown, "value", False), lambda: setattr(shown, "value", True))


_every_container = pytest.mark.parametrize("kind", ["deck", "visible", "collapsible"])
_with_or_without_fade = pytest.mark.parametrize("fades", [False, True], ids=["instant", "fade"])


# --- Hidden while open --------------------------------------------------------------


@_every_container
@_with_or_without_fade
async def test_a_popup_closes_as_its_widget_starts_to_leave_and_stays_closed(kind: str, fades: bool) -> None:
    is_open = State(True)
    anchor = Button("File").modifier(popup(_panel(), is_open=is_open))
    page = _hidden_by(kind, anchor, fades=fades)
    with AppHarness(page.root, size=_SIZE) as app:
        await app.idle()
        assert len(app.open_overlays) == 1

        page.hide()
        app.settle()
        assert (app.open_overlays, is_open.value) == ((), False)
        if fades:
            assert is_shown(anchor)

        await app.wait_for(lambda: not is_shown(anchor))
        page.show()
        await app.wait_for(lambda: stays_shown(anchor))
        await app.idle()
        assert (app.open_overlays, is_open.value) == ((), False)


@pytest.mark.parametrize("hidden_first", [True, False], ids=["visible_first", "visible_last"])
@_with_or_without_fade
async def test_a_popup_closes_wherever_visible_stands_among_the_modifiers(hidden_first: bool, fades: bool) -> None:
    is_open, shown = State(True), State(True)
    hiding = visible(shown, transition=_fade() if fades else None)
    opening = popup(_panel(), is_open=is_open)
    anchor = Button("File").modifier(hiding | opening if hidden_first else opening | hiding)
    with AppHarness(Column([anchor]), size=_SIZE) as app:
        await app.idle()
        assert len(app.open_overlays) == 1
        shown.value = False
        app.settle()
        assert (app.open_overlays, is_open.value) == ((), False)


@pytest.mark.parametrize("hidden_first", [True, False], ids=["visible_first", "visible_last"])
async def test_a_popup_over_a_widget_hidden_from_the_start_does_not_open(hidden_first: bool) -> None:
    is_open = State(True)
    opening = popup(_panel(), is_open=is_open)
    anchor = Button("File").modifier(visible(False) | opening if hidden_first else opening | visible(False))
    with AppHarness(Column([anchor]), size=_SIZE) as app:
        await app.idle()
        assert (app.open_overlays, is_open.value) == ((), True)


async def test_a_fade_turned_back_midway_does_not_open_the_popup_again() -> None:
    is_open, shown = State(True), State(True)
    anchor = Button("File").modifier(popup(_panel(), is_open=is_open) | visible(shown, transition=_fade(30.0)))
    with AppHarness(Column([anchor]), size=_SIZE) as app:
        await app.idle()
        shown.value = False
        app.settle()
        shown.value = True
        app.settle()
        assert (app.open_overlays, is_open.value) == ((), False)


async def test_a_page_left_and_come_back_to_in_one_handler_keeps_its_popup() -> None:
    is_open, index = State(True), State(0)
    anchor = Button("File").modifier(popup(_panel(), is_open=is_open))
    with AppHarness(Deck([Column([anchor]), Text("page 2")], index=index), size=_SIZE) as app:
        await app.idle()
        index.value = 1
        index.value = 0
        await app.idle()
        assert (len(app.open_overlays), is_open.value) == (1, True)


async def test_a_popup_asked_for_between_leaving_and_coming_back_in_one_handler_opens() -> None:
    is_open, index = State(False), State(0)
    anchor = Button("File").modifier(popup(_panel(), is_open=is_open))
    with AppHarness(Deck([Column([anchor]), Text("page 2")], index=index), size=_SIZE) as app:
        await app.idle()
        index.value = 1
        is_open.value = True
        index.value = 0
        await app.idle()
        assert (len(app.open_overlays), is_open.value) == (1, True)


@pytest.mark.parametrize("next_child", [None, "text"])
async def test_a_popup_closes_as_a_slot_starts_to_drop_its_widget(next_child: Optional[str]) -> None:
    is_open, value = State(True), State(0)
    anchor = Button("File").modifier(popup(_panel(), is_open=is_open))
    other = None if next_child is None else Text(next_child)
    slot = Slot(value, lambda number: anchor if number == 0 else other, transition=_fade(30.0))
    with AppHarness(slot, size=_SIZE) as app:
        await app.idle()
        assert len(app.open_overlays) == 1
        value.value = 1
        app.settle()
        assert is_shown(anchor)
        assert (app.open_overlays, is_open.value) == ((), False)


async def test_a_removed_widget_keeps_its_is_open() -> None:
    is_open, numbers = State(True), State([1])
    column = Column.builder(numbers, lambda _n, _i: Button("File").modifier(popup(_panel(), is_open=is_open)))
    with AppHarness(column, size=_SIZE) as app:
        await app.idle()
        numbers.value = []
        await app.idle()
        assert (app.open_overlays, is_open.value) == ((), True)
        numbers.value = [2]
        await app.idle()
        assert (len(app.open_overlays), is_open.value) == (1, True)


# --- The closing motion ---------------------------------------------------------------


async def test_the_closing_motion_plays_while_the_page_leaves_and_is_cut_when_it_has_left() -> None:
    is_open = State(False)
    panel = _panel()
    anchor = Button("File").modifier(popup(panel, is_open=is_open, transition=_SLOW_EXIT))
    page = _hidden_by("deck", anchor, fades=True)
    with AppHarness(page.root, size=_SIZE) as app:
        is_open.value = True
        await app.idle()
        page.hide()
        app.settle()
        assert is_open.value is False
        assert app.open_overlays == (panel,)

        # Asked at each step of the wait: no frame may have the panel over the new page.
        await app.wait_for(lambda: not is_shown(anchor))
        app.settle()
        assert app.open_overlays == ()


async def test_the_closing_motion_is_cut_when_a_popped_screen_is_gone() -> None:
    is_open = State(False)
    panel = _panel()
    anchor = Button("File").modifier(popup(panel, is_open=is_open, transition=_SLOW_EXIT))
    navigator = Navigator(Text("home"))
    with AppHarness(navigator, size=_SIZE) as app:
        navigator.push(Column([anchor]), transition=_Motions())
        await app.wait_for(lambda: not app.in_transition)
        is_open.value = True
        await app.idle()
        assert app.open_overlays == (panel,)

        navigator.pop()
        await app.wait_for(lambda: not is_open.value)
        assert app.open_overlays == (panel,)
        await app.wait_for(lambda: len(app.route_stack) == 1)
        assert app.open_overlays == ()


async def test_a_closing_motion_that_runs_already_is_cut_too() -> None:
    is_open = State(True)
    anchor = Button("File").modifier(popup(_panel(), is_open=is_open, transition=_SLOW_EXIT))
    page = _hidden_by("deck", anchor)
    with AppHarness(page.root, size=_SIZE) as app:
        await app.idle()
        is_open.value = False
        await app.idle()
        assert len(app.open_overlays) == 1
        page.hide()
        app.settle()
        assert app.open_overlays == ()


async def test_a_removed_widget_leaves_its_popup_to_its_closing_motion() -> None:
    is_open, numbers = State(True), State([1])
    column = Column.builder(
        numbers, lambda _n, _i: Button("File").modifier(popup(_panel(), is_open=is_open, transition=_SLOW_EXIT))
    )
    with AppHarness(column, size=_SIZE) as app:
        await app.idle()
        numbers.value = []
        await app.idle()
        assert len(app.open_overlays) == 1


# --- Input ----------------------------------------------------------------------------


@pytest.mark.parametrize("closed_first", [False, True], ids=["open", "closing"])
async def test_a_push_gives_the_click_and_enter_to_the_new_screen(closed_first: bool) -> None:
    log: list[str] = []
    is_open = State(False)
    menu = Menu([MenuItem("Delete", on_click=lambda: log.append("Delete"))])
    anchor = Button("File", on_click=lambda: None).modifier(popup(menu, is_open=is_open, transition=_SLOW_EXIT))
    navigator = Navigator(Column([anchor]))
    with AppHarness(navigator, size=_SIZE) as app:
        app.key("tab")
        is_open.value = True
        await app.idle()
        app.key("down")
        if closed_first:
            is_open.value = False
        new = Button("New", on_click=lambda: log.append("New"), key="new")
        navigator.push(Column([new]), transition=_Motions(enter=_fade(30.0), exit_=_fade(30.0)))
        app.settle()
        assert app.in_transition
        assert app.open_overlays == (menu,)

        app.key("enter", require_handled=False)
        assert log == []
        app.click(key="new")
        app.key("tab")
        app.key("enter")
        assert log == ["New", "New"]


async def test_escape_during_a_push_is_not_taken_by_the_closing_menu() -> None:
    is_open = State(True)
    anchor = Button("File").modifier(popup(_panel(), is_open=is_open, transition=_SLOW_EXIT))
    navigator = Navigator(Column([anchor]))
    with AppHarness(navigator, size=_SIZE) as app:
        await app.idle()
        navigator.push(Text("page 2"), transition=_Motions())
        app.settle()
        assert len(app.open_overlays) == 1
        app.key("escape")
        await app.wait_for(lambda: len(app.route_stack) == 1)


async def test_over_a_dialog_the_closing_popup_stops_a_close_with_no_target_and_not_escape() -> None:
    panel = _panel()
    anchor = Button("File").modifier(popup(panel, is_open=State(True), transition=_SLOW_EXIT))
    page = _hidden_by("visible", anchor, fades=True)
    page.root.width_sizing = page.root.height_sizing = 200
    with AppHarness(Text("home"), size=_SIZE) as app:
        overlay = app.window.overlay
        dialog = overlay.show(page.root, passthrough=False)
        await app.idle()
        assert app.open_overlays == (page.root, panel)
        page.hide()
        app.settle()
        assert is_shown(anchor)

        # The top entry is in its exit motion, so the entry below stays open.
        overlay.close()
        assert app.open_overlays == (page.root, panel)
        assert not dialog.done()

        app.key("escape")
        await app.idle()
        assert dialog.done()


async def test_cutting_the_closing_motion_ends_no_other_one() -> None:
    panel, other = _panel(), _panel()
    is_open = State(True)
    anchor = Button("File").modifier(popup(panel, is_open=is_open, transition=_SLOW_EXIT))
    page = _hidden_by("deck", anchor)
    with AppHarness(page.root, size=_SIZE) as app:
        await app.idle()
        app.window.overlay.show(other, passthrough=True, transition=_SLOW_EXIT).close()
        assert app.open_overlays == (panel, other)
        page.hide()
        app.settle()
        assert app.open_overlays == (other,)


async def test_the_focus_in_the_popup_goes_to_no_hidden_widget() -> None:
    is_open, index = State(False), State(0)
    menu = Menu([MenuItem("Open")])
    anchor = Button("File", on_click=lambda: None).modifier(popup(menu, is_open=is_open))
    second = Button("page 2", on_click=lambda: None)
    with AppHarness(Deck([Column([anchor]), Column([second])], index=index), size=_SIZE) as app:
        app.key("tab")
        is_open.value = True
        await app.idle()
        app.key("down")
        assert app.window._focused_node is not None

        index.value = 1
        app.settle()
        assert app.window._focused_node is None
        app.key("tab")
        assert app.window._focused_node is not None
        assert app.window._focused_node.owner is second


async def test_a_popup_inside_a_leaving_popup_closes_with_it() -> None:
    inner_open, outer_open = State(True), State(True)
    inner = _panel()
    outer = Container(Button("more").modifier(popup(inner, is_open=inner_open)), width=120, height=80)
    anchor = Button("File").modifier(popup(outer, is_open=outer_open, transition=_SLOW_EXIT))
    page = _hidden_by("deck", anchor, fades=True)
    with AppHarness(page.root, size=_SIZE) as app:
        await app.idle()
        assert app.open_overlays == (outer, inner)
        page.hide()
        app.settle()
        assert app.open_overlays == (outer,)
        assert (outer_open.value, inner_open.value) == (False, False)


# --- Asked for while hidden -------------------------------------------------------------


@_every_container
@_with_or_without_fade
@pytest.mark.parametrize("from_start", [True, False], ids=["from_start", "written"])
async def test_a_popup_asked_for_while_hidden_opens_once_shown(kind: str, fades: bool, from_start: bool) -> None:
    is_open = State(from_start)
    page = _hidden_by(kind, Button("File").modifier(popup(_panel(), is_open=is_open)), fades=fades, hidden=True)
    with AppHarness(page.root, size=_SIZE) as app:
        await app.idle()
        is_open.value = True
        await app.idle()
        assert (app.open_overlays, is_open.value) == ((), True)

        page.show()
        await app.idle()
        assert (len(app.open_overlays), is_open.value) == (1, True)


async def test_a_popup_asked_for_and_taken_back_while_hidden_does_not_open() -> None:
    is_open = State(True)
    page = _hidden_by("deck", Button("File").modifier(popup(_panel(), is_open=is_open)), hidden=True)
    with AppHarness(page.root, size=_SIZE) as app:
        await app.idle()
        is_open.value = False
        page.show()
        await app.idle()
        assert app.open_overlays == ()


@pytest.mark.parametrize("page_first", [True, False])
async def test_a_handler_may_open_the_hint_of_the_page_it_switches_to_in_either_order(page_first: bool) -> None:
    is_open, index = State(False), State(0)

    def go() -> None:
        if page_first:
            index.value = 1
        is_open.value = True
        index.value = 1

    first = Column([Button("Next", on_click=go, key="next")])
    second = Column([Button("File").modifier(popup(_panel(), is_open=is_open))])
    with AppHarness(Deck([first, second], index=index), size=_SIZE) as app:
        app.click(key="next")
        await app.idle()
        assert (len(app.open_overlays), is_open.value) == (1, True)


async def test_a_popup_of_a_row_mounted_during_layout_opens_without_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    def row(number: int, _index: int) -> Widget:
        if number != 60:
            return Spacer(width=40, height=40)
        return Button("File").modifier(popup(_panel(), is_open=State(True)))

    controller = ScrollController()
    rows = Column.lazy(list(range(200)), row, item_height=40)
    with AppHarness(VerticalScrollable(rows, controller=controller), size=_SIZE) as app:
        await app.idle()
        assert app.open_overlays == ()
        controller.scroll_to(2200)
        # The row mounts in this frame's layout, and is painted in the same frame.
        app.window._render_snapshot()
        await app.idle()
        app.window._render_snapshot()
        assert len(app.open_overlays) == 1
    assert "no layout rect" not in caplog.text


# --- Tooltip ------------------------------------------------------------------------------


def _tip(show_delay: float = 0.0) -> ModifierElement:
    return tooltip(_panel(), show_delay=show_delay)


@_every_container
@_with_or_without_fade
async def test_a_tooltip_closes_and_waits_for_the_pointer_to_move(kind: str, fades: bool) -> None:
    anchor = Button("Save", on_click=lambda: None).modifier(_tip())
    page = _hidden_by(kind, anchor, fades=fades)
    with AppHarness(page.root, size=_SIZE) as app:
        app.hover(x=20, y=20)
        await app.idle()
        assert len(app.open_overlays) == 1

        page.hide()
        app.settle()
        assert app.open_overlays == ()
        await app.wait_for(lambda: not is_shown(anchor))
        page.show()
        await app.idle()
        # A Collapsible opens over the point only as its motion goes on.
        await app.wait_for(lambda: page.root.hit_test(22, 20) is not None)
        assert app.open_overlays == ()

        app.hover(x=22, y=20)
        await app.idle()
        assert len(app.open_overlays) == 1


async def test_a_tooltip_about_to_open_does_not_open_over_the_next_page() -> None:
    anchor = Button("Save", on_click=lambda: None).modifier(_tip(show_delay=0.05))
    page = _hidden_by("deck", anchor)
    with AppHarness(page.root, size=_SIZE) as app:
        app.hover(x=20, y=20)
        page.hide()
        app.settle()
        assert isinstance(anchor, TooltipBox)
        assert anchor._open_callback is None
        page.show()
        await app.idle()
        assert app.open_overlays == ()


async def test_a_tooltip_hears_no_drag_that_goes_on_after_its_page_left() -> None:
    anchor = Button("Save", on_click=lambda: None).modifier(_tip())
    page = _hidden_by("deck", anchor)
    with AppHarness(page.root, size=_SIZE) as app:
        await app.idle()
        app.window._dispatch_mouse_press(20, 20)
        page.hide()
        app.settle()
        app.window._dispatch_mouse_motion(22, 20, buttons=1)
        await app.idle()
        app.window._dispatch_mouse_release(22, 20)
        page.show()
        await app.idle()
        assert app.open_overlays == ()

        app.hover(x=24, y=20)
        await app.idle()
        assert len(app.open_overlays) == 1


# --- The other widgets that open a popup -----------------------------------------------------


async def _press_down(app: AppHarness) -> None:
    app.key("tab")
    app.key("down")
    await app.idle()


@pytest.mark.parametrize("name", ["context_menu", "DropdownField", "DockedDatePicker", "FabMenu"])
@_with_or_without_fade
async def test_the_other_popups_close_with_their_widget(name: str, fades: bool) -> None:
    is_open = State(False)
    if name == "context_menu":
        menu = Menu([MenuItem("Open")])
        anchor: Widget = Container(width=100, height=60).modifier(context_menu(menu, is_open=is_open))
    elif name == "DropdownField":
        anchor = DropdownField([DropdownOption("a", "A")], label="Letter")
        is_open = anchor._is_open
    elif name == "DockedDatePicker":
        anchor = DockedDatePicker(value=State(""))
        is_open = anchor._is_open
    else:
        anchor = FabMenu("add", [FabMenuItem("edit", "Edit")])
        is_open = anchor.is_open
    page = _hidden_by("deck", anchor, fades=fades)
    with AppHarness(page.root, size=_SIZE) as app:
        await app.idle()
        if name == "context_menu":
            app.click(x=30, y=30, button=BUTTON_RIGHT)
        elif name == "DropdownField":
            await _press_down(app)
        else:
            is_open.value = True
        await app.idle()
        assert (len(app.open_overlays), is_open.value) == (1, True)

        page.hide()
        app.settle()
        assert is_open.value is False
        await app.wait_for(lambda: not is_shown(anchor))
        app.settle()
        assert app.open_overlays == ()
        assert app.window._focused_node is None

        page.show()
        await app.wait_for(lambda: stays_shown(anchor))
        await app.idle()
        assert (app.open_overlays, is_open.value) == ((), False)


@_every_container
@_with_or_without_fade
async def test_a_submenu_of_a_menu_on_the_page_closes_with_it(kind: str, fades: bool) -> None:
    item = SubMenuItem("More", [MenuItem("Copy")])
    page = _hidden_by(kind, Menu([item, MenuItem("Open")]), fades=fades)
    with AppHarness(page.root, size=_SIZE) as app:
        rect = item.global_layout_rect
        assert rect is not None
        app.hover(x=rect[0] + 20, y=rect[1] + 20)
        await app.wait_for(lambda: len(app.open_overlays) == 1)

        page.hide()
        app.settle()
        assert app.open_overlays == ()
        # The poll would open it again: the item still counts as hovered.
        item._update_submenu_visibility()
        assert app.open_overlays == ()

        await app.wait_for(lambda: not is_shown(item))
        page.show()
        await app.wait_for(lambda: stays_shown(item))
        await app.idle()
        assert app.open_overlays == ()


@pytest.mark.parametrize("clicked_shut", [False, True])
async def test_a_submenu_opens_by_hover_again_once_its_page_is_back(clicked_shut: bool) -> None:
    item = SubMenuItem("More", [MenuItem("Copy")])
    page = _hidden_by("deck", Menu([item, MenuItem("Open")]))
    with AppHarness(page.root, size=_SIZE) as app:
        rect = item.global_layout_rect
        assert rect is not None
        x, y = rect[0] + 20, rect[1] + 20
        app.hover(x=x, y=y)
        await app.wait_for(lambda: len(app.open_overlays) == 1)
        if clicked_shut:
            # The first click pins it, and the second holds it closed until the pointer leaves.
            app.click(x=x, y=y)
            app.click(x=x, y=y)
            assert app.open_overlays == ()
        page.hide()
        app.settle()
        page.show()
        await app.idle()
        assert app.open_overlays == ()

        app.hover(x=x + 2, y=y)
        await app.wait_for(lambda: len(app.open_overlays) == 1)
