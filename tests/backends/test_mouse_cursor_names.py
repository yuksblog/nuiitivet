"""Every cursor shape has a native cursor on each backend."""

import sys

import pyglet
import pytest

from nuiitivet.backends.pyglet.mouse_cursor_macos import macos_mouse_cursor, nscursor_call
from nuiitivet.backends.pyglet.runner import PYGLET_CURSOR_NAMES
from nuiitivet.backends.web.input import CSS_CURSOR_NAMES, cursor_css
from nuiitivet.input.cursor import MouseCursor

macos_only = pytest.mark.skipif(sys.platform != "darwin", reason="NSCursor is macOS-only")

_DIAGONALS = (MouseCursor.RESIZE_UP_LEFT_DOWN_RIGHT, MouseCursor.RESIZE_UP_RIGHT_DOWN_LEFT)


def test_every_shape_has_a_pyglet_system_cursor() -> None:
    window_cls = pyglet.window.Window
    system_cursors = {getattr(window_cls, name) for name in dir(window_cls) if name.startswith("CURSOR_")}
    for shape in MouseCursor:
        assert PYGLET_CURSOR_NAMES[shape] in system_cursors


def test_every_shape_has_a_css_cursor() -> None:
    for shape in MouseCursor:
        assert cursor_css(shape) == CSS_CURSOR_NAMES[shape]
        assert cursor_css(shape)


def test_no_two_shapes_share_a_backend_cursor() -> None:
    assert len(set(PYGLET_CURSOR_NAMES.values())) == len(MouseCursor)
    assert len(set(CSS_CURSOR_NAMES.values())) == len(MouseCursor)


def test_the_hand_and_the_i_beam_are_the_browser_names() -> None:
    assert cursor_css(MouseCursor.POINTER) == "pointer"
    assert cursor_css(MouseCursor.TEXT) == "text"
    assert cursor_css(MouseCursor.DEFAULT) == "default"


def test_the_move_and_diagonal_shapes_are_the_browser_names() -> None:
    assert cursor_css(MouseCursor.MOVE) == "move"
    assert cursor_css(MouseCursor.RESIZE_UP_LEFT_DOWN_RIGHT) == "nwse-resize"
    assert cursor_css(MouseCursor.RESIZE_UP_RIGHT_DOWN_LEFT) == "nesw-resize"


# --- macOS: the shapes pyglet shows as the arrow --------------------------------


def test_macos_answers_only_the_shapes_pyglet_lacks() -> None:
    answered = {shape for shape in MouseCursor if nscursor_call(shape, lambda selector: True) is not None}
    assert answered == {MouseCursor.MOVE, *_DIAGONALS}


def test_macos_move_is_the_open_hand() -> None:
    assert nscursor_call(MouseCursor.MOVE, lambda selector: True) == ("openHandCursor", ())


def test_macos_diagonals_differ_and_fall_back_where_the_method_is_missing() -> None:
    calls = [nscursor_call(shape, lambda selector: True) for shape in _DIAGONALS]
    assert None not in calls
    assert calls[0] != calls[1]

    def before_macos_15(selector: str) -> bool:
        return not selector.startswith("frameResizeCursor")

    assert [nscursor_call(shape, before_macos_15) for shape in _DIAGONALS] == [None, None]
    assert nscursor_call(MouseCursor.MOVE, before_macos_15) is not None


@macos_only
def test_macos_shows_no_shape_but_the_default_as_the_arrow() -> None:
    from pyglet.window.cocoa import CocoaMouseCursor, CocoaWindow

    for shape in MouseCursor:
        # A shape this module answers shows the arrow only where macOS lacks its method.
        if shape is MouseCursor.DEFAULT or nscursor_call(shape, lambda selector: True) is not None:
            continue
        # The class stands in for a window: the lookup reads only its CURSOR_* names.
        name = PYGLET_CURSOR_NAMES[shape]
        pyglet_cursor = CocoaWindow.get_system_mouse_cursor(CocoaWindow, name)  # type: ignore[arg-type]
        assert isinstance(pyglet_cursor, CocoaMouseCursor)
        assert pyglet_cursor.cursorName != "arrowCursor", shape


@macos_only
def test_macos_draws_each_added_shape_differently() -> None:
    import ctypes
    from typing import Any

    from pyglet.libs.darwin.cocoapy import ObjCClass

    def pixels(nscursor: Any) -> bytes:
        data = nscursor.image().TIFFRepresentation()
        return ctypes.string_at(data.bytes(), data.length())

    # AppKit answers nil for the arrow until the application object exists.
    ObjCClass("NSApplication").sharedApplication()
    arrow = pixels(ObjCClass("NSCursor").arrowCursor())
    move = macos_mouse_cursor(MouseCursor.MOVE)
    assert move is not None
    # The diagonals are absent before macOS 15, where they show the arrow.
    cursors = [move, *(cursor for cursor in map(macos_mouse_cursor, _DIAGONALS) if cursor is not None)]
    drawn = [pixels(cursor.nscursor()) for cursor in cursors]
    assert arrow not in drawn
    assert len(set(drawn)) == len(drawn)
