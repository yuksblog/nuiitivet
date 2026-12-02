"""A derived State compares its results by ``compare=``, or by ``==`` with a warning on a non-bool."""

from __future__ import annotations

import warnings
from typing import Any, Callable

import pytest

from nuiitivet.animation.animatable import Animatable
from nuiitivet.observable.combine import combine
from nuiitivet.observable.computed import ComputedState
from nuiitivet.observable.equality import same_object
from nuiitivet.observable.value import State


class Frame:
    """A value whose ``==`` answers with an object, as a numpy array does."""

    eq_calls = 0

    def __init__(self, fill: int) -> None:
        self.fill = fill

    def __eq__(self, other: object) -> Any:  # type: ignore[override]
        Frame.eq_calls += 1
        return [self.fill == getattr(other, "fill", None)]

    __hash__ = object.__hash__


@pytest.fixture(autouse=True)
def _reset_eq_calls() -> None:
    Frame.eq_calls = 0


def _derivations(index: State[int], compare: Any) -> dict[str, Callable[[], ComputedState[Any]]]:
    """Every surface that builds a derived State, each reading ``index`` into a fresh Frame."""
    return {
        "State.map": lambda: index.map(Frame, compare=compare),
        "ComputedState.map": lambda: index.map(lambda n: n).map(Frame, compare=compare),
        "wrapper.map": lambda: index.filter(lambda n: True, initial=0).map(Frame, compare=compare),
        "State.compute": lambda: State.compute(lambda: Frame(index.value), compare=compare),
        "combine.compute": lambda: combine(index, index).compute(lambda a, _b: Frame(a), compare=compare),
    }


@pytest.mark.parametrize("surface", list(_derivations(State(0), None)))
def test_same_object_never_calls_eq(surface: str) -> None:
    index = State(0)
    derived = _derivations(index, same_object)[surface]()
    seen: list[Frame] = []
    derived.subscribe(seen.append)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for i in range(1, 6):
            index.value = i

    assert Frame.eq_calls == 0
    assert [frame.fill for frame in seen] == [1, 2, 3, 4, 5]


@pytest.mark.parametrize("surface", list(_derivations(State(0), None)))
def test_an_equal_result_by_compare_notifies_nobody(surface: str) -> None:
    index = State(0)
    derived = _derivations(index, lambda old, new: True)[surface]()
    seen: list[Frame] = []
    derived.subscribe(seen.append)

    index.value = 1

    assert seen == []


def test_a_derived_state_warns_on_a_non_bool_eq() -> None:
    index = State(0)
    derived = index.map(Frame)
    seen: list[Frame] = []
    derived.subscribe(seen.append)

    with pytest.warns(RuntimeWarning, match="compare=") as caught:
        index.value = 1

    assert str(caught[0].message).startswith("Derived State of ")
    assert ".Frame:" in str(caught[0].message)
    assert "builtins.list" in str(caught[0].message)
    assert [frame.fill for frame in seen] == [1]


def test_the_warning_names_the_function_each_derivation_was_built_from() -> None:
    def make_frame(n: int) -> Frame:
        return Frame(n)

    def make_mask(n: int) -> Frame:
        return Frame(-n)

    index = State(0)
    derivations = [
        index.map(make_frame),
        combine(index).compute(make_mask),
    ]
    for derived in derivations:
        derived.subscribe(lambda _: None)

    with pytest.warns(RuntimeWarning) as caught:
        index.value = 1

    messages = sorted(str(warning.message) for warning in caught)
    assert "make_frame" in messages[0] and "make_mask" in messages[1]


def test_a_derived_state_warns_when_compare_raises() -> None:
    def broken(old: int, new: int) -> bool:
        raise ValueError("boom")

    index = State(0)
    derived = index.map(lambda n: n * 2, compare=broken)
    seen: list[int] = []
    derived.subscribe(seen.append)

    with pytest.warns(RuntimeWarning, match="boom"):
        index.value = 1

    assert seen == [2]


def test_a_plain_state_with_same_object_notifies_on_another_object_only() -> None:
    first = Frame(0)
    state = State(first, compare=same_object)
    seen: list[Frame] = []
    state.subscribe(seen.append)

    state.value = first
    state.value = Frame(0)

    assert Frame.eq_calls == 0
    assert len(seen) == 1


def test_a_plain_state_warning_points_to_compare() -> None:
    state = State(Frame(0))

    with pytest.warns(RuntimeWarning, match="compare="):
        state.value = Frame(1)


def test_animatable_map_takes_compare() -> None:
    value = Animatable(0.0)
    derived = value.map(lambda v: Frame(int(v)), compare=same_object)
    seen: list[Frame] = []
    derived.subscribe(seen.append)

    value.target = 1.0

    assert Frame.eq_calls == 0
    assert len(seen) == 1
