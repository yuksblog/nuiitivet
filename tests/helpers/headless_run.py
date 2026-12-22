"""Run the pyglet runner's real loop with no display: pyglet's platform loop and each OS window stood in for."""

from __future__ import annotations

from typing import Any, Callable, Optional

import pyglet
import pytest

from nuiitivet.backends.pyglet import runner
from nuiitivet.runtime.window import Window

# Steps of the platform loop before the stand-in ends a run that nothing ended.
MAX_STEPS = 2000


class PlatformLoop:
    """pyglet's platform loop, with no OS events; it ends the loop after ``MAX_STEPS`` steps."""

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
        if self.steps >= MAX_STEPS:
            pyglet.app.event_loop.exit()
        return True


def stand_in_display(
    monkeypatch: pytest.MonkeyPatch, realize: Callable[[Any, Window, Any, Any], None]
) -> None:
    """Have ``runner.run_app`` run headless: ``realize`` stands in for giving a window its OS window.

    The macOS quit handler is left unset and no quit event is replied to, so that a test touches no AppKit state.
    """
    monkeypatch.setattr(runner, "_realize_window", realize)
    monkeypatch.setattr(runner, "_set_quit_handler", lambda _handler: None)
    monkeypatch.setattr(runner, "_begin_quit_exit", lambda: None)
    monkeypatch.setattr(runner, "_resume_quit_events", lambda: None)
    monkeypatch.setattr(runner, "set_ui_thread", lambda: None)
    monkeypatch.setattr(runner, "set_clock", lambda _clock: None)
    monkeypatch.setattr(runner, "_patch_pyglet_cocoa_view", lambda: None)
    monkeypatch.setattr(pyglet.options, "dpi_scaling", pyglet.options.dpi_scaling)
    monkeypatch.setattr(pyglet.app, "platform_event_loop", PlatformLoop(), raising=False)
    monkeypatch.setattr(pyglet.app, "windows", [], raising=False)
    monkeypatch.setattr(pyglet.app, "event_loop", None, raising=False)
