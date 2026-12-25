"""An async handler runs each step from one await to the next in a batch of its own."""

from __future__ import annotations

import asyncio
import logging
import types
from collections.abc import Generator, Iterator
from typing import Any, Awaitable, Callable

import pytest

from nuiitivet.common.call_probe import set_call_probe
from nuiitivet.observable import State, batch
from nuiitivet.widgeting.callbacks import invoke_event_handler
from tests.helpers.two_writes import TwoWrites


async def _run(handler: Callable[[], Awaitable[Any]]) -> "asyncio.Task[None]":
    task = invoke_event_handler(handler, error_key="test_handler", error_msg="Test handler raised")
    assert task is not None
    await asyncio.wait([task])
    return task


@pytest.mark.asyncio
async def test_the_writes_after_an_await_reach_a_derivation_once() -> None:
    two = TwoWrites()

    async def handler() -> None:
        await asyncio.sleep(0)
        two.write()

    await _run(handler)

    assert two.received == [11]


@pytest.mark.asyncio
async def test_the_writes_before_the_first_await_reach_a_derivation_once() -> None:
    two = TwoWrites()

    async def handler() -> None:
        two.write()
        await asyncio.sleep(0)

    await _run(handler)

    assert two.received == [11]


@pytest.mark.asyncio
async def test_writes_on_either_side_of_an_await_are_two_changes() -> None:
    two = TwoWrites()

    async def handler() -> None:
        two.first.value += 1
        await asyncio.sleep(0)
        two.second.value += 10

    await _run(handler)

    assert two.received == [1, 11]


@pytest.mark.asyncio
async def test_a_batch_the_handler_opens_itself_nests() -> None:
    two = TwoWrites()

    async def handler() -> None:
        await asyncio.sleep(0)
        with batch():
            two.first.value += 1
        two.second.value += 10

    await _run(handler)

    assert two.received == [11]


@pytest.mark.asyncio
async def test_a_raising_handler_is_still_logged_and_its_writes_still_land_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    two = TwoWrites()

    async def handler() -> None:
        await asyncio.sleep(0)
        two.write()
        raise RuntimeError("boom")

    with caplog.at_level(logging.ERROR):
        task = await _run(handler)

    assert task.exception() is None  # contained, as before
    assert any("Test handler raised" in message for message in caplog.messages)
    assert two.received == [11]


@pytest.mark.asyncio
async def test_a_cancelled_handler_is_still_cancelled_and_its_writes_still_land_once() -> None:
    two = TwoWrites()
    reached: list[Any] = []

    async def handler() -> None:
        two.write()
        reached.append(True)
        await asyncio.Event().wait()

    task = invoke_event_handler(handler, error_key="test_handler", error_msg="Test handler raised")
    assert task is not None
    while not reached:
        await asyncio.sleep(0)
    task.cancel()
    await asyncio.wait([task])

    assert task.cancelled()
    assert two.received == [11]


# --- Every awaitable a handler may return ------------------------------------


def _then_write(two: TwoWrites) -> Generator[Any, Any, None]:
    yield from asyncio.sleep(0).__await__()
    two.write()


class _Awaitable:
    """Not a coroutine: an object whose ``__await__`` is a plain generator."""

    def __init__(self, two: TwoWrites) -> None:
        self._two = two

    def __await__(self) -> Generator[Any, Any, None]:
        return _then_write(self._two)


class _IteratorAwaitable:
    """An ``__await__`` that returns an iterator with no ``send``, which ``await`` also takes."""

    def __init__(self, two: TwoWrites) -> None:
        self._two = two
        self._stepped = False

    def __await__(self) -> Iterator[Any]:
        return self

    def __iter__(self) -> Iterator[Any]:
        return self

    def __next__(self) -> None:
        if not self._stepped:
            self._stepped = True
            return None  # one bare step, as asyncio.sleep(0) takes
        self._two.write()
        raise StopIteration


def _returns_a_generator_coroutine(two: TwoWrites) -> Callable[[], Awaitable[None]]:
    @types.coroutine
    def handler() -> Generator[Any, Any, None]:
        yield from _then_write(two)

    return handler  # type: ignore[return-value]


def _returns_an_object_with_await(two: TwoWrites) -> Callable[[], Awaitable[None]]:
    return lambda: _Awaitable(two)


def _returns_an_iterator_await(two: TwoWrites) -> Callable[[], Awaitable[None]]:
    return lambda: _IteratorAwaitable(two)  # type: ignore[return-value,arg-type]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "make_handler",
    [_returns_a_generator_coroutine, _returns_an_object_with_await, _returns_an_iterator_await],
    ids=["generator-based coroutine", "object with __await__", "__await__ returning an iterator"],
)
async def test_each_kind_of_awaitable_groups_its_writes(
    make_handler: Callable[[TwoWrites], Callable[[], Awaitable[None]]],
) -> None:
    two = TwoWrites()

    task = await _run(make_handler(two))

    assert task.exception() is None
    assert two.received == [11]


@pytest.mark.asyncio
async def test_a_future_a_handler_returns_is_awaited() -> None:
    loop = asyncio.get_running_loop()
    future: asyncio.Future[str] = loop.create_future()
    loop.call_soon(future.set_result, "done")

    task = await _run(lambda: future)

    assert task.exception() is None
    assert future.done()


@pytest.mark.asyncio
async def test_a_dev_session_probe_still_groups_the_writes_after_an_await() -> None:
    """A dev session's call probe hands the task a generator-based coroutine, not the handler's own."""
    two = TwoWrites()

    async def handler() -> None:
        await asyncio.sleep(0)
        two.write()

    set_call_probe(types.SimpleNamespace(call=lambda _kind, fn, *args: fn(*args)))  # type: ignore[arg-type]
    try:
        task = await _run(handler)
    finally:
        set_call_probe(None)

    assert task.exception() is None
    assert two.received == [11]


@pytest.mark.nuiitivet(callback_errors="off")
@pytest.mark.asyncio
async def test_a_flush_that_raises_after_a_step_is_logged_and_the_handler_goes_on(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A derivation in a feedback loop raises as the step's batch exits; the handler still runs to its end."""
    source = State(0)
    echo = source.map(lambda value: value)
    keep = echo.subscribe(lambda value: setattr(source, "value", value + 1))  # writes what it reads
    reached: list[str] = []

    async def handler() -> None:
        try:
            source.value = 1
            await asyncio.sleep(0)
            reached.append("after the await")
        except asyncio.CancelledError:
            reached.append("cancelled")
            raise
        except GeneratorExit:
            reached.append("closed")
            raise

    with caplog.at_level(logging.ERROR):
        task = invoke_event_handler(handler, error_key="looping_handler", error_msg="Looping handler raised")
        assert task is not None
        await asyncio.wait([task])
    keep.dispose()

    assert reached == ["after the await"]
    assert not task.cancelled() and task.exception() is None
    assert any("A batch flush raised" in message for message in caplog.messages)
    assert not any("Looping handler raised" in message for message in caplog.messages)
