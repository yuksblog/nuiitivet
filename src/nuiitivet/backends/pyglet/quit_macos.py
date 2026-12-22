"""macOS: Cmd+Q, the Dock's Quit and a logout end the app through ``App.exit()``.

AppKit's own reaction to a quit ends the process inside ``NSApp terminate:``,
so neither ``App(on_exit=...)`` nor the code after ``run()`` would run. A quit
arrives in two ways, and this module answers both on pyglet's application
delegate, adding its methods to the delegate's class once per process through
pyglet's bundled cocoapy:

- ``NSApp terminate:``: pyglet's own Quit menu item, which Cmd+Q chooses
  while no window has a menu bar, and pyglet's SIGINT and SIGTERM handlers.
  ``applicationShouldTerminate:`` calls the quit handler and answers
  ``NSTerminateCancel``; the loop then ends as on ``App.exit()``. Nothing
  waits for that answer. ``NSTerminateLater`` would hang the app:
  ``terminate:`` then runs a modal loop until
  ``replyToApplicationShouldTerminate:``, and the app's loop, below it on the
  stack, cannot end.
- The quit Apple Event: the Dock's Quit, a logout, a restart or a shutdown.
  AppKit's handler for it calls ``terminate:`` and replies "cancelled" to a
  cancel, which cancels a logout. The handler set here suspends the event
  instead, so its sender waits, and calls the quit handler. The runner sends
  the reply with ``resume_quit_events`` once the app's ``on_exit`` has run.
  AppKit sets its own handler as the app finishes launching, which replaces
  one set earlier.

Once the runner calls ``begin_exit``, the app is exiting: ``terminate:`` ends
the process, so a Ctrl+C or a SIGTERM still stops an ``on_exit`` that hangs,
while a quit Apple Event, a logout's or a second Dock Quit, is suspended
without calling anything and gets its reply with the first one's.

AppKit dispatches Apple Events, the reopen event of ``single_instance_cocoa``
among them, only to an event pump that asks for every event:
``NSUIntegerMax``. cocoapy's ``NSAnyEventMask``, which pyglet's pump asks
with, is ``0xFFFFFFFF``, so setting a handler widens it.

Before the handler is set and after ``resume_quit_events``, both answer as
AppKit does on its own: the process ends.
"""

from __future__ import annotations

import logging
import sys
from typing import Any, Callable, Optional

if sys.platform != "darwin":  # pragma: no cover - guards Darwin-only ObjC use
    raise ImportError("quit_macos is only available on macOS")

logger = logging.getLogger(__name__)

_SHOULD_TERMINATE = "applicationShouldTerminate:"
_HANDLE_QUIT = "nuiitivetHandleQuitEvent:withReplyEvent:"

# NSApplicationTerminateReply.
_NS_TERMINATE_CANCEL = 0
_NS_TERMINATE_NOW = 1

# kCoreEventClass and kAEQuitApplication.
_CORE_EVENT_CLASS = int.from_bytes(b"aevt", "big")
_QUIT_APPLICATION = int.from_bytes(b"quit", "big")

#: NSEventMaskAny on 64-bit AppKit: NSUIntegerMax.
_NS_EVENT_MASK_ANY = 0xFFFFFFFFFFFFFFFF

_handler: Optional[Callable[[], None]] = None
# Between begin_exit and resume_quit_events: a quit event is held for the exit's reply.
_exiting = False
# The suspension IDs of the quit events whose reply waits for the app's exit.
_suspended: list[int] = []
# Must stay referenced for the process lifetime: the ctypes trampolines behind the added IMPs.
_IMPS: list[Any] = []


def set_quit_handler(handler: Callable[[], None]) -> None:
    """Run ``handler`` on each quit request, in place of ending the process.

    Call on the UI thread once the app has finished launching: AppKit's own
    quit Apple Event handler, set then, would replace this one.
    """
    global _handler, _exiting
    # Whatever happens to the quit methods: the reopen event needs the wide pump too.
    _widen_event_mask()
    if not _add_methods():
        return
    _set_quit_event_handler()
    _handler = handler
    _exiting = False


def begin_exit() -> None:
    """Call as the loop ends: ``terminate:`` then ends the process; a quit event waits for ``resume_quit_events``."""
    global _handler, _exiting
    _handler = None
    _exiting = True


def _should_terminate(self: Any, cmd: Any, sender: Any) -> int:
    handler = _handler
    if handler is None:
        return _NS_TERMINATE_NOW
    _call(handler)
    return _NS_TERMINATE_CANCEL


def _handle_quit_event(self: Any, cmd: Any, event: Any, reply: Any) -> None:
    if _exiting:
        # A logout during on_exit waits for it, as the first quit does.
        _hold_reply()
        return
    handler = _handler
    if handler is None:
        # What AppKit's own handler does.
        _terminate()
        return
    _hold_reply()
    _call(handler)


def _hold_reply() -> None:
    try:
        suspension = _suspend_current_event()
    except Exception:
        logger.exception("Suspending the quit event raised; its sender gets its reply now")
    else:
        if suspension is not None:
            _suspended.append(suspension)


def resume_quit_events() -> None:
    """Send the reply of each quit event suspended so far; call once the app's exit work is done."""
    global _exiting
    _exiting = False
    pending = list(_suspended)
    _suspended.clear()
    for suspension in pending:
        try:
            _resume(suspension)
        except Exception:
            logger.exception("Replying to a quit event raised")


def _call(handler: Callable[[], None]) -> None:
    try:
        handler()
    except Exception:
        logger.exception("The quit handler raised")


def _widen_event_mask() -> None:
    """Have pyglet's event pump ask AppKit for every event, so that Apple Events are dispatched."""
    from pyglet.libs.darwin import cocoapy

    cocoapy.NSAnyEventMask = _NS_EVENT_MASK_ANY


def _suspend_current_event() -> Optional[int]:
    """Hold the quit event's reply, so that a logout waits for the app; return the suspension ID."""
    from ctypes import c_size_t

    from pyglet.libs.darwin.cocoapy import ObjCClass, send_message

    manager = ObjCClass("NSAppleEventManager").sharedAppleEventManager()
    # An opaque pointer, read as an integer.
    suspension = send_message(manager.ptr, "suspendCurrentAppleEvent", restype=c_size_t, argtypes=[])
    return int(suspension) if suspension else None


def _resume(suspension: int) -> None:
    from ctypes import c_void_p

    from pyglet.libs.darwin.cocoapy import ObjCClass, send_message

    manager = ObjCClass("NSAppleEventManager").sharedAppleEventManager()
    send_message(manager.ptr, "resumeWithSuspensionID:", c_void_p(suspension), argtypes=[c_void_p])


def _terminate() -> None:
    from pyglet.libs.darwin.cocoapy import ObjCClass

    ObjCClass("NSApplication").sharedApplication().terminate_(None)


def _set_quit_event_handler() -> None:
    from pyglet.libs.darwin.cocoapy import ObjCClass, get_selector

    delegate = ObjCClass("NSApplication").sharedApplication().delegate()
    ObjCClass("NSAppleEventManager").sharedAppleEventManager().setEventHandler_andSelector_forEventClass_andEventID_(
        delegate, get_selector(_HANDLE_QUIT), _CORE_EVENT_CLASS, _QUIT_APPLICATION
    )


def _add_methods() -> bool:
    """Add both methods to the application delegate's class; False when there is no delegate."""
    if _IMPS:
        return True
    from ctypes import c_void_p

    from pyglet.libs.darwin.cocoapy import ObjCClass
    from pyglet.libs.darwin.cocoapy.runtime import add_method, get_selector, objc

    delegate = ObjCClass("NSApplication").sharedApplication().delegate()
    if delegate is None:
        logger.warning("No application delegate; a quit ends the process at once")
        return False
    if delegate.respondsToSelector_(get_selector(_SHOULD_TERMINATE)):
        logger.warning("The application delegate already answers a quit; it is left as it is")
        return False
    cls = c_void_p(objc.object_getClass(delegate.ptr))
    _IMPS.append(add_method(cls, _SHOULD_TERMINATE, _should_terminate, b"Q@:@"))
    _IMPS.append(add_method(cls, _HANDLE_QUIT, _handle_quit_event, b"v@:@@"))
    return True
