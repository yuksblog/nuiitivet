"""macOS: a quit, from Cmd+Q, the Dock or a logout, runs the quit handler in place of ending the process.

The module's logic runs on every platform under a faked ``sys.platform``;
what touches AppKit is replaced. The tests marked macOS-only drive AppKit.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import textwrap
from typing import Any, List

import pytest

_TERMINATE_CANCEL = 0
_TERMINATE_NOW = 1


@pytest.fixture
def quit_macos(monkeypatch: pytest.MonkeyPatch) -> Any:
    """A fresh copy of the module, loaded as on macOS, with its AppKit calls recorded."""
    name = "nuiitivet.backends.pyglet.quit_macos"
    with monkeypatch.context() as patch:
        patch.setattr(sys, "platform", "darwin")
        spec = importlib.util.find_spec(name)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    monkeypatch.setitem(sys.modules, name, module)
    calls: List[str] = []
    setattr(module, "calls", calls)
    monkeypatch.setattr(module, "_add_methods", lambda: True)
    monkeypatch.setattr(module, "_widen_event_mask", lambda: calls.append("widen"))
    monkeypatch.setattr(module, "_set_quit_event_handler", lambda: calls.append("set event handler"))

    def _suspend() -> int:
        calls.append("suspend")
        return 7

    monkeypatch.setattr(module, "_suspend_current_event", _suspend)
    monkeypatch.setattr(module, "_resume", lambda suspension: calls.append(f"resume {suspension}"))
    monkeypatch.setattr(module, "_terminate", lambda: calls.append("terminate"))
    return module


def test_without_a_handler_a_quit_ends_the_process_as_appkit_does(quit_macos: Any) -> None:
    assert quit_macos._should_terminate(None, None, None) == _TERMINATE_NOW
    quit_macos._handle_quit_event(None, None, None, None)

    assert quit_macos.calls == ["terminate"]


def test_terminate_runs_the_handler_and_is_cancelled(quit_macos: Any) -> None:
    quit_macos.set_quit_handler(lambda: quit_macos.calls.append("handler"))

    # Cancelled, not "later": terminate: would run a modal loop until a reply, and the app's loop could not end.
    assert quit_macos._should_terminate(None, None, None) == _TERMINATE_CANCEL
    assert quit_macos.calls == ["widen", "set event handler", "handler"]


def test_the_event_pump_is_widened_even_when_the_delegate_already_answers_a_quit(
    quit_macos: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The reopen event of a single-instance app needs the wide pump whatever becomes of the quit methods.
    monkeypatch.setattr(quit_macos, "_add_methods", lambda: False)

    quit_macos.set_quit_handler(lambda: quit_macos.calls.append("handler"))

    assert quit_macos.calls == ["widen"]
    assert quit_macos._should_terminate(None, None, None) == _TERMINATE_NOW


def test_the_quit_event_is_suspended_then_runs_the_handler(quit_macos: Any) -> None:
    quit_macos.set_quit_handler(lambda: quit_macos.calls.append("handler"))
    quit_macos.calls.clear()

    quit_macos._handle_quit_event(None, None, None, None)

    # Suspended, its sender (the Dock, a logout) waits for the app's exit work rather than being told "cancelled".
    assert quit_macos.calls == ["suspend", "handler"]


def test_the_suspended_quit_event_gets_its_reply_once_the_exit_work_is_done(quit_macos: Any) -> None:
    quit_macos.set_quit_handler(lambda: None)
    quit_macos._handle_quit_event(None, None, None, None)
    quit_macos.begin_exit()
    quit_macos.calls.clear()

    quit_macos.resume_quit_events()
    quit_macos.resume_quit_events()

    assert quit_macos.calls == ["resume 7"]


def test_a_handler_that_raises_is_logged_and_the_quit_still_does_not_end_the_process(
    quit_macos: Any, caplog: pytest.LogCaptureFixture
) -> None:
    def _raise() -> None:
        raise RuntimeError("boom")

    quit_macos.set_quit_handler(_raise)

    assert quit_macos._should_terminate(None, None, None) == _TERMINATE_CANCEL
    assert "The quit handler raised" in caplog.text
    assert "RuntimeError: boom" in caplog.text


def test_while_the_app_exits_terminate_ends_the_process(quit_macos: Any) -> None:
    quit_macos.set_quit_handler(lambda: quit_macos.calls.append("handler"))
    quit_macos.begin_exit()
    quit_macos.calls.clear()

    # A Ctrl+C or a SIGTERM stops an on_exit that hangs.
    assert quit_macos._should_terminate(None, None, None) == _TERMINATE_NOW
    assert quit_macos.calls == []


def test_a_quit_event_while_the_app_exits_waits_for_the_exit_reply(quit_macos: Any) -> None:
    quit_macos.set_quit_handler(lambda: quit_macos.calls.append("handler"))
    quit_macos._handle_quit_event(None, None, None, None)
    quit_macos.begin_exit()
    quit_macos.calls.clear()

    # A logout or a second Dock Quit while on_exit saves: held, not "terminate", which would end the save.
    quit_macos._handle_quit_event(None, None, None, None)
    assert quit_macos.calls == ["suspend"]

    quit_macos.resume_quit_events()
    assert quit_macos.calls == ["suspend", "resume 7", "resume 7"]


def test_after_the_exit_reply_a_quit_ends_the_process_as_appkit_does(quit_macos: Any) -> None:
    quit_macos.set_quit_handler(lambda: quit_macos.calls.append("handler"))
    quit_macos.begin_exit()
    quit_macos.resume_quit_events()
    quit_macos.calls.clear()

    assert quit_macos._should_terminate(None, None, None) == _TERMINATE_NOW
    quit_macos._handle_quit_event(None, None, None, None)
    assert quit_macos.calls == ["terminate"]


@pytest.mark.skipif(sys.platform != "darwin", reason="The Cocoa event mask is macOS-only")
def test_a_quit_handler_has_pyglet_ask_appkit_for_every_event(
    quit_macos: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Under cocoapy's 32-bit mask AppKit dispatches no Apple Event: neither the quit event nor the reopen event.
    from pyglet.libs.darwin import cocoapy

    monkeypatch.setattr(cocoapy, "NSAnyEventMask", 0xFFFFFFFF)
    spec = importlib.util.find_spec("nuiitivet.backends.pyglet.quit_macos")
    assert spec is not None and spec.loader is not None
    real = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(real)

    real._widen_event_mask()

    assert cocoapy.NSAnyEventMask == 2**64 - 1


# Sends the quit Apple Event to this very process, as the Dock's Quit does, and
# asks the delegate whether to terminate, as Cmd+Q's menu item does. The app is
# kept from activating, so that the test takes no focus.
_APPKIT_SCRIPT = """
import ctypes
import time
from ctypes import POINTER, Structure, byref, c_int16, c_int32, c_long, c_uint32, c_void_p

import pyglet.app
from pyglet.libs.darwin import cocoapy
from pyglet.libs.darwin.cocoapy import ObjCClass, send_message

pyglet.app.platform_event_loop  # sets pyglet's application delegate
nsapp = ObjCClass("NSApplication").sharedApplication()
nsapp.setActivationPolicy_(2)  # NSApplicationActivationPolicyProhibited
nsapp.finishLaunching()  # sets AppKit's own quit handler, which the one below replaces

from nuiitivet.backends.pyglet.quit_macos import set_quit_handler

calls = []
set_quit_handler(lambda: calls.append("quit"))

ae = ctypes.CDLL("/System/Library/Frameworks/CoreServices.framework/CoreServices")


class AEDesc(Structure):
    _fields_ = [("descriptorType", c_uint32), ("dataHandle", c_void_p)]


def fourcc(text):
    return int.from_bytes(text.encode(), "big")


ae.AECreateDesc.argtypes = [c_uint32, c_void_p, c_long, POINTER(AEDesc)]
ae.AECreateAppleEvent.argtypes = [c_uint32, c_uint32, POINTER(AEDesc), c_int16, c_int32, POINTER(AEDesc)]
ae.AESendMessage.argtypes = [POINTER(AEDesc), POINTER(AEDesc), c_int32, c_long]
target, event, reply = AEDesc(), AEDesc(), AEDesc()
psn = (c_uint32 * 2)(0, 2)  # kCurrentProcess
ae.AECreateDesc(fourcc("psn "), psn, 8, byref(target))
ae.AECreateAppleEvent(fourcc("aevt"), fourcc("quit"), byref(target), -1, 0, byref(event))
ae.AESendMessage(byref(event), byref(reply), 0x1 | 0x10, -1)  # kAENoReply | kAECanInteract

deadline = time.monotonic() + 5.0
while not calls and time.monotonic() < deadline:
    until = ObjCClass("NSDate").dateWithTimeIntervalSinceNow_(0.05)
    ns_event = nsapp.nextEventMatchingMask_untilDate_inMode_dequeue_(
        cocoapy.NSAnyEventMask, until, cocoapy.NSDefaultRunLoopMode, True
    )
    if ns_event is not None:
        nsapp.sendEvent_(ns_event)
print(calls)

answer = send_message(
    nsapp.delegate().ptr, "applicationShouldTerminate:", nsapp.ptr, restype=ctypes.c_ulong, argtypes=[ctypes.c_void_p]
)
print(answer, calls)
"""


@pytest.mark.skipif(sys.platform != "darwin", reason="AppKit is macOS-only")
def test_appkit_sends_the_quit_to_the_handler() -> None:
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(_APPKIT_SCRIPT)],
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.stdout.strip().splitlines() == ["['quit']", "0 ['quit', 'quit']"], result.stderr
