"""macOS IME hook: the methods it adds to pyglet's text view, and the view surviving AppKit's queries.

On Apple silicon, AppKit's caret query returns its rect in registers. A
ctypes callback cannot fill them: one that writes through a hidden result
pointer overwrote the text view, and the next key crashed the process.

The conversion tests send a real text view what was recorded from the Japanese
input method, and read the field after it.
"""

from __future__ import annotations

import ctypes
import platform
import subprocess
import sys
import textwrap
from types import SimpleNamespace
from typing import Any, Callable

import pytest
from pyglet.window import key as pyglet_key

from nuiitivet.backends.pyglet import runner
from nuiitivet.layout.column import Column
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.widgets.interaction import FocusNode
from nuiitivet.widgets.text_editing import TextRange
from tests.helpers.fake_pyglet import fake_realize

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS IME hook")


def _added_selectors(monkeypatch: pytest.MonkeyPatch, machine: str) -> list[int]:
    """Install the hook as on ``machine``; the selectors it adds to the text view class."""
    from pyglet.libs.darwin import cocoapy

    from nuiitivet.backends.pyglet.ime import macos as ime_macos

    added: list[int] = []

    def class_add_method(cls: Any, sel: Any, imp: Any, types: bytes) -> bool:
        added.append(int(ctypes.cast(sel, ctypes.c_void_p).value or 0))
        return True

    monkeypatch.setattr(ime_macos.platform, "machine", lambda: machine)
    monkeypatch.setattr(ime_macos, "_patch_installed", False)
    monkeypatch.setattr(cocoapy.objc, "class_addMethod", class_add_method)
    monkeypatch.setattr(ime_macos, "_find_text_view", lambda window: None)

    ime_macos.install_patch(SimpleNamespace(register_event_type=lambda name: None), SimpleNamespace())
    return added


def _selector(name: bytes) -> int:
    from pyglet.libs.darwin.cocoapy import get_selector

    return int(ctypes.cast(get_selector(name), ctypes.c_void_p).value or 0)


def test_apple_silicon_keeps_appkits_caret_rect(monkeypatch: pytest.MonkeyPatch) -> None:
    added = _added_selectors(monkeypatch, "arm64")

    assert added == [_selector(b"setMarkedText:selectedRange:replacementRange:")]


def test_an_intel_mac_reports_the_caret_rect_for_the_candidate_window(monkeypatch: pytest.MonkeyPatch) -> None:
    added = _added_selectors(monkeypatch, "x86_64")

    assert added == [
        _selector(b"setMarkedText:selectedRange:replacementRange:"),
        _selector(b"firstRectForCharacterRange:actualRange:"),
    ]


# The view sits in no window: a window needs a display, and macOS reports none
# while the screen is locked or asleep.
_QUERY_SCRIPT = textwrap.dedent(
    """
    import ctypes
    from types import SimpleNamespace

    import pyglet

    pyglet.options["shadow_window"] = False  # Importing pyglet.window would open one.

    from pyglet.libs.darwin import cocoapy
    from pyglet.window.cocoa.pyglet_textview import PygletTextView

    from nuiitivet.backends.pyglet.ime import macos as ime_macos

    class Win:
        pass

    window = SimpleNamespace(register_event_type=lambda name: None)
    win = Win()
    view = PygletTextView.alloc().initWithCocoaWindow_(window)
    ime_macos._find_text_view = lambda _window: view
    ime_macos.install_patch(window, win)

    # The query AppKit sends for the candidate window, with this platform's calling convention.
    query = ctypes.cast(
        cocoapy.objc.objc_msgSend,
        ctypes.CFUNCTYPE(ime_macos.NSRect, ctypes.c_void_p, ctypes.c_void_p, ime_macos.NSRange, ctypes.c_void_p),
    )
    query(view.ptr, cocoapy.get_selector("firstRectForCharacterRange:actualRange:"), ime_macos.NSRange(0, 0), None)

    print("alive", bool(view.isKindOfClass_(cocoapy.ObjCClass("PygletTextView"))), flush=True)
    """
)


@pytest.mark.skipif(platform.machine() != "arm64", reason="the query is sent with Apple silicon's calling convention")
def test_the_text_view_survives_appkits_caret_query() -> None:
    result = subprocess.run(
        [sys.executable, "-X", "faulthandler", "-c", _QUERY_SCRIPT],
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
    assert "alive True" in result.stdout
    assert "Failed to install IME patch" not in result.stderr


# --- conversions, as the Japanese input method sends them -----------------------


class _Conversion:
    """Two fields in a window whose events come from a real text view, through the hook."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from pyglet.libs.darwin.cocoapy import ObjCClass

        from nuiitivet.backends.pyglet.ime import macos as ime_macos

        self.changes: list[str] = []
        self.submits: list[str] = []
        self.field = EditableText("abc", on_change=self.changes.append, on_submit=self.submits.append)
        self.other = EditableText("")
        self.win = Window(content=Column([self.field, self.other]), width=300, height=200)
        App(self.win)
        self.win.app._build_windows()
        self.win.root.mount(self.win)

        self._time = 0.0
        self._hook: Any = ime_macos
        self.handlers = fake_realize(monkeypatch)(self.win, "darwin").handlers
        monkeypatch.setattr(runner, "_appkit_event_time", lambda: self._time)

        self._os_window = SimpleNamespace(
            register_event_type=lambda name: None, dispatch_event=lambda name, *args: self.handlers[name](*args)
        )
        self.view: Any = ObjCClass("PygletTextView").alloc().initWithCocoaWindow_(self._os_window)
        monkeypatch.setattr(ime_macos, "_find_text_view", lambda window: self.view)
        monkeypatch.setattr(runner, "_discard_ime_conversation", ime_macos.discard_conversation)
        ime_macos.install_patch(self._os_window, self.win)
        self.focus(self.field)

    def focus(self, field: EditableText) -> None:
        node = field.get_node(FocusNode)
        assert isinstance(node, FocusNode)
        node.request_focus()

    def select(self, start: int, end: int) -> None:
        self.field._update_value(self.field._state_internal.value.copy_with(selection=TextRange(start, end)))

    def mark(self, text: str, start: int, length: int) -> None:
        from pyglet.libs.darwin.cocoapy import CFSTR, send_message

        ns_range = self._hook.NSRange
        no_result: Any = None
        send_message(
            self.view,
            "setMarkedText:selectedRange:replacementRange:",
            CFSTR(text),
            ns_range(start, length),
            ns_range(2**63 - 1, 0),
            restype=no_result,
            argtypes=[ctypes.c_void_p, ns_range, ns_range],
        )

    def insert(self, text: str) -> None:
        from pyglet.libs.darwin.cocoapy import CFSTR

        self.view.insertText_(CFSTR(text))

    def key(self, symbol: int, *before: Callable[[], None]) -> None:
        """Press and release a key: ``before`` is what the input method does with it first, in its event."""
        self._time += 1.0
        for act in before:
            act()
        self.handlers["on_key_press"](symbol, 0)
        self._time += 1.0
        self.handlers["on_key_release"](symbol, 0)

    def compose(self, text: str) -> None:
        self.key(pyglet_key.K, lambda: self.mark(text, len(text), 0))

    def convert(self) -> None:
        """かんじ, then Space."""
        self.compose("かんじ")
        self.key(pyglet_key.SPACE, lambda: self.mark("感じ", 0, 2))

    def cancel(self) -> None:
        self.key(pyglet_key.ESCAPE, lambda: self.mark(" ", 0, 1))

    def confirm(self, text: str) -> None:
        self.key(pyglet_key.RETURN, lambda: self.insert(text))

    def backspace(self) -> None:
        """One the input method lets through."""
        self.key(pyglet_key.BACKSPACE, lambda: self.view.deleteBackward_(None))

    def state(self) -> tuple[str, TextRange, bool]:
        value = self.field._state_internal.value
        return value.text, value.selection, value.is_composing


@pytest.fixture
def conversion(monkeypatch: pytest.MonkeyPatch) -> _Conversion:
    made = _Conversion(monkeypatch)
    made.select(1, 1)
    return made


def test_a_cancelled_conversion_leaves_the_text_and_the_caret(conversion: _Conversion) -> None:
    """The input method puts a marked half-width space in its place."""
    conversion.convert()
    conversion.key(pyglet_key.ESCAPE, lambda: conversion.mark("かんじ", 3, 0))
    conversion.cancel()
    assert conversion.state() == ("abc", TextRange(1, 1), False)
    assert conversion.changes == []

    conversion.backspace()
    assert conversion.state() == ("bc", TextRange(0, 0), False)


def test_a_confirmed_conversion_is_announced_once_and_does_not_submit(conversion: _Conversion) -> None:
    conversion.convert()
    conversion.confirm("感じ")
    assert conversion.state() == ("a感じbc", TextRange(3, 3), False)
    assert conversion.changes == ["a感じbc"]
    assert conversion.submits == []

    conversion.backspace()
    assert conversion.state() == ("a感bc", TextRange(2, 2), False)

    conversion.key(pyglet_key.RETURN, lambda: conversion.insert("\r"))
    assert conversion.submits == ["a感bc"]


@pytest.mark.parametrize("leave", ["window", "field"])
def test_leaving_an_open_conversion_keeps_its_text_once(conversion: _Conversion, leave: str) -> None:
    conversion.compose("か")
    if leave == "window":
        conversion.win._os_active = True
        conversion.handlers["on_deactivate"]()
    else:
        conversion.focus(conversion.other)

    assert conversion.state() == ("aかbc", TextRange(2, 2), False)
    assert conversion.changes == ["aかbc"]
    assert conversion.other.value == ""


def test_a_half_width_space_chosen_as_a_candidate_is_inserted(conversion: _Conversion) -> None:
    conversion.compose("すぺーす")
    conversion.key(pyglet_key.SPACE, lambda: conversion.mark(" ", 0, 1))
    conversion.confirm(" ")

    assert conversion.state() == ("a bc", TextRange(2, 2), False)
    assert conversion.submits == []


def test_text_typed_with_no_conversion_reaches_the_field(conversion: _Conversion) -> None:
    conversion.key(pyglet_key.X, lambda: conversion.insert("x"))
    conversion.key(pyglet_key.SPACE, lambda: conversion.insert(" "))
    conversion.key(pyglet_key.SPACE, lambda: conversion.insert("\u3000"))

    assert conversion.state() == ("ax \u3000bc", TextRange(4, 4), False)


def test_two_windows_compose_apart(conversion: _Conversion, monkeypatch: pytest.MonkeyPatch) -> None:
    second = _Conversion(monkeypatch)
    conversion.compose("か")
    second.compose("き")
    second.cancel()

    assert conversion.state()[0] == "aかbc"
    assert second.state()[0] == "abc"
