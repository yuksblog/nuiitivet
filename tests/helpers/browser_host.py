"""Pretend the app runs in a browser whose ``navigator`` names a host platform.

Pyodide reports ``sys.platform`` as ``emscripten`` and exposes the page's
globals as the ``js`` module; both are faked here, and the cached answer of
``is_macos`` is cleared so the fake ``navigator`` is read.
"""

from __future__ import annotations

import sys
import types
from typing import Optional

import pytest


def in_browser(monkeypatch: pytest.MonkeyPatch, platform: str, *, ua_platform: Optional[str] = None) -> None:
    """Run as Pyodide in a page whose ``navigator.platform`` is ``platform``.

    ``ua_platform`` sets ``navigator.userAgentData.platform``; without it the
    browser has no ``userAgentData``, as Firefox and Safari have none.
    """
    navigator = types.SimpleNamespace(platform=platform)
    if ua_platform is not None:
        navigator.userAgentData = types.SimpleNamespace(platform=ua_platform)
    monkeypatch.setitem(sys.modules, "js", types.SimpleNamespace(navigator=navigator))
    monkeypatch.setattr(sys, "platform", "emscripten")
    monkeypatch.setattr("nuiitivet.common.target._browser_on_macos", None)
