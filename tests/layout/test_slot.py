"""Slot builds one child from a State's value."""

from __future__ import annotations

from typing import Callable, List, Optional

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.layout.slot import Slot
from nuiitivet.layout.spacer import Spacer
from nuiitivet.layout.stack import Stack
from nuiitivet.observable import State
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import Widget


def _running(content: Widget, callback_errors: Optional[str] = None) -> AppHarness:
    return AppHarness(content, size=(200, 200), callback_errors=callback_errors)


class _Built:
    """A builder that records each value it is given and each widget it returns."""

    def __init__(self, build: Callable[[object], Optional[Widget]]) -> None:
        self.values: List[object] = []
        self.widgets: List[Optional[Widget]] = []
        self._build = build

    def __call__(self, value: object) -> Optional[Widget]:
        self.values.append(value)
        widget = self._build(value)
        self.widgets.append(widget)
        return widget


def _box_or_none(value: object) -> Optional[Widget]:
    return None if value is None else Spacer(width=int(str(value)), height=10)


def test_the_child_is_built_at_the_mount_from_the_value_then() -> None:
    value = State(10)
    builder = _Built(_box_or_none)
    slot = Slot(value, builder)
    value.value = 20
    assert builder.values == []
    assert slot.child is None

    with _running(Column([slot])):
        assert builder.values == [20]
        assert slot.child is builder.widgets[0]
        assert slot.children_snapshot() == [slot.child]


class _CountedState(State[int]):
    """Counts the reads of its value."""

    reads = 0

    @property  # type: ignore[override]
    def value(self) -> int:
        self.reads += 1
        return State.value.fget(self)  # type: ignore[attr-defined]

    @value.setter
    def value(self, new: int) -> None:
        State.value.fset(self, new)  # type: ignore[attr-defined]


def test_the_state_is_not_read_before_the_mount() -> None:
    value = _CountedState(10)
    slot = Slot(value, _box_or_none)
    assert value.reads == 0

    with _running(Column([slot])):
        assert value.reads > 0
        assert slot.child is not None


def test_a_changed_value_builds_a_new_child_and_unmounts_the_old() -> None:
    value = State(10)
    builder = _Built(_box_or_none)
    slot = Slot(value, builder)
    with _running(Column([slot])) as app:
        old = slot.child
        assert old is not None
        value.value = 30
        app.settle()

        assert builder.values == [10, 30]
        assert slot.child is builder.widgets[1]
        assert slot.children_snapshot() == [slot.child]
        assert old._parent is None
        assert not old._mounted


def test_an_equal_value_keeps_the_child() -> None:
    value = State(10, compare=lambda _a, _b: False)
    builder = _Built(_box_or_none)
    slot = Slot(value, builder)
    with _running(Column([slot])) as app:
        child = slot.child
        value.value = 10
        app.settle()

        assert builder.values == [10]
        assert slot.child is child


def test_the_builder_is_given_none_and_may_build_nothing() -> None:
    value: State[Optional[int]] = State(None)
    builder = _Built(_box_or_none)
    slot = Slot(value, builder, padding=4)
    with _running(Column([slot])) as app:
        assert builder.values == [None]
        assert slot.child is None
        assert slot.children_snapshot() == []
        assert slot.layout_rect is not None and slot.layout_rect[2:] == (8, 8)

        value.value = 30
        app.settle()
        assert slot.child is not None
        assert slot.layout_rect[2:] == (38, 18)

        value.value = None
        app.settle()
        assert builder.values == [None, 30, None]
        assert slot.child is None
        assert slot.children_snapshot() == []
        assert slot.layout_rect[2:] == (8, 8)


def test_a_slot_with_no_size_takes_its_childs_and_a_fixed_one_keeps_it() -> None:
    value = State(30)
    auto = Slot(value, _box_or_none)
    fixed = Slot(value, _box_or_none, width=100, height=50, alignment="center")
    with _running(Column([auto, fixed])) as app:
        assert auto.layout_rect is not None and auto.layout_rect[2:] == (30, 10)
        assert fixed.layout_rect is not None and fixed.layout_rect[2:] == (100, 50)
        assert fixed.child is not None and fixed.child.layout_rect == (35, 20, 30, 10)

        value.value = 60
        app.settle()
        assert auto.layout_rect[2:] == (60, 10)
        assert fixed.layout_rect[2:] == (100, 50)


def test_a_builder_that_raises_leaves_no_child() -> None:
    value = State(10)

    def build(v: int) -> Optional[Widget]:
        if v == 20:
            raise RuntimeError("no panel for 20")
        return _box_or_none(v)

    slot = Slot(value, build)
    with _running(Column([slot]), callback_errors="off") as app:
        value.value = 20
        app.settle()
        assert slot.child is None
        assert slot.children_snapshot() == []

        value.value = 30
        app.settle()
        assert slot.child is not None


def test_a_builder_that_returns_no_widget_leaves_no_child() -> None:
    value = State(10)
    slot = Slot(value, lambda v: "not a widget")  # type: ignore[arg-type,return-value]
    with _running(Column([slot]), callback_errors="off"):
        assert slot.child is None
        assert slot.children_snapshot() == []


@pytest.mark.parametrize("changed", [False, True])
def test_a_slot_mounted_again_rebuilds_only_for_a_value_changed_meanwhile(changed: bool) -> None:
    value = State(10)
    builder = _Built(_box_or_none)
    slot = Slot(value, builder)
    stack = Stack([slot])
    with _running(stack) as app:
        first = slot.child
        stack.remove_child(slot)
        if changed:
            value.value = 20
        stack.add_child(slot)
        app.settle()

        assert builder.values == ([10, 20] if changed else [10])
        assert (slot.child is first) is not changed
        assert slot.children_snapshot() == [slot.child]

        value.value = 30
        app.settle()
        assert builder.values[-1] == 30
