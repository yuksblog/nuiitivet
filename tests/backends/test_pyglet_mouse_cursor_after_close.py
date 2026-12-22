"""A cursor change after the OS window has closed reaches no pyglet window.

A button whose press calls ``app.exit()`` closes the window inside the press;
the release that follows still resets the cursor. pyglet's Cocoa window then
raised from ``set_mouse_cursor``, and the log showed "Mouse cursor sink raised".
"""

from __future__ import annotations

import pytest

from nuiitivet.input.cursor import MouseCursor
from nuiitivet.layout.container import Container
from nuiitivet.runtime.window import Window
from tests.helpers.fake_pyglet import Realize, fake_realize


@pytest.fixture
def realize(monkeypatch: pytest.MonkeyPatch) -> Realize:
    return fake_realize(monkeypatch)


def test_the_cursor_sink_leaves_a_closed_pyglet_window_alone(realize: Realize) -> None:
    win = Window(content=Container(), width=200, height=200)
    os_window = realize(win, "linux")
    sink = win._mouse_cursor_sink
    assert sink is not None

    sink(MouseCursor.POINTER)
    os_window.close()
    sink(MouseCursor.DEFAULT)

    assert len(os_window.cursors) == 1
