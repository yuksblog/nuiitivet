"""``switch_map`` with a coroutine function: a task per run, cancelled when superseded."""

from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass, field
from typing import Any, assert_type

import pytest

from nuiitivet.observable import State
from nuiitivet.observable import runtime
from nuiitivet.observable.switched import CancelToken, SwitchMappedState
from nuiitivet.widgeting import callbacks


class ManualClock:
    def __init__(self) -> None:
        self.scheduled: list = []

    def schedule_once(self, fn, delay) -> None:
        self.scheduled.append(fn)

    def schedule_interval(self, fn, interval) -> None:
        raise NotImplementedError

    def unschedule(self, fn) -> None:
        self.scheduled = [each for each in self.scheduled if each != fn]

    def tick(self) -> None:
        due, self.scheduled = self.scheduled, []
        for fn in due:
            fn(0.0)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> ManualClock:
    manual = ManualClock()
    monkeypatch.setattr(runtime, "clock", manual)
    return manual


class GatedRuns:
    """A coroutine ``fn`` whose runs finish when the test releases them."""

    def __init__(self) -> None:
        self.release: dict[str, asyncio.Event] = {}
        self.cancelled: list[str] = []
        self.calls: list[str] = []

    async def __call__(self, value: str) -> str:
        self.calls.append(value)
        gate = self.release.setdefault(value, asyncio.Event())
        try:
            await gate.wait()
        except asyncio.CancelledError:
            self.cancelled.append(value)
            raise
        return f"result:{value}"

    def finish(self, value: str) -> None:
        self.release.setdefault(value, asyncio.Event()).set()


async def _settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


async def test_the_result_lands_through_the_clock(clock: ManualClock) -> None:
    source = State("")
    runs = GatedRuns()
    results = source.switch_map(runs, initial="<none>")

    source.value = "a"
    await _settle()
    assert runs.calls == ["a"]
    runs.finish("a")
    await _settle()
    assert results.value == "<none>"
    clock.tick()

    assert results.value == "result:a"


async def test_a_newer_value_cancels_the_run_in_flight(clock: ManualClock) -> None:
    source = State("")
    runs = GatedRuns()
    results = source.switch_map(runs, initial="<none>")

    source.value = "a"
    await _settle()
    source.value = "b"
    await _settle()
    assert runs.cancelled == ["a"]

    runs.finish("a")
    runs.finish("b")
    await _settle()
    clock.tick()

    assert results.value == "result:b"


async def test_dispose_cancels_the_run_in_flight(clock: ManualClock) -> None:
    source = State("")
    runs = GatedRuns()
    results = source.switch_map(runs, initial="<none>")
    source.value = "a"
    await _settle()

    results.dispose()
    await _settle()

    assert runs.cancelled == ["a"]


@pytest.mark.nuiitivet(callback_errors="off")
async def test_a_raising_run_publishes_nothing(clock: ManualClock) -> None:
    async def broken(value: str) -> str:
        raise RuntimeError("boom")

    source = State("")
    results = source.switch_map(broken, initial="<none>")

    source.value = "a"
    await _settle()
    clock.tick()

    assert results.value == "<none>"


async def test_a_superseded_run_ends_as_a_cancelled_task(clock: ManualClock) -> None:
    source = State("")
    runs = GatedRuns()
    results = source.switch_map(runs, initial="<none>")
    source.value = "a"
    await _settle()
    first = results._current_task
    assert first is not None

    source.value = "b"
    await _settle()

    assert first.cancelled()
    results.dispose()
    await _settle()


async def test_a_dispose_while_the_run_starts_cancels_its_task(
    clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = State("")
    runs = GatedRuns()
    results = source.switch_map(runs, initial="<none>")
    started: list[asyncio.Task] = []

    def dispose_at_start(task: asyncio.Task) -> None:
        started.append(task)
        results.dispose()

    monkeypatch.setattr(callbacks, "_task_observers", {*callbacks._task_observers, dispose_at_start})
    source.value = "a"
    await _settle()

    assert [task.cancelled() for task in started] == [True]
    assert results._current_task is None


@dataclass
class SearchOutcome:
    items: list[str] = field(default_factory=list)
    error: str = ""


def search(query: str, cancel: CancelToken) -> SearchOutcome:
    return SearchOutcome(items=[query])


async def search_products(query: str) -> SearchOutcome:
    return SearchOutcome(items=[query])


def _docstring_examples(query: State[str]) -> None:
    """The examples of ``SwitchMappedState``'s docstring, as written there: mypy checks this body."""
    results = query.debounce(0.3).switch_map(search, initial=SearchOutcome())
    assert_type(results, SwitchMappedState[str, SearchOutcome])
    results = query.debounce(0.3).switch_map(search_products, initial=SearchOutcome())
    assert_type(results, SwitchMappedState[str, SearchOutcome])


def _coroutine_form_on_each_kind(query: State[str]) -> None:
    """A coroutine ``fn`` types on a State, a derivation and an operator alike: mypy checks this body."""
    assert_type(query.switch_map(search_products, initial=SearchOutcome()), SwitchMappedState[str, SearchOutcome])
    derived = query.map(str.strip)
    assert_type(derived.switch_map(search_products, initial=SearchOutcome()), SwitchMappedState[Any, SearchOutcome])
    operator = query.debounce(0.3)
    assert_type(operator.switch_map(search_products, initial=SearchOutcome()), SwitchMappedState[str, SearchOutcome])


def test_the_docstring_examples_are_the_ones_mypy_checks() -> None:
    doc = inspect.getdoc(SwitchMappedState) or ""
    examples = [line.strip() for line in doc.splitlines() if ".switch_map(" in line]
    checked = inspect.getsource(_docstring_examples)

    assert examples
    assert [line for line in examples if line not in checked] == []
