"""A widget that works by itself works only while it is shown."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Callable, Literal, Optional, cast

import pytest

from nuiitivet.animation.motion import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.layout.collapsible import Collapsible
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.deck import Deck
from nuiitivet.layout.for_each import ForEach
from nuiitivet.layout.row import Row
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.layout.spacer import Spacer
from nuiitivet.layout.stack import Stack
from nuiitivet.material.loading_indicator import LoadingIndicator
from nuiitivet.material.progress_indicators import (
    IndeterminateCircularProgressIndicator,
    IndeterminateLinearProgressIndicator,
)
from nuiitivet.modifiers.absorb_pointer import absorb_pointer
from nuiitivet.modifiers.background import background
from nuiitivet.modifiers.block_focus_traversal import block_focus_traversal
from nuiitivet.modifiers.block_pointer import block_pointer
from nuiitivet.modifiers.border import border
from nuiitivet.modifiers.clickable import clickable
from nuiitivet.modifiers.clip import clip
from nuiitivet.modifiers.context_menu import context_menu
from nuiitivet.modifiers.corner_radius import corner_radius
from nuiitivet.modifiers.cursor import cursor
from nuiitivet.modifiers.defer_pointer import defer_pointer
from nuiitivet.modifiers.drop_target import drop_target
from nuiitivet.modifiers.focus import focusable
from nuiitivet.modifiers.hover import hoverable
from nuiitivet.modifiers.key_shortcut import key_shortcut
from nuiitivet.modifiers.on_intent import on_intent
from nuiitivet.modifiers.passthrough_pointer import passthrough_pointer
from nuiitivet.modifiers.pointer_input import pointer_input
from nuiitivet.modifiers.popup import popup
from nuiitivet.modifiers.shadow import shadows
from nuiitivet.modifiers.stick import stick
from nuiitivet.modifiers.tooltip import tooltip
from nuiitivet.modifiers.transform import opacity, rotate, scale, translate
from nuiitivet.modifiers.visible import visible
from nuiitivet.navigation.navigator import Navigator
from nuiitivet.observable import State
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.shown import WorksWhileShown, is_shown, stays_shown
from nuiitivet.widgeting.widget import ComposableWidget, Widget

_MOTION_SECONDS = 0.1


class _Follower(WorksWhileShown):
    """Records each change it hears."""

    def __init__(self) -> None:
        super().__init__(width=20, height=20)
        self.heard: list[bool] = []

    def _on_shown_changed(self, shown: bool) -> None:
        self.heard.append(shown)


class _StayingFollower(WorksWhileShown):
    """Records both changes it hears, in order."""

    def __init__(self) -> None:
        super().__init__(width=20, height=20)
        self.heard: list[tuple[str, bool]] = []

    def _on_shown_changed(self, shown: bool) -> None:
        self.heard.append(("shown", shown))

    def _on_staying_changed(self, staying: bool) -> None:
        self.heard.append(("staying", staying))


def _fade() -> TransitionDefinition:
    return TransitionDefinition(motion=LinearMotion(_MOTION_SECONDS), pattern=FadePattern(start_alpha=0.0))


@dataclass(frozen=True)
class _Moving:
    """A route transition whose two motions last ``_MOTION_SECONDS``."""

    enter: TransitionDefinition = field(default_factory=_fade)
    exit_: TransitionDefinition = field(default_factory=_fade)


def _running(content: "Widget | Callable[[], Widget]", callback_errors: Optional[str] = None) -> AppHarness:
    return AppHarness(content, size=(200, 200), callback_errors=callback_errors)


def _page() -> Widget:
    return Spacer(width=20, height=20)


# --- What hides a widget -----------------------------------------------------------


async def test_a_deck_page_is_shown_only_while_it_is_selected() -> None:
    index = State(0)
    pages = [_Follower(), _Follower()]
    with _running(Deck(pages, index=index)) as app:
        await app.idle()
        assert [page.heard for page in pages] == [[True], []]

        index.value = 1
        await app.idle()
        assert [page.heard for page in pages] == [[True, False], [True]]


async def test_a_deck_page_picked_by_set_index_is_shown() -> None:
    page = _Follower()
    deck = Deck([_page(), page])
    with _running(deck) as app:
        await app.idle()
        deck.set_index(1)
        await app.idle()
        assert page.heard == [True]


async def test_a_page_is_shown_when_the_index_was_read_before_the_deck_heard_of_it() -> None:
    index = State(0)
    decks: list[Deck] = []
    read: list[int] = []
    # Subscribed before the Deck, so it runs before the Deck's own.
    index.subscribe(lambda _value: read.extend(deck.current_index for deck in decks))
    page = _Follower()
    decks.append(Deck([_page(), page], index=index))
    with _running(decks[0]) as app:
        await app.idle()
        index.value = 1
        assert read == [1]
        assert decks[0].needs_layout
        await app.idle()
        assert page.heard == [True]


@pytest.mark.parametrize("condition", [False, State(False)])
async def test_what_visible_hides_is_not_shown(condition: "bool | State[bool]") -> None:
    follower = _Follower()
    with _running(follower.modifier(visible(condition))) as app:
        await app.idle()
        assert follower.heard == []


async def test_visible_follows_its_state() -> None:
    condition = State(True)
    follower = _Follower()
    with _running(follower.modifier(visible(condition))) as app:
        await app.idle()
        condition.value = False
        await app.idle()
        assert follower.heard == [True, False]
        condition.value = True
        await app.idle()
        assert follower.heard == [True, False, True]


_WRAPPING: dict[str, Callable[[], ModifierElement]] = {
    "absorb_pointer": absorb_pointer,
    "background": lambda: background("#ffffff"),
    "block_focus_traversal": block_focus_traversal,
    "block_pointer": block_pointer,
    "border": lambda: border("#000000", 1.0),
    "clickable": lambda: clickable(lambda: None),
    "clip": clip,
    "context_menu": lambda: context_menu(_page(), is_open=State(False)),
    "corner_radius": lambda: corner_radius(4),
    "cursor": lambda: cursor(MouseCursor.POINTER),
    "defer_pointer": defer_pointer,
    "drop_target": lambda: drop_target(on_drop=lambda _files: None),
    "focusable": focusable,
    "hoverable": hoverable,
    "key_shortcut": lambda: key_shortcut("Accel+S", on_trigger=lambda: None),
    "on_intent": lambda: on_intent(str, lambda _intent: None),
    "opacity": lambda: opacity(0.5),
    "passthrough_pointer": passthrough_pointer,
    "pointer_input": lambda: pointer_input(on_press=lambda _event: None),
    "popup": lambda: popup(_page()),
    "rotate": lambda: rotate(10.0),
    "scale": lambda: scale(0.5),
    "shadows": lambda: shadows(None),
    "stick": lambda: stick(_page()),
    "tooltip": lambda: tooltip(_page()),
    "translate": lambda: translate((1.0, 1.0)),
    "visible": lambda: visible(True),
}


@pytest.mark.parametrize("transition", [None, _fade()], ids=["instant", "fade"])
@pytest.mark.parametrize("name", _WRAPPING)
async def test_a_modifiers_wrapper_is_shown_as_its_widget_whatever_the_order(
    name: str, transition: Optional[TransitionDefinition]
) -> None:
    condition = State(False)
    hiding = visible(condition, transition=transition)
    widget = _page()
    before = widget.modifier(hiding | _WRAPPING[name]())
    after = _page().modifier(_WRAPPING[name]())
    assert before._wrapped_widget is not None
    with _running(Column([before, after.modifier(hiding)])) as app:
        await app.idle()
        assert [is_shown(before), is_shown(after)] == [False, False]
        condition.value = True
        await app.idle()
        assert [is_shown(before), is_shown(after)] == [True, True]


class _FollowerBox(_Follower):
    """A modifier's wrapper that follows whether its widget is shown."""

    def __init__(self, child: Widget) -> None:
        super().__init__()
        self.add_child(child)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        child = self.children[0]
        child.layout(width, height)
        child.set_layout_rect(0, 0, width, height)


class _Following(ModifierElement):
    def apply(self, widget: Widget) -> Widget:
        return _FollowerBox(widget)


async def test_a_wrapper_hears_of_a_visible_applied_before_it() -> None:
    condition = State(True)
    box = cast(_FollowerBox, _page().modifier(visible(condition) | _Following()))
    with _running(box) as app:
        await app.idle()
        condition.value = False
        await app.idle()
        assert box.heard == [True, False]
        condition.value = True
        await app.idle()
        assert box.heard == [True, False, True]


async def test_a_wrapper_hears_of_a_visible_applied_before_it_when_the_exit_has_ended() -> None:
    condition = State(True)
    box = cast(_FollowerBox, _page().modifier(visible(condition, transition=_fade()) | _Following()))
    with _running(box) as app:
        await app.idle()
        condition.value = False
        await app.idle()
        assert is_shown(box)
        await app.wait_for(lambda: box.heard == [True, False])
        assert not is_shown(box)


async def test_a_wrapper_around_a_component_that_builds_something_hidden_is_shown() -> None:
    class _Hidden(ComposableWidget):
        def build(self) -> Widget:
            return _page().modifier(visible(False))

    box = _Hidden().modifier(hoverable())
    with _running(box) as app:
        await app.idle()
        assert is_shown(box)


async def test_a_wrapper_around_a_closed_collapsible_is_shown() -> None:
    box = Collapsible(_page(), opened=False).modifier(hoverable())
    with _running(box) as app:
        await app.idle()
        assert is_shown(box)


async def test_a_covered_screen_is_not_shown_until_it_is_on_top_again() -> None:
    follower = _Follower()
    with _running(follower) as app:
        await app.idle()
        navigator = Navigator.of(follower)
        navigator.push(_page(), transition=_Moving())
        await app.wait_for(lambda: not app.in_transition)
        await app.idle()
        assert follower.heard == [True, False]

        navigator.pop()
        await app.wait_for(lambda: len(navigator.stack) == 1)
        await app.idle()
        assert follower.heard == [True, False, True]


async def test_the_screens_below_the_top_are_not_shown_from_the_start() -> None:
    below, top = _Follower(), _Follower()
    navigator = Navigator.routes([below, top])
    with _running(navigator) as app:
        await app.idle()
        assert (below.heard, top.heard) == ([], [True])


# --- What does not -----------------------------------------------------------------


async def test_a_widget_behind_a_dialog_is_shown() -> None:
    follower = _Follower()
    with _running(Container(follower)) as app:
        await app.idle()
        app.window.overlay.show(_page(), passthrough=False)
        await app.idle()
        assert app.open_overlays
        assert follower.heard == [True]


async def test_a_widget_at_opacity_zero_is_shown() -> None:
    follower = _Follower()
    with _running(follower.modifier(opacity(0.0))) as app:
        await app.idle()
        assert follower.heard == [True]


async def test_a_widget_scrolled_out_of_view_is_shown() -> None:
    follower = _Follower()
    content = Column([Spacer(width=20, height=2000), follower])
    with _running(VerticalScrollable(content)) as app:
        await app.idle()
        assert follower.heard == [True]


# --- Transitions -------------------------------------------------------------------


async def test_both_screens_are_shown_until_the_push_ends() -> None:
    below, top = _Follower(), _Follower()
    navigator = Navigator(below)
    with _running(navigator) as app:
        await app.idle()
        navigator.push(top, transition=_Moving())
        app.settle()
        assert navigator.in_transition
        assert (below.heard, top.heard) == ([True], [True])

        await app.wait_for(lambda: not navigator.in_transition)
        await app.idle()
        assert (below.heard, top.heard) == ([True, False], [True])


async def test_both_screens_are_shown_until_the_pop_ends() -> None:
    below, top = _Follower(), _Follower()
    navigator = Navigator(below)
    with _running(navigator) as app:
        await app.idle()
        navigator.push(top, transition=_Moving())
        await app.wait_for(lambda: not navigator.in_transition)
        await app.idle()

        navigator.pop()
        await app.wait_for(lambda: navigator._transition is not None)
        assert (is_shown(below), is_shown(top)) == (True, True)
        assert below.heard == [True, False, True]

        await app.wait_for(lambda: len(navigator.stack) == 1)
        assert top.heard == [True, False]


async def test_a_push_and_a_pop_without_motion_change_what_is_shown() -> None:
    below = _Follower()
    navigator = Navigator(below)
    with _running(navigator) as app:
        await app.idle()
        navigator.push(_page())
        await app.idle()
        assert below.heard == [True, False]

        navigator.pop()
        await app.wait_for(lambda: len(navigator.stack) == 1)
        await app.idle()
        assert below.heard == [True, False, True]


async def test_a_push_that_raises_during_a_transition_leaves_the_stack_settled() -> None:
    below, top = _Follower(), _Follower()
    navigator = Navigator(below)
    with _running(navigator) as app:
        await app.idle()
        navigator.push(top, transition=_Moving())
        app.settle()
        app.window._dirty = False
        with pytest.raises(RuntimeError):
            navigator.push(object())
        assert app.window._dirty
        app.settle()
        assert (below.heard, top.heard) == ([True, False], [True])


async def test_an_animated_visible_shows_its_child_until_the_exit_ends() -> None:
    condition = State(True)
    follower = _Follower()
    with _running(follower.modifier(visible(condition, transition=_fade()))) as app:
        await app.idle()
        condition.value = False
        app.settle()
        assert follower.heard == [True]

        await app.wait_for(lambda: not is_shown(follower))
        app.settle()
        assert follower.heard == [True, False]

        condition.value = True
        app.settle()
        assert follower.heard == [True, False, True]


async def test_an_animated_visible_turned_back_midway_never_hides_its_child() -> None:
    condition = State(True)
    follower = _Follower()
    with _running(follower.modifier(visible(condition, transition=_fade()))) as app:
        await app.idle()
        condition.value = False
        await asyncio.sleep(_MOTION_SECONDS / 3)
        app.clock.pump()
        app.settle()
        condition.value = True
        await asyncio.sleep(_MOTION_SECONDS * 1.5)
        await app.idle()
        assert follower.heard == [True]


async def test_an_animated_visible_hidden_again_before_its_first_step_hides_its_child() -> None:
    condition = State(False)
    follower = _Follower()
    with _running(follower.modifier(visible(condition, transition=_fade()))) as app:
        await app.idle()
        condition.value = True
        app.settle()
        assert follower.heard == [True]
        condition.value = False
        app.settle()
        assert follower.heard == [True, False]
        assert not any(pending.is_interval for pending in app.clock.pending())


async def test_a_navigator_unmounted_during_a_transition_mounts_again_settled() -> None:
    below, top = _Follower(), _Follower()
    navigator = Navigator(below)
    stack = Stack([navigator])
    with _running(stack) as app:
        await app.idle()
        navigator.push(top, transition=_Moving())
        app.settle()

        stack.remove_child(navigator)
        assert not navigator.in_transition
        stack.add_child(navigator)
        await app.idle()
        assert (is_shown(below), is_shown(top)) == (False, True)


async def test_a_pop_cut_by_the_unmount_drops_its_screen() -> None:
    below, top = _Follower(), _Follower()
    navigator = Navigator(below)
    stack = Stack([navigator])
    with _running(stack) as app:
        await app.idle()
        navigator.push(top, transition=_Moving())
        await app.wait_for(lambda: not navigator.in_transition)
        navigator.pop()
        await app.wait_for(lambda: navigator._transition is not None)

        stack.remove_child(navigator)
        assert navigator.stack == (below,)
        stack.add_child(navigator)
        await app.idle()
        assert is_shown(below)


# --- Collapsible -------------------------------------------------------------------

_Axis = Literal["both", "horizontal", "vertical"]
_AXES: list[_Axis] = ["both", "horizontal", "vertical"]


def _panel(child: Widget, opened: "bool | State[bool]", axis: _Axis = "both") -> Collapsible:
    content = Container(child, width=40, height=40)
    return Collapsible(content, opened=opened, axis=axis, motion=LinearMotion(_MOTION_SECONDS))


@pytest.mark.parametrize("axis", _AXES)
@pytest.mark.parametrize("by_state", [False, True])
async def test_a_collapsible_mounted_closed_hides_its_child_from_the_start(axis: _Axis, by_state: bool) -> None:
    follower, indicator = _Follower(), LoadingIndicator()
    opened: "bool | State[bool]" = State(False) if by_state else False
    with _running(_panel(Column([follower, indicator]), opened, axis)) as app:
        assert app.clock.pending() == []
        await app.idle()
        assert follower.heard == []
        assert app.clock.pending() == []


@pytest.mark.parametrize("axis", _AXES)
@pytest.mark.parametrize("by_state", [False, True])
async def test_a_collapsible_mounted_open_shows_its_child(axis: _Axis, by_state: bool) -> None:
    follower = _Follower()
    with _running(_panel(follower, State(True) if by_state else True, axis)) as app:
        await app.idle()
        assert follower.heard == [True]


@pytest.mark.parametrize("axis", _AXES)
async def test_a_collapsible_shows_its_child_until_the_closing_ends_and_from_the_start_of_the_opening(
    axis: _Axis,
) -> None:
    opened = State(True)
    follower = _Follower()
    with _running(_panel(follower, opened, axis)) as app:
        await app.idle()
        opened.value = False
        app.settle()
        assert follower.heard == [True]
        await asyncio.sleep(_MOTION_SECONDS / 3)
        app.clock.pump()
        app.settle()
        assert follower.heard == [True]

        await app.wait_for(lambda: not is_shown(follower))
        app.settle()
        assert follower.heard == [True, False]
        assert app.clock.pending() == []

        opened.value = True
        # The start of the frame, before the layout that starts the motion.
        app.window._flush_frame_queues()
        assert follower.heard == [True, False, True]


async def test_a_collapsible_turned_back_midway_never_hides_its_child() -> None:
    opened = State(True)
    follower = _Follower()
    with _running(_panel(follower, opened)) as app:
        await app.idle()
        opened.value = False
        app.settle()
        await asyncio.sleep(_MOTION_SECONDS / 3)
        app.clock.pump()
        app.settle()
        opened.value = True
        app.settle()
        await asyncio.sleep(_MOTION_SECONDS * 1.5)
        await app.idle()
        assert follower.heard == [True]


async def test_a_collapsible_closed_again_while_it_opens_hides_its_child_when_that_ends() -> None:
    opened = State(False)
    follower = _Follower()
    with _running(_panel(follower, opened)) as app:
        await app.idle()
        opened.value = True
        app.settle()
        await asyncio.sleep(_MOTION_SECONDS / 2)
        app.clock.pump()
        app.settle()
        opened.value = False
        app.settle()
        assert follower.heard == [True]
        await app.wait_for(lambda: not is_shown(follower))
        app.settle()
        assert follower.heard == [True, False]


async def test_a_collapsible_closed_again_before_its_first_step_hides_its_child() -> None:
    opened = State(False)
    follower = _Follower()
    with _running(_panel(follower, opened)) as app:
        await app.idle()
        opened.value = True
        app.settle()
        assert follower.heard == [True]
        opened.value = False
        app.settle()
        assert follower.heard == [True, False]
        assert not any(pending.is_interval for pending in app.clock.pending())


@pytest.mark.parametrize("axis", _AXES)
async def test_a_closing_cut_by_the_unmount_ends_after_the_next_mount(axis: _Axis) -> None:
    opened = State(True)
    follower = _Follower()
    panel = _panel(follower, opened, axis)
    stack = Stack([panel])
    with _running(stack) as app:
        await app.idle()
        opened.value = False
        app.settle()
        await asyncio.sleep(_MOTION_SECONDS / 3)
        app.clock.pump()
        stack.remove_child(panel)
        assert follower.heard == [True, False]

        stack.add_child(panel)
        app.settle()
        assert follower.heard == [True, False, True]
        await app.wait_for(lambda: not is_shown(follower))
        app.settle()
        assert follower.heard == [True, False, True, False]
        assert app.clock.pending() == []


async def test_a_closing_cut_less_than_a_pixel_from_its_end_is_closed() -> None:
    opened = State(True)
    follower = _Follower()
    panel = _panel(follower, opened, "vertical")
    stack = Stack([panel])
    with _running(stack) as app:
        await app.idle()
        opened.value = False
        # What an unmount leaves that stops the motion there.
        panel._height_anim.snap_to(0.3)
        stack.remove_child(panel)
        stack.add_child(panel)
        await app.idle()
        assert app.clock.pending() == []
        assert follower.heard == [True, False]


async def test_an_open_collapsible_with_no_room_shows_its_child() -> None:
    follower = _Follower()
    with _running(Column([Container(_panel(follower, State(True)), width=0, height=0)])) as app:
        await app.idle()
        assert follower.heard == [True]


@pytest.mark.parametrize("axis", _AXES)
async def test_an_open_collapsible_shows_a_child_of_no_size(axis: _Axis) -> None:
    follower = _Follower()
    assert follower.preferred_size() == (0, 0)
    with _running(Collapsible(follower, opened=State(True), axis=axis)) as app:
        await app.idle()
        assert follower.heard == [True]


# --- Nesting, and trees that change ------------------------------------------------


async def test_a_widget_is_shown_only_when_every_container_above_shows_it() -> None:
    outer, inner, condition = State(0), State(0), State(False)
    follower = _Follower()
    nested = Deck([_page(), follower.modifier(visible(condition))], index=inner)
    with _running(Deck([_page(), nested], index=outer)) as app:
        for change in (lambda: outer.set(1), lambda: inner.set(1)):
            change()
            await app.idle()
            assert follower.heard == []
        condition.value = True
        await app.idle()
        assert follower.heard == [True]
        outer.value = 0
        await app.idle()
        assert follower.heard == [True, False]


async def test_a_deck_over_a_for_each_shows_the_page_at_its_index() -> None:
    items = State(["a", "b"])
    made: dict[str, _Follower] = {}

    def build(item: str, _index: int) -> Widget:
        made[item] = _Follower()
        return made[item]

    with _running(Deck([ForEach(items, build, key_fn=lambda item, _i: item)], index=0)) as app:
        await app.idle()
        assert (made["a"].heard, made["b"].heard) == ([True], [])

        # No index moves: the page at it does.
        items.value = ["b"]
        await app.idle()
        assert made["b"].heard == [True]


async def test_removing_the_selected_page_shows_the_one_that_takes_its_place() -> None:
    first, second = _Follower(), _Follower()
    deck = Deck([first, second], index=0)
    with _running(deck) as app:
        await app.idle()
        deck.remove_child(first)
        await app.idle()
        assert (first.heard, second.heard) == ([True, False], [True])


@pytest.mark.parametrize("by_state", [False, True])
@pytest.mark.parametrize("read", [False, True])
async def test_removing_the_last_page_while_selected_shows_the_one_before(by_state: bool, read: bool) -> None:
    first, second = _Follower(), _Follower()
    deck = Deck([first, second], index=State(1) if by_state else 1)
    with _running(deck) as app:
        await app.idle()
        deck.remove_child(second)
        if read:
            assert deck.current_index == 0
        await app.idle()
        assert (first.heard, second.heard) == ([True], [True, False])
        assert deck.current_index == 0


async def test_a_page_added_back_at_the_index_of_the_state_is_shown() -> None:
    first, second = _Follower(), _Follower()
    deck = Deck([first, second], index=State(1))
    with _running(deck) as app:
        await app.idle()
        deck.remove_child(second)
        await app.idle()
        deck.add_child(second)
        await app.idle()
        assert deck.current_index == 1
        assert (is_shown(first), is_shown(second)) == (False, True)
        assert second.heard == [True, False, True]


@pytest.mark.parametrize("by_state", [False, True])
async def test_a_deck_over_a_for_each_sizes_and_shows_its_page_as_the_items_shrink_and_grow(by_state: bool) -> None:
    items = State([10, 20, 30])

    def build(size: int, _index: int) -> Widget:
        return Container(_Follower(), width=size, height=size)

    deck = Deck([ForEach(items, build, key_fn=lambda size, _i: size)], index=State(2) if by_state else 2)
    with _running(Row([deck])) as app:
        for shown, size in ([10, 20, 30], 30), ([10], 10), ([10, 20, 30], 30):
            items.value = shown
            await app.idle()
            assert deck.current_index == len(shown) - 1
            assert deck.layout_rect is not None and deck.layout_rect[2:] == (size, size)


async def test_a_widget_moved_to_another_page_follows_its_new_place() -> None:
    follower = _Follower()
    shown, hidden = Stack([]), Stack([follower])
    with _running(Deck([shown, hidden], index=0)) as app:
        await app.idle()
        hidden.remove_child(follower)
        shown.add_child(follower)
        await app.idle()
        assert follower.heard == [True]
        shown.remove_child(follower)
        assert follower.heard == [True, False]


async def test_a_subtree_handed_to_another_page_without_a_removal_follows_its_new_place() -> None:
    follower = _Follower()
    content = Container(follower)
    shown, hidden = Stack([]), Stack([content])
    with _running(Deck([shown, hidden], index=0)) as app:
        await app.idle()
        assert follower.heard == []
        shown.add_child(content)
        await app.idle()
        assert follower.heard == [True]
        hidden.add_child(content)
        await app.idle()
        assert follower.heard == [True, False]


async def test_a_mounted_subtree_a_host_builds_again_follows_its_new_place() -> None:
    follower = _Follower()
    content = Container(follower)

    class _Host(ComposableWidget):
        holds = False

        def build(self) -> Widget:
            return content if self.holds else _page()

    hidden, shown = _Host(), _Host()
    hidden.holds = True
    with _running(Deck([shown, hidden], index=0)) as app:
        await app.idle()
        assert follower.heard == []
        shown.holds = True
        shown.rebuild()
        await app.idle()
        assert follower.heard == [True]


async def test_a_subclass_that_misses_super_still_hears() -> None:
    class _Unchained(_Follower):
        def on_mount(self) -> None:
            return None

    follower = _Unchained()
    stack = Stack([follower])
    with _running(stack) as app:
        await app.idle()
        assert follower.heard == [True]
        stack.remove_child(follower)
        assert follower.heard == [True, False]


async def test_a_rebuilt_host_leaves_the_new_widget_paused_on_a_hidden_page() -> None:
    made: list[_Follower] = []

    class _Host(ComposableWidget):
        def build(self) -> Widget:
            made.append(_Follower())
            return made[-1]

    host = _Host()
    with _running(Deck([_page(), host], index=0)) as app:
        await app.idle()
        host.rebuild()
        await app.idle()
        assert [follower.heard for follower in made] == [[], []]


@pytest.mark.parametrize("strict", [False, True])
async def test_a_widget_a_build_mounts_is_shown_before_that_frame_paints(strict: bool) -> None:
    follower = _Follower()
    stack = Stack([])
    with _running(stack) as app:
        await app.idle()
        # As a build of this frame does, after the start of the frame.
        stack.add_child(follower)
        app.window._finish_layout(strict=strict)
        assert follower.heard == [True]


async def test_a_hot_reload_pauses_the_new_tree_as_the_old_one() -> None:
    made: list[LoadingIndicator] = []

    def root() -> Widget:
        made.append(LoadingIndicator())
        return Deck([_page(), made[-1]], index=0)

    with _running(root) as app:
        await app.idle()
        app.window._commit_content_root(app.window._rebuild_content_root())
        await app.idle()
        assert len(made) == 2
        assert app.clock.pending() == []


async def test_a_follower_that_raises_does_not_stop_the_next() -> None:
    class _Raising(WorksWhileShown):
        def _on_shown_changed(self, shown: bool) -> None:
            raise ValueError("no")

    followers = [_Raising(), _Follower(), _Follower(), _Raising()]
    with _running(Stack(followers), callback_errors="off") as app:
        await app.idle()
        assert [f.heard for f in followers if isinstance(f, _Follower)] == [[True], [True]]


# --- The looping indicators --------------------------------------------------------

_INDICATORS: list[Callable[[], Widget]] = [
    LoadingIndicator,
    IndeterminateCircularProgressIndicator,
    IndeterminateLinearProgressIndicator,
]


def _phase(indicator: Widget) -> float:
    anim = getattr(indicator, "_phase_anim")
    return 0.0 if anim is None else float(anim.value)


async def _let_time_pass(app: AppHarness, seconds: float = 0.1) -> None:
    await asyncio.sleep(seconds)
    app.clock.pump()


@pytest.mark.parametrize("make", _INDICATORS)
async def test_an_indicator_mounted_hidden_never_starts(make: Callable[[], Widget]) -> None:
    indicator = make()
    with _running(Deck([_page(), indicator], index=0)) as app:
        assert app.clock.pending() == []
        await app.idle()
        assert app.clock.pending() == []
        assert _phase(indicator) == 0.0


@pytest.mark.parametrize("make", _INDICATORS)
async def test_a_hidden_indicator_leaves_the_clock_and_goes_on_when_shown(make: Callable[[], Widget]) -> None:
    index = State(0)
    indicator = make()
    with _running(Deck([indicator, _page()], index=index)) as app:
        await app.idle()
        await _let_time_pass(app)
        assert _phase(indicator) > 0.0

        index.value = 1
        await app.idle()
        assert app.clock.pending() == []
        held = _phase(indicator)
        await _let_time_pass(app)
        assert _phase(indicator) == held

        index.value = 0
        await app.idle()
        await _let_time_pass(app)
        assert app.clock.pending() != []
        resumed = _phase(indicator)
        await _let_time_pass(app)
        assert _phase(indicator) > resumed


@pytest.mark.parametrize("make", _INDICATORS)
async def test_an_indicator_unmounted_while_hidden_leaves_nothing_and_starts_where_shown(
    make: Callable[[], Widget],
) -> None:
    index = State(0)
    indicator = make()
    page = Stack([indicator])
    with _running(Deck([page, _page()], index=index)) as app:
        await app.idle()
        index.value = 1
        await app.idle()
        page.remove_child(indicator)
        assert app.clock.pending() == []

        page.add_child(indicator)
        await app.idle()
        assert app.clock.pending() == []
        index.value = 0
        await app.idle()
        assert app.clock.pending() != []
        page.remove_child(indicator)
        assert app.clock.pending() == []


# --- Starting to leave --------------------------------------------------------------


@pytest.mark.parametrize("fades", [False, True], ids=["instant", "fade"])
async def test_a_follower_hears_that_it_starts_to_leave_before_it_is_hidden(fades: bool) -> None:
    index = State(0)
    follower = _StayingFollower()
    deck = Deck([follower, _page()], index=index, transition=_fade() if fades else None)
    with _running(deck) as app:
        await app.idle()
        assert follower.heard == [("shown", True), ("staying", True)]

        follower.heard.clear()
        index.value = 1
        app.settle()
        assert follower.heard[:1] == [("staying", False)]
        assert (is_shown(follower), stays_shown(follower)) == (fades, False)
        await app.wait_for(lambda: not is_shown(follower))
        app.settle()
        assert follower.heard == [("staying", False), ("shown", False)]


async def test_a_removed_follower_does_not_hear_that_it_leaves() -> None:
    follower = _StayingFollower()
    column = Column([follower])
    with _running(column) as app:
        await app.idle()
        follower.heard.clear()
        column.remove_child(follower)
        await app.idle()
        assert follower.heard == [("shown", False)]

        follower.heard.clear()
        column.add_child(follower)
        await app.idle()
        assert follower.heard == [("shown", True), ("staying", True)]


async def test_what_takes_no_input_for_another_reason_stays_shown() -> None:
    blocked, behind = _StayingFollower(), _StayingFollower()
    blocking = block_focus_traversal() | block_pointer()
    with _running(Column([Container(blocked).modifier(blocking), behind])) as app:
        await app.idle()
        app.window.overlay.show(_page(), passthrough=False)
        await app.idle()
        assert stays_shown(blocked) and stays_shown(behind)


async def test_what_a_component_builds_stays_shown() -> None:
    follower = _StayingFollower()

    class _Built(ComposableWidget):
        def build(self) -> Widget:
            return follower

    with _running(Deck([_Built(), _page()], index=0)) as app:
        await app.idle()
        assert follower.heard == [("shown", True), ("staying", True)]
