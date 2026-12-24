"""macOS: a file drop is answered as accepted, so Finder does not slide it back.

The AppKit tests are skipped everywhere but darwin (CI is Linux) and run in the
local suite.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from nuiitivet.backends.pyglet import file_drop_macos

macos_only = pytest.mark.skipif(sys.platform != "darwin", reason="AppKit drags are macOS-only")


class _Window:
    def __init__(self) -> None:
        self.events: list[tuple[Any, ...]] = []

    def dispatch_event(self, *event: Any) -> None:
        self.events.append(event)


def test_a_drop_with_paths_is_dispatched_and_accepted() -> None:
    window = _Window()

    assert file_drop_macos.deliver(window, 10.0, 20.0, ["/tmp/a.txt"]) is True
    assert window.events == [("on_file_drop", 10.0, 20.0, ["/tmp/a.txt"])]


def test_a_drop_with_no_file_raises_nothing_and_is_refused() -> None:
    window = _Window()

    assert file_drop_macos.deliver(window, 10.0, 20.0, []) is False
    assert window.events == []


@macos_only
def test_the_view_class_answers_with_the_patch() -> None:
    if sys.platform != "darwin":  # mypy on Linux does not see the darwin-only names
        return
    import pyglet.window  # noqa: F401  (registers PygletView)
    from pyglet.libs.darwin import cocoapy
    from pyglet.libs.darwin.cocoapy import ObjCClass, get_selector

    file_drop_macos.install_patch()

    implementation = cocoapy.objc.class_getMethodImplementation(
        ObjCClass("PygletView"), get_selector("performDragOperation:")
    )
    assert implementation == file_drop_macos._imp_ptr.value


@macos_only
def test_the_paths_are_read_from_the_pasteboard(tmp_path: Path) -> None:
    if sys.platform != "darwin":  # mypy on Linux does not see the darwin-only names
        return
    from pyglet.libs.darwin import cocoapy
    from pyglet.libs.darwin.cocoapy import ObjCClass

    dropped = tmp_path / "dropped.txt"
    dropped.write_text("x", encoding="utf-8")
    pasteboard = ObjCClass("NSPasteboard").pasteboardWithUniqueName()
    try:
        assert file_drop_macos._file_paths(pasteboard) == []

        url = ObjCClass("NSURL").fileURLWithPath_(cocoapy.CFSTR(str(dropped)))
        pasteboard.clearContents()
        pasteboard.writeObjects_(ObjCClass("NSArray").arrayWithObject_(url))

        assert [Path(path).resolve() for path in file_drop_macos._file_paths(pasteboard)] == [dropped.resolve()]
    finally:
        pasteboard.releaseGlobally()


@macos_only
@pytest.mark.parametrize("with_file", [True, False], ids=["a file", "no file"])
def test_appkit_reads_the_answer_of_a_real_view(monkeypatch: pytest.MonkeyPatch, with_file: bool) -> None:
    if sys.platform != "darwin":  # mypy on Linux does not see the darwin-only names
        return
    import pyglet.window  # noqa: F401  (registers PygletView)
    from pyglet.libs.darwin import NSMakeRect, cocoapy
    from pyglet.libs.darwin.cocoapy import ObjCClass, send_message

    file_drop_macos.install_patch()
    window = _Window()
    view = ObjCClass("PygletView").alloc().initWithFrame_cocoaWindow_(NSMakeRect(0, 0, 10, 10), window)
    pasteboard = ObjCClass("NSPasteboard").pasteboardWithUniqueName()
    pasteboard.clearContents()
    if with_file:
        url = ObjCClass("NSURL").fileURLWithPath_(cocoapy.CFSTR(__file__))
        pasteboard.writeObjects_(ObjCClass("NSArray").arrayWithObject_(url))
    # Any object stands in for the NSDraggingInfo AppKit would send; its two reads are faked.
    sender = ObjCClass("NSObject").alloc().init()
    real = file_drop_macos.ObjCInstance
    location = SimpleNamespace(x=5.0, y=6.0)
    info = SimpleNamespace(draggingPasteboard=lambda: pasteboard, draggingLocation=lambda: location)
    monkeypatch.setattr(file_drop_macos, "ObjCInstance", lambda ptr: info if ptr == sender.ptr.value else real(ptr))
    try:
        answer = send_message(
            view, "performDragOperation:", sender, restype=cocoapy.c_bool, argtypes=[cocoapy.c_void_p]
        )
    finally:
        pasteboard.releaseGlobally()

    assert answer is with_file
    assert [event[:3] for event in window.events] == ([("on_file_drop", 5.0, 6.0)] if with_file else [])
