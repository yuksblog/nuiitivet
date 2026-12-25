"""Where writes run outside an input handler's batch, and what ``batch()`` changes there.

The cases the guide's ``batch()`` page names: an async click handler, whose
writes between two awaits are grouped for it, and writes from a worker thread
or from a callback put on the event loop, which are not. Without a batch a
derivation over two written States tells its subscriber the value between the
writes; inside one, only the final value.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
from typing import Any

import pytest

from nuiitivet.dev.slow_calls import SlowCallReporter
from nuiitivet.material.buttons import Button
from nuiitivet.material.text import Text
from nuiitivet.observable import batch
from samples.advanced.batch import Order
from tests.helpers.two_writes import TwoWrites

_IN_BETWEEN_AND_FINAL = [1, 11]
_FINAL = [11]


def _grouped(two: TwoWrites, grouped: bool) -> None:
    if grouped:
        with batch():
            two.write()
    else:
        two.write()


@pytest.mark.asyncio
@pytest.mark.parametrize("await_first", [True, False])
async def test_an_async_click_handler_groups_its_writes_between_awaits(nuiitivet_app: Any, await_first: bool) -> None:
    two = TwoWrites()

    async def reload() -> None:
        if await_first:
            await asyncio.sleep(0)
        two.write()
        await asyncio.sleep(0)

    app = nuiitivet_app(lambda: Button("Reload", on_click=reload, key="reload"), size=(300, 200))
    app.click(key="reload")
    await app.idle()

    assert two.received == _FINAL


@pytest.mark.parametrize("grouped, received", [(False, _IN_BETWEEN_AND_FINAL), (True, _FINAL)])
def test_writes_on_a_worker_thread(nuiitivet_app: Any, grouped: bool, received: list[int]) -> None:
    two = TwoWrites()
    app = nuiitivet_app(lambda: Text("x"), size=(300, 200))

    worker = threading.Thread(target=_grouped, args=(two, grouped))
    worker.start()
    worker.join()
    app.settle()

    assert two.received == received


@pytest.mark.parametrize("grouped, shown_between", [(False, "1 / 1"), (True, "0 / 0")])
def test_a_frame_between_two_worker_writes(nuiitivet_app: Any, grouped: bool, shown_between: str) -> None:
    two = TwoWrites()
    label = two.first.combine(two.total).compute(lambda first, total: f"{first} / {total}")
    app = nuiitivet_app(lambda: Text(label, key="label"), size=(300, 200))
    first_written, go_on = threading.Event(), threading.Event()

    def work() -> None:
        with batch() if grouped else contextlib.nullcontext():
            two.first.value = 1
            first_written.set()
            go_on.wait()
            two.second.value = 10

    worker = threading.Thread(target=work)
    worker.start()
    first_written.wait()
    app.settle()
    between = app.get(key="label").text
    go_on.set()
    worker.join()
    app.settle()

    assert between == shown_between
    assert app.get(key="label").text == "1 / 11"


@pytest.mark.asyncio
@pytest.mark.parametrize("grouped, received", [(False, _IN_BETWEEN_AND_FINAL), (True, _FINAL)])
async def test_writes_in_a_callback_on_the_event_loop(
    nuiitivet_app: Any, grouped: bool, received: list[int]
) -> None:
    two = TwoWrites()
    done = asyncio.Event()

    def later() -> None:
        _grouped(two, grouped)
        done.set()

    def start() -> None:
        asyncio.get_running_loop().call_later(0.01, later)

    app = nuiitivet_app(lambda: Button("Start", on_click=start, key="start"), size=(300, 200))
    app.click(key="start")
    await asyncio.wait_for(done.wait(), timeout=1.0)

    assert two.received == received


# --- The guide page's sample ------------------------------------------------


@pytest.mark.asyncio
async def test_the_sample_saves_one_total_per_reload(nuiitivet_app: Any) -> None:
    order = Order()
    app = nuiitivet_app(lambda: order, size=(400, 300))

    app.click(key="reload")
    await app.wait_for(lambda: order.saved.value, timeout=2.0)

    assert order.saved.value == (360,)


@pytest.mark.asyncio
async def test_the_sample_saves_one_total_per_reprice(nuiitivet_app: Any) -> None:
    order = Order()
    app = nuiitivet_app(lambda: order, size=(400, 300))

    app.click(key="reprice")
    await app.wait_for(lambda: order.saved.value, timeout=2.0)

    assert order.saved.value == (450,)
    assert app.get(key="saved").text == "Saved: 450"


@pytest.mark.asyncio
async def test_the_sample_reloads_in_a_dev_session(nuiitivet_app: Any) -> None:
    """``python -m nuiitivet.dev`` times each step of an async handler through a call probe."""
    order = Order()
    app = nuiitivet_app(lambda: order, size=(400, 300))
    slow_calls = SlowCallReporter()
    slow_calls.install()
    try:
        app.click(key="reload")
        await app.wait_for(lambda: order.saved.value, timeout=2.0)
    finally:
        slow_calls.shutdown()

    assert order.saved.value == (360,)
    assert app.get(key="saved").text == "Saved: 360"


@pytest.mark.asyncio
async def test_a_handler_reads_the_old_total_until_its_group_ends(nuiitivet_app: Any) -> None:
    """As the guide says: right after the writes, the old total; after the next await, the new one."""
    order = Order()
    read: list[int] = []

    async def reload() -> None:
        order.price.value = 120
        order.quantity.value = 3
        read.append(order.total.value)
        await asyncio.sleep(0)
        read.append(order.total.value)

    app = nuiitivet_app(lambda: Button("Reload", on_click=reload, key="reload"), size=(200, 100))
    app.click(key="reload")
    await app.wait_for(lambda: len(read) == 2, timeout=2.0)

    assert read == [200, 360]


def test_a_click_handler_reads_the_old_total(nuiitivet_app: Any) -> None:
    order = Order()
    read: list[int] = []

    def reprice() -> None:
        order.price.value = 90
        order.quantity.value = 5
        read.append(order.total.value)

    app = nuiitivet_app(lambda: Button("Reprice", on_click=reprice, key="reprice"), size=(200, 100))
    app.click(key="reprice")

    assert read == [200]
    assert order.total.value == 450
