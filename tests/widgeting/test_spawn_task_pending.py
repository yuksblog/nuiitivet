"""``spawn_task`` before the loop runs: the work waits, then starts in order.

The main window is mounted when the App is constructed and the runner starts
the asyncio loop afterwards, so a root widget's async ``on_mount`` is spawned
with no loop to run it. It is kept, and started when the runner enters the loop.
"""

from __future__ import annotations

import asyncio
import logging
import warnings

import pytest

from nuiitivet.widgeting import callbacks
from nuiitivet.widgeting.callbacks import (
    PendingTask,
    allow_pending_tasks,
    drop_pending_tasks,
    invoke_event_handler,
    refuse_pending_tasks,
    spawn_task,
    start_pending_tasks,
)


def _spawn(ran: list[str], name: str) -> PendingTask:
    async def _work() -> None:
        ran.append(name)

    task = spawn_task(_work(), owner_name=name)
    assert isinstance(task, PendingTask)
    return task


def test_work_waits_until_the_loop_starts_it_in_spawn_order() -> None:
    ran: list[str] = []
    first = _spawn(ran, "first")
    second = _spawn(ran, "second")
    assert ran == []
    assert first.done() is False

    async def _enter_loop() -> None:
        start_pending_tasks()
        await asyncio.sleep(0)

    asyncio.run(_enter_loop())

    assert ran == ["first", "second"]
    assert first.done() is True and second.done() is True
    assert callbacks._pending == []


def test_cancel_before_the_loop_closes_the_work(recwarn) -> None:
    ran: list[str] = []
    warnings.simplefilter("always")
    task = _spawn(ran, "cancelled")
    finished: list[PendingTask] = []
    task.add_done_callback(finished.append)

    assert task.cancel() is True
    assert task.done() is True
    assert task.cancel() is False
    assert finished == [task]
    assert callbacks._pending == []

    async def _enter_loop() -> None:
        start_pending_tasks()
        await asyncio.sleep(0)

    asyncio.run(_enter_loop())
    assert ran == []
    assert not [w for w in recwarn.list if issubclass(w.category, RuntimeWarning)]


def test_cancel_after_the_start_forwards_to_the_task() -> None:
    cancelled = []

    async def _poll() -> None:
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.append(True)
            raise

    task = spawn_task(_poll(), owner_name="poll")
    assert isinstance(task, PendingTask)

    async def _enter_loop() -> None:
        start_pending_tasks()
        await asyncio.sleep(0)
        assert task.done() is False
        assert task.cancel() is True
        await asyncio.sleep(0)

    asyncio.run(_enter_loop())
    assert cancelled == [True]
    assert task.done() is True


def test_drop_closes_the_work_and_logs_once(caplog, recwarn) -> None:
    ran: list[str] = []
    warnings.simplefilter("always")
    task = _spawn(ran, "dropped")

    with caplog.at_level(logging.WARNING, logger=callbacks.__name__):
        drop_pending_tasks()

    assert task.done() is True
    assert callbacks._pending == []
    assert "Async work from dropped was dropped: no event loop will run it." in caplog.text
    assert not [w for w in recwarn.list if issubclass(w.category, RuntimeWarning)]


def test_a_handler_dropped_before_the_loop_leaves_no_unawaited_coroutine(recwarn) -> None:
    """The handler's own coroutine is nested inside the wrapper, and closed with it."""
    ran = []
    warnings.simplefilter("always")

    async def _handler() -> None:  # pragma: no cover - never started
        ran.append(True)

    task = invoke_event_handler(_handler, error_key="test", error_msg="test handler", owner_name="test")
    assert isinstance(task, PendingTask)

    task.cancel()

    assert ran == []
    assert not [w for w in recwarn.list if issubclass(w.category, RuntimeWarning)]


def test_refuse_drops_the_waiting_work_and_what_is_spawned_until_allowed(caplog, recwarn) -> None:
    """After a run has ended no loop is coming, until the next run starts."""
    ran: list[str] = []
    warnings.simplefilter("always")
    waiting = _spawn(ran, "waiting")

    with caplog.at_level(logging.WARNING, logger=callbacks.__name__):
        refuse_pending_tasks()
        late = _spawn(ran, "late")

    assert waiting.done() is True
    assert late.done() is True
    assert late.cancel() is False
    assert callbacks._pending == []
    assert "Async work from late was dropped: no event loop will run it." in caplog.text

    allow_pending_tasks()
    kept = _spawn(ran, "kept")

    async def _enter_loop() -> None:
        start_pending_tasks()
        await asyncio.sleep(0)

    asyncio.run(_enter_loop())
    assert ran == ["kept"]
    assert kept.done() is True
    assert not [w for w in recwarn.list if issubclass(w.category, RuntimeWarning)]


def test_a_handler_spawned_after_a_run_leaves_no_unawaited_coroutine(recwarn) -> None:
    """The handler's own coroutine is nested inside the wrapper the refusal closes."""
    ran = []
    warnings.simplefilter("always")

    async def _handler() -> None:  # pragma: no cover - never started
        ran.append(True)

    refuse_pending_tasks()
    task = invoke_event_handler(_handler, error_key="test", error_msg="test handler", owner_name="test")

    assert isinstance(task, PendingTask)
    assert task.done() is True
    assert ran == []
    assert not [w for w in recwarn.list if issubclass(w.category, RuntimeWarning)]


@pytest.mark.asyncio
async def test_a_running_loop_gets_a_task_at_once() -> None:
    async def _work() -> None:
        return None

    task = spawn_task(_work(), owner_name="live")
    assert isinstance(task, asyncio.Task)
    await task


def test_render_to_png_preserves_pending_on_mount_work_for_later_run(tmp_path) -> None:
    """render_to_png() must not drop pending async on_mount work queued before run()."""
    from nuiitivet.runtime.app import App
    from nuiitivet.runtime.window import Window
    from nuiitivet.widgeting.widget import Widget

    ran: list[str] = []

    class _AsyncMountWidget(Widget):
        def build(self) -> Widget:
            return self

        def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
            return None

        def on_mount(self) -> None:
            async def _work() -> None:
                ran.append("mounted")

            spawn_task(_work(), owner_name="mount_work")

    app = App(Window(content=_AsyncMountWidget(), width=120, height=80))
    app.render_to_png(str(tmp_path / "out.png"))

    assert ran == []
    assert len(callbacks._pending) >= 1

    async def _enter_loop() -> None:
        start_pending_tasks()
        await asyncio.sleep(0)

    asyncio.run(_enter_loop())
    assert ran == ["mounted"]
