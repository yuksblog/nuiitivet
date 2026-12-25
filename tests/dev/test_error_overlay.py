"""The on-screen banner of a failed hot reload."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from nuiitivet.dev.error_overlay import clear_reload_error, show_reload_error
from nuiitivet.layout.container import Container


async def test_escape_closes_the_banner_and_the_next_good_reload_logs_nothing(
    nuiitivet_app: Any, caplog: pytest.LogCaptureFixture
) -> None:
    window = nuiitivet_app(Container(), size=(400, 300)).window
    show_reload_error(window, "SyntaxError: invalid syntax")
    assert len(window.overlay.open_entries) == 1

    assert await window.handle_back_event() is True
    assert window.overlay.open_entries == ()

    with caplog.at_level(logging.WARNING):
        clear_reload_error(window)
    assert caplog.records == []


def test_the_next_good_reload_closes_the_banner(nuiitivet_app: Any) -> None:
    window = nuiitivet_app(Container(), size=(400, 300)).window
    show_reload_error(window, "SyntaxError: invalid syntax")

    clear_reload_error(window)

    assert window.overlay.open_entries == ()


async def test_the_banner_says_the_window_keeps_the_previous_ui(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    show_reload_error(app.window, "SyntaxError: invalid syntax")
    await app.idle()

    assert app.query(label="⚠ Hot reload failed — keeping the previous UI") is not None


async def test_a_banner_after_the_new_tree_went_up_does_not_say_the_previous_ui_is_kept(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    show_reload_error(app.window, "RuntimeError: restore failed", kept_previous=False)
    await app.idle()

    assert app.query(label="⚠ Hot reload failed") is not None
    assert app.query(label="⚠ Hot reload failed — keeping the previous UI") is None
