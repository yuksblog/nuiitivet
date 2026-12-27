"""What the popup guide says of a popup that follows its field's focus."""

from __future__ import annotations

from typing import Callable

import pytest

import nuiitivet.material as nv
from nuiitivet.testing import AppHarness


def _rules() -> nv.Widget:
    return nv.Card(
        nv.Column([nv.Text("At least 8 characters"), nv.Text("At least one number")], gap=4),
        padding=12,
    )


def _screen(
    is_open: nv.State[bool], content: nv.Widget, *, passthrough: bool, on_next: Callable[[], None] = lambda: None
) -> nv.Widget:
    def follow_focus(focused: bool, source: nv.FocusSource) -> None:
        is_open.value = focused

    field = nv.TextField(label="Password", obscure_text=True, on_focus_change=follow_focus, key="password").modifier(
        nv.popup(content, is_open=is_open, passthrough=passthrough, offset=(0.0, 4.0))
    )
    return nv.Column([field, nv.Button("Next", on_click=on_next, key="next")], gap=200, padding=20)


@pytest.mark.parametrize("leave_with", ["escape", "tab"])
async def test_popup_stays_open_while_the_field_has_the_focus(leave_with: str) -> None:
    is_open = nv.State(False)
    with AppHarness(_screen(is_open, _rules(), passthrough=True), size=(400, 400)) as app:
        app.click(key="password")
        await app.idle()
        app.type("secret")
        await app.idle()
        assert is_open.value and app.open_overlays

        app.key(leave_with)
        await app.idle()
        assert not is_open.value and not app.open_overlays


async def test_click_on_another_button_runs_it_and_closes_the_popup() -> None:
    is_open = nv.State(False)
    clicks: list[str] = []
    screen = _screen(is_open, _rules(), passthrough=True, on_next=lambda: clicks.append("next"))
    with AppHarness(screen, size=(400, 400)) as app:
        app.click(key="password")
        await app.idle()
        app.click(key="next")
        await app.idle()
        assert clicks == ["next"]
        assert not is_open.value and not app.open_overlays


async def test_popup_that_takes_the_focus_does_not_stay_open() -> None:
    is_open = nv.State(False)
    with AppHarness(_screen(is_open, _rules(), passthrough=False), size=(400, 400)) as app:
        app.click(key="password")
        await app.idle()
        assert not is_open.value and not app.open_overlays


async def test_click_on_a_list_item_in_the_popup_closes_it_before_the_item_runs() -> None:
    is_open = nv.State(False)
    picked: list[str] = []
    items = nv.ListGroup([nv.ListItem("Kyoto", on_click=lambda: picked.append("Kyoto"), key="kyoto")])
    with AppHarness(_screen(is_open, items, passthrough=True), size=(400, 400)) as app:
        app.click(key="password")
        await app.idle()
        assert app.open_overlays
        app.click(key="kyoto")
        await app.idle()
        assert picked == []
        assert not is_open.value and not app.open_overlays
