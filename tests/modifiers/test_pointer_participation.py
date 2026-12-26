"""Tests for the pointer-participation modifier family.

``defer_pointer`` / ``block_pointer`` / ``absorb_pointer`` each pick one posture
on the internal S (self surface) x C (children) hit model, and
``passthrough_pointer`` is the both-off corner. The matrix is exercised with a
transparent aligner child (which defers under ``auto``) holding one small painted
Box, so an "inner" point lands on a descending child while an "empty" point only
resolves via the wrapper's own surface.
"""

from __future__ import annotations

from typing import Callable

import pytest

from nuiitivet.animation.motion import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern
from nuiitivet.layout.collapsible import Collapsible
from nuiitivet.layout.column import Column
from nuiitivet.layout.deck import Deck
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.layout.slot import Slot
from nuiitivet.material.buttons import Button
from nuiitivet.modifiers.absorb_pointer import (
    AbsorbPointerBox,
    absorb_pointer,
)
from nuiitivet.modifiers.block_pointer import BlockPointerBox, block_pointer
from nuiitivet.modifiers.defer_pointer import DeferPointerBox, defer_pointer
from nuiitivet.modifiers.passthrough_pointer import passthrough_pointer
from nuiitivet.modifiers import background, block_focus_traversal, clickable, opacity, visible
from nuiitivet.navigation import Navigator
from nuiitivet.observable import State, StateBase
from nuiitivet.observable.value import _StateValue
from nuiitivet.layout.container import Container
from nuiitivet.layout.stack import Stack
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.box import Box


class _DummyApp:
    def __init__(self) -> None:
        self.invalidated = 0

    def invalidate(self, immediate: bool = False) -> None:
        del immediate
        self.invalidated += 1


# An "inner" child that catches (painted), pinned top-left inside a transparent
# aligner that defers. Points over ``inner`` reach a descending child; points in
# the empty area only resolve via the wrapper's own surface (S).
_INNER = "inner"
_EMPTY = "empty"
_INNER_POINT = (10, 10)
_EMPTY_POINT = (80, 40)


def _make_child() -> Container:
    inner = Box(
        width=Sizing.fixed(40),
        height=Sizing.fixed(20),
        background_color=(255, 0, 0, 255),
    )
    return Container(inner, width="wt", height="wt", alignment="top-left")


def _inner_of(child: Container) -> Box:
    box = child.children[0]
    assert isinstance(box, Box)
    return box


def test_defer_pointer_self_defers_children_catch() -> None:
    child = _make_child()
    inner = _inner_of(child)
    wrapped = child.modifier(defer_pointer())
    assert isinstance(wrapped, DeferPointerBox)
    assert wrapped._active is True

    wrapped.layout(100, 50)
    # C: descends -> inner catches.
    assert wrapped.hit_test(*_INNER_POINT) is inner
    # S = none: empty area is not caught by the wrapper.
    assert wrapped.hit_test(*_EMPTY_POINT) is None


def test_block_pointer_self_catches_children_catch() -> None:
    child = _make_child()
    inner = _inner_of(child)
    wrapped = child.modifier(block_pointer())
    assert isinstance(wrapped, BlockPointerBox)

    wrapped.layout(100, 50)
    # C: descends -> inner still catches.
    assert wrapped.hit_test(*_INNER_POINT) is inner
    # S = all: empty area is caught by the wrapper itself (blocks what's behind).
    assert wrapped.hit_test(*_EMPTY_POINT) is wrapped


def test_absorb_pointer_self_catches_children_absorbed() -> None:
    child = _make_child()
    wrapped = child.modifier(absorb_pointer())
    assert isinstance(wrapped, AbsorbPointerBox)

    wrapped.layout(100, 50)
    # C = none: the child is not descended into; the wrapper absorbs the click.
    assert wrapped.hit_test(*_INNER_POINT) is wrapped
    # S = all: empty area is caught too.
    assert wrapped.hit_test(*_EMPTY_POINT) is wrapped


def test_passthrough_pointer_whole_subtree_click_through() -> None:
    child = _make_child()
    wrapped = child.modifier(passthrough_pointer())

    wrapped.layout(100, 50)
    # Both axes off: nothing in the subtree catches.
    assert wrapped.hit_test(*_INNER_POINT) is None
    assert wrapped.hit_test(*_EMPTY_POINT) is None


def test_inactive_condition_falls_back_to_auto() -> None:
    """A falsy condition disables the override -> the ``auto`` default applies."""
    child = _make_child()
    inner = _inner_of(child)
    # block_pointer(False): the transparent aligner reverts to deferring.
    wrapped = child.modifier(block_pointer(False))
    assert isinstance(wrapped, BlockPointerBox)
    assert wrapped._active is False

    wrapped.layout(100, 50)
    assert wrapped.hit_test(*_INNER_POINT) is inner
    # auto: transparent aligner does not catch the empty area.
    assert wrapped.hit_test(*_EMPTY_POINT) is None


def test_defer_pointer_suppresses_painted_self_surface() -> None:
    """The distinguishing case: a painted leaf that would catch under ``auto``.

    ``defer_pointer`` turns off the wrapped widget's own surface (S = none);
    with no children to catch, the painted box now lets clicks pass through.
    """
    painted = Box(width=Sizing.fixed(100), height=Sizing.fixed(50), background_color=(1, 2, 3, 255))
    assert painted.modifier(defer_pointer()).__class__ is DeferPointerBox

    deferred = painted.modifier(defer_pointer())
    deferred.layout(100, 50)
    assert deferred.hit_test(50, 25) is None

    # Sanity: the same painted box catches under auto (no modifier).
    bare = Box(width=Sizing.fixed(100), height=Sizing.fixed(50), background_color=(1, 2, 3, 255))
    bare.layout(100, 50)
    assert bare.hit_test(50, 25) is bare


def test_reported_bug_repro_with_explicit_defer_pointer() -> None:
    """Stack([canvas, full-size Container(toolbar)]) with explicit defer_pointer().

    The bug that motivated hit participation, spelled out explicitly: the full-size alignment
    Container hands empty-area clicks to the canvas behind it, while the toolbar
    strip still catches.
    """
    canvas = Box(width="wt", height="wt", background_color=(10, 20, 30, 255))
    toolbar = Box(width=Sizing.fixed(200), height=Sizing.fixed(40), background_color=(200, 200, 200, 255))
    overlay = Container(
        toolbar,
        width="wt",
        height="wt",
        alignment="bottom-center",
    ).modifier(defer_pointer())
    stack = Stack(children=[canvas, overlay])

    stack.layout(400, 300)

    # Empty area: the overlay defers, so the canvas behind receives the hit.
    assert stack.hit_test(200, 50) is canvas
    # Over the toolbar strip (bottom-center, 200x40 at x=100, y=260): it catches.
    assert stack.hit_test(200, 280) is toolbar


def test_state_condition_read_at_construction() -> None:
    """The condition is resolved at construction, not deferred to first click."""
    cond = _StateValue(True)
    child = _make_child()
    wrapped = child.modifier(block_pointer(cond))
    assert isinstance(wrapped, BlockPointerBox)
    # Active state reflects the State immediately, before any hit_test.
    assert wrapped._active is True


class _RaisingState(StateBase[bool]):
    """State whose value read raises -- to prove construction is defensive."""

    @property
    def value(self) -> bool:  # type: ignore[override]
        raise RuntimeError("boom")

    def subscribe(self, callback):  # pragma: no cover - not exercised here
        raise NotImplementedError


@pytest.mark.nuiitivet(callback_errors="off")
def test_invalid_state_condition_caught_at_construction() -> None:
    child = _make_child()
    # Construction must not raise; the bad read is reported and turns the box off.
    wrapped = child.modifier(defer_pointer(_RaisingState()))
    assert isinstance(wrapped, DeferPointerBox)
    assert wrapped._active is False
    wrapped.layout(100, 50)
    # And a click does not surface the error either.
    wrapped.hit_test(*_EMPTY_POINT)


def test_reactive_toggle_switches_posture() -> None:
    cond = _StateValue(False)
    child = _make_child()
    inner = _inner_of(child)
    wrapped = child.modifier(block_pointer(cond))
    assert isinstance(wrapped, BlockPointerBox)

    app = _DummyApp()
    wrapped.mount(app)
    wrapped.layout(100, 50)

    # Inactive -> auto: empty area defers (transparent aligner).
    assert wrapped._active is False
    assert wrapped.hit_test(*_EMPTY_POINT) is None

    cond.value = True
    assert wrapped._active is True
    # Active -> block_pointer: empty area now caught by the wrapper.
    assert wrapped.hit_test(*_EMPTY_POINT) is wrapped
    # Children keep working across the toggle.
    assert wrapped.hit_test(*_INNER_POINT) is inner

    cond.value = False
    assert wrapped._active is False
    assert wrapped.hit_test(*_EMPTY_POINT) is None


def test_stacking_outermost_governs_contested_self_surface() -> None:
    """When two postures are stacked, the outermost (last-applied) box wins.

    ``defer_pointer() | block_pointer()`` nests block_pointer outside defer.
    block_pointer descends into the defer box (which yields nothing on the empty
    area) and then catches on its own surface -> the outer posture governs S.
    """
    child = _make_child()
    inner = _inner_of(child)
    wrapped = child.modifier(defer_pointer() | block_pointer())
    assert isinstance(wrapped, BlockPointerBox)

    wrapped.layout(100, 50)
    # Descent still reaches the inner child through both boxes.
    assert wrapped.hit_test(*_INNER_POINT) is inner
    # Empty area: the outermost block_pointer catches.
    assert wrapped.hit_test(*_EMPTY_POINT) is wrapped


def test_stacking_passthrough_pointer_dominates_whole_subtree() -> None:
    """An outer passthrough_pointer opens the whole subtree regardless of inner posture."""
    child = _make_child()
    wrapped = child.modifier(block_pointer() | passthrough_pointer())

    wrapped.layout(100, 50)
    assert wrapped.hit_test(*_INNER_POINT) is None
    assert wrapped.hit_test(*_EMPTY_POINT) is None


# -- What the wrapped widget keeps out of reach stays out of reach ------------

_DESCENDING = pytest.mark.parametrize("posture", [block_pointer, defer_pointer])
_FADE = TransitionDefinition(motion=LinearMotion(60.0), pattern=FadePattern(start_alpha=0.0, end_alpha=1.0))


def _page(child: Widget) -> Widget:
    return Container(child, width="wt", height="wt", alignment="center")


@_DESCENDING
def test_a_hidden_deck_page_is_not_clicked(nuiitivet_app, posture) -> None:
    clicks: list[str] = []
    index = State(0)
    pages: list[Widget] = [_page(Button(name, on_click=lambda n=name: clicks.append(n))) for name in ("a", "b")]
    pages[0] = _page(Box(width=10, height=10))
    app = nuiitivet_app(Deck(pages, index=index, width="wt", height="wt").modifier(posture()), size=(200, 100))

    app.click(x=100, y=50)
    assert clicks == []

    index.value = 1
    app.settle()
    app.click(x=100, y=50)
    assert clicks == ["b"]


@_DESCENDING
def test_a_slot_child_that_is_leaving_is_not_clicked(nuiitivet_app, posture) -> None:
    clicks: list[int] = []
    value = State(0)

    def build(v: int) -> Widget:
        return _page(Button("old", on_click=lambda: clicks.append(v)) if v == 0 else Box(width=10, height=10))

    slot = Slot(value, build, transition=_FADE, width="wt", height="wt")
    app = nuiitivet_app(slot.modifier(posture()), size=(200, 100))
    value.value = 1
    app.settle()
    assert len(slot.children_snapshot()) == 2

    app.click(x=100, y=50)

    assert clicks == []


@_DESCENDING
def test_a_collapsible_that_is_closing_is_not_clicked(nuiitivet_app, posture) -> None:
    clicks: list[int] = []
    opened = State(True)
    panel = Collapsible(Button("inside", on_click=lambda: clicks.append(1)), opened=opened)
    app = nuiitivet_app(Column([panel.modifier(posture())]), size=(200, 100))
    opened.value = False
    app.settle()
    rect = panel.layout_rect
    assert rect is not None and rect[3] > 20

    app.click(x=20, y=10)

    assert clicks == []


@_DESCENDING
def test_a_covered_screen_is_not_clicked(nuiitivet_app, posture) -> None:
    clicks: list[int] = []
    navigator = Navigator(_page(Button("covered", on_click=lambda: clicks.append(1))))
    app = nuiitivet_app(navigator.modifier(posture()), size=(200, 100))
    navigator.push(_page(Box(width=10, height=10)))
    app.settle()

    app.click(x=100, y=50)

    assert clicks == []


@_DESCENDING
def test_a_hit_test_of_an_app_widget_is_kept(posture) -> None:
    class LeftHalf(Container):
        def hit_test(self, x: int, y: int):
            return super().hit_test(x, y) if x < 50 else None

    content = Box(width=Sizing.fixed(100), height=Sizing.fixed(50), background_color=(1, 2, 3, 255))
    wrapped = LeftHalf(content).modifier(posture())
    wrapped.layout(100, 50)

    assert wrapped.hit_test(25, 25) is content
    assert wrapped.hit_test(75, 25) is not content


@pytest.mark.parametrize("transition", [None, _FADE])
@_DESCENDING
def test_a_hidden_button_is_not_clicked(nuiitivet_app, posture, transition) -> None:
    clicks: list[int] = []
    button = Button("hidden", on_click=lambda: clicks.append(1))
    app = nuiitivet_app(button.modifier(visible(False, transition=transition) | posture()), size=(200, 100))

    app.click(x=20, y=20)

    assert clicks == []


# -- The wrapped widget's own surface -----------------------------------------


def _over_a_canvas(nuiitivet_app, build: Callable[[list[str]], Widget]):
    """Mount ``build(log)`` over a canvas that logs ``"behind"``; return the app and the log."""
    log: list[str] = []
    canvas = Container(width="wt", height="wt").modifier(clickable(on_click=lambda: log.append("behind")))
    app = nuiitivet_app(Stack([canvas, build(log)], width="wt", height="wt"), size=(400, 300))
    return app, log


def _card(log: list[str], *modifiers: ModifierElement) -> Widget:
    button = Button("button", on_click=lambda: log.append("button"))
    card: Widget = Container(button, width=300, height=200, alignment="center")
    for modifier in (clickable(on_click=lambda: log.append("card")), *modifiers):
        card = card.modifier(modifier)
    return card


_ON_BUTTON = (150, 100)
_ON_GAP = (20, 20)


def _click(app, log: list[str], point: tuple[int, int]) -> list[str]:
    log.clear()
    app.click(x=point[0], y=point[1])
    return list(log)


def test_block_pointer_leaves_a_button_clickable(nuiitivet_app) -> None:
    app, log = _over_a_canvas(
        nuiitivet_app, lambda log: Button("ok", on_click=lambda: log.append("ok")).modifier(block_pointer())
    )

    assert _click(app, log, (20, 20)) == ["ok"]


def test_a_gap_under_block_pointer_runs_the_widgets_own_handler(nuiitivet_app) -> None:
    app, log = _over_a_canvas(nuiitivet_app, lambda log: _card(log, block_pointer()))

    assert _click(app, log, _ON_BUTTON) == ["button"]
    assert _click(app, log, _ON_GAP) == ["card"]


def test_the_wheel_scrolls_over_a_gap_under_block_pointer(nuiitivet_app) -> None:
    rows = Column([Container(Box(width=20, height=20), height=80) for _ in range(20)])
    app = nuiitivet_app(VerticalScrollable(rows, width="wt", height="wt").modifier(block_pointer()), size=(200, 100))

    app.window._dispatch_mouse_scroll(150, 50, 0.0, 3.0)
    app.settle()

    rect = rows.global_visual_rect
    assert rect is not None and rect[1] < 0


@pytest.mark.parametrize("between", [opacity(0.9), visible(True), clickable(on_click=lambda: None)])
def test_defer_pointer_turns_off_a_surface_with_a_modifier_between(nuiitivet_app, between: ModifierElement) -> None:
    def overlay(log: list[str]) -> Widget:
        button = Button("button", on_click=lambda: log.append("button"))
        panel = Container(button, width=300, height=200, alignment="center")
        return panel.modifier(background("#2196F3") | between | defer_pointer())

    app, log = _over_a_canvas(nuiitivet_app, overlay)

    assert _click(app, log, _ON_BUTTON) == ["button"]
    assert _click(app, log, _ON_GAP) == ["behind"]


_POSTURES = {
    "defer": defer_pointer,
    "block": block_pointer,
    "absorb": absorb_pointer,
    "passthrough": passthrough_pointer,
}
_NOTHING: list[str] = []


@pytest.mark.parametrize(
    ("inner", "outer", "on_button", "on_gap"),
    [
        ("defer", "defer", ["button"], ["behind"]),
        ("defer", "block", ["button"], _NOTHING),
        ("defer", "absorb", _NOTHING, _NOTHING),
        ("defer", "passthrough", ["behind"], ["behind"]),
        ("block", "defer", ["button"], ["behind"]),
        ("block", "block", ["button"], ["card"]),
        ("block", "absorb", _NOTHING, _NOTHING),
        ("block", "passthrough", ["behind"], ["behind"]),
        ("absorb", "defer", ["behind"], ["behind"]),
        ("absorb", "block", _NOTHING, _NOTHING),
        ("absorb", "absorb", _NOTHING, _NOTHING),
        ("absorb", "passthrough", ["behind"], ["behind"]),
        ("passthrough", "defer", ["behind"], ["behind"]),
        ("passthrough", "block", _NOTHING, _NOTHING),
        ("passthrough", "absorb", _NOTHING, _NOTHING),
        ("passthrough", "passthrough", ["behind"], ["behind"]),
    ],
)
def test_stacked_postures_on_a_clickable_card(
    nuiitivet_app, inner: str, outer: str, on_button: list[str], on_gap: list[str]
) -> None:
    app, log = _over_a_canvas(nuiitivet_app, lambda log: _card(log, _POSTURES[inner](), _POSTURES[outer]()))

    assert _click(app, log, _ON_BUTTON) == on_button
    assert _click(app, log, _ON_GAP) == on_gap


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_raising_condition_leaves_the_subtree_in_the_tab_sequence() -> None:
    wrapped = _make_child().modifier(block_focus_traversal(_RaisingState()))

    assert getattr(wrapped, "blocks_focus_traversal") is False
