"""Tests for ``settle(strict=True)`` -- the error policy a test caller needs.

The default settle swallows a failing layout so a long-lived bridge session
survives a bad frame. A test asserting against the tree that layout failed to
produce would pass on a stale one, so the strict path is the same work with
nothing caught, and with the pass loop bounded rather than fixed.
"""

from __future__ import annotations

from typing import Optional

import pytest

from nuiitivet._interaction.action import LayoutNotConvergedError, settle


class _Root:
    def __init__(self, *, layout_error: Optional[Exception] = None) -> None:
        self.layout_error = layout_error
        self.layouts = 0

    def layout(self, width: int, height: int) -> None:
        self.layouts += 1
        if self.layout_error is not None:
            raise self.layout_error

    def clear_needs_layout(self) -> None:
        pass


class _App:
    def __init__(self, root: _Root) -> None:
        self.root = root
        self.width = 360
        self.height = 240
        self.invalidated = 0

    def invalidate(self) -> None:
        self.invalidated += 1


def _flushes(monkeypatch: pytest.MonkeyPatch, *results: bool) -> None:
    """Make ``flush_size_change_callbacks`` report ``results``, then ``False``.

    Patched where the frame start runs it, one result per pass.
    """
    remaining = list(results)
    monkeypatch.setattr(
        "nuiitivet.widgeting.frame_start.flush_size_change_callbacks",
        lambda: remaining.pop(0) if remaining else False,
    )


def test_strict_settle_propagates_a_layout_error() -> None:
    app = _App(_Root(layout_error=RuntimeError("bad constraints")))

    with pytest.raises(RuntimeError, match="bad constraints"):
        settle(app, strict=True)


def test_default_settle_swallows_a_layout_error() -> None:
    app = _App(_Root(layout_error=RuntimeError("bad constraints")))

    settle(app)

    assert app.invalidated == 1


def test_strict_settle_leaves_invalidate_uncalled() -> None:
    app = _App(_Root())

    settle(app, strict=True)

    assert app.invalidated == 0
    assert app.root.layouts == 1


def test_strict_settle_relays_out_until_size_callbacks_stop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _flushes(monkeypatch, False, True, True)
    app = _App(_Root())

    settle(app, strict=True, max_passes=3)

    # The first pass, plus one for each round of callbacks that fired.
    assert app.root.layouts == 3


def test_strict_settle_raises_when_the_tree_never_converges(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _flushes(monkeypatch, False, True, True, True, True, True)
    app = _App(_Root())

    with pytest.raises(LayoutNotConvergedError, match="after 2 settle passes"):
        settle(app, strict=True, max_passes=2)


def test_strict_settle_without_a_root_is_a_no_op() -> None:
    app = _App(_Root())
    app.root = None  # type: ignore[assignment]

    settle(app, strict=True)


# -- the ``before_pass`` hook ---------------------------------------------
#
# The core owns no policy here: it only promises to call the hook in every
# pass, before the builds, so a caller that advances something of its own
# between passes (the test harness pumps its clock) has the flush in the *same*
# pass turn that into an updated tree.


def test_before_pass_runs_in_every_strict_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _flushes(monkeypatch, False, True, True)
    app = _App(_Root())
    order: list[str] = []

    original_layout = app.root.layout

    def recording_layout(width: int, height: int) -> None:
        order.append("layout")
        original_layout(width, height)

    app.root.layout = recording_layout  # type: ignore[method-assign]

    settle(app, strict=True, before_pass=lambda: order.append("hook"))

    assert order == ["hook", "layout", "hook", "layout", "hook", "layout"]


def test_before_pass_runs_in_default_mode_too() -> None:
    app = _App(_Root())
    calls: list[int] = []

    settle(app, before_pass=lambda: calls.append(1))

    # One per flush round; the default settle runs two.
    assert len(calls) == 2


def test_before_pass_is_optional_and_the_bridge_passes_nothing() -> None:
    app = _App(_Root())

    settle(app)
    settle(app, strict=True)

    assert app.root.layouts == 3


def test_a_raising_before_pass_reaches_the_caller() -> None:
    app = _App(_Root())

    def boom() -> None:
        raise RuntimeError("hook failed")

    with pytest.raises(RuntimeError, match="hook failed"):
        settle(app, strict=True, before_pass=boom)


# -- the focus upkeep --------------------------------------------------------
#
# A frame runs the window's focus upkeep after its layout and before its paint,
# so a settle that stands in for a frame runs it at the same place.


class _Window(_App):
    def __init__(
        self,
        root: _Root,
        order: list[str],
        *,
        upkeep_error: Optional[Exception] = None,
        focus_moves: int = 0,
    ) -> None:
        super().__init__(root)
        self.order = order
        self.upkeep_error = upkeep_error
        self.focus_moves = focus_moves
        self.strict_flags: list[bool] = []
        self._focused_node: Optional[object] = None

    def _finish_layout(self, *, strict: bool = False) -> None:
        self.order.append("upkeep")
        self.strict_flags.append(strict)
        if self.upkeep_error is not None:
            raise self.upkeep_error
        if self.focus_moves:
            self.focus_moves -= 1
            self._focused_node = object()


def _recorded(order: list[str], *, upkeep_error: Optional[Exception] = None, focus_moves: int = 0) -> _Window:
    root = _Root()
    original_layout = root.layout

    def recording_layout(width: int, height: int) -> None:
        order.append("layout")
        original_layout(width, height)

    root.layout = recording_layout  # type: ignore[method-assign]
    return _Window(root, order, upkeep_error=upkeep_error, focus_moves=focus_moves)


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "default"])
def test_settle_runs_the_focus_upkeep_after_each_layout(strict: bool) -> None:
    order: list[str] = []
    app = _recorded(order)

    settle(app, strict=strict, before_pass=lambda: order.append("frame start"))

    passes = 1 if strict else 2
    assert order == ["frame start", "layout", "upkeep"] * passes
    assert app.strict_flags == [strict] * passes


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "default"])
def test_settle_runs_one_more_pass_when_the_upkeep_moves_the_focus(strict: bool) -> None:
    # What shows the focus changes after the layout that came before the move.
    order: list[str] = []
    passes = 1 if strict else 2
    app = _recorded(order, focus_moves=passes)

    settle(app, strict=strict, before_pass=lambda: order.append("frame start"))

    assert order == ["frame start", "layout", "upkeep"] * (passes + 1)


def test_a_focus_move_leaves_the_size_callbacks_their_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    # The first pass moves the focus; the pass after it lays out what the move
    # changed, and two rounds of size callbacks follow, as many as converge
    # under max_passes=3 with no focus move.
    _flushes(monkeypatch, False, False, True, True)
    order: list[str] = []
    app = _recorded(order, focus_moves=1)

    settle(app, strict=True, max_passes=3)

    assert order.count("layout") == 4


def test_strict_settle_raises_when_the_focus_keeps_moving() -> None:
    app = _recorded([], focus_moves=10)

    with pytest.raises(LayoutNotConvergedError, match="the focus keeps moving"):
        settle(app, strict=True, max_passes=3)


def test_strict_settle_propagates_a_focus_upkeep_error() -> None:
    app = _recorded([], upkeep_error=RuntimeError("upkeep failed"))

    with pytest.raises(RuntimeError, match="upkeep failed"):
        settle(app, strict=True)


def test_default_settle_swallows_a_focus_upkeep_error() -> None:
    app = _recorded([], upkeep_error=RuntimeError("upkeep failed"))

    settle(app)

    assert app.invalidated == 1
