"""The pyglet runner keeps work spawned before its loop and drops what is spawned after it.

``run_app`` runs here with a stand-in for ``ResponsiveEventLoop``: its ``run()``
serves one asyncio loop that starts the waiting work, as ``run_async`` does.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any, Callable, Optional

import pyglet
import pytest

from nuiitivet.backends.pyglet import event_loop as event_loop_module
from nuiitivet.backends.pyglet import runner
from nuiitivet.widgeting import callbacks
from nuiitivet.widgeting.callbacks import PendingTask, spawn_task, start_pending_tasks


class _Loop:
    def __init__(self, draw: Callable[[float], None], draw_fps: Optional[float], **_kwargs: Any) -> None:
        self.clock = object()

    def run(self) -> None:
        async def _serve() -> None:
            start_pending_tasks()
            await asyncio.sleep(0)

        asyncio.run(_serve())


@pytest.fixture
def stand_in_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_loop_module, "ResponsiveEventLoop", _Loop)
    monkeypatch.setattr(runner, "set_ui_thread", lambda: None)
    monkeypatch.setattr(runner, "set_clock", lambda _clock: None)
    monkeypatch.setattr(runner, "_patch_pyglet_cocoa_view", lambda: None)
    monkeypatch.setattr(pyglet.options, "dpi_scaling", pyglet.options.dpi_scaling)
    monkeypatch.setattr(pyglet.app, "event_loop", object(), raising=False)


def _app(**hooks: Callable[[], object]) -> SimpleNamespace:
    return SimpleNamespace(windows=(), _preferred_draw_fps=None, **hooks)


def _spawn(ran: list[str], name: str) -> "asyncio.Task[Any] | PendingTask":
    async def _work() -> None:
        ran.append(name)

    return spawn_task(_work(), owner_name=name)


def test_work_spawned_after_the_loop_never_starts_in_the_next_run(stand_in_loop: None) -> None:
    ran: list[str] = []
    handles: list["asyncio.Task[Any] | PendingTask"] = []
    app = _app(_uninstall_badge=lambda: handles.append(_spawn(ran, "badge uninstall")))

    runner.run_app(app)
    handles.append(_spawn(ran, "after run"))

    assert [handle.done() for handle in handles] == [True, True]
    assert callbacks._pending == []

    runner.run_app(app)

    assert ran == []


def test_work_spawned_before_the_next_loop_starts_in_it(stand_in_loop: None) -> None:
    ran: list[str] = []
    runner.run_app(_app())

    runner.run_app(_app(_install_tray=lambda: _spawn(ran, "tray install")))

    assert ran == ["tray install"]


def test_work_spawned_before_the_first_run_starts_in_it(stand_in_loop: None) -> None:
    ran: list[str] = []
    _spawn(ran, "mount")

    runner.run_app(_app())

    assert ran == ["mount"]
