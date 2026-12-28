"""A widget hidden by ``visible()`` takes no input through a modifier, wherever ``visible()`` stands among them."""

from __future__ import annotations

from typing import Any, Callable, Optional

import pytest

from nuiitivet.animation.motion import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern
from nuiitivet.input.codes import BUTTON_RIGHT
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.layout.collapsible import Collapsible
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.stack import Stack
from nuiitivet.material.buttons import Button
from nuiitivet.material.text import Text
from nuiitivet.modifiers.absorb_pointer import absorb_pointer
from nuiitivet.modifiers.background import background
from nuiitivet.modifiers.block_focus_traversal import block_focus_traversal
from nuiitivet.modifiers.block_pointer import block_pointer
from nuiitivet.modifiers.clickable import clickable
from nuiitivet.modifiers.context_menu import context_menu
from nuiitivet.modifiers.cursor import cursor
from nuiitivet.modifiers.drop_target import drop_target
from nuiitivet.modifiers.focus import focusable
from nuiitivet.modifiers.hover import hoverable
from nuiitivet.modifiers.pointer_input import pointer_input
from nuiitivet.modifiers.stick import stick
from nuiitivet.modifiers.tooltip import tooltip
from nuiitivet.modifiers.visible import visible
from nuiitivet.observable import State
from nuiitivet.runtime.app_events import resolve_mouse_cursor
from nuiitivet.runtime.semantics_tree import ROOT_ID
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.shown import is_shown, takes_input
from nuiitivet.widgeting.widget import Widget

_SIZE = (300, 200)
_FADE = TransitionDefinition(motion=LinearMotion(0.1), pattern=FadePattern(start_alpha=0.0))

# The point inside every widget under test; each stands at the top left corner.
_X, _Y = 20, 20

_either_order = pytest.mark.parametrize("hidden_first", [True, False], ids=["visible_first", "visible_last"])
_with_or_without_fade = pytest.mark.parametrize("transition", [None, _FADE], ids=["instant", "fade"])


def _box(size: int = 100) -> Widget:
    return Container(width=size, height=size)


def _ordered(hidden_first: bool, hiding: ModifierElement, other: ModifierElement) -> ModifierElement:
    return hiding | other if hidden_first else other | hiding


def _over(behind: Widget, front: Widget) -> Widget:
    return Stack([behind, front], width="wt", height="wt")


def _stops(app: AppHarness) -> int:
    return len(app.window._collect_focus_nodes())


@_either_order
@_with_or_without_fade
async def test_a_click_goes_past_a_hidden_widget_until_it_is_shown_again(
    hidden_first: bool, transition: Optional[TransitionDefinition]
) -> None:
    log: list[str] = []
    shown = State(True)
    behind = Container(width="wt", height="wt").modifier(clickable(lambda: log.append("behind")))
    front = _box().modifier(
        _ordered(hidden_first, visible(shown, transition=transition), clickable(lambda: log.append("front")))
    )
    with AppHarness(_over(behind, front), size=_SIZE) as app:
        await app.idle()
        app.click(x=_X, y=_Y)
        # Without an idle in between: the exit transition has not ended here.
        shown.value = False
        app.click(x=_X, y=_Y)
        await app.wait_for(lambda: not is_shown(front))
        app.click(x=_X, y=_Y)
        shown.value = True
        app.click(x=_X, y=_Y)
    assert log == ["front", "behind", "behind", "front"]


def test_a_widget_hidden_from_the_start_takes_no_click() -> None:
    log: list[str] = []
    widget = Text("Save").modifier(visible(False) | clickable(lambda: log.append("click")) | hoverable())
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.click(x=5, y=5)
    assert log == []


@_either_order
@_with_or_without_fade
async def test_a_hidden_widget_is_no_tab_stop_and_gives_up_the_focus(
    hidden_first: bool, transition: Optional[TransitionDefinition]
) -> None:
    heard: list[bool] = []
    shown = State(True)
    widget = _box().modifier(
        _ordered(
            hidden_first,
            visible(shown, transition=transition),
            clickable(lambda: None) | focusable(on_focus_change=lambda focused, _source: heard.append(focused)),
        )
    )
    with AppHarness(Column([widget]), size=_SIZE) as app:
        await app.idle()
        app.key("tab")
        assert (heard, _stops(app)) == ([True], 1)

        shown.value = False
        assert _stops(app) == 0
        app.settle()
        assert (heard, app.window._focused_node) == ([True, False], None)

        shown.value = True
        assert _stops(app) == 1


def test_a_blocker_before_focusable_leaves_one_tab_stop() -> None:
    widget = Button("Save", on_click=lambda: None).modifier(block_focus_traversal() | focusable())
    with AppHarness(Column([widget]), size=_SIZE) as app:
        assert _stops(app) == 1


def _pointer_log(log: list[str]) -> ModifierElement:
    return pointer_input(
        on_press=lambda _e: log.append("press"),
        on_enter=lambda _e: log.append("enter"),
        on_move=lambda _e: log.append("move"),
        on_leave=lambda _e: log.append("leave"),
        on_scroll=lambda _e: log.append("scroll"),
    )


def _touch_everything(app: AppHarness) -> None:
    app.hover(x=_X, y=_Y)
    app.click(x=_X, y=_Y)
    app.click(x=_X, y=_Y, button=BUTTON_RIGHT)
    app.window._dispatch_mouse_scroll(_X, _Y, 0.0, 1.0)
    app.window._dispatch_file_drop(_X, _Y, ["/tmp/a.txt"])


@pytest.mark.parametrize(
    "make",
    [
        lambda log: clickable(lambda: log.append("click")),
        lambda log: hoverable(lambda _hovered: log.append("hover")),
        _pointer_log,
        lambda log: drop_target(lambda _event: log.append("drop")),
    ],
    ids=["clickable", "hoverable", "pointer_input", "drop_target"],
)
@pytest.mark.parametrize("between", [None, background("#ff0000")], ids=["bare", "background"])
@_either_order
@_with_or_without_fade
def test_no_input_modifier_hears_of_a_hidden_widget(
    make: Callable[[list[str]], ModifierElement],
    between: Optional[ModifierElement],
    hidden_first: bool,
    transition: Optional[TransitionDefinition],
) -> None:
    log: list[str] = []
    shown = State(False)
    hiding: ModifierElement = visible(shown, transition=transition)
    if between is not None:
        hiding = hiding | between
    widget = _box().modifier(_ordered(hidden_first, hiding, make(log)))
    with AppHarness(Column([widget]), size=_SIZE) as app:
        _touch_everything(app)
        # The background after visible() is on screen; one before the modifier is part of its widget.
        if hidden_first or between is None:
            assert log == []
        app.hover(x=299, y=199)
        log.clear()
        shown.value = True
        _touch_everything(app)
        assert log != []


@_either_order
def test_a_hidden_widget_opens_no_context_menu(hidden_first: bool) -> None:
    shown = State(False)
    is_open = State(False)
    widget = _box().modifier(_ordered(hidden_first, visible(shown), context_menu(Text("Menu"), is_open=is_open)))
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.click(x=_X, y=_Y, button=BUTTON_RIGHT)
        assert is_open.value is False
        shown.value = True
        app.click(x=_X, y=_Y, button=BUTTON_RIGHT)
        assert is_open.value is True


@_either_order
async def test_a_hidden_widget_opens_no_tooltip(hidden_first: bool) -> None:
    shown = State(False)
    widget = _box().modifier(_ordered(hidden_first, visible(shown), tooltip(Text("Hint"), show_delay=0.0)))
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.hover(x=_X, y=_Y)
        await app.idle()
        assert app.open_overlays == ()
        shown.value = True
        app.hover(x=_X + 1, y=_Y)
        await app.idle()
        assert len(app.open_overlays) == 1


# --- what a wrapper still shows on a hidden widget -----------------------------


def test_a_badge_on_a_hidden_widget_keeps_its_own_click_and_tab_stop() -> None:
    log: list[str] = []
    badge = _box(40).modifier(background("#00ff00") | clickable(lambda: log.append("badge")) | focusable())
    widget = _box().modifier(
        visible(False)
        | stick(badge, target_anchor="top-left", content_anchor="top-left")
        | clickable(lambda: log.append("widget"))
        | focusable()
    )
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.click(x=_X, y=_Y)
        app.click(x=80, y=80)
        app.key("tab")
        assert [node.owner for node in app.window._collect_focus_nodes()] == [badge]
        assert app.window._focused_node.owner is badge
    assert log == ["badge"]


def test_a_badge_that_only_displays_clicks_no_hidden_widget() -> None:
    log: list[str] = []
    shown = State(False)
    badge = _box(40).modifier(background("#00ff00"))
    widget = _box().modifier(
        visible(shown)
        | stick(badge, target_anchor="top-left", content_anchor="top-left")
        | clickable(lambda: log.append("widget"))
    )
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.click(x=_X, y=_Y)
        assert log == []
        shown.value = True
        app.click(x=_X, y=_Y)
    assert log == ["widget"]


@pytest.mark.parametrize(
    ("make", "heard"),
    [
        (lambda log: clickable(lambda: log.append("sticker")), ["base", "sticker"]),
        (lambda _log: block_pointer(), ["base"]),
    ],
    ids=["clickable", "block_pointer"],
)
def test_a_sticker_whose_input_is_off_while_hidden_leaves_the_click_to_the_base(
    make: Callable[[list[str]], ModifierElement], heard: list[str]
) -> None:
    log: list[str] = []
    shown = State(False)
    sticker = _box(40).modifier(visible(shown) | background("#00ff00") | make(log))
    base = _box().modifier(
        clickable(lambda: log.append("base")) | stick(sticker, target_anchor="top-left", content_anchor="top-left")
    )
    with AppHarness(Column([base]), size=_SIZE) as app:
        app.click(x=_X, y=_Y)
        shown.value = True
        app.click(x=_X, y=_Y)
    assert log == heard


def test_a_hover_ends_when_the_widget_is_hidden_and_starts_again_once_it_is_shown() -> None:
    hovers: list[bool] = []
    log: list[str] = []
    shown = State(True)
    # The background stays on screen, so the pointer never leaves the wrapper.
    widget = _box().modifier(visible(shown) | background("#ff0000") | hoverable(hovers.append) | _pointer_log(log))
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.hover(x=_X, y=_Y)
        shown.value = False
        log.clear()
        app.hover(x=_X + 1, y=_Y)
        app.hover(x=_X + 2, y=_Y)
        assert (hovers, log) == ([True, False], ["leave"])

        shown.value = True
        app.hover(x=_X + 3, y=_Y)
        assert (hovers, log) == ([True, False, True], ["leave", "enter", "move"])

        shown.value = False
        app.hover(x=_X + 4, y=_Y)
        app.hover(x=299, y=199)
    assert (hovers, log) == ([True, False, True, False], ["leave", "enter", "move", "leave"])


def test_the_widget_around_hovers_only_while_the_one_inside_is_hidden() -> None:
    outer: list[bool] = []
    shown = State(True)
    inner = _box().modifier(visible(shown) | background("#ff0000") | hoverable(lambda _hovered: None))
    with AppHarness(Column([Column([inner]).modifier(hoverable(outer.append))]), size=_SIZE) as app:
        app.hover(x=_X, y=_Y)
        assert outer == []
        shown.value = False
        app.hover(x=_X + 1, y=_Y)
        assert outer == [True]
        shown.value = True
        app.hover(x=_X + 2, y=_Y)
        app.hover(x=299, y=199)
    assert outer == [True, False]


def test_a_leave_goes_to_no_widget_that_missed_the_enter() -> None:
    log: list[str] = []
    shown = State(True)
    widget = _box().modifier(visible(shown) | background("#ff0000") | _pointer_log(log))
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.hover(x=_X, y=_Y)
        shown.value = False
        app.hover(x=_X + 1, y=_Y)
        shown.value = True
        app.hover(x=299, y=199)
    assert log == ["enter", "move", "leave"]


def test_a_press_on_a_widget_shown_again_under_the_pointer_leaves_enter_and_leave_paired() -> None:
    log: list[str] = []
    shown = State(False)
    widget = _box().modifier(visible(shown) | background("#ff0000") | _pointer_log(log))
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.hover(x=_X, y=_Y)
        shown.value = True
        app.window._dispatch_mouse_press(_X, _Y)
        app.window._dispatch_mouse_motion(_X + 1, _Y, buttons=1)
        app.window._dispatch_mouse_release(_X + 1, _Y)
        app.hover(x=_X + 2, y=_Y)
        app.hover(x=299, y=199)
    assert log == ["enter", "press", "move", "move", "leave"]


@pytest.mark.parametrize("order", ["visible, background, input", "visible, input", "input, visible"])
def test_a_drag_out_of_a_widget_shown_again_under_the_pointer_ends_its_hover(order: str) -> None:
    hovers: list[bool] = []
    shown = State(False)
    parts = {
        "visible": visible(shown),
        "background": background("#ff0000"),
        "input": hoverable(hovers.append) | clickable(lambda: None),
    }
    widget = _box()
    for name in order.split(", "):
        widget = widget.modifier(parts[name])
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.hover(x=_X, y=_Y)
        shown.value = True
        app.window._dispatch_mouse_press(_X, _Y)
        app.window._dispatch_mouse_motion(_X + 1, _Y, buttons=1)
        app.window._dispatch_mouse_release(_X + 1, _Y)
        app.hover(x=299, y=199)
    assert hovers == [True, False]


def test_a_click_with_no_move_before_it_begins_no_hover() -> None:
    log: list[str] = []
    widget = _box().modifier(_pointer_log(log))
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.click(x=_X, y=_Y)
        app.click(x=_X, y=_Y)
    assert "enter" not in log
    assert "press" in log


@_either_order
def test_a_press_that_hides_the_widget_still_hears_its_release(hidden_first: bool) -> None:
    log: list[str] = []
    shown = State(True)

    def press(_event: Any) -> None:
        log.append("press")
        shown.value = False

    drag = pointer_input(
        on_press=press, on_move=lambda _e: log.append("move"), on_release=lambda _e: log.append("release")
    )
    widget = _box().modifier(_ordered(hidden_first, visible(shown), drag))
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.window._dispatch_mouse_press(_X, _Y)
        app.window._dispatch_mouse_motion(_X + 5, _Y, buttons=1)
        app.window._dispatch_mouse_release(_X + 5, _Y)
        app.window._dispatch_mouse_press(_X, _Y)
    assert log == ["press", "move", "release"]


def test_the_cursor_of_a_hidden_widget_is_not_shown() -> None:
    shown = State(False)
    widget = _box().modifier(visible(shown) | background("#ff0000") | cursor(MouseCursor.TEXT))
    with AppHarness(Column([widget]), size=_SIZE) as app:
        assert resolve_mouse_cursor(app.window.root.hit_test(_X, _Y)) is MouseCursor.DEFAULT
        shown.value = True
        assert resolve_mouse_cursor(app.window.root.hit_test(_X, _Y)) is MouseCursor.TEXT


@_either_order
def test_a_drag_that_hides_its_widget_keeps_the_cursor(hidden_first: bool) -> None:
    shown = State(True)

    def hide(_event: Any) -> None:
        shown.value = False

    chain = _ordered(hidden_first, visible(shown), cursor(MouseCursor.TEXT) | pointer_input(on_press=hide))
    widget = _box().modifier(chain)
    with AppHarness(Column([widget]), size=_SIZE) as app:
        app.window._dispatch_mouse_press(_X, _Y)
        owner = app.window._pointer_capture_manager.owner_of(app.window._primary_pointer_id)
        assert (shown.value, resolve_mouse_cursor(owner)) == (False, MouseCursor.TEXT)


@pytest.mark.parametrize("posture", [block_pointer, absorb_pointer])
@_either_order
@_with_or_without_fade
def test_a_posture_on_a_hidden_widget_lets_the_click_through(
    posture: Callable[[], ModifierElement], hidden_first: bool, transition: Optional[TransitionDefinition]
) -> None:
    log: list[str] = []
    shown = State(True)
    behind = Container(width="wt", height="wt").modifier(clickable(lambda: log.append("behind")))
    front = _box().modifier(_ordered(hidden_first, visible(shown, transition=transition), posture()))
    with AppHarness(_over(behind, front), size=_SIZE) as app:
        app.click(x=_X, y=_Y)
        assert log == []
        shown.value = False
        app.click(x=_X, y=_Y)
        assert log == ["behind"]
        shown.value = True
        app.click(x=_X, y=_Y)
    assert log == ["behind"]


@pytest.mark.parametrize(("posture", "clicked"), [(block_pointer, ["badge"]), (absorb_pointer, [])])
def test_a_posture_on_a_hidden_widget_still_rules_the_badge_on_it(
    posture: Callable[[], ModifierElement], clicked: list[str]
) -> None:
    log: list[str] = []
    behind = Container(width="wt", height="wt").modifier(clickable(lambda: log.append("behind")))
    badge = _box(40).modifier(clickable(lambda: log.append("badge")))
    front = _box().modifier(
        visible(False) | stick(badge, target_anchor="top-left", content_anchor="top-left") | posture()
    )
    with AppHarness(_over(behind, front), size=_SIZE) as app:
        app.click(x=_X, y=_Y)
        assert log == clicked
        app.click(x=80, y=80)
    assert log == [*clicked, "behind"]


# --- assistive technology ------------------------------------------------------


@_either_order
async def test_assistive_technology_reads_no_widget_that_is_leaving(hidden_first: bool) -> None:
    shown = State(True)
    # The blocker makes ``focusable()`` the one that is read and focused for the text.
    named = block_focus_traversal() | focusable()
    widget = Text("Save").modifier(_ordered(hidden_first, visible(shown, transition=_FADE), named))
    with AppHarness(Column([widget]), size=_SIZE) as app:
        await app.idle()
        assert len(app.window.semantics_tree().entries[ROOT_ID].children) == 1
        shown.value = False
        assert app.window.semantics_tree().entries[ROOT_ID].children == ()
        shown.value = True
        assert len(app.window.semantics_tree().entries[ROOT_ID].children) == 1


# --- takes_input() -------------------------------------------------------------


async def test_takes_input_stops_as_an_exit_transition_starts_and_is_shown_as_it_ends() -> None:
    shown = State(True)
    widget = _box().modifier(visible(shown, transition=_FADE) | hoverable())
    with AppHarness(Column([widget]), size=_SIZE) as app:
        await app.idle()
        assert (takes_input(widget), is_shown(widget)) == (True, True)
        shown.value = False
        assert (takes_input(widget), is_shown(widget)) == (False, True)
        await app.wait_for(lambda: not is_shown(widget))
        assert takes_input(widget) is False


def test_a_modifier_on_a_closed_collapsible_still_takes_input() -> None:
    log: list[str] = []
    panel = Collapsible(_box(), opened=False, axis="vertical", padding=12).modifier(
        clickable(lambda: log.append("click")) | focusable()
    )
    with AppHarness(Column([panel]), size=_SIZE) as app:
        app.click(x=5, y=5)
        assert (log, _stops(app)) == (["click"], 1)
