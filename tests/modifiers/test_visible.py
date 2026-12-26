"""Tests for visible() modifier (opacity + block_focus_traversal + passthrough_pointer)."""

from __future__ import annotations

from typing import Callable

import pytest

from nuiitivet.animation import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern
from nuiitivet.modifiers.block_focus_traversal import BlockFocusTraversalBox
from nuiitivet.modifiers.passthrough_pointer import PassthroughPointerBox
from nuiitivet.modifiers.transform import TransformBox
from nuiitivet.modifiers.visible import _AnimatedVisibleBox, visible
from nuiitivet.observable import StateBase, runtime as observable_runtime
from nuiitivet.observable.value import _StateValue
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.box import Box


class _FakeClock:
    def __init__(self) -> None:
        self._intervals: list[Callable[[float], None]] = []

    def schedule_once(self, fn: Callable[[float], None], delay: float) -> None:
        del fn, delay

    def schedule_interval(self, fn: Callable[[float], None], interval: float) -> None:
        del interval
        if fn not in self._intervals:
            self._intervals.append(fn)

    def unschedule(self, fn: Callable[[float], None]) -> None:
        self._intervals = [cb for cb in self._intervals if cb is not fn]

    def advance(self, dt: float) -> None:
        for cb in list(self._intervals):
            cb(dt)


class _DummyApp:
    def __init__(self) -> None:
        self.invalidated = 0

    def invalidate(self, immediate: bool = False) -> None:
        del immediate
        self.invalidated += 1


def _make_child() -> Box:
    return Box(width=Sizing.fixed(100), height=Sizing.fixed(50))


def _blocker(wrapped: Widget) -> BlockFocusTraversalBox:
    """Return the BlockFocusTraversalBox nested inside the outer PassthroughPointerBox."""
    box = wrapped.children[0]
    assert isinstance(box, BlockFocusTraversalBox)
    return box


def _inner(wrapped: Widget) -> Widget:
    """Return the paint wrapper (TransformBox / _AnimatedVisibleBox) of a visible() chain."""
    child = _blocker(wrapped).children[0]
    assert isinstance(child, Widget)
    return child


# ---------------------------------------------------------------------------
# Static (non-animated) composition
# ---------------------------------------------------------------------------


def test_visible_static_true_composes_opacity_and_passthrough_pointer() -> None:
    child = _make_child()
    wrapped = child.modifier(visible(True))

    # Outer wrapper is PassthroughPointerBox; inside is a TransformBox (opacity).
    assert isinstance(wrapped, PassthroughPointerBox)
    assert wrapped._active is False
    inner = _inner(wrapped)
    assert isinstance(inner, TransformBox)
    assert inner._opacity == 1.0


def test_visible_static_false_keeps_layout_and_blocks_input() -> None:
    child = _make_child()
    wrapped = child.modifier(visible(False))

    assert isinstance(wrapped, PassthroughPointerBox)
    assert wrapped._active is True
    inner = _inner(wrapped)
    assert isinstance(inner, TransformBox)
    assert inner._opacity == 0.0

    # Layout space is preserved (no zero collapse).
    assert wrapped.preferred_size() == (100, 50)

    # Hit-test is blocked while hidden.
    wrapped.layout(100, 50)
    assert wrapped.hit_test(50, 25) is None


def test_visible_state_toggles_input_blocking_and_opacity() -> None:
    cond = _StateValue(True)
    child = _make_child()
    wrapped = child.modifier(visible(cond))
    assert isinstance(wrapped, PassthroughPointerBox)
    inner = _inner(wrapped)
    assert isinstance(inner, TransformBox)

    app = _DummyApp()
    wrapped.mount(app)

    assert wrapped._active is False
    assert inner._opacity == 1.0

    cond.value = False
    assert wrapped._active is True
    assert inner._opacity == 0.0

    cond.value = True
    assert wrapped._active is False
    assert inner._opacity == 1.0


def test_visible_state_layout_space_preserved_when_hidden() -> None:
    cond = _StateValue(False)
    child = _make_child()
    wrapped = child.modifier(visible(cond))

    app = _DummyApp()
    wrapped.mount(app)

    # Layout space stays at child's natural size in both states.
    assert wrapped.preferred_size() == (100, 50)
    cond.value = True
    assert wrapped.preferred_size() == (100, 50)
    cond.value = False
    assert wrapped.preferred_size() == (100, 50)


def test_visible_child_stays_mounted_across_hide_show_cycles() -> None:
    cond = _StateValue(True)
    child = _make_child()
    wrapped = child.modifier(visible(cond))

    app = _DummyApp()
    wrapped.mount(app)

    inner = _inner(wrapped)
    assert isinstance(inner, TransformBox)
    # The original child is the inner-most descendant.
    assert child in inner.children

    cond.value = False
    cond.value = True

    # Same child instance is still mounted (state preserved).
    assert child in inner.children


# ---------------------------------------------------------------------------
# Animated path
# ---------------------------------------------------------------------------


def test_visible_with_transition_initial_visible_animates_exit() -> None:
    prev_clock = observable_runtime.clock
    fake_clock = _FakeClock()
    observable_runtime.set_clock(fake_clock)
    try:
        cond = _StateValue(True)
        child = _make_child()
        transition = TransitionDefinition(
            motion=LinearMotion(1.0),
            pattern=FadePattern(start_alpha=0.0, end_alpha=1.0),
        )
        wrapped = child.modifier(visible(cond, transition=transition))

        # Outer wrapper is PassthroughPointerBox; inside is _AnimatedVisibleBox.
        assert isinstance(wrapped, PassthroughPointerBox)
        paint_box = _inner(wrapped)
        assert isinstance(paint_box, _AnimatedVisibleBox)

        app = _DummyApp()
        wrapped.mount(app)

        assert paint_box._progress == 1.0
        assert wrapped._active is False

        # Trigger hide. Hit-test is blocked immediately (passthrough_pointer toggles).
        cond.value = False
        assert wrapped._active is True
        wrapped.layout(100, 50)
        assert wrapped.hit_test(50, 25) is None

        # Halfway through exit: progress ~0.5, child still mounted.
        fake_clock.advance(0.5)
        assert 0.4 <= paint_box._progress <= 0.6
        assert child in paint_box.children

        # Animation completes: progress reaches 0.0; child remains mounted.
        fake_clock.advance(0.5)
        assert paint_box._progress == 0.0
        assert child in paint_box.children
    finally:
        observable_runtime.set_clock(prev_clock)


def test_visible_with_transition_enter_animates_progress_up() -> None:
    prev_clock = observable_runtime.clock
    fake_clock = _FakeClock()
    observable_runtime.set_clock(fake_clock)
    try:
        cond = _StateValue(False)
        child = _make_child()
        transition = TransitionDefinition(
            motion=LinearMotion(1.0),
            pattern=FadePattern(start_alpha=0.0, end_alpha=1.0),
        )
        wrapped = child.modifier(visible(cond, transition=transition))
        assert isinstance(wrapped, PassthroughPointerBox)
        paint_box = _inner(wrapped)
        assert isinstance(paint_box, _AnimatedVisibleBox)

        app = _DummyApp()
        wrapped.mount(app)

        assert paint_box._progress == 0.0
        assert wrapped._active is True

        cond.value = True
        assert wrapped._active is False

        fake_clock.advance(0.5)
        assert 0.4 <= paint_box._progress <= 0.6

        fake_clock.advance(0.5)
        assert paint_box._progress == 1.0
    finally:
        observable_runtime.set_clock(prev_clock)


def test_visible_transition_out_used_on_exit() -> None:
    prev_clock = observable_runtime.clock
    fake_clock = _FakeClock()
    observable_runtime.set_clock(fake_clock)
    try:
        cond = _StateValue(True)
        child = _make_child()
        # Slow enter (1.0s), fast exit (0.1s) with distinct definitions.
        transition = TransitionDefinition(
            motion=LinearMotion(1.0),
            pattern=FadePattern(start_alpha=0.0, end_alpha=1.0),
        )
        transition_out = TransitionDefinition(
            motion=LinearMotion(0.1),
            pattern=FadePattern(start_alpha=0.0, end_alpha=1.0),
        )
        wrapped = child.modifier(visible(cond, transition=transition, transition_out=transition_out))
        assert isinstance(wrapped, PassthroughPointerBox)
        paint_box = _inner(wrapped)
        assert isinstance(paint_box, _AnimatedVisibleBox)

        app = _DummyApp()
        wrapped.mount(app)
        assert paint_box._progress == 1.0

        # Trigger exit: motion_out is fast (0.1s); after ~0.12s fully hidden.
        cond.value = False
        fake_clock.advance(0.12)
        assert paint_box._progress == 0.0
    finally:
        observable_runtime.set_clock(prev_clock)


def test_visible_transition_out_omitted_falls_back_to_transition() -> None:
    prev_clock = observable_runtime.clock
    fake_clock = _FakeClock()
    observable_runtime.set_clock(fake_clock)
    try:
        cond = _StateValue(True)
        child = _make_child()
        transition = TransitionDefinition(
            motion=LinearMotion(1.0),
            pattern=FadePattern(start_alpha=0.0, end_alpha=1.0),
        )
        wrapped = child.modifier(visible(cond, transition=transition))
        paint_box = _inner(wrapped)
        assert isinstance(paint_box, _AnimatedVisibleBox)
        # transition_out falls back to transition for the exit direction.
        assert paint_box._transition_out is paint_box._transition_in

        app = _DummyApp()
        wrapped.mount(app)

        # Exit uses the same 1.0s motion: halfway at 0.5s.
        cond.value = False
        fake_clock.advance(0.5)
        assert 0.4 <= paint_box._progress <= 0.6
        fake_clock.advance(0.5)
        assert paint_box._progress == 0.0
    finally:
        observable_runtime.set_clock(prev_clock)


def test_visible_chains_with_other_modifiers() -> None:
    from nuiitivet.modifiers import opacity

    cond = _StateValue(True)
    child = _make_child()
    # Apply opacity first, then visible. visible() expands to opacity|passthrough_pointer
    # so the outer-most wrapper is PassthroughPointerBox.
    wrapped = child.modifier(opacity(0.5) | visible(cond))
    assert isinstance(wrapped, PassthroughPointerBox)
    assert wrapped._active is False


def test_visible_paint_outsets_follow_the_slide() -> None:
    """Mid-transition the child is drawn away from its rect, and reports it."""
    from nuiitivet.animation.transition_pattern import FractionalSlidePattern

    cond = _StateValue(True)
    child = _make_child()
    transition = TransitionDefinition(
        motion=LinearMotion(1.0),
        pattern=FractionalSlidePattern(start_y=1.0, end_y=0.0),
    )
    wrapped = child.modifier(visible(cond, transition=transition))
    paint_box = _inner(wrapped)
    assert isinstance(paint_box, _AnimatedVisibleBox)
    wrapped.layout(100, 50)

    # Fully shown: no offset.
    assert paint_box.paint_outsets() == (0, 0, 0, 0)

    # Halfway in: still half its height below its rect.
    paint_box._progress = 0.5
    assert paint_box.paint_outsets() == (0, 0, 0, 25)


def test_visible_unmounted_mid_transition_lands_and_animates_again_once_back() -> None:
    prev_clock = observable_runtime.clock
    fake_clock = _FakeClock()
    observable_runtime.set_clock(fake_clock)
    try:
        cond = _StateValue(True)
        transition = TransitionDefinition(
            motion=LinearMotion(1.0),
            pattern=FadePattern(start_alpha=0.0, end_alpha=1.0),
        )
        wrapped = _make_child().modifier(visible(cond, transition=transition))
        paint_box = _inner(wrapped)
        assert isinstance(paint_box, _AnimatedVisibleBox)
        wrapped.mount(_DummyApp())
        cond.value = False
        fake_clock.advance(0.5)

        wrapped.unmount()

        assert fake_clock._intervals == []
        assert paint_box._progress == 0.0

        wrapped.mount(_DummyApp())
        cond.value = True
        fake_clock.advance(0.5)
        assert 0.4 <= paint_box._progress <= 0.6
        fake_clock.advance(0.5)
        assert paint_box._progress == 1.0
    finally:
        observable_runtime.set_clock(prev_clock)


class _UnreadableState(StateBase[bool]):
    @property
    def value(self) -> bool:  # type: ignore[override]
        raise RuntimeError("boom")

    def subscribe(self, callback):
        raise NotImplementedError


@pytest.mark.nuiitivet(callback_errors="off")
def test_visible_with_a_condition_that_cannot_be_read_shows_what_it_leaves_clickable() -> None:
    fade = TransitionDefinition(motion=LinearMotion(0.2), pattern=FadePattern(start_alpha=0.0, end_alpha=1.0))
    wrapped = Box(width=Sizing.fixed(10), height=Sizing.fixed(10)).modifier(
        visible(_UnreadableState(), transition=fade)
    )

    assert isinstance(wrapped, PassthroughPointerBox)
    assert wrapped._active is False
    paint_box = wrapped.children[0].children[0]
    assert isinstance(paint_box, _AnimatedVisibleBox)
    assert paint_box._is_gone is False
