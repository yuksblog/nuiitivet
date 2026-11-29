"""The mouse cursor shapes a widget can ask the window to show."""

from __future__ import annotations

from enum import Enum


class MouseCursor(str, Enum):
    """A mouse cursor shape.

    Every member is a cursor the OS draws itself on macOS, Windows and X11,
    and one the browser draws for the canvas. Where an OS has no cursor of a
    member's shape, the member shows the OS cursor named below. A widget
    answers one from
    :attr:`~nuiitivet.widgeting.widget.Widget.mouse_cursor`, or has one
    attached with the ``cursor()`` modifier.

    Attributes:
        DEFAULT: The arrow.
        POINTER: The pointing hand, over something that can be clicked.
        TEXT: The I-beam, over text that can be edited or selected.
        NOT_ALLOWED: The barred circle, over a target that refuses the action.
        CROSSHAIR: The thin cross, over a canvas that places or picks a point.
        MOVE: The four-way arrow, over something that can be dragged in any
            direction. macOS shows the open hand.
        RESIZE_LEFT_RIGHT: The horizontal double arrow, over a vertical divider.
        RESIZE_UP_DOWN: The vertical double arrow, over a horizontal divider.
        RESIZE_UP_LEFT_DOWN_RIGHT: The diagonal double arrow, over an upper
            left or a lower right corner. X11 shows its upper left corner
            cursor. macOS before 15 shows the arrow.
        RESIZE_UP_RIGHT_DOWN_LEFT: The diagonal double arrow, over an upper
            right or a lower left corner. X11 shows its upper right corner
            cursor. macOS before 15 shows the arrow.
    """

    DEFAULT = "default"
    POINTER = "pointer"
    TEXT = "text"
    NOT_ALLOWED = "not_allowed"
    CROSSHAIR = "crosshair"
    MOVE = "move"
    RESIZE_LEFT_RIGHT = "resize_left_right"
    RESIZE_UP_DOWN = "resize_up_down"
    RESIZE_UP_LEFT_DOWN_RIGHT = "resize_up_left_down_right"
    RESIZE_UP_RIGHT_DOWN_LEFT = "resize_up_right_down_left"
