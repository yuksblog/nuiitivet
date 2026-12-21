"""``spawn_task`` with no running event loop: the work is closed and logged once per owner.

``App.run()`` mounts the trees inside its loop, so no loop is running only
where none will run the work: ``render_to_png()``, the synchronous pyglet loop,
and after ``run()`` has returned.
"""

from __future__ import annotations

import asyncio
import logging
import warnings

import pytest

from nuiitivet.widgeting import callbacks
from nuiitivet.widgeting.callbacks import invoke_event_handler, spawn_task


def test_the_work_is_closed_and_logged_once_per_owner(caplog, recwarn) -> None:
    ran: list[str] = []
    warnings.simplefilter("always")

    async def _work() -> None:  # pragma: no cover - never started
        ran.append("work")

    with caplog.at_level(logging.WARNING, logger=callbacks.__name__):
        first = spawn_task(_work(), owner_name="dropped")
        second = spawn_task(_work(), owner_name="dropped")

    assert first is None and second is None
    assert ran == []
    assert caplog.text.count("Async work from dropped was dropped: no event loop is running.") == 1
    assert not [w for w in recwarn.list if issubclass(w.category, RuntimeWarning)]


def test_a_dropped_handler_leaves_no_unawaited_coroutine(recwarn) -> None:
    """The handler's own coroutine is nested inside the wrapper, and closed with it."""
    ran = []
    warnings.simplefilter("always")

    async def _handler() -> None:  # pragma: no cover - never started
        ran.append(True)

    task = invoke_event_handler(_handler, error_key="test", error_msg="test handler", owner_name="test")

    assert task is None
    assert ran == []
    assert not [w for w in recwarn.list if issubclass(w.category, RuntimeWarning)]


@pytest.mark.asyncio
async def test_a_running_loop_gets_a_task_at_once() -> None:
    async def _work() -> None:
        return None

    task = spawn_task(_work(), owner_name="live")
    assert isinstance(task, asyncio.Task)
    await task
