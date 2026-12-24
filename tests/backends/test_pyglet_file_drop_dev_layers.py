"""The pyglet runner offers a file drop to the dev input layers before the window gets it; the wheel passes."""

from __future__ import annotations

import pytest

from nuiitivet.dev.comment_mode import CommentMode
from nuiitivet.dev.comments import Comments
from nuiitivet.dev.layout_edit_mode import LayoutEditMode
from nuiitivet.dev.source_edit import EditLog
from nuiitivet.input.codes import MOD_CTRL, MOD_SHIFT
from nuiitivet.layout.column import Column
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from tests.helpers.fake_pyglet import FakePygletWindow, Realize, fake_realize

_CHORD = MOD_CTRL | MOD_SHIFT


@pytest.fixture
def realize(monkeypatch: pytest.MonkeyPatch) -> Realize:
    return fake_realize(monkeypatch)


def _window(realize: Realize, monkeypatch: pytest.MonkeyPatch) -> tuple[Window, FakePygletWindow, list[list[str]]]:
    win = App(Window(content=Column([])))._main_window
    win._comment_mode = CommentMode(Comments())
    win._layout_edit_mode = LayoutEditMode(EditLog())
    os_window = realize(win, "win32")
    drops: list[list[str]] = []
    monkeypatch.setattr(win, "_dispatch_file_drop", lambda x, y, paths: drops.append(list(paths)))
    return win, os_window, drops


def test_a_drop_with_no_mode_latched_reaches_the_window(realize: Realize, monkeypatch: pytest.MonkeyPatch) -> None:
    _win, os_window, drops = _window(realize, monkeypatch)

    os_window.handlers["on_file_drop"](10, 10, ["/tmp/a.txt"])

    assert drops == [["/tmp/a.txt"]]


@pytest.mark.parametrize(("layer", "key"), [("_comment_mode", "c"), ("_layout_edit_mode", "e")])
def test_a_drop_while_a_mode_is_latched_never_reaches_the_window(
    realize: Realize, monkeypatch: pytest.MonkeyPatch, layer: str, key: str
) -> None:
    win, os_window, drops = _window(realize, monkeypatch)
    mode = getattr(win, layer)
    mode.on_key_press(win, key, _CHORD)
    assert mode.active

    os_window.handlers["on_file_drop"](10, 10, ["/tmp/a.txt"])

    assert drops == []


def test_a_drop_after_leaving_the_mode_reaches_the_window(realize: Realize, monkeypatch: pytest.MonkeyPatch) -> None:
    win, os_window, drops = _window(realize, monkeypatch)
    mode = win._comment_mode
    assert mode is not None
    mode.on_key_press(win, "c", _CHORD)
    mode.on_key_press(win, "escape", 0)

    os_window.handlers["on_file_drop"](10, 10, ["/tmp/a.txt"])

    assert drops == [["/tmp/a.txt"]]


@pytest.mark.parametrize(("layer", "key"), [("_comment_mode", "c"), ("_layout_edit_mode", "e")])
def test_the_wheel_still_scrolls_the_window_while_a_mode_is_latched(
    realize: Realize, monkeypatch: pytest.MonkeyPatch, layer: str, key: str
) -> None:
    win, os_window, _drops = _window(realize, monkeypatch)
    scrolls: list[float] = []
    monkeypatch.setattr(win, "_dispatch_mouse_scroll", lambda x, y, dx, dy: scrolls.append(dy))
    getattr(win, layer).on_key_press(win, key, _CHORD)

    os_window.handlers["on_mouse_scroll"](10, 10, 0, -1)

    assert len(scrolls) == 1
