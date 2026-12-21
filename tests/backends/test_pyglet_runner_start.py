"""The pyglet runner builds the windows' trees inside its asyncio loop, then creates their OS windows.

``run_app`` runs here with the real ``ResponsiveEventLoop``. Only what needs a
display is stood in for: pyglet's platform loop, and the OS window each
``Window`` gets (``_realize_window``).
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, Optional

import pyglet
import pytest

from nuiitivet.backends.pyglet import runner
from nuiitivet.layout.container import Container
from nuiitivet.runtime.app import App, ExitPolicy
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.callbacks import spawn_task
from nuiitivet.widgeting.widget import ComposableWidget, Widget

# Steps of the platform loop before the stand-in ends a run that nothing ended.
_MAX_STEPS = 2000


class _PlatformLoop:
    def __init__(self) -> None:
        self.steps = 0

    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def dispatch_posted_events(self) -> None:
        return None

    def notify(self) -> None:
        return None

    def step(self, timeout: Optional[float] = None) -> bool:
        self.steps += 1
        if self.steps >= _MAX_STEPS:
            pyglet.app.event_loop.exit()
        return True


@pytest.fixture
def realized(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Window, bool]]:
    """Each window given an OS window, with whether its tree was mounted by then."""
    seen: list[tuple[Window, bool]] = []

    def _realize(_app: Any, win: Window, _loop: Any, _renderer: Any = "auto") -> None:
        root = win._root
        seen.append((win, root is not None and root._app is win))

    monkeypatch.setattr(runner, "_realize_window", _realize)
    monkeypatch.setattr(runner, "set_ui_thread", lambda: None)
    monkeypatch.setattr(runner, "set_clock", lambda _clock: None)
    monkeypatch.setattr(runner, "_patch_pyglet_cocoa_view", lambda: None)
    monkeypatch.setattr(pyglet.options, "dpi_scaling", pyglet.options.dpi_scaling)
    monkeypatch.setattr(pyglet.app, "platform_event_loop", _PlatformLoop(), raising=False)
    monkeypatch.setattr(pyglet.app, "windows", [], raising=False)
    monkeypatch.setattr(pyglet.app, "event_loop", None, raising=False)
    return seen


class _Screen(ComposableWidget):
    """The issue's screen: an ``on_mount`` override that starts async loading on the running loop."""

    def __init__(self, record: list[str]) -> None:
        super().__init__()
        self.record = record
        self.load_task: "Optional[asyncio.Task[None]]" = None

    def on_mount(self) -> None:
        super().on_mount()
        try:
            self.load_task = asyncio.get_running_loop().create_task(self.load())
        except RuntimeError as error:
            self.record.append(repr(error))

    async def load(self) -> None:
        await asyncio.sleep(0)
        self.record.append("loaded by override")
        App.of(self).exit()

    def build(self) -> Widget:
        return Container(width=40, height=20)


def test_an_on_mount_override_on_the_first_screen_starts_async_work(realized: list[tuple[Window, bool]]) -> None:
    record: list[str] = []
    app = App(Window(content=lambda: _Screen(record), width=300, height=200), exit_policy=ExitPolicy.EXPLICIT)

    runner.run_app(app)

    assert record == ["loaded by override"]


def test_a_render_before_run_leaves_the_async_mount_work_to_the_run(
    realized: list[tuple[Window, bool]], tmp_path: Path
) -> None:
    record: list[str] = []
    app = App(Window(content=lambda: _Screen(record), width=300, height=200), exit_policy=ExitPolicy.EXPLICIT)

    app.render_to_png(str(tmp_path / "first.png"))
    rendered = list(record)
    runner.run_app(app)

    assert rendered == ["RuntimeError('no running event loop')"]
    assert record == rendered + ["loaded by override"]


def test_each_window_is_mounted_before_its_os_window_is_made(realized: list[tuple[Window, bool]]) -> None:
    main = Window(content=lambda: Container(width=90, height=30), width="auto", height="auto")
    app = App(main)
    second = Window(content=lambda: Container(), width=120, height=80).open()

    assert main._root is None and second._root is None
    runner.run_app(app)

    assert realized == [(main, True), (second, True)]
    assert (main.width, main.height) == (90, 30)


def test_work_spawned_after_the_run_is_dropped_with_a_log_line(
    realized: list[tuple[Window, bool]], caplog: pytest.LogCaptureFixture
) -> None:
    ran: list[str] = []

    async def _work() -> None:
        ran.append("after run")

    runner.run_app(App(Window(content=lambda: Container(), width=120, height=80)))
    with caplog.at_level(logging.WARNING, logger="nuiitivet.widgeting.callbacks"):
        task = spawn_task(_work(), owner_name="after run")

    assert task is None
    assert ran == []
    assert "Async work from after run was dropped" in caplog.text
