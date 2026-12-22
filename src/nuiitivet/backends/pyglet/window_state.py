"""Whether a pyglet window is maximized or minimized, read from the OS, and the way back to normal.

pyglet can maximize and minimize a window but cannot tell which state it is in,
and has no call that leaves the maximized state. ``Window.restore`` needs both:
the user can leave the maximized state through the OS (the title-bar button, a
double-click), and a size saved when the app maximized is stale after that.

macOS has no maximized state of its own: ``Window.maximize`` sets the frame to
the screen's visible frame, so a window with that frame counts as maximized.
"""

from __future__ import annotations

import ctypes
import logging
import sys
from typing import Any, Literal, Optional

from nuiitivet.common.logging_once import exception_once

from .window_placement import x11_long_property

logger = logging.getLogger(__name__)

OSWindowState = Literal["normal", "maximized", "minimized"]
"""The state the OS shows a window in."""

_SW_RESTORE = 9
_XA_ATOM = 4
# EWMH _NET_WM_STATE client message: action, two properties, source indication.
_NET_WM_STATE_REMOVE = 0
_NET_WM_SOURCE_APPLICATION = 1


def os_window_state(window: Any) -> Optional[OSWindowState]:
    """Return the state the OS shows ``window`` in, or ``None`` when the platform cannot tell.

    Args:
        window: The pyglet window.
    """
    try:
        if sys.platform == "win32":
            return win32_window_state(getattr(window, "_hwnd", None), ctypes.windll.user32)
        if sys.platform == "darwin":
            return cocoa_window_state(window._nswindow)
        if sys.platform.startswith("linux"):
            from pyglet.libs.x11 import xlib

            return x11_window_state(window, xlib)
    except Exception:
        exception_once(logger, "window_state_read_exc", "Could not read the window's maximized state")
    return None


def leave_os_window_state(window: Any, state: Optional[OSWindowState]) -> None:
    """Take ``window`` out of the maximized or minimized ``state`` where the OS has a call for it.

    On Windows the window returns to the size and place it had before; on
    Linux the window manager is asked to drop the maximized state. macOS has
    no call: the caller sets the frame.

    Args:
        window: The pyglet window.
        state: What :func:`os_window_state` returned for it.
    """
    if sys.platform == "win32":
        hwnd = getattr(window, "_hwnd", None)
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, _SW_RESTORE)
    elif sys.platform.startswith("linux") and state != "minimized":
        from pyglet.libs.x11 import xlib

        x11_remove_maximized(window, xlib)


def win32_window_state(hwnd: Any, user32: Any) -> Optional[OSWindowState]:
    """Return the state of the window ``hwnd``.

    Args:
        hwnd: The window handle, or ``None`` before the window exists.
        user32: The ``user32`` DLL.
    """
    if not hwnd:
        return None
    handle = ctypes.c_void_p(int(getattr(hwnd, "value", hwnd)))
    if user32.IsIconic(handle):
        return "minimized"
    if user32.IsZoomed(handle):
        return "maximized"
    return "normal"


def cocoa_window_state(nswindow: Any) -> Optional[OSWindowState]:
    """Return the state of ``nswindow``; maximized means its frame is its screen's visible frame.

    Args:
        nswindow: The ``NSWindow``.
    """
    if nswindow.isMiniaturized():
        return "minimized"
    screen = nswindow.screen()
    if screen is None:
        return None
    frame = nswindow.frame()
    visible = screen.visibleFrame()
    edges = (
        (frame.origin.x, visible.origin.x),
        (frame.origin.y, visible.origin.y),
        (frame.size.width, visible.size.width),
        (frame.size.height, visible.size.height),
    )
    return "maximized" if all(abs(a - b) < 1 for a, b in edges) else "normal"


def x11_window_state(window: Any, xlib: Any) -> OSWindowState:
    """Return the state of an X11 window from its EWMH ``_NET_WM_STATE``.

    Args:
        window: The pyglet window.
        xlib: pyglet's ``xlib`` module.
    """
    display = window._x_display
    present = set(x11_long_property(xlib, display, window._window, b"_NET_WM_STATE", _XA_ATOM))

    def _has(name: bytes) -> bool:
        return xlib.XInternAtom(display, name, False) in present

    if _has(b"_NET_WM_STATE_HIDDEN"):
        return "minimized"
    if _has(b"_NET_WM_STATE_MAXIMIZED_HORZ") and _has(b"_NET_WM_STATE_MAXIMIZED_VERT"):
        return "maximized"
    return "normal"


def x11_remove_maximized(window: Any, xlib: Any) -> None:
    """Ask the window manager to take a mapped X11 window out of its maximized state.

    Args:
        window: The pyglet window.
        xlib: pyglet's ``xlib`` module.
    """
    display = window._x_display
    event = xlib.XEvent()
    event.xclient.type = xlib.ClientMessage
    event.xclient.message_type = xlib.XInternAtom(display, b"_NET_WM_STATE", False)
    event.xclient.display = ctypes.cast(display, ctypes.POINTER(xlib.Display))
    event.xclient.window = window._window
    event.xclient.format = 32
    event.xclient.data.l[0] = _NET_WM_STATE_REMOVE
    event.xclient.data.l[1] = xlib.XInternAtom(display, b"_NET_WM_STATE_MAXIMIZED_HORZ", False)
    event.xclient.data.l[2] = xlib.XInternAtom(display, b"_NET_WM_STATE_MAXIMIZED_VERT", False)
    event.xclient.data.l[3] = _NET_WM_SOURCE_APPLICATION
    root = xlib.XRootWindow(display, window._x_screen_id)
    mask = xlib.SubstructureRedirectMask | xlib.SubstructureNotifyMask
    xlib.XSendEvent(display, root, False, mask, ctypes.byref(event))
    xlib.XFlush(display)


__all__ = [
    "OSWindowState",
    "cocoa_window_state",
    "leave_os_window_state",
    "os_window_state",
    "win32_window_state",
    "x11_remove_maximized",
    "x11_window_state",
]
