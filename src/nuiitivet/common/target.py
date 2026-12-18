"""Which runtime the app is on: the desktop or a browser, and which OS hosts it."""

from __future__ import annotations

import sys
from typing import Any, Optional

# The browser's answer, read once: the host OS does not change while the page runs.
_browser_on_macos: Optional[bool] = None

# ``navigator`` platform names whose keyboards put the accelerator on Cmd.
_APPLE_PLATFORMS = ("mac", "iphone", "ipad", "ipod")


def is_web() -> bool:
    """Whether the app runs in a browser, on Pyodide.

    The runtime decides, not the app code: the same ``app.py`` picks the
    browser backend there and the desktop backend everywhere else.
    """
    return sys.platform == "emscripten"


def is_macos() -> bool:
    """Whether the app runs on macOS, on the desktop or in a browser on an Apple device.

    In a browser the platform its ``navigator`` reports decides, so a page
    opened on a Mac answers ``True`` although Python sees ``emscripten``.
    """
    if not is_web():
        return sys.platform == "darwin"
    global _browser_on_macos
    if _browser_on_macos is None:
        _browser_on_macos = _browser_platform().lower().startswith(_APPLE_PLATFORMS)
    return _browser_on_macos


def _browser_platform() -> str:
    """The host platform the browser reports, ``""`` when it reports none."""
    try:
        import js

        navigator: Any = js.navigator
        data = getattr(navigator, "userAgentData", None)
        name = getattr(data, "platform", None) if data is not None else None
        return str(name or getattr(navigator, "platform", None) or "")
    except Exception:
        return ""


__all__ = ["is_macos", "is_web"]
