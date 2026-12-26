"""``@worker(process=True)`` on the desktop: the calls run in child processes, through the real transport.

The functions live in ``process_jobs``, which each child imports by name. A
function that must wait does so on a file the test creates, so the test
decides when it goes on.
"""

from __future__ import annotations

import asyncio
import json
import multiprocessing
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from nuiitivet.backends.pyglet import runner
from nuiitivet.layout.container import Container
from nuiitivet.observable import State, runtime
from nuiitivet.remote import RemoteError
from nuiitivet.remote import process as transport
from nuiitivet.remote.function import lookup
from nuiitivet.remote.pool import Slot
from nuiitivet.remote.worker import WorkerFunction, process_pool, renew_pool, warm_pool, worker
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from tests.remote import process_jobs as jobs
from tests.remote import sigterm_jobs
from tests.remote.models import Order
from tests.remote.test_server_function import ManualClock

_TIMEOUT = 30.0


@pytest.fixture(autouse=True, scope="module")
def _no_children_left() -> Iterator[None]:
    yield
    renew_pool()


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> ManualClock:
    manual = ManualClock()
    monkeypatch.setattr(runtime, "clock", manual)
    return manual


async def until(condition: Callable[[], bool], clock: ManualClock | None = None) -> None:
    deadline = asyncio.get_running_loop().time() + _TIMEOUT
    while not condition():
        assert asyncio.get_running_loop().time() < deadline, "the condition never held"
        if clock is not None:
            clock.tick()
        await asyncio.sleep(0.01)


def child_pids() -> set[int]:
    return {child.pid for child in multiprocessing.active_children() if child.pid is not None}


# -- the call -----------------------------------------------------------------


async def test_a_function_marked_process_runs_in_another_process_and_a_bare_one_on_a_thread() -> None:
    assert await jobs.pid() != os.getpid()
    assert await jobs.pid_alone() != os.getpid()
    assert await jobs.pid_on_thread() == os.getpid()


async def test_arguments_and_result_are_copies() -> None:
    sent = Order(1, ["a"])

    returned = await jobs.keep(sent)

    assert sent.items == ["a"]
    assert returned == Order(1, ["a", "added in the worker"])


async def test_a_builtin_exception_reaches_the_caller_as_itself() -> None:
    with pytest.raises(ValueError, match="bad input"):
        await jobs.fail_builtin()


async def test_any_other_exception_reaches_the_caller_as_remote_error() -> None:
    with pytest.raises(RemoteError) as caught:
        await jobs.fail_custom(7)

    assert (caught.value.type_name, caught.value.message) == ("NotFound", "no order 7")


async def test_progress_arrives_while_the_call_runs(clock: ManualClock, tmp_path: Path) -> None:
    progress = State(0.0)
    task = asyncio.ensure_future(jobs.report(str(tmp_path / "go"), progress))

    await until(lambda: progress.value == 0.5, clock)

    assert not task.done()
    (tmp_path / "go").touch()
    assert await task != os.getpid()
    clock.tick()
    assert progress.value == 1.0


# -- the ceiling --------------------------------------------------------------


async def test_two_calls_run_at_once_in_two_processes_and_the_third_waits(clock: ManualClock, tmp_path: Path) -> None:
    progress = [State(0.0) for _ in range(3)]
    gates = [tmp_path / f"go{index}" for index in range(3)]
    tasks = [asyncio.ensure_future(jobs.report(str(gate), each)) for gate, each in zip(gates, progress)]

    await until(lambda: progress[0].value == 0.5 and progress[1].value == 0.5, clock)
    await asyncio.sleep(0.2)
    clock.tick()
    assert progress[2].value == 0.0
    assert process_pool().size == 2

    gates[0].touch()
    first = await tasks[0]
    await until(lambda: progress[2].value == 0.5, clock)
    gates[1].touch()
    gates[2].touch()
    second, third = await asyncio.gather(tasks[1], tasks[2])

    assert first != second
    assert third in (first, second)


async def test_warm_starts_the_processes_with_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    renew_pool()
    function = lookup(f"{jobs.__name__}.pid")
    assert isinstance(function, WorkerFunction)
    monkeypatch.setattr(function, "warm", True)

    warm_pool()

    assert process_pool().size == 2
    assert await jobs.pid() != os.getpid()


# -- cancel, a death, and renew -----------------------------------------------


async def test_cancelling_ends_the_process_of_a_function_that_never_polls_its_token(clock: ManualClock) -> None:
    started = State(0)
    task = asyncio.ensure_future(jobs.forever(started))
    await until(lambda: started.value != 0, clock)
    victim = started.value

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await until(lambda: victim not in child_pids())

    assert await jobs.pid() != victim


async def test_a_process_that_dies_fails_its_call_and_the_next_call_works() -> None:
    with pytest.raises(ConnectionError, match=r"crash: the worker stopped before answering: exit code 3"):
        await jobs.crash()

    assert await jobs.pid() != os.getpid()


async def test_renew_ends_the_processes_and_the_next_call_starts_a_fresh_one() -> None:
    before = await jobs.pid()

    renew_pool()
    await until(lambda: before not in child_pids())

    assert await jobs.pid() != before


async def test_renew_starts_the_warmed_processes_again(monkeypatch: pytest.MonkeyPatch) -> None:
    renew_pool()
    await until(lambda: not child_pids())
    function = lookup(f"{jobs.__name__}.pid")
    assert isinstance(function, WorkerFunction)
    monkeypatch.setattr(function, "warm", True)
    warm_pool()
    warmed = child_pids()
    assert len(warmed) == 2

    renew_pool()
    await until(lambda: not warmed & child_pids())

    assert process_pool().size == 2
    renewed = child_pids()
    assert len(renewed) == 2
    assert await jobs.pid() in renewed


async def test_renew_warms_no_process_once_warm_is_taken_off(monkeypatch: pytest.MonkeyPatch) -> None:
    renew_pool()
    await until(lambda: not child_pids())
    function = lookup(f"{jobs.__name__}.pid")
    assert isinstance(function, WorkerFunction)
    monkeypatch.setattr(function, "warm", True)
    warm_pool()
    warmed = child_pids()
    assert len(warmed) == 2

    monkeypatch.setattr(function, "warm", False)
    renew_pool()
    await until(lambda: not warmed & child_pids())

    assert process_pool().size == 0


class _RecordingSlot(Slot):
    """A slot with no pool behind it: it hands the child's messages to the test and records its exit."""

    def __init__(self) -> None:
        self.became_ready = threading.Event()
        self.messages: queue.Queue[Any] = queue.Queue()
        self.exited = threading.Event()

    def ready(self) -> None:
        self.became_ready.set()

    def message(self, text: str) -> None:
        self.messages.put(json.loads(text))

    def exit(self, reason: str) -> None:
        self.exited.set()


@pytest.fixture
def child(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[transport._ProcessWorker, _RecordingSlot]]:
    """A worker process of the transport alone, which imports ``sigterm_jobs`` and no pool knows of."""
    monkeypatch.setattr(transport, "_JOIN_TIMEOUT", 0.5)
    slot = _RecordingSlot()
    started = transport.ProcessTransport(lambda: [sigterm_jobs.__name__]).start(slot)
    assert slot.became_ready.wait(_TIMEOUT)
    yield started, slot
    started._process.kill()
    started._process.join()


def test_ending_an_idle_child_that_a_sigterm_misses_still_ends_it(
    child: tuple[transport._ProcessWorker, _RecordingSlot],
) -> None:
    started, slot = child
    started.post(1, f"{sigterm_jobs.__name__}.ignore_sigterm", {})
    assert slot.messages.get(timeout=_TIMEOUT) == {"id": 1, "r": None}

    started.end()

    assert slot.exited.wait(_TIMEOUT), "the child outlived end()"


def test_ending_a_busy_child_that_a_sigterm_misses_still_ends_it(
    child: tuple[transport._ProcessWorker, _RecordingSlot],
) -> None:
    started, slot = child
    started.post(1, f"{sigterm_jobs.__name__}.ignore_sigterm_and_run", {})
    assert slot.messages.get(timeout=_TIMEOUT) == {"id": 1, "w": "started", "v": True}

    started.end()

    assert slot.exited.wait(_TIMEOUT), "the child outlived end()"


# -- the mark -----------------------------------------------------------------


def plain() -> None:
    pass


def test_the_mark_takes_its_forms() -> None:
    assert isinstance(lookup(f"{jobs.__name__}.pid_on_thread"), WorkerFunction)
    numbered = lookup(f"{jobs.__name__}.pid")
    assert isinstance(numbered, WorkerFunction)
    assert (numbered.parallel, numbered.process, numbered.warm, numbered.ceiling) == (2, True, False, 2)
    alone = lookup(f"{jobs.__name__}.pid_alone")
    assert isinstance(alone, WorkerFunction)
    assert (alone.parallel, alone.process, alone.ceiling) == (None, True, 1)

    worker()(plain)
    bare = lookup(f"{__name__}.plain")
    assert isinstance(bare, WorkerFunction)
    assert (bare.parallel, bare.process, bare.warm, bare.ceiling) == (None, False, False, 1)


def test_parallel_is_a_positive_int_and_warm_needs_it() -> None:
    with pytest.raises(TypeError, match=r"@worker .*plain: parallel is how many calls may run at once"):
        worker(parallel=0)(plain)
    with pytest.raises(TypeError, match="parallel is how many calls"):
        worker(parallel=True)(plain)  # type: ignore[call-overload]
    with pytest.raises(TypeError, match=r"@worker .*plain: warm starts the workers that parallel allows"):
        worker(warm=True)(plain)


# -- a child that would start the app again ------------------------------------

_UNGUARDED_APP = """
import asyncio
import sys
from types import ModuleType

import nuiitivet.material as nv


@nv.worker(process=True)
def work() -> int:
    return 1


async def call() -> None:
    try:
        await work()
    except ConnectionError as error:
        print("caller:", error, flush=True)


def loop(app: nv.App, **options: object) -> None:
    print("app started", flush=True)  # a child that gets here would open the window again
    if __name__ == "__main__":
        asyncio.run(call())


# In place of the whole module: importing the real one needs a display on Linux.
runner = ModuleType("nuiitivet.backends.pyglet.runner")
runner.run_app = loop
sys.modules[runner.__name__] = runner

nv.App(nv.Window(content=nv.Text("hello"))).run()
"""


def test_an_entry_script_without_the_main_guard_is_told_so(tmp_path: Path) -> None:
    script = tmp_path / "unguarded.py"
    script.write_text(_UNGUARDED_APP)

    finished = subprocess.run([sys.executable, str(script)], timeout=60, capture_output=True, text=True)

    assert finished.stdout.count("app started") == 1
    assert "caller: __main__.work: the worker did not start" in finished.stdout
    assert 'Put the call under `if __name__ == "__main__":`' in finished.stderr


@pytest.mark.parametrize(
    "arguments",
    [
        ["--multiprocessing-fork", "tracker_fd=5", "pipe_handle=7"],
        ["-B", "-c", "from multiprocessing.resource_tracker import main;main(5)"],
    ],
)
def test_a_frozen_app_started_again_as_a_child_names_freeze_support(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str]
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", ["MyApp", *arguments])
    monkeypatch.setattr(runner, "run_app", lambda app, **options: None)

    with pytest.raises(RuntimeError, match=r"Call multiprocessing\.freeze_support\(\)"):
        App(Window(content=Container())).run()
