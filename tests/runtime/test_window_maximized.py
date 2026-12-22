"""``Window(maximized=True)``: maximized before the first show, restored to its given geometry.

The OS window is a fake pyglet window that records the calls made on it, in
order, so a test can tell whether the window was maximized while still hidden.
Windows and Linux are exercised through ``sys.platform``; no test host has all
three platforms.
"""

from __future__ import annotations

import ctypes
import sys
from types import ModuleType, SimpleNamespace
from typing import Any

import pyglet
import pytest

from nuiitivet.layout.container import Container
from nuiitivet.runtime.app import App
from nuiitivet.backends.pyglet import window_state
from nuiitivet.backends.pyglet.window_state import (
    cocoa_window_state,
    win32_window_state,
    x11_remove_maximized,
    x11_window_state,
)
from nuiitivet.runtime.window import Window
from tests.helpers.fake_pyglet import FakePygletWindow, fake_realize


class _RecordingWindow(FakePygletWindow):
    """A fake pyglet window that records visibility, placement and maximize calls."""

    def __init__(self, width: int, height: int, **kwargs: Any) -> None:
        super().__init__(width, height, **kwargs)
        self.calls: list[str] = []
        self.visible = bool(kwargs.get("visible", True))
        self.location = (0, 0)
        self.fullscreen = False

    def set_visible(self, visible: bool = True) -> None:
        self.visible = visible
        self.calls.append(f"set_visible({visible})")

    def activate(self) -> None:
        self.calls.append("activate")

    def get_location(self) -> tuple[int, int]:
        return self.location

    def set_location(self, x: int, y: int) -> None:
        self.location = (x, y)
        self.calls.append(f"set_location({x}, {y})")

    def set_size(self, width: int, height: int) -> None:
        super().set_size(width, height)
        self.calls.append(f"set_size({width}, {height})")

    def maximize(self) -> None:
        self.calls.append(f"maximize(visible={self.visible})")
        self.width, self.height = 1920, 1050


@pytest.fixture
def realize(monkeypatch: pytest.MonkeyPatch) -> Any:
    realize_on = fake_realize(monkeypatch)
    monkeypatch.setattr(pyglet.window, "Window", _RecordingWindow)
    monkeypatch.setattr(
        "nuiitivet.backends.pyglet.runner.apply_initial_position",
        lambda window, pos, ratio: window.set_location(300, 200),
    )
    return realize_on


def _window(**kwargs: Any) -> Window:
    win = Window(content=lambda: Container(), width=800, height=600, **kwargs)
    App(win)
    return win


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_maximized_is_applied_while_hidden_then_shown(realize: Any, platform: str) -> None:
    win = _window(window_position="center", maximized=True)

    os_window = realize(win, platform)

    assert os_window.calls == [
        "set_location(300, 200)",
        "maximize(visible=False)",
        "set_visible(True)",
        "activate",
    ]


def test_the_saved_rect_is_the_given_size_at_the_given_position(realize: Any) -> None:
    win = _window(window_position="center", maximized=True)

    realize(win, "linux")

    assert win._saved_window_rect == (300, 200, 800, 600)


def test_without_maximized_the_window_is_shown_at_its_size(realize: Any) -> None:
    win = _window()

    os_window = realize(win, "linux")

    assert os_window.calls == ["set_visible(True)", "activate"]


def test_a_window_hidden_before_realization_maximizes_at_its_first_show(realize: Any) -> None:
    win = _window(maximized=True)
    win.hide()

    os_window = realize(win, "win32")
    assert os_window.calls == []

    win.show()
    assert os_window.calls == ["maximize(visible=False)", "set_visible(True)", "activate"]


def test_only_the_first_show_maximizes(realize: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(window_state, "os_window_state", lambda window: "maximized")
    win = _window(maximized=True)
    os_window = realize(win, "win32")
    win.restore()
    win.hide()
    os_window.calls.clear()

    win.show()

    assert os_window.calls == ["set_visible(True)", "activate"]


def test_show_brings_a_minimized_window_back(realize: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    win = _window()
    os_window = realize(win, "win32")
    monkeypatch.setattr(window_state, "os_window_state", lambda window: "minimized")
    monkeypatch.setattr(
        window_state, "leave_os_window_state", lambda window, state: os_window.calls.append(f"leave({state})")
    )
    os_window.calls.clear()

    win.show()

    assert os_window.calls == ["leave(minimized)", "set_visible(True)", "activate"]


def test_show_leaves_a_maximized_window_maximized(realize: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    win = _window()
    os_window = realize(win, "win32")
    monkeypatch.setattr(window_state, "os_window_state", lambda window: "maximized")
    monkeypatch.setattr(
        window_state, "leave_os_window_state", lambda window, state: os_window.calls.append(f"leave({state})")
    )
    os_window.calls.clear()

    win.show()

    assert os_window.calls == ["set_visible(True)", "activate"]


def test_a_maximize_before_the_first_show_is_not_repeated_by_it(realize: Any) -> None:
    win = _window(window_position="center", maximized=True)
    win.hide()
    os_window = realize(win, "win32")

    win.maximize()
    win.show()

    assert os_window.calls == ["set_location(300, 200)", "maximize(visible=False)", "set_visible(True)", "activate"]
    assert win._saved_window_rect == (300, 200, 800, 600)


def _maximized_at_start(realize: Any, monkeypatch: pytest.MonkeyPatch, state: str, platform: str) -> Any:
    """A window opened with ``maximized=True`` that the OS now shows in ``state``."""
    win = _window(window_position="center", maximized=True)
    os_window = realize(win, platform)
    monkeypatch.setattr(window_state, "os_window_state", lambda window: state)
    os_window.calls.clear()
    return win, os_window


def test_restore_returns_to_the_given_size_at_the_given_position(
    realize: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    win, os_window = _maximized_at_start(realize, monkeypatch, "maximized", "win32")

    win.restore()

    assert os_window.calls == ["activate", "set_location(300, 200)", "set_size(800, 600)"]
    assert (os_window.width, os_window.height) == (800, 600)


def test_restore_after_the_user_left_maximized_keeps_the_window_where_it_is(
    realize: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    win, os_window = _maximized_at_start(realize, monkeypatch, "normal", "win32")

    win.restore()

    assert os_window.calls == ["activate"]
    assert win._saved_window_rect is None


def test_restore_from_minimized_keeps_the_saved_rect_for_the_next_restore(
    realize: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    win, os_window = _maximized_at_start(realize, monkeypatch, "minimized", "win32")

    win.restore()

    assert os_window.calls == ["activate"]
    assert win._saved_window_rect == (300, 200, 800, 600)


def test_win32_window_state_reads_iconic_then_zoomed() -> None:
    def _user32(iconic: bool, zoomed: bool) -> SimpleNamespace:
        return SimpleNamespace(IsIconic=lambda hwnd: iconic, IsZoomed=lambda hwnd: zoomed)

    assert win32_window_state(5, _user32(True, True)) == "minimized"
    assert win32_window_state(5, _user32(False, True)) == "maximized"
    assert win32_window_state(5, _user32(False, False)) == "normal"
    assert win32_window_state(None, _user32(False, True)) is None


def _ns_rect(x: float, y: float, width: float, height: float) -> SimpleNamespace:
    return SimpleNamespace(origin=SimpleNamespace(x=x, y=y), size=SimpleNamespace(width=width, height=height))


def _ns_window(frame: SimpleNamespace, miniaturized: bool = False) -> SimpleNamespace:
    screen = SimpleNamespace(visibleFrame=lambda: _ns_rect(0, 0, 2560, 1410))
    return SimpleNamespace(isMiniaturized=lambda: miniaturized, screen=lambda: screen, frame=lambda: frame)


def test_cocoa_window_state_counts_the_visible_frame_as_maximized() -> None:
    assert cocoa_window_state(_ns_window(_ns_rect(0, 0, 2560, 1410))) == "maximized"
    assert cocoa_window_state(_ns_window(_ns_rect(880, 391, 800, 628))) == "normal"
    assert cocoa_window_state(_ns_window(_ns_rect(0, 0, 2560, 1410), miniaturized=True)) == "minimized"


@pytest.mark.skipif(sys.platform != "darwin", reason="AppKit is only loadable on macOS")
def test_maximize_on_macos_falls_back_to_the_main_screen_when_the_window_is_on_none(
    realize: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pyglet.libs.darwin import cocoapy

    main_screen = object()
    sent: list[tuple[Any, str]] = []
    monkeypatch.setattr(cocoapy, "ObjCClass", lambda name: SimpleNamespace(mainScreen=lambda: main_screen))
    monkeypatch.setattr(
        cocoapy, "send_message", lambda receiver, selector, *args, **kwargs: sent.append((receiver, selector))
    )
    win = _window()
    os_window = realize(win, "darwin")
    os_window._nswindow = SimpleNamespace(screen=lambda: None)

    win.maximize()

    assert sent[0] == (main_screen, "visibleFrame")
    assert sent[1] == (os_window._nswindow, "setFrame:display:")


# --- X11 ---------------------------------------------------------------------


class _Display(ctypes.Structure):
    """An opaque X display; only pointers to it are passed."""


class _ClientData(ctypes.Union):
    _fields_ = [("l", ctypes.c_long * 5)]


class _XClientMessageEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("display", ctypes.POINTER(_Display)),
        ("window", ctypes.c_ulong),
        ("message_type", ctypes.c_ulong),
        ("format", ctypes.c_int),
        ("data", _ClientData),
    ]


class _XEvent(ctypes.Union):
    _fields_ = [("xclient", _XClientMessageEvent)]


_ATOMS = {
    b"_NET_WM_STATE": 100,
    b"_NET_WM_STATE_MAXIMIZED_HORZ": 101,
    b"_NET_WM_STATE_MAXIMIZED_VERT": 102,
    b"_NET_WM_STATE_HIDDEN": 103,
}


def _fake_xlib(sent: list[tuple[int, int, int, list[int]]]) -> ModuleType:
    """An Xlib stand-in that records each client message sent to the root window."""
    xlib = ModuleType("pyglet.libs.x11.xlib")

    def _send_event(display: Any, root: int, propagate: bool, mask: int, event_ref: Any) -> int:
        client = ctypes.cast(event_ref, ctypes.POINTER(_XEvent)).contents.xclient
        sent.append((root, client.window, client.message_type, list(client.data.l)))
        return 1

    xlib.Display = _Display  # type: ignore[attr-defined]
    xlib.XEvent = _XEvent  # type: ignore[attr-defined]
    xlib.ClientMessage = 33  # type: ignore[attr-defined]
    xlib.SubstructureRedirectMask = 1 << 20  # type: ignore[attr-defined]
    xlib.SubstructureNotifyMask = 1 << 19  # type: ignore[attr-defined]
    xlib.XInternAtom = lambda display, name, only_if_exists: _ATOMS[name]  # type: ignore[attr-defined]
    xlib.XRootWindow = lambda display, screen_id: 1  # type: ignore[attr-defined]
    xlib.XSendEvent = _send_event  # type: ignore[attr-defined]
    xlib.XFlush = lambda display: None  # type: ignore[attr-defined]
    return xlib


def _x11_window() -> Any:
    return SimpleNamespace(_x_display=ctypes.POINTER(_Display)(), _window=7, _x_screen_id=0)


def test_x11_remove_maximized_asks_the_window_manager_to_drop_both_axes() -> None:
    sent: list[tuple[int, int, int, list[int]]] = []

    x11_remove_maximized(_x11_window(), _fake_xlib(sent))

    # Action 0 removes; source 1 is an application.
    assert sent == [(1, 7, 100, [0, 101, 102, 1, 0])]


@pytest.mark.parametrize(
    ("atoms", "state"),
    [([101, 102], "maximized"), ([101, 102, 103], "minimized"), ([101], "normal"), ([], "normal")],
)
def test_x11_window_state_reads_net_wm_state(monkeypatch: pytest.MonkeyPatch, atoms: list[int], state: str) -> None:
    monkeypatch.setattr(window_state, "x11_long_property", lambda xlib, display, xwindow, name, kind: atoms)

    assert x11_window_state(_x11_window(), _fake_xlib([])) == state


@pytest.fixture
def fake_xlib(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    import pyglet.libs.x11

    xlib = _fake_xlib([])
    monkeypatch.setitem(sys.modules, "pyglet.libs.x11.xlib", xlib)
    monkeypatch.setattr(pyglet.libs.x11, "xlib", xlib, raising=False)
    return xlib


def _record_unmaximize(monkeypatch: pytest.MonkeyPatch, xlib: ModuleType, os_window: Any) -> None:
    os_window._x_display = ctypes.POINTER(_Display)()
    os_window._window = 7
    os_window._x_screen_id = 0

    def _record_send(*args: Any) -> int:
        os_window.calls.append("unmaximize")
        return 1

    monkeypatch.setattr(xlib, "XSendEvent", _record_send)


def test_restore_on_linux_unmaximizes_before_moving_back(
    realize: Any, monkeypatch: pytest.MonkeyPatch, fake_xlib: ModuleType
) -> None:
    win, os_window = _maximized_at_start(realize, monkeypatch, "maximized", "linux")
    _record_unmaximize(monkeypatch, fake_xlib, os_window)

    win.restore()

    assert os_window.calls == ["unmaximize", "activate", "set_location(300, 200)", "set_size(800, 600)"]


def test_restore_on_linux_from_minimized_leaves_the_maximized_state(
    realize: Any, monkeypatch: pytest.MonkeyPatch, fake_xlib: ModuleType
) -> None:
    win, os_window = _maximized_at_start(realize, monkeypatch, "minimized", "linux")
    _record_unmaximize(monkeypatch, fake_xlib, os_window)

    win.restore()

    assert os_window.calls == ["activate"]
