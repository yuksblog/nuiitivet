"""The macOS reopen event: opening a running ``.app`` again, or clicking its Dock icon.

macOS starts no second process for a packaged ``.app`` opened again: it sends
the running one ``applicationShouldHandleReopen:hasVisibleWindows:``. pyglet's
application delegate does not answer it, so this module adds the method to
the delegate's class, once per process, through pyglet's bundled cocoapy.
While no handler is set, the method lets AppKit do what it does without one.

AppKit dispatches Apple Events, the reopen event among them, only to an
event pump that asks for every event: ``NSUIntegerMax``. cocoapy's
``NSAnyEventMask``, which pyglet's pump asks with, is ``0xFFFFFFFF``, so
the first handler also widens it. From then on the quit event (the Dock's
Quit, logout) reaches ``NSApp terminate:`` too, as pyglet's own Quit menu
item does.
"""

from __future__ import annotations

import logging
import sys
from typing import Any, Callable, Optional

if sys.platform != "darwin":  # pragma: no cover - guards Darwin-only ObjC use
    raise ImportError("single_instance_cocoa is only available on macOS")

logger = logging.getLogger(__name__)

_SELECTOR = "applicationShouldHandleReopen:hasVisibleWindows:"

#: NSEventMaskAny on 64-bit AppKit: NSUIntegerMax.
_NS_EVENT_MASK_ANY = 0xFFFFFFFFFFFFFFFF

_handler: Optional[Callable[[], None]] = None
# Must stay referenced for the process lifetime: the ctypes trampoline behind the added IMP.
_IMP: Any = None


def set_reopen_handler(handler: Optional[Callable[[], None]]) -> None:
    """Run ``handler`` on each reopen event, in place of AppKit's own reaction; ``None`` restores it.

    Call on the UI thread, once the application delegate is set. The
    process has one handler: only ``SingleInstance`` sets it.
    """
    global _handler
    if handler is not None:
        if not _add_method():
            return
        _widen_event_mask()
    _handler = handler


def _should_handle_reopen(self: Any, cmd: Any, sender: Any, has_visible_windows: bool) -> bool:
    handler = _handler
    if handler is None:
        return True
    try:
        handler()
    except Exception:
        logger.exception("The reopen handler raised")
    return False


def _widen_event_mask() -> None:
    """Have pyglet's event pump ask AppKit for every event, so that Apple Events are dispatched."""
    from pyglet.libs.darwin import cocoapy

    cocoapy.NSAnyEventMask = _NS_EVENT_MASK_ANY


def _add_method() -> bool:
    """Add the reopen method to the application delegate's class; False when there is no delegate."""
    global _IMP
    if _IMP is not None:
        return True
    from ctypes import c_void_p

    from pyglet.libs.darwin.cocoapy import ObjCClass
    from pyglet.libs.darwin.cocoapy.runtime import add_method, get_selector, objc

    delegate = ObjCClass("NSApplication").sharedApplication().delegate()
    if delegate is None:
        logger.warning("No application delegate; a reopen event keeps AppKit's own reaction")
        return False
    if delegate.respondsToSelector_(get_selector(_SELECTOR)):
        logger.warning("The application delegate already answers the reopen event; it is left as it is")
        return False
    cls = c_void_p(objc.object_getClass(delegate.ptr))
    _IMP = add_method(cls, _SELECTOR, _should_handle_reopen, b"B@:@B")
    return True
