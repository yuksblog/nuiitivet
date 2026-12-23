"""Tests for the Window operation methods and App theme methods."""

import threading
from typing import Callable
from unittest.mock import MagicMock, patch

import pytest
from nuiitivet.runtime.app import App
from nuiitivet.runtime.threading import is_ui_thread
from nuiitivet.runtime.window import Window
from nuiitivet.testing.clock import HarnessClock
from nuiitivet.theme.plain_theme import PlainTheme
from nuiitivet.theme.theme import Theme
from nuiitivet.widgeting.widget import Widget


class MockWidget(Widget):
    def build(self):
        return self


@pytest.fixture
def app():
    root = MockWidget()
    app = App(Window(content=root))
    # Mock the backend window on the main window
    window = app._main_window
    window._window = MagicMock()
    window._window.screen = MagicMock()
    window._window.screen.width = 1920
    window._window.screen.height = 1080
    window._window.width = 800
    window._window.height = 600
    window._window.fullscreen = False
    return app


@patch("sys.platform", "linux")
def test_center_window(app):
    app._main_window.center()
    # (1920 - 800) // 2 = 560
    # (1080 - 600) // 2 = 240
    app._main_window._window.set_location.assert_called_once_with(560, 240)


@patch("sys.platform", "linux")
def test_maximize_window(app):
    app._main_window.maximize()
    app._main_window._window.maximize.assert_called_once()


@patch("sys.platform", "linux")
def test_minimize_window(app):
    app._main_window.minimize()
    app._main_window._window.minimize.assert_called_once()


@patch("sys.platform", "linux")
def test_restore_window(app):
    app._main_window._window.fullscreen = True
    app._main_window.restore()
    app._main_window._window.set_fullscreen.assert_called_once_with(False)


@patch("sys.platform", "linux")
def test_toggle_fullscreen(app):
    app._main_window._window.fullscreen = False
    app._main_window.full_screen()
    app._main_window._window.set_fullscreen.assert_called_once_with(True)


@patch("sys.platform", "linux")
def test_move_window(app):
    app._main_window.move_to(100, 200)
    app._main_window._window.set_location.assert_called_once_with(100, 200)


@patch("sys.platform", "linux")
def test_resize_window(app):
    app._main_window.resize(1024, 768)
    app._main_window._window.set_size.assert_called_once_with(1024, 768)


@patch("sys.platform", "linux")
def test_close_window(app):
    os_window = app._main_window._window
    app._main_window.close()
    os_window.close.assert_called_once()
    assert app.windows == ()


def test_set_theme_with_instance(app):
    theme = PlainTheme.dark()
    app.set_theme(theme)
    assert app._theme_manager.current is theme


def test_set_theme_by_registered_name(app):
    theme = PlainTheme.dark()
    app.register_themes({"midnight": theme})
    app.set_theme("midnight")
    assert app._theme_manager.current is theme


def test_set_theme_falls_back_to_builtins(app):
    app.set_theme("dark")
    assert app._theme_manager.current.mode == "dark"
    app.set_theme("light")
    assert app._theme_manager.current.mode == "light"


def _on_worker(fn: Callable[[], None]) -> None:
    worker = threading.Thread(target=fn)
    worker.start()
    worker.join()


def test_set_theme_from_a_worker_rebuilds_on_the_ui_thread(app: App, nuiitivet_clock: HarnessClock) -> None:
    theme = PlainTheme.dark()
    rebuilds_on_ui: list[bool] = []
    rebuild = app._on_theme_changed

    def spy(changed: Theme) -> None:
        rebuilds_on_ui.append(is_ui_thread())
        rebuild(changed)

    app._theme_manager.on_change = spy

    _on_worker(lambda: app.set_theme(theme))
    assert (rebuilds_on_ui, app._theme_manager.current is theme) == ([], False)
    nuiitivet_clock.pump()

    assert rebuilds_on_ui == [True]
    assert app._theme_manager.current is theme


def test_set_theme_from_a_worker_switches_in_call_order(app: App, nuiitivet_clock: HarnessClock) -> None:
    def switch_twice() -> None:
        app.set_theme("dark")
        app.set_theme("light")

    _on_worker(switch_twice)
    nuiitivet_clock.pump()

    assert app._theme_manager.current.mode == "light"
    assert app._theme_manager.generation == 2
