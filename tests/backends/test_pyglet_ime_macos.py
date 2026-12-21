"""macOS IME hook: the methods it adds to pyglet's text view, and the view surviving AppKit's queries.

On Apple silicon, AppKit's caret query returns its rect in registers. A
ctypes callback cannot fill them: one that writes through a hidden result
pointer overwrote the text view, and the next key crashed the process.
"""

from __future__ import annotations

import ctypes
import platform
import subprocess
import sys
import textwrap
from types import SimpleNamespace
from typing import Any

import pytest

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
