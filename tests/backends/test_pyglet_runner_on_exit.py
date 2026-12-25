"""``App(on_exit=...)`` runs once when the pyglet runner's loop ends, before the single-instance lock is released.

``run_app`` runs here with the real ``ResponsiveEventLoop``; only the display
is stood in for (``tests/helpers/headless_run.py``).
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Iterator, List

import pytest

from nuiitivet.backends.pyglet import runner
from nuiitivet.common.logging_once import _clear_log_once_keys_for_tests
from nuiitivet.layout.container import Container
from nuiitivet.runtime.app import App, ExitPolicy
from nuiitivet.runtime.window import Window
from tests.helpers.headless_run import stand_in_display

Action = Callable[[App], None]


class _Lock:
    """Stands in for the single-instance lock; records its release."""

    name = "demo"

    def __init__(self, calls: List[str]) -> None:
        self._calls = calls

    def start(self, _on_launch: Callable[[List[str], str], None]) -> None:
        return None

    def close(self) -> None:
        self._calls.append("lock released")


@pytest.fixture(autouse=True)
def _fresh_log_once() -> Iterator[None]:
    _clear_log_once_keys_for_tests()
    yield
    _clear_log_once_keys_for_tests()


@pytest.fixture
def actions(monkeypatch: pytest.MonkeyPatch) -> List[Action]:
    """What runs once the windows are realized, inside the loop, on its first tick."""
    pending: List[Action] = []

    def _realize(owner: Any, win: Window, loop: Any, _renderer: Any = "auto") -> None:
        if win is owner._main_window:
            for action in pending:
                loop.clock.schedule_once(lambda _dt, action=action: action(owner), 0.0)

    stand_in_display(monkeypatch, _realize)
    return pending


def _app(calls: List[str], *, exit_policy: ExitPolicy = ExitPolicy.LAST_WINDOW_CLOSED) -> App:
    app: App

    def on_exit() -> None:
        calls.append(f"on_exit, {len(app.windows)} window(s) open")

    app = App(Window(content=Container, width=120, height=80), exit_policy=exit_policy, on_exit=on_exit)
    app._single_instance = _Lock(calls)  # type: ignore[assignment]
    return app


def test_exit_runs_on_exit_once_after_the_windows_closed_and_before_the_lock_is_released(
    actions: List[Action],
) -> None:
    calls: List[str] = []
    app = _app(calls)
    Window(content=Container, width=100, height=60).open()
    actions.append(lambda app: app.exit(3))

    runner.run_app(app)

    assert calls == ["on_exit, 0 window(s) open", "lock released"]
    assert app.exit_code == 3


def test_closing_the_last_window_runs_on_exit_once(actions: List[Action]) -> None:
    calls: List[str] = []
    app = _app(calls)
    actions.append(lambda app: app._main_window.close())

    runner.run_app(app)

    assert calls == ["on_exit, 0 window(s) open", "lock released"]


def test_closing_a_window_that_leaves_another_open_does_not_run_it(actions: List[Action]) -> None:
    calls: List[str] = []
    app = _app(calls)
    second = Window(content=Container, width=100, height=60).open()

    def _close_second_then_check(app: App) -> None:
        second.close()
        calls.append("second closed")
        app.exit()

    actions.append(_close_second_then_check)

    runner.run_app(app)

    assert calls == ["second closed", "on_exit, 0 window(s) open", "lock released"]


def test_a_loop_that_raises_runs_on_exit_then_releases_the_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: List[str] = []

    def _realize(_owner: Any, _win: Window, _loop: Any, _renderer: Any = "auto") -> None:
        raise RuntimeError("no OS window")

    stand_in_display(monkeypatch, _realize)
    app = _app(calls)

    with pytest.raises(RuntimeError, match="no OS window"):
        runner.run_app(app)

    assert calls == ["on_exit, 1 window(s) open", "lock released"]


@pytest.mark.nuiitivet(callback_errors="off")
def test_an_on_exit_that_raises_is_logged_and_the_exit_goes_on(
    actions: List[Action], caplog: pytest.LogCaptureFixture
) -> None:
    calls: List[str] = []

    def on_exit() -> None:
        calls.append("on_exit")
        raise ValueError("settings file is read-only")

    app = App(Window(content=Container, width=120, height=80), on_exit=on_exit)
    app._single_instance = _Lock(calls)  # type: ignore[assignment]
    actions.append(lambda app: app.exit(2))

    with caplog.at_level(logging.ERROR, logger="nuiitivet.runtime.app"):
        runner.run_app(app)

    assert calls == ["on_exit", "lock released"]
    assert app.exit_code == 2
    assert "on_exit raised" in caplog.text
    assert "ValueError: settings file is read-only" in caplog.text


def test_an_on_exit_that_exits_the_process_still_releases_the_lock(actions: List[Action]) -> None:
    calls: List[str] = []

    def on_exit() -> None:
        raise SystemExit(4)

    app = App(Window(content=Container, width=120, height=80), on_exit=on_exit)
    app._single_instance = _Lock(calls)  # type: ignore[assignment]
    actions.append(lambda app: app.exit())

    with pytest.raises(SystemExit):
        runner.run_app(app)

    assert calls == ["lock released"]


def test_a_quit_request_ends_the_loop_through_exit_and_runs_on_exit(
    actions: List[Action], monkeypatch: pytest.MonkeyPatch
) -> None:
    # macOS: Cmd+Q, the Dock's Quit and a logout reach the handler the runner sets once the loop has started.
    calls: List[str] = []
    handlers: List[Callable[[], None]] = []

    def _set_quit_handler(handler: Callable[[], None]) -> None:
        handlers.append(handler)
        calls.append("quit handler set")

    monkeypatch.setattr(runner, "_set_quit_handler", _set_quit_handler)
    monkeypatch.setattr(runner, "_begin_quit_exit", lambda: calls.append("exit begun"))
    monkeypatch.setattr(runner, "_resume_quit_events", lambda: calls.append("quit events replied"))
    app = _app(calls, exit_policy=ExitPolicy.EXPLICIT)

    def _quit(_app: App) -> None:
        handlers[-1]()

    actions.append(_quit)

    runner.run_app(app)

    # Begun first: a Ctrl+C while on_exit runs ends the process. Replied last: a logout waits for on_exit.
    assert calls == [
        "quit handler set",
        "exit begun",
        "on_exit, 0 window(s) open",
        "lock released",
        "quit events replied",
    ]


def test_an_app_without_on_exit_exits_as_before(actions: List[Action]) -> None:
    app = App(Window(content=Container, width=120, height=80))
    actions.append(lambda app: app.exit())

    runner.run_app(app)

    assert app.windows == ()
