"""``App.ui_scale``: where the UI scale comes from, and how a change reaches the windows."""

from __future__ import annotations

import gc

import pytest

import nuiitivet.material as nv
from nuiitivet.backends.pyglet.ime.macos import caret_in_window_units
from nuiitivet.runtime.app import App
from nuiitivet.runtime.ui_scale import resolve_ui_scale
from nuiitivet.runtime.window import Window
from nuiitivet.widgets.text import TextBase as Text


def _window() -> Window:
    return Window(content=lambda: Text("x"))


# --- resolve_ui_scale ---------------------------------------------------


def test_none_follows_the_os() -> None:
    assert resolve_ui_scale(None, 1.5) == 1.5


def test_the_app_value_wins_over_the_os() -> None:
    assert resolve_ui_scale(1.0, 1.5) == 1.0


@pytest.mark.parametrize("requested", [0.0, -2.0, float("inf")])
def test_an_invalid_app_value_falls_back_to_the_os(requested: float) -> None:
    assert resolve_ui_scale(requested, 1.5) == 1.5


# --- App.ui_scale -------------------------------------------------------


def test_the_public_app_carries_the_scale() -> None:
    app = nv.App(nv.Window(content=lambda: nv.Text("x")), ui_scale=1.25)
    assert app.ui_scale.value == 1.25


def test_no_scale_by_default() -> None:
    assert App(_window()).ui_scale.value is None


@pytest.mark.parametrize("value", [0, -1.0, float("nan")])
def test_the_constructor_refuses_a_scale_that_is_not_positive(value: float) -> None:
    with pytest.raises(ValueError):
        App(_window(), ui_scale=value)


@pytest.mark.parametrize("value", ["2", True])
def test_the_constructor_refuses_a_scale_that_is_not_a_number(value: object) -> None:
    with pytest.raises(TypeError):
        App(_window(), ui_scale=value)  # type: ignore[arg-type]


def test_a_write_reaches_every_open_window() -> None:
    main = _window()
    app = App(main)
    second = _window()
    second._attach_app(app)
    second.open()
    applied: list[Window] = []
    main._ui_scale_sink = lambda: applied.append(main)
    second._ui_scale_sink = lambda: applied.append(second)

    app.ui_scale.value = 1.0

    assert applied == [main, second]


# --- Window units -------------------------------------------------------


def test_window_units_divide_out_the_backing_scale() -> None:
    win = _window()
    win._scale, win._window_unit_ratio = 1.0, 2.0

    assert win._to_window_units(400) == 200


def test_the_macos_caret_is_in_points() -> None:
    win = _window()
    win._scale, win._window_unit_ratio = 1.0, 2.0
    win.ime.set_cursor_source(lambda: (100.0, 40.0, 2.0, 20.0))

    assert caret_in_window_units(win) == (50.0, 20.0, 1.0, 10.0)


def test_the_macos_ime_does_not_keep_a_closed_window_alive() -> None:
    from nuiitivet.backends.pyglet.ime import macos

    win: Window | None = _window()
    macos._register_view(12345, object(), win)
    assert macos._win_for_view(12345) is win

    win = None
    gc.collect()

    assert macos._win_for_view(12345) is None


def test_a_png_renders_at_a_scale_below_one() -> None:
    win = _window()
    App(win)
    win.width, win.height = 200, 100
    win._scale = 0.5

    png = win._render_to_png_bytes()

    width = int.from_bytes(png[16:20], "big")
    assert width == 100
