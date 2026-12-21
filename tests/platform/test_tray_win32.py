"""Tests for the Windows tray backend.

The menu plan and the icon decode make no Win32 call and run on every
platform. So does the bridge's thread, run against a fake Win32 that delivers
messages the way the real message loop does. The smoke tests at the bottom are
Windows-only: CI runs on Linux, so run them manually on a Windows machine.
They put a real icon in the notification area for a moment and never open the
menu.
"""

from __future__ import annotations

import ctypes
import queue
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

import pytest
import skia as _skia

from nuiitivet.menus import MenuEntry
from nuiitivet.observable import State, runtime
from nuiitivet.platform.tray import TrayIcon
from nuiitivet.platform.tray_win32_plan import (
    MF_CHECKED,
    MF_GRAYED,
    MF_POPUP,
    MF_SEPARATOR,
    MF_STRING,
    load_icon_bgra,
    plan_menu,
)

# The skia stub covers only what src/ uses.
skia: Any = _skia

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Win32 tray backend is Windows-only")


# ---- Menu plan --------------------------------------------------------------


def test_plan_maps_each_action_to_its_own_command_id() -> None:
    open_entry = MenuEntry("Open", on_select=lambda: None)
    child = MenuEntry("Child", on_select=lambda: None)
    more_entry = MenuEntry("More", submenu=[child])
    quit_entry = MenuEntry.quit()
    items, commands = plan_menu(
        [
            open_entry,
            MenuEntry.separator(),
            more_entry,
            quit_entry,
        ]
    )

    open_item, separator, more, quit_item = items
    assert (open_item.label, open_item.flags) == ("Open", MF_STRING)
    assert (separator.flags, separator.command_id) == (MF_SEPARATOR, 0)
    assert (more.flags, more.command_id) == (MF_STRING | MF_POPUP, 0)
    assert commands == {
        open_item.command_id: (open_entry,),
        more.children[0].command_id: (more_entry, child),
        quit_item.command_id: (quit_entry,),
    }
    # 0 is what TrackPopupMenu returns for a dismissed menu.
    assert 0 not in commands
    assert len(commands) == 3


def test_plan_reads_states_at_plan_time() -> None:
    label = State("Ping (0)")
    enabled = State(True)
    checked = State(False)
    menu = [MenuEntry(label, on_select=lambda: None, enabled=enabled, checked=checked)]

    (before,), _ = plan_menu(menu)
    assert (before.label, before.flags) == ("Ping (0)", MF_STRING)

    label.value = "Ping (1)"
    enabled.value = False
    checked.value = True
    (after,), _ = plan_menu(menu)
    assert (after.label, after.flags) == ("Ping (1)", MF_STRING | MF_GRAYED | MF_CHECKED)


def test_plan_checks_the_selected_radio_entry() -> None:
    size = State("large")
    menu = [
        MenuEntry("Small", group=size, option="small"),
        MenuEntry("Large", group=size, option="large"),
    ]
    (small, large), _ = plan_menu(menu)
    assert (small.flags, large.flags) == (MF_STRING, MF_STRING | MF_CHECKED)


def test_plan_greys_a_disabled_submenu() -> None:
    (more,), _ = plan_menu(
        [MenuEntry("More", enabled=False, submenu=[MenuEntry("Child", on_select=lambda: None)])]
    )
    assert more.flags == MF_STRING | MF_GRAYED | MF_POPUP


def test_plan_reads_the_entries_of_a_state() -> None:
    entries: State[List[MenuEntry]] = State([])
    menu = [MenuEntry("Recent", submenu=entries)]
    (recent,), commands = plan_menu(menu)
    assert (recent.flags, recent.children, commands) == (MF_STRING | MF_GRAYED | MF_POPUP, (), {})

    entries.value = [MenuEntry("a", on_select=lambda: None)]
    (recent,), commands = plan_menu(menu)
    assert recent.flags == MF_STRING | MF_POPUP
    assert [child.label for child in recent.children] == ["a"]
    assert list(commands.values()) == [(menu[0], entries.value[0])]


def test_plan_escapes_ampersand() -> None:
    (item,), _ = plan_menu([MenuEntry("Save & Quit", on_select=lambda: None)])
    assert item.label == "Save && Quit"


def test_plan_of_empty_menu_is_empty() -> None:
    assert plan_menu([]) == ((), {})


# ---- Icon decode ------------------------------------------------------------


def _write_png(path: Path, size: int, color: int) -> None:
    surface = skia.Surface(size, size)
    surface.getCanvas().clear(color)
    surface.makeImageSnapshot().save(str(path), skia.kPNG)


def test_icon_decodes_to_bgra_with_straight_alpha(tmp_path: Path) -> None:
    path = tmp_path / "icon.png"
    _write_png(path, 16, skia.Color(255, 0, 0, 128))

    pixels = load_icon_bgra(path, 16)
    assert pixels is not None
    assert len(pixels) == 16 * 16 * 4
    blue, green, red, alpha = pixels[:4]
    assert (blue, green, alpha) == (0, 0, 128)
    assert red >= 254  # not premultiplied down to 128


def test_icon_is_scaled_to_the_requested_size(tmp_path: Path) -> None:
    path = tmp_path / "icon.png"
    _write_png(path, 64, skia.Color(0, 0, 255, 255))

    pixels = load_icon_bgra(path, 16)
    assert pixels is not None
    assert len(pixels) == 16 * 16 * 4
    assert tuple(pixels[:4]) == (255, 0, 0, 255)


def test_icon_that_cannot_be_decoded_is_none(tmp_path: Path) -> None:
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"not an image")
    assert load_icon_bgra(broken, 16) is None
    assert load_icon_bgra(tmp_path / "missing.png", 16) is None


# ---- Bridge thread under a fake Win32 ---------------------------------------

_TIMEOUT = 5.0
_NIM_ADD = 0x0
_NIM_DELETE = 0x2
_WM_DESTROY = 0x0002
_WM_TIMER = 0x0113
_TASKBAR_CREATED = 0xC123


class _FakeFunction:
    """A DLL export; the module sets ``restype`` and ``argtypes`` on it."""

    def __init__(self, impl: Callable[..., Any]) -> None:
        self.impl = impl

    def __call__(self, *args: Any) -> Any:
        return self.impl(*args)


class _FakeDll:
    """A DLL whose exports return 1 unless the desktop implements them."""

    def __init__(self, impls: Dict[str, Callable[..., Any]]) -> None:
        self._impls = impls

    def __getattr__(self, name: str) -> _FakeFunction:
        if name.startswith("_"):
            raise AttributeError(name)
        function = _FakeFunction(self._impls.get(name, lambda *args: 1))
        setattr(self, name, function)
        return function


class _FakeDesktop:
    """Windows' side: windows, the tray thread's message queue and the notification area."""

    def __init__(self) -> None:
        self.bridge: Any = None
        self.thread: Optional[threading.Thread] = None
        self.register_gate = threading.Event()
        self.register_gate.set()
        self.add_succeeds = True
        self.icon_shown = False
        self.icon_ops: List[int] = []
        self.windows: Set[int] = set()
        self.timers: Dict[Tuple[int, int], int] = {}
        self._messages: "queue.Queue[Optional[Tuple[int, int, int] | threading.Event]]" = queue.Queue()
        impls: Dict[str, Callable[..., Any]] = {
            "RegisterClassW": self._register_class,
            "RegisterWindowMessageW": lambda name: _TASKBAR_CREATED,
            "CreateWindowExW": self._create_window,
            "DestroyWindow": self._destroy_window,
            "PostMessageW": self._post_message,
            "SetTimer": self._set_timer,
            "KillTimer": self._kill_timer,
            "PostQuitMessage": lambda code: self._messages.put(None),
            "DefWindowProcW": lambda *args: 0,
            "Shell_NotifyIconW": self._notify_icon,
        }
        self.dlls: Dict[str, _FakeDll] = {}
        self._impls = impls

    def dll(self, name: str, use_last_error: bool = False) -> _FakeDll:
        return self.dlls.setdefault(name, _FakeDll(self._impls))

    def broadcast(self, message: int) -> None:
        for hwnd in list(self.windows):
            self._messages.put((hwnd, message, 0))

    def tick_timers(self) -> None:
        """Let every running timer elapse once, then wait until the tray thread handled it."""
        for hwnd, timer_id in list(self.timers):
            self._messages.put((hwnd, _WM_TIMER, timer_id))
        self.settle()

    def settle(self) -> None:
        """Wait until the tray thread handled every message posted so far."""
        handled = threading.Event()
        self._messages.put(handled)
        assert handled.wait(timeout=_TIMEOUT)

    def run_message_loop(self) -> None:
        while True:
            try:
                item = self._messages.get(timeout=_TIMEOUT)
            except queue.Empty:
                return
            if item is None:
                return
            if isinstance(item, threading.Event):
                item.set()
                continue
            hwnd, message, wparam = item
            if hwnd in self.windows:
                self.bridge._on_message(hwnd, message, wparam, 0)

    def _register_class(self, wndclass: Any) -> int:
        self.thread = threading.current_thread()
        self.register_gate.wait(timeout=_TIMEOUT)
        return 1

    def _create_window(self, *args: Any) -> int:
        self.windows.add(100)
        return 100

    def _destroy_window(self, hwnd: int) -> int:
        if hwnd not in self.windows:
            return 0
        self.windows.discard(hwnd)
        # Destroying a window kills its timers.
        self.timers = {key: elapse for key, elapse in self.timers.items() if key[0] != hwnd}
        self.bridge._on_message(hwnd, _WM_DESTROY, 0, 0)
        return 1

    def _post_message(self, hwnd: int, message: int, wparam: int, lparam: int) -> int:
        if hwnd not in self.windows:
            return 0
        self._messages.put((hwnd, message, wparam))
        return 1

    def _set_timer(self, hwnd: int, timer_id: int, elapse: int, timer_proc: Any) -> int:
        if hwnd not in self.windows:
            return 0
        # A timer with the same window and id replaces the running one.
        self.timers[(hwnd, timer_id)] = elapse
        return timer_id

    def _kill_timer(self, hwnd: int, timer_id: int) -> int:
        return int(self.timers.pop((hwnd, timer_id), None) is not None)

    def _notify_icon(self, op: int, data: Any) -> int:
        self.icon_ops.append(op)
        if op == _NIM_ADD:
            if self.icon_shown or not self.add_succeeds:
                return 0
            self.icon_shown = True
            return 1
        if op == _NIM_DELETE:
            self.icon_shown = False
            return 1
        return int(self.icon_shown)


class _ThreadSafeClock:
    """Collects the callbacks the tray thread hops to the UI thread."""

    def __init__(self) -> None:
        self.scheduled: "queue.Queue[Callable[[float], None]]" = queue.Queue()

    def schedule_once(self, fn: Callable[[float], None], delay: float) -> None:
        self.scheduled.put(fn)

    def run_next(self) -> None:
        self.scheduled.get(timeout=_TIMEOUT)(0.0)


class _App:
    """Weakref-able stand-in for the App a tray is installed on."""


@pytest.fixture
def win32(
    monkeypatch: pytest.MonkeyPatch, load_module: Callable[[str], Any]
) -> Iterator[Tuple[_FakeDesktop, Any]]:
    desktop = _FakeDesktop()
    with monkeypatch.context() as patch:
        patch.setattr(sys, "platform", "win32")
        patch.setattr(ctypes, "WinDLL", desktop.dll, raising=False)
        patch.setattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, raising=False)
        notify_icon = load_module("nuiitivet.platform.notify_icon_win32")
        module = load_module("nuiitivet.platform.tray_win32")
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 0, raising=False)
    monkeypatch.setattr(notify_icon, "run_message_loop", desktop.run_message_loop)
    yield desktop, module
    thread = desktop.thread
    if thread is not None:
        desktop.register_gate.set()
        thread.join(timeout=_TIMEOUT)


def _bridge_for(monkeypatch: pytest.MonkeyPatch, desktop: _FakeDesktop, module: Any, tray: TrayIcon) -> Any:
    bridge = module.TrayWin32Bridge(tray)
    desktop.bridge = bridge
    monkeypatch.setattr(TrayIcon, "_create_bridge", lambda self: bridge)
    return bridge


def test_failed_install_stops_the_thread_once_its_window_exists(
    monkeypatch: pytest.MonkeyPatch, win32: Tuple[_FakeDesktop, Any]
) -> None:
    desktop, module = win32
    monkeypatch.setattr(module, "_READY_TIMEOUT", 0.05)
    desktop.register_gate.clear()  # the thread is still starting when install() gives up
    tray = TrayIcon()
    _bridge_for(monkeypatch, desktop, module, tray)

    tray._install(_App())  # type: ignore[arg-type]
    assert tray.installed.value is False

    desktop.register_gate.set()
    assert desktop.thread is not None
    desktop.thread.join(timeout=_TIMEOUT)
    assert not desktop.thread.is_alive()
    assert desktop.icon_ops == [_NIM_ADD, _NIM_DELETE]
    assert desktop.windows == set()


def test_explorer_restart_reports_whether_the_icon_came_back(
    monkeypatch: pytest.MonkeyPatch, win32: Tuple[_FakeDesktop, Any]
) -> None:
    desktop, module = win32
    clock = _ThreadSafeClock()
    monkeypatch.setattr(runtime, "clock", clock)
    tray = TrayIcon()
    _bridge_for(monkeypatch, desktop, module, tray)

    tray._install(_App())  # type: ignore[arg-type]
    assert tray.installed.value is True
    try:
        # A rebuilt taskbar that kept the icon refuses to add it again.
        desktop.broadcast(_TASKBAR_CREATED)
        clock.run_next()
        assert tray.installed.value is True

        # Explorer restarted, dropped the icon and refuses it.
        desktop.icon_shown = False
        desktop.add_succeeds = False
        desktop.broadcast(_TASKBAR_CREATED)
        clock.run_next()
        assert tray.installed.value is False

        desktop.add_succeeds = True
        desktop.broadcast(_TASKBAR_CREATED)
        clock.run_next()
        assert tray.installed.value is True
    finally:
        tray._uninstall()
    assert desktop.thread is not None
    desktop.thread.join(timeout=_TIMEOUT)
    assert not desktop.thread.is_alive()
    assert desktop.icon_ops[-1] == _NIM_DELETE


def _install_and_refuse_readd(
    monkeypatch: pytest.MonkeyPatch, desktop: _FakeDesktop, module: Any
) -> Tuple[TrayIcon, _ThreadSafeClock]:
    """Install a tray, then restart Explorer with a taskbar that refuses the icon."""
    clock = _ThreadSafeClock()
    monkeypatch.setattr(runtime, "clock", clock)
    tray = TrayIcon()
    _bridge_for(monkeypatch, desktop, module, tray)
    tray._install(_App())  # type: ignore[arg-type]
    assert tray.installed.value is True
    desktop.icon_shown = False
    desktop.add_succeeds = False
    desktop.broadcast(_TASKBAR_CREATED)
    clock.run_next()
    assert tray.installed.value is False
    assert len(desktop.timers) == 1  # a retry is pending
    assert list(desktop.timers.values()) == [module._READD_RETRY_INTERVAL_MS]
    return tray, clock


def _tick_until_timers_stop(desktop: _FakeDesktop) -> int:
    """Let the re-add timer elapse until it is killed; return how many times it elapsed."""
    ticks = 0
    while desktop.timers and ticks < 10:
        desktop.tick_timers()
        ticks += 1
    return ticks


def test_refused_readd_is_retried_until_the_icon_shows(
    monkeypatch: pytest.MonkeyPatch, win32: Tuple[_FakeDesktop, Any]
) -> None:
    desktop, module = win32
    tray, clock = _install_and_refuse_readd(monkeypatch, desktop, module)
    try:
        desktop.tick_timers()
        assert desktop.timers
        assert clock.scheduled.empty()  # a refused retry reports nothing new
        assert tray.installed.value is False

        desktop.add_succeeds = True
        desktop.tick_timers()
        clock.run_next()
        assert tray.installed.value is True
        assert desktop.icon_shown is True
        assert desktop.timers == {}
    finally:
        tray._uninstall()


def test_readd_gives_up_after_the_retry_limit(
    monkeypatch: pytest.MonkeyPatch, win32: Tuple[_FakeDesktop, Any]
) -> None:
    desktop, module = win32
    tray, clock = _install_and_refuse_readd(monkeypatch, desktop, module)
    try:
        adds_before = desktop.icon_ops.count(_NIM_ADD)
        assert _tick_until_timers_stop(desktop) == module._READD_RETRIES
        assert desktop.icon_ops.count(_NIM_ADD) - adds_before == module._READD_RETRIES
        assert clock.scheduled.empty()
        assert tray.installed.value is False
    finally:
        tray._uninstall()


def test_uninstall_stops_a_readd_retry(
    monkeypatch: pytest.MonkeyPatch, win32: Tuple[_FakeDesktop, Any]
) -> None:
    desktop, module = win32
    tray, _clock = _install_and_refuse_readd(monkeypatch, desktop, module)
    tray._uninstall()
    assert desktop.thread is not None
    desktop.thread.join(timeout=_TIMEOUT)
    assert not desktop.thread.is_alive()
    assert desktop.timers == {}
    assert desktop.icon_ops[-1] == _NIM_DELETE


def test_taskbar_created_during_a_retry_restarts_it(
    monkeypatch: pytest.MonkeyPatch, win32: Tuple[_FakeDesktop, Any]
) -> None:
    desktop, module = win32
    tray, clock = _install_and_refuse_readd(monkeypatch, desktop, module)
    try:
        desktop.tick_timers()
        desktop.broadcast(_TASKBAR_CREATED)
        clock.run_next()
        assert len(desktop.timers) == 1

        adds_before = desktop.icon_ops.count(_NIM_ADD)
        assert _tick_until_timers_stop(desktop) == module._READD_RETRIES
        assert desktop.icon_ops.count(_NIM_ADD) - adds_before == module._READD_RETRIES
        assert tray.installed.value is False
    finally:
        tray._uninstall()


# ---- Windows smoke tests ----------------------------------------------------


@windows_only
def test_selected_bridge_is_win32() -> None:
    from nuiitivet.platform.tray_win32 import TrayWin32Bridge

    assert isinstance(TrayIcon()._create_bridge(), TrayWin32Bridge)


@windows_only
def test_bridge_installs_and_uninstalls() -> None:
    from nuiitivet.platform.tray_win32 import TrayWin32Bridge, active_bridge

    tooltip = State("nuiitivet test")
    bridge = TrayWin32Bridge(TrayIcon(tooltip=tooltip, menu=[MenuEntry.quit()]))
    bridge.install()
    try:
        assert active_bridge() is bridge
        tooltip.value = "nuiitivet test (changed)"
        assert bridge.show_balloon("Title", "Body") is True
    finally:
        bridge.uninstall()
    assert active_bridge() is None
    assert bridge.show_balloon("Title", "Body") is False


@windows_only
def test_bridge_installs_again_after_uninstall() -> None:
    from nuiitivet.platform.tray_win32 import TrayWin32Bridge

    for _ in range(2):
        bridge = TrayWin32Bridge(TrayIcon())
        bridge.install()
        bridge.uninstall()


@windows_only
def test_bridge_builds_icon_from_png(tmp_path: Path) -> None:
    from nuiitivet.platform.tray_win32 import TrayWin32Bridge

    path = tmp_path / "icon.png"
    _write_png(path, 64, skia.Color(0, 128, 255, 255))
    bridge = TrayWin32Bridge(TrayIcon(icon=path))
    bridge.install()
    try:
        assert vars(bridge)["_owns_icon"] is True
    finally:
        bridge.uninstall()
