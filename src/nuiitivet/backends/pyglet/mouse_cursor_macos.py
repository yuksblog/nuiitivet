"""macOS: the cursor shapes pyglet shows as the arrow.

pyglet's Cocoa window maps its move cursor and its diagonal resize cursors to
``arrowCursor``. This module answers those shapes from ``NSCursor`` itself.

Only public ``NSCursor`` class methods are called. A private one can respond
to its selector and still abort the process when called, as ``_moveCursor``
does on macOS 26, and no check made from Python tells the two apart.
"""

from __future__ import annotations

import sys
from typing import Any, Callable, Optional

from nuiitivet.input.cursor import MouseCursor

# ``NSCursorFrameResizePosition``: top is 1, left 2, right 8.
_TOP_LEFT = 1 | 2
_TOP_RIGHT = 1 | 8
# ``NSCursorFrameResizeDirections``: inward and outward.
_BOTH_DIRECTIONS = 1 | 2

# The class method that draws each shape, and its arguments. AppKit has no
# four-way arrow; the open hand is its cursor for something that can be dragged.
_NSCURSOR_CALLS: dict[MouseCursor, tuple[str, tuple[int, ...]]] = {
    MouseCursor.MOVE: ("openHandCursor", ()),
    MouseCursor.RESIZE_UP_LEFT_DOWN_RIGHT: (
        "frameResizeCursorFromPosition:inDirections:",
        (_TOP_LEFT, _BOTH_DIRECTIONS),
    ),
    MouseCursor.RESIZE_UP_RIGHT_DOWN_LEFT: (
        "frameResizeCursorFromPosition:inDirections:",
        (_TOP_RIGHT, _BOTH_DIRECTIONS),
    ),
}


def nscursor_call(shape: MouseCursor, responds: Callable[[str], bool]) -> Optional[tuple[str, tuple[int, ...]]]:
    """The ``NSCursor`` class method that draws ``shape``, and its arguments.

    Args:
        shape: The cursor shape.
        responds: Whether ``NSCursor`` has the class method of a selector.

    Returns:
        ``None`` for a shape pyglet draws itself, and for one whose method
        this macOS lacks.
    """
    call = _NSCURSOR_CALLS.get(shape)
    if call is None or not responds(call[0]):
        return None
    return call


if sys.platform != "darwin":

    def macos_mouse_cursor(shape: MouseCursor) -> Optional[Any]:
        """The pyglet cursor that shows ``shape`` through ``NSCursor``; always ``None`` off macOS."""
        return None

else:
    from pyglet.libs.darwin import cocoapy
    from pyglet.libs.darwin.cocoapy import ObjCClass, get_selector
    from pyglet.window.cocoa import CocoaMouseCursor

    _NSCursor = ObjCClass("NSCursor")

    def _responds(selector: str) -> bool:
        objc = cocoapy.objc
        # A class method is an instance method of the metaclass.
        return bool(objc.class_respondsToSelector(objc.object_getClass(_NSCursor.ptr), get_selector(selector)))

    class _NSCursorCall(CocoaMouseCursor):
        """A pyglet cursor set by one ``NSCursor`` class method call."""

        def __init__(self, selector: str, args: tuple[int, ...]) -> None:
            super().__init__(selector)
            self._args = args

        def nscursor(self) -> Any:
            return getattr(_NSCursor, self.cursorName.replace(":", "_"))(*self._args)

        def set(self) -> None:
            self.nscursor().set()

    def macos_mouse_cursor(shape: MouseCursor) -> Optional[Any]:
        """The pyglet cursor that shows ``shape`` through ``NSCursor``.

        Args:
            shape: The cursor shape.

        Returns:
            ``None`` where pyglet's own system cursor is the one to show.
        """
        call = nscursor_call(shape, _responds)
        if call is None:
            return None
        return _NSCursorCall(*call)


__all__ = ["macos_mouse_cursor", "nscursor_call"]
