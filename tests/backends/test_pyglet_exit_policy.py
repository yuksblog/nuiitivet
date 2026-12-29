"""The exit policy decides whether the pyglet loop ends when a window closes, not pyglet's own close handler.

``run_app`` runs here with the real ``ResponsiveEventLoop``, and each window
closes through pyglet's ``BaseWindow.close``, which sends ``on_window_close``
to the loop. Only the display is stood in for.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import Any, Callable, Iterator, List

import pyglet
import pytest

from nuiitivet.backends.pyglet import runner
from nuiitivet.backends.pyglet.event_loop import ResponsiveEventLoop
from nuiitivet.layout.container import Container
from nuiitivet.observable.value import State
from nuiitivet.runtime.app import App, ExitPolicy
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.view_model import ViewModel
from tests.helpers.fake_pyglet import FakePygletWindow, fake_realize
from tests.helpers.headless_run import stand_in_display

Step = Callable[[], None]

# Past the tick that schedules it, so a step runs on the next turn of the loop.
NEXT_TURN = 1e-6


class _OSWindow:
    """An OS window with no display, closed by pyglet's own ``BaseWindow.close``."""

    has_exit = False

    def __init__(self) -> None:
        self._context: Any = SimpleNamespace(destroy=lambda: None)
        self.frames = 0
        pyglet.app.windows.append(self)  # type: ignore[attr-defined]

    def switch_to(self) -> None:
        return None

    def dispatch_pending_events(self) -> None:
        return None

    def dispatch_events(self) -> None:
        return None

    def dispatch_event(self, *_args: Any) -> None:
        return None

    def flip(self) -> None:
        self.frames += 1

    def close(self) -> None:
        window: Any = self
        pyglet.window.BaseWindow.close(window)


@pytest.fixture
def steps(monkeypatch: pytest.MonkeyPatch) -> Iterator[List[Step]]:
    """What runs inside the loop once the main window is realized, one step per turn, with a draw in between."""
    pending: List[Step] = []

    def _run_next(_dt: float, loop: Any) -> None:
        pending.pop(0)()
        if pending:
            loop.clock.schedule_once(_run_next, NEXT_TURN, loop)

    def _realize(owner: Any, win: Window, loop: Any, _renderer: Any = "auto") -> None:
        setattr(win, "_window", _OSWindow())
        setattr(win, "_event_loop", loop)
        win.invalidate()
        if win is owner._main_window:
            loop.clock.schedule_once(_run_next, NEXT_TURN, loop)

    stand_in_display(monkeypatch, _realize)
    yield pending
    # Every loop shares pyglet's default clock: a step the exit left waiting would run in the next test.
    pyglet.clock.unschedule(_run_next)


@pytest.mark.parametrize("sync", ["0", "1"])
def test_an_explicit_app_runs_on_with_no_window_until_exit(
    steps: List[Step], monkeypatch: pytest.MonkeyPatch, sync: str
) -> None:
    monkeypatch.setenv("NUIITIVET_PYGLET_SYNC", sync)
    main = Window(content=Container, width=120, height=80)
    app = App(main, exit_policy=ExitPolicy.EXPLICIT)
    seen: List[str] = []
    reopened: List[Window] = []

    def _note(what: str) -> None:
        seen.append(f"{what}: {len(app.windows)} open, {len(pyglet.app.windows)} on screen")

    def _reopen() -> None:
        _note("before reopening")
        reopened.append(Window(content=Container, width=100, height=60).open())

    def _close_reopened() -> None:
        os_window: Any = reopened[0]._window
        _note("drawn" if os_window.frames else "blank")
        reopened[0].close()

    def _exit() -> None:
        _note("before exit")
        app.exit(3)

    steps.extend([main.close, _reopen, _close_reopened, _exit, lambda: _note("after exit")])

    runner.run_app(app)

    assert seen == [
        "before reopening: 0 open, 0 on screen",
        "drawn: 1 open, 1 on screen",
        "before exit: 0 open, 0 on screen",
    ]
    assert app.exit_code == 3


def test_the_default_policy_exits_at_the_last_window_only(steps: List[Step]) -> None:
    main = Window(content=Container, width=120, height=80)
    app = App(main)
    second = Window(content=Container, width=100, height=60).open()
    seen: List[str] = []

    def _close_second() -> None:
        seen.append("main closed, still running")
        second.close()

    steps.extend([main.close, _close_second, lambda: seen.append("still running with no window")])

    runner.run_app(app)

    assert seen == ["main closed, still running"]


def test_closing_the_main_window_exits_under_its_policy(steps: List[Step]) -> None:
    main = Window(content=Container, width=120, height=80)
    app = App(main, exit_policy=ExitPolicy.MAIN_WINDOW_CLOSED)
    second = Window(content=Container, width=100, height=60).open()
    seen: List[str] = []
    steps.extend([main.close, lambda: seen.append("still running")])

    runner.run_app(app)

    assert seen == []
    assert not second.is_open.value


def test_win32_releases_skia_before_pyglet_drops_the_gl_context(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    previous = SimpleNamespace(set_current=lambda: calls.append("restore"))
    gl = SimpleNamespace(current_context=previous)

    class _Window(FakePygletWindow):
        def switch_to(self) -> None:
            gl.current_context = self._context
            calls.append("switch")

        def close(self) -> None:
            calls.append("close")
            super().close()

    win = Window(content=Container())
    app = App(win)
    app._build_windows()
    fake_realize(monkeypatch)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(pyglet.window, "Window", _Window)
    monkeypatch.setattr(pyglet, "gl", gl)
    monkeypatch.setitem(sys.modules, "OpenGL", SimpleNamespace(GL=gl))
    context = SimpleNamespace(releaseResourcesAndAbandonContext=lambda: calls.append("release"))
    skia = SimpleNamespace(GrDirectContext=SimpleNamespace(MakeGL=lambda: context))
    monkeypatch.setattr(runner, "get_skia", lambda **_: skia)
    runner._realize_window(app, win, event_loop=None, renderer="gpu")

    win.hide()
    assert calls == []
    win.close()
    assert calls == ["switch", "release", "restore", "close"]


def test_win32_releases_a_window_after_its_opening_view_model_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Model(ViewModel):
        def __init__(self) -> None:
            Window(content=Container).open()

    class _Owner(Container):
        def __init__(self) -> None:
            super().__init__()
            self.model = _Model()

    app = App(Window(content=Container))
    app._build_windows()
    realize = fake_realize(monkeypatch)
    detached: list[Window] = []

    def _realize(win: Window) -> None:
        realize(win, "win32")

    def _install(window: FakePygletWindow, win: Window) -> SimpleNamespace:
        return SimpleNamespace(detach=lambda: detached.append(win))

    app._realize_window_hook = _realize
    monkeypatch.setattr(runner, "_install_accessibility", _install)

    host = Window(content=_Owner).open()
    host.close()
    _, second = app.windows
    second.hide()
    assert detached == [host]
    second.close()
    assert detached == [host, second]


def test_a_window_opened_while_the_loop_is_idle_asks_for_its_first_frame(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_realize(monkeypatch)
    monkeypatch.setattr(sys, "platform", "linux")
    loop = ResponsiveEventLoop(lambda _dt: None)
    loop._draw_pending = False

    runner._realize_window(
        SimpleNamespace(_ui_scale=State(None)), Window(content=Container()), event_loop=loop, renderer="cpu"
    )

    assert loop._draw_pending
