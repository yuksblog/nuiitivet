"""A fake pyglet window the runner can be realized on, to call its event handlers directly."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import Any, Callable

import pyglet
import pytest

from nuiitivet.backends.pyglet import runner
from nuiitivet.observable.value import State
from nuiitivet.runtime.window import Window


class FakePygletWindow:
    """A pyglet window that records its event handlers and draws nothing."""

    WINDOW_STYLE_BORDERLESS = "borderless"
    WINDOW_STYLE_DIALOG = "dialog"
    WINDOW_STYLE_TOOL = "tool"
    WINDOW_STYLE_TRANSPARENT = "transparent"

    def __init__(self, width: int, height: int, **_: Any) -> None:
        self.width = width
        self.height = height
        self.handlers: dict[str, Callable[..., Any]] = {}
        # pyglet's window drops its context on close().
        self._context: Any = object()
        self.cursors: list[Any] = []

    def event(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        self.handlers[fn.__name__] = fn
        return fn

    def get_pixel_ratio(self) -> float:
        return 1.0

    def get_framebuffer_size(self) -> tuple[int, int]:
        return self.width, self.height

    def set_size(self, width: int, height: int) -> None:
        self.width, self.height = width, height

    def set_caption(self, caption: str) -> None:
        pass

    def set_visible(self, visible: bool) -> None:
        pass

    def activate(self) -> None:
        pass

    def get_system_mouse_cursor(self, name: str) -> str:
        return name

    def set_mouse_cursor(self, cursor: Any) -> None:
        self.cursors.append(cursor)

    def close(self) -> None:
        self._context = None


Realize = Callable[[Window, str], FakePygletWindow]


def fake_realize(monkeypatch: pytest.MonkeyPatch) -> Realize:
    """Return a function that realizes a window on a fake pyglet window, as on the given ``sys.platform``."""
    monkeypatch.setattr(pyglet.window, "Window", FakePygletWindow)
    monkeypatch.setattr(runner, "_install_ime_patch", lambda window, win: None)
    monkeypatch.setattr(runner, "_install_text_command_patch", lambda: None)
    monkeypatch.setattr(runner, "_install_file_drop_patch", lambda: None)
    monkeypatch.setattr(runner, "_install_first_mouse_patch", lambda window, win: None)
    monkeypatch.setattr(runner, "_install_accessibility", lambda window, win: None)
    monkeypatch.setattr(runner, "_appkit_event_time", lambda: None)
    monkeypatch.setattr(runner, "_discard_ime_conversation", lambda window: None)

    def _realize(win: Window, platform: str) -> FakePygletWindow:
        monkeypatch.setattr(sys, "platform", platform)
        runner._realize_window(SimpleNamespace(_ui_scale=State(None)), win, event_loop=None, renderer="cpu")
        os_window = win._window
        assert isinstance(os_window, FakePygletWindow)
        return os_window

    return _realize
