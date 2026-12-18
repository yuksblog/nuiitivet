"""Which OS hosts the app: the desktop's own, or the one a browser reports."""

from __future__ import annotations

import sys

import pytest

from nuiitivet.common.target import is_macos, is_web
from tests.helpers.browser_host import in_browser


@pytest.mark.parametrize("platform, expected", [("darwin", True), ("win32", False), ("linux", False)])
def test_the_desktop_answers_from_sys_platform(monkeypatch: pytest.MonkeyPatch, platform: str, expected: bool) -> None:
    monkeypatch.setattr(sys, "platform", platform)

    assert is_web() is False
    assert is_macos() is expected


@pytest.mark.parametrize(
    "platform, expected",
    [("MacIntel", True), ("iPad", True), ("iPhone", True), ("Win32", False), ("Linux x86_64", False), ("", False)],
)
def test_a_browser_answers_from_navigator_platform(
    monkeypatch: pytest.MonkeyPatch, platform: str, expected: bool
) -> None:
    in_browser(monkeypatch, platform)

    assert is_web() is True
    assert is_macos() is expected


def test_user_agent_data_wins_over_navigator_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    in_browser(monkeypatch, "Linux x86_64", ua_platform="macOS")

    assert is_macos() is True


def test_a_browser_without_navigator_is_not_macos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "js", None)
    monkeypatch.setattr(sys, "platform", "emscripten")
    monkeypatch.setattr("nuiitivet.common.target._browser_on_macos", None)

    assert is_macos() is False
