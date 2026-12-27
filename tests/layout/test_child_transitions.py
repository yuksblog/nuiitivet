"""Slot and Deck switch their child with a transition.

Each test runs on both: a ``Slot`` over a ``State`` of the child's number, and
a ``Deck`` over a ``State`` of the page's index. The old child keeps showing
while it leaves, the new one enters, and each keeps its own progress.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple

import pytest
import skia as _skia_stubbed

from nuiitivet.animation.motion import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern, SlidePattern, TransitionVisuals
from nuiitivet.layout.child_transition import ChildTransitions, translation
from nuiitivet.layout.column import Column
from nuiitivet.layout.deck import Deck
from nuiitivet.layout.slot import Slot
from nuiitivet.layout.spacer import Spacer
from nuiitivet.layout.stack import Stack
from nuiitivet.observable import State
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.shown import WorksWhileShown
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.clickable import Clickable

skia: Any = _skia_stubbed

Kind = Literal["slot", "deck"]
KINDS: List[Kind] = ["slot", "deck"]

# Long enough that a test reads the progress mid-way; short enough to wait out.
_LONG = 1.0
_SHORT = 0.05

_SIZES: Dict[int, Tuple[int, int]] = {0: (100, 20), 1: (20, 60), 2: (50, 50)}


def _fade(seconds: float) -> TransitionDefinition:
    return TransitionDefinition(motion=LinearMotion(seconds), pattern=FadePattern(start_alpha=0.0))


def _box(i: int) -> Widget:
    width, height = _SIZES.get(i, (40, 40))
    return Spacer(width=width, height=height)


class _Switcher:
    """A Slot or a Deck that shows child ``i`` for the value ``i``."""

    def __init__(
        self,
        kind: Kind,
        make: Callable[[int], Widget] = _box,
        *,
        transition: Optional[TransitionDefinition] = None,
        transition_out: Optional[TransitionDefinition] = None,
        initial: Optional[int] = 0,
        pages: int = 3,
    ) -> None:
        self.kind = kind
        self.value: State[Optional[int]] = State(initial)
        self.built: Dict[int, List[Widget]] = {}
        self.container: Widget
        if kind == "slot":

            def build(i: Optional[int]) -> Optional[Widget]:
                if i is None:
                    return None
                widget = make(i)
                self.built.setdefault(i, []).append(widget)
                return widget

            self.container = Slot(self.value, build, transition=transition, transition_out=transition_out)
        else:
            for i in range(pages):
                self.built[i] = [make(i)]
            self.container = Deck(
                [self.built[i][0] for i in range(pages)],
                index=self.value,  # type: ignore[arg-type]
                transition=transition,
                transition_out=transition_out,
            )

    def child(self, i: int) -> Widget:
        """The widget last built for ``i``."""
        return self.built[i][-1]

    def go(self, i: Optional[int]) -> None:
        self.value.value = i

    def shown(self) -> List[Widget]:
        """The children the container shows, a leaving one included."""
        if isinstance(self.container, Slot):
            return list(self.container.children_snapshot())
        assert isinstance(self.container, Deck)
        return self.container._shown_children()

    def progress(self, widget: Widget) -> Optional[float]:
        transitions = self.container._transitions  # type: ignore[attr-defined]
        return None if transitions is None else transitions.progress(widget)

    def leaving(self) -> List[Widget]:
        transitions = self.container._transitions  # type: ignore[attr-defined]
        return [] if transitions is None else transitions.leaving()

    def size(self) -> Tuple[int, int]:
        rect = self.container.layout_rect
        assert rect is not None
        return (rect[2], rect[3])


def _running(content: Widget) -> AppHarness:
    return AppHarness(content, size=(300, 300))


async def _step(app: AppHarness, seconds: float = 0.2) -> None:
    await asyncio.sleep(seconds)
    app.clock.pump()
    app.settle()


class _Follower(WorksWhileShown):
    """Records each change it hears."""

    def __init__(self) -> None:
        super().__init__(width=20, height=20)
        self.heard: List[bool] = []

    def _on_shown_changed(self, shown: bool) -> None:
        self.heard.append(shown)


class _Painted(Spacer):
    """Records its own paints in a shared log."""

    def __init__(self, name: int, log: List[int]) -> None:
        super().__init__(width=40, height=40)
        self._name = name
        self._log = log

    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        self._log.append(self._name)


def _paint(widget: Widget) -> None:
    rect = widget.layout_rect
    assert rect is not None
    surface: Any = skia.Surface(300, 300)
    widget.paint(surface.getCanvas(), 0, 0, rect[2], rect[3])


# --- Without a transition -----------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_without_a_transition_the_old_child_goes_at_once(kind: Kind) -> None:
    switcher = _Switcher(kind)
    with _running(Column([switcher.container])) as app:
        old = switcher.child(0)
        switcher.go(1)
        app.settle()

        assert switcher.shown() == [switcher.child(1)]
        assert switcher.size() == _SIZES[1]
        if kind == "slot":
            assert not old._mounted
        assert app.clock.pending() == []


@pytest.mark.parametrize("kind", KINDS)
def test_the_child_at_the_mount_is_shown_with_no_transition(kind: Kind) -> None:
    switcher = _Switcher(kind, transition=_fade(_LONG), initial=1)
    switcher.go(2)
    with _running(Column([switcher.container])) as app:
        assert switcher.shown() == [switcher.child(2)]
        assert switcher.progress(switcher.child(2)) is None
        assert app.clock.pending() == []


# --- The enter and the exit ------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
async def test_the_new_child_enters_while_the_old_one_leaves(kind: Kind) -> None:
    switcher = _Switcher(kind, transition=_fade(_LONG))
    with _running(Column([switcher.container])) as app:
        old = switcher.child(0)
        switcher.go(1)
        app.settle()
        new = switcher.child(1)
        assert switcher.shown() == [old, new]
        assert switcher.progress(old) == 1.0
        assert switcher.progress(new) == 0.0

        await _step(app)
        old_progress, new_progress = switcher.progress(old), switcher.progress(new)
        assert old_progress is not None and 0.0 < old_progress < 1.0
        assert new_progress is not None and 0.0 < new_progress < 1.0
        assert switcher.leaving() == [old]


@pytest.mark.parametrize("kind", KINDS)
async def test_the_old_child_is_shown_until_its_exit_ends(kind: Kind) -> None:
    followers: List[_Follower] = []

    def make(i: int) -> Widget:
        follower = _Follower()
        followers.append(follower)
        return follower

    switcher = _Switcher(kind, make, transition=_fade(_SHORT))
    with _running(Column([switcher.container])) as app:
        await app.idle()
        old = switcher.child(0)
        assert isinstance(old, _Follower)
        assert old.heard == [True]

        switcher.go(1)
        app.settle()
        assert old.heard == [True]

        await app.wait_for(lambda: switcher.progress(old) is None)
        app.settle()
        assert old.heard == [True, False]
        assert switcher.shown() == [switcher.child(1)]
        if kind == "slot":
            assert not old._mounted
        else:
            assert old._mounted
        assert app.clock.pending() == []


@pytest.mark.parametrize("kind", KINDS)
async def test_transition_out_is_the_exit(kind: Kind) -> None:
    switcher = _Switcher(kind, transition=_fade(10.0), transition_out=_fade(_SHORT))
    with _running(Column([switcher.container])) as app:
        old = switcher.child(0)
        switcher.go(1)
        app.settle()

        await app.wait_for(lambda: old not in switcher.shown(), timeout=2.0)
        new_progress = switcher.progress(switcher.child(1))
        assert new_progress is not None and new_progress < 0.5


@pytest.mark.parametrize("kind", KINDS)
async def test_the_leaving_child_is_painted_under_the_new_one(kind: Kind) -> None:
    log: List[int] = []
    switcher = _Switcher(kind, lambda i: _Painted(i, log), transition=_fade(_SHORT))
    with _running(Column([switcher.container])) as app:
        old = switcher.child(0)
        switcher.go(1)
        app.settle()
        log.clear()
        _paint(switcher.container)
        assert log == [0, 1]

        await app.wait_for(lambda: switcher.progress(old) is None)
        app.settle()
        log.clear()
        _paint(switcher.container)
        assert log == [1]


@pytest.mark.parametrize("kind", KINDS)
async def test_a_slide_reports_where_the_children_are_drawn(kind: Kind) -> None:
    slide = TransitionDefinition(motion=LinearMotion(_LONG), pattern=SlidePattern(start_x=-30.0, end_x=0.0))
    switcher = _Switcher(kind, transition=slide)
    with _running(Column([switcher.container])) as app:
        assert switcher.container.paint_outsets() == (0, 0, 0, 0)
        switcher.go(1)
        app.settle()

        left, _top, _right, _bottom = switcher.container.paint_outsets()
        assert left > 0
        assert switcher.container._drawn_outsets() is None


# --- A change during a transition ------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
async def test_a_change_during_a_transition_moves_each_child_on_from_what_it_shows(kind: Kind) -> None:
    switcher = _Switcher(kind, transition=_fade(_LONG))
    with _running(Column([switcher.container])) as app:
        first = switcher.child(0)
        switcher.go(1)
        app.settle()
        await _step(app)
        second = switcher.child(1)
        first_progress, second_progress = switcher.progress(first), switcher.progress(second)
        assert first_progress is not None and second_progress is not None

        switcher.go(2)
        app.settle()
        third = switcher.child(2)
        assert switcher.progress(first) == pytest.approx(first_progress, abs=0.05)
        assert switcher.progress(second) == pytest.approx(second_progress, abs=0.05)
        assert switcher.progress(third) == 0.0
        assert switcher.leaving() == [first, second]
        assert switcher.shown() == [first, second, third]


@pytest.mark.parametrize("kind", KINDS)
async def test_a_change_back_during_a_transition(kind: Kind) -> None:
    switcher = _Switcher(kind, transition=_fade(_LONG))
    with _running(Column([switcher.container])) as app:
        first = switcher.child(0)
        switcher.go(1)
        app.settle()
        await _step(app)
        first_progress = switcher.progress(first)
        assert first_progress is not None and first_progress < 1.0

        switcher.go(0)
        app.settle()
        if kind == "deck":
            # The page comes back from what it shows.
            assert switcher.child(0) is first
            assert switcher.progress(first) == pytest.approx(first_progress, abs=0.05)
            assert switcher.leaving() == [switcher.child(1)]
        else:
            # A new child is built; the old one keeps leaving.
            again = switcher.child(0)
            assert again is not first
            assert switcher.progress(again) == 0.0
            assert switcher.progress(first) == pytest.approx(first_progress, abs=0.05)
            assert switcher.leaving() == [first, switcher.child(1)]


# --- A child cut off part-way ------------------------------------------------------

# Pages come in from the right and leave to the left, so every child moves left.
_FROM_RIGHT = 100.0
_TO_LEFT = -100.0
# How far a child moves between a read and the change right after it: a few ticks at most.
_JUMP = 6.0


def _slide(start_x: float, seconds: float = _LONG) -> TransitionDefinition:
    return TransitionDefinition(motion=LinearMotion(seconds), pattern=SlidePattern(start_x=start_x, end_x=0.0))


def _cached(make: Callable[[int], Widget] = _box) -> Callable[[int], Widget]:
    """A builder that hands back the child it built before for the same value."""
    cache: Dict[int, Widget] = {}
    return lambda i: cache.setdefault(i, make(i))


def _sliding(kind: Kind, make: Callable[[int], Widget] = _box, *, pages: int = 3) -> _Switcher:
    return _Switcher(
        kind,
        _cached(make),
        transition=_slide(_FROM_RIGHT),
        transition_out=_slide(_TO_LEFT),
        pages=pages,
    )


def _transitions(switcher: _Switcher) -> ChildTransitions:
    transitions = switcher.container._transitions  # type: ignore[attr-defined]
    assert isinstance(transitions, ChildTransitions)
    return transitions


def _look(switcher: _Switcher, child: Widget) -> TransitionVisuals:
    """How ``child`` is drawn now; the plain look when it is settled."""
    if switcher.progress(child) is None:
        return TransitionVisuals()
    visuals = _transitions(switcher).visuals(child)
    return visuals if visuals is not None else TransitionVisuals()


def _x(switcher: _Switcher, child: Widget) -> float:
    rect = child.layout_rect
    assert rect is not None
    return translation(_look(switcher, child), rect[2], rect[3])[0]


def _moving(switcher: _Switcher) -> List[Widget]:
    children = [child for i in sorted(switcher.built) for child in switcher.built[i]]
    return [child for child in children if switcher.progress(child) is not None]


class _Track:
    """Each moving child's x, read at each step and around each change."""

    def __init__(self, switcher: _Switcher) -> None:
        self.switcher = switcher
        self.xs: Dict[int, List[float]] = {}

    def read(self) -> None:
        for child in _moving(self.switcher):
            self.xs.setdefault(id(child), []).append(_x(self.switcher, child))

    def change(self, app: AppHarness, value: int) -> None:
        """Change the value; every moving child is drawn where it was just before."""
        before = {id(child): _x(self.switcher, child) for child in _moving(self.switcher)}
        self.read()
        self.switcher.go(value)
        app.settle()
        for child in _moving(self.switcher):
            if id(child) in before:
                assert _x(self.switcher, child) == pytest.approx(before[id(child)], abs=_JUMP)
        self.read()

    async def run_out(self, app: AppHarness, timeout: float = 3.0) -> float:
        """Read at each step until nothing moves; the seconds it took."""
        started = time.monotonic()
        while _moving(self.switcher):
            assert time.monotonic() - started < timeout
            await _step(app, 0.03)
            self.read()
        return time.monotonic() - started

    def assert_each_moves_left(self) -> None:
        for xs in self.xs.values():
            for before, after in zip(xs, xs[1:]):
                assert after <= before + 0.5, xs


@pytest.mark.parametrize("kind", KINDS)
async def test_a_page_selected_again_as_it_leaves_comes_back_from_the_left(kind: Kind) -> None:
    switcher = _sliding(kind)
    with _running(Column([switcher.container])) as app:
        track = _Track(switcher)
        first = switcher.child(0)
        track.change(app, 1)
        await _step(app, 0.3)
        left_at = _x(switcher, first)
        assert left_at < -10.0

        track.change(app, 0)
        await _step(app, 0.1)
        assert left_at < _x(switcher, first) < 0.0

        await track.run_out(app)
        assert switcher.progress(first) is None
        assert first in switcher.shown()
        assert _x(switcher, first) == 0.0
        xs = track.xs[id(first)]
        # Out to the left, then back in from the left: never right of where it lies.
        assert max(xs) <= 0.5


@pytest.mark.parametrize("kind", KINDS)
async def test_a_page_passed_by_as_it_enters_leaves_to_the_left(kind: Kind) -> None:
    log: List[int] = []
    switcher = _sliding(kind, lambda i: _Painted(i, log))
    with _running(Column([switcher.container])) as app:
        track = _Track(switcher)
        first = switcher.child(0)
        track.change(app, 1)
        await _step(app, 0.3)
        second = switcher.child(1)
        assert _x(switcher, second) > 10.0

        track.change(app, 2)
        third = switcher.child(2)
        assert switcher.leaving() == [first, second]
        log.clear()
        _paint(switcher.container)
        assert log == [0, 1, 2]

        await track.run_out(app)
        track.assert_each_moves_left()
        assert switcher.shown() == [third]
        assert min(track.xs[id(second)]) < -10.0


@pytest.mark.parametrize("kind", KINDS)
async def test_pages_changed_quickly_each_move_left_and_stop_one_transition_after_the_last(kind: Kind) -> None:
    switcher = _sliding(kind, pages=5)
    with _running(Column([switcher.container])) as app:
        track = _Track(switcher)
        for value in (1, 2, 3, 4):
            track.change(app, value)
            await _step(app, 0.1)
            track.read()

        took = await track.run_out(app)
        track.assert_each_moves_left()
        assert switcher.shown() == [switcher.child(4)]
        assert took < _LONG + 0.3
        for i in range(4):
            assert min(track.xs[id(switcher.child(i))]) < -10.0


@pytest.mark.parametrize("kind", KINDS)
async def test_a_page_switched_again_and_again_is_drawn_on_from_where_it_is(kind: Kind) -> None:
    switcher = _sliding(kind)
    with _running(Column([switcher.container])) as app:
        track = _Track(switcher)
        first = switcher.child(0)
        for value in (1, 0, 1, 2, 0):
            track.change(app, value)
            await _step(app, 0.1)

        await track.run_out(app)
        assert switcher.shown() == [first]
        assert switcher.progress(first) is None
        assert _x(switcher, first) == 0.0


@pytest.mark.parametrize("kind", KINDS)
async def test_a_fade_cut_off_part_way_keeps_its_opacity(kind: Kind) -> None:
    fade_in = TransitionDefinition(motion=LinearMotion(_LONG), pattern=FadePattern(start_alpha=0.0))
    fade_out = TransitionDefinition(motion=LinearMotion(_LONG), pattern=FadePattern(start_alpha=0.0, end_alpha=0.5))
    switcher = _Switcher(kind, _cached(), transition=fade_in, transition_out=fade_out)
    with _running(Column([switcher.container])) as app:
        first = switcher.child(0)
        switcher.go(1)
        app.settle()
        await _step(app, 0.3)
        second = switcher.child(1)
        before: Dict[Widget, float] = {}
        for child in (first, second):
            opacity = _look(switcher, child).opacity
            assert opacity is not None
            before[child] = opacity

        switcher.go(0)
        app.settle()
        for child in (first, second):
            opacity = _look(switcher, child).opacity
            assert opacity is not None and opacity == pytest.approx(before[child], abs=0.06)

        await _step(app, 0.1)
        first_opacity = _look(switcher, first).opacity
        assert first_opacity is not None and first_opacity > before[first]


@pytest.mark.parametrize("kind", KINDS)
async def test_a_child_that_changes_direction_takes_the_timing_of_its_new_direction(kind: Kind) -> None:
    switcher = _Switcher(kind, _cached(), transition=_fade(10.0), transition_out=_fade(_SHORT))
    with _running(Column([switcher.container])) as app:
        switcher.go(1)
        app.settle()
        await _step(app)
        second = switcher.child(1)

        switcher.go(0)
        app.settle()
        # It leaves at the quick pace of transition_out, not the slow one it came in at.
        await app.wait_for(lambda: switcher.progress(second) is None, timeout=0.5)
        assert second not in switcher.leaving()


@pytest.mark.parametrize("kind", KINDS)
async def test_a_change_back_before_the_first_step_settles_both_children(kind: Kind) -> None:
    switcher = _Switcher(kind, _cached(), transition=_fade(_LONG))
    with _running(Column([switcher.container])) as app:
        first = switcher.child(0)
        switcher.go(1)
        app.settle()
        second = switcher.child(1)
        assert switcher.progress(second) == 0.0

        switcher.go(0)
        app.settle()

        assert switcher.progress(first) is None
        assert switcher.progress(second) is None
        assert switcher.shown() == [first]
        assert not any(pending.is_interval for pending in app.clock.pending())


# --- Input -------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
async def test_pointer_and_tab_reach_only_the_new_child_during_a_transition(kind: Kind) -> None:
    clicks: List[int] = []

    def make(i: int) -> Widget:
        width, height = (100, 100) if i == 0 else (20, 20)
        return Clickable(on_click=lambda: clicks.append(i), width=width, height=height)

    switcher = _Switcher(kind, make, transition=_fade(_LONG))
    before, after = Clickable(width=10, height=10), Clickable(width=10, height=10)
    with _running(Column([before, switcher.container, after])) as app:
        switcher.go(1)
        app.settle()
        assert switcher.child(0) in switcher.shown()

        owners = [node.owner for node in app.window._collect_focus_nodes()]
        assert owners == [before, switcher.child(1), after]

        rect = switcher.container.global_layout_rect
        assert rect is not None
        app.click(x=rect[0] + 80, y=rect[1] + 80)
        assert 0 not in clicks


# --- Size --------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
async def test_the_size_is_the_larger_of_the_children_until_the_exit_ends(kind: Kind) -> None:
    switcher = _Switcher(kind, transition=_fade(_SHORT))
    with _running(Column([switcher.container])) as app:
        assert switcher.size() == _SIZES[0]
        old = switcher.child(0)
        switcher.go(1)
        app.settle()
        assert switcher.size() == (100, 60)

        await app.wait_for(lambda: switcher.progress(old) is None)
        app.settle()
        assert switcher.size() == _SIZES[1]


# --- Unmount -----------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
async def test_an_unmount_during_a_transition_ends_it(kind: Kind) -> None:
    switcher = _Switcher(kind, transition=_fade(_LONG))
    stack = Stack([switcher.container])
    with _running(stack) as app:
        old = switcher.child(0)
        switcher.go(1)
        app.settle()
        await _step(app, 0.1)
        assert app.clock.pending() != []

        stack.remove_child(switcher.container)
        assert app.clock.pending() == []
        assert switcher.progress(old) is None
        assert switcher.progress(switcher.child(1)) is None

        stack.add_child(switcher.container)
        app.settle()
        assert switcher.shown() == [switcher.child(1)]
        if kind == "slot":
            assert not old._mounted
        assert app.clock.pending() == []


# --- To or from no child ------------------------------------------------------------


async def test_a_slot_plays_only_the_enter_from_no_child_and_only_the_exit_to_none() -> None:
    switcher = _Switcher("slot", transition=_fade(_SHORT), initial=None)
    with _running(Column([switcher.container])) as app:
        assert switcher.shown() == []
        switcher.go(0)
        app.settle()
        child = switcher.child(0)
        assert switcher.leaving() == []
        assert switcher.progress(child) == 0.0

        await app.wait_for(lambda: switcher.progress(child) is None)
        switcher.go(None)
        app.settle()
        assert switcher.leaving() == [child]
        assert switcher.size() == _SIZES[0]

        await app.wait_for(lambda: switcher.progress(child) is None)
        app.settle()
        assert switcher.shown() == []
        assert switcher.size() == (0, 0)


@pytest.mark.parametrize("transition", [None, _fade(_LONG)])
async def test_a_slot_whose_builder_hands_back_a_child_it_holds_holds_it_once(
    transition: Optional[TransitionDefinition],
) -> None:
    cache: Dict[int, Widget] = {}
    value = State(0)
    slot = Slot(value, lambda i: cache.setdefault(i, _box(i)), transition=transition)
    shared = Spacer(width=10, height=10)
    same = Slot(value, lambda _i: shared, transition=transition)
    with _running(Column([slot, same])) as app:
        value.value = 1
        app.settle()
        value.value = 0
        app.settle()

        assert slot.child is cache[0]
        assert sum(child is cache[0] for child in slot.children_snapshot()) == 1
        assert same.children_snapshot() == [shared]
        assert shared._mounted
