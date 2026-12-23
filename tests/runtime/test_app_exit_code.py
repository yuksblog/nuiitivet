"""``App.exit(exit_code)`` becomes the process exit status once ``App.run()`` ends."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from nuiitivet.layout.container import Container
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window


def _loop_that_exits(*codes: int) -> Any:
    """A stand-in for the pyglet loop: the app calls ``exit`` with each code, then the loop ends."""

    def run_app(app: App, **_kwargs: Any) -> None:
        for code in codes:
            app.exit(code)

    return run_app


def test_run_raises_system_exit_with_the_code_passed_to_exit() -> None:
    app = App(Window(content=Container()))
    with patch("nuiitivet.backends.pyglet.runner.run_app", _loop_that_exits(2)):
        with pytest.raises(SystemExit) as raised:
            app.run()
    assert raised.value.code == 2


def test_run_returns_after_exit_with_zero() -> None:
    app = App(Window(content=Container()))
    with patch("nuiitivet.backends.pyglet.runner.run_app", _loop_that_exits(0)):
        assert app.run() is None


def test_run_returns_when_the_last_window_closes() -> None:
    app = App(Window(content=Container()))

    def run_app(app: App, **_kwargs: Any) -> None:
        app._main_window.close()

    with patch("nuiitivet.backends.pyglet.runner.run_app", run_app):
        assert app.run() is None


def test_the_first_exit_code_wins() -> None:
    app = App(Window(content=Container()))
    with patch("nuiitivet.backends.pyglet.runner.run_app", _loop_that_exits(3, 0)):
        with pytest.raises(SystemExit) as raised:
            app.run()
    assert raised.value.code == 3
    assert app.exit_code == 3
