"""Tests for Overlay intent resolution and loading context manager."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import pytest

from nuiitivet.layout.container import Container
from nuiitivet.material.dialogs import BasicDialog
from nuiitivet.material.intents import BasicDialogIntent
from nuiitivet.material.loading_indicator import LoadingIndicator
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.transition_spec import MaterialTransitions
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.testing import AppHarness
from nuiitivet.transition.spec import EmptyTransitionSpec


@dataclass(frozen=True, slots=True)
class _ConfirmIntent:
    message: str


def test_overlay_dialog_intent_resolves_to_widget() -> None:
    overlay = MaterialOverlay(
        intents={
            _ConfirmIntent: lambda i: BasicDialog(title="Confirm", message=i.message),
        }
    )

    overlay.dialog(_ConfirmIntent("hi"), dismiss_on_outside_tap=False)

    assert overlay.has_entries() is True
    route = next(iter(overlay._entry_to_layer.values()))
    assert not isinstance(route.transition_spec, EmptyTransitionSpec)


def test_overlay_dialog_unknown_intent_raises() -> None:
    overlay = MaterialOverlay(intents={})

    with pytest.raises(RuntimeError, match=r"No overlay intent is registered: _ConfirmIntent"):
        overlay.dialog(_ConfirmIntent("x"), dismiss_on_outside_tap=False)


def test_an_unknown_intent_names_where_to_register_it() -> None:
    overlay = MaterialOverlay(intents={})

    with pytest.raises(RuntimeError) as raised:
        overlay.dialog(_ConfirmIntent("x"))

    message = str(raised.value)
    assert "nv.Overlay(intents={_ConfirmIntent: ...})" in message
    assert "pass the same overlay= to nuiitivet_app() or AppHarness()" in message


def test_a_harness_given_the_apps_overlay_resolves_its_intents() -> None:
    def build_overlay() -> MaterialOverlay:
        return MaterialOverlay(intents={_ConfirmIntent: lambda i: BasicDialog(title="Confirm", message=i.message)})

    with AppHarness(Container(width=10, height=10), size=(400, 300), overlay=build_overlay) as app:
        app.window.overlay.dialog(_ConfirmIntent("hi"))
        assert isinstance(app.top_overlay, BasicDialog)


def test_material_overlay_dialog_shows_widget_with_dialog_transition() -> None:
    overlay = MaterialOverlay(intents={})
    widget = BasicDialog(title="Widget dialog")

    overlay.dialog(widget, dismiss_on_outside_tap=False)

    route = next(iter(overlay._entry_to_layer.values()))
    assert route._content_widget is widget
    assert not isinstance(route.transition_spec, EmptyTransitionSpec)


def test_material_overlay_default_loading_has_no_transition() -> None:
    overlay = MaterialOverlay()

    overlay.loading()

    route = next(iter(overlay._entry_to_layer.values()))
    assert isinstance(route._content_widget, LoadingIndicator)
    assert isinstance(route.transition_spec, EmptyTransitionSpec)


def test_overlay_show_transition_does_not_carry_to_next_show() -> None:
    overlay = MaterialOverlay(intents={})

    overlay.show(BasicDialog(title="First"), transition=MaterialTransitions.dialog())
    overlay.show(BasicDialog(title="Second"))

    first, second = overlay._entry_to_layer.values()
    assert not isinstance(first.transition_spec, EmptyTransitionSpec)
    assert isinstance(second.transition_spec, EmptyTransitionSpec)


def test_overlay_loading_returns_handle() -> None:
    overlay = MaterialOverlay()

    handle = overlay.loading()
    assert overlay.has_entries() is True
    handle.close(None)
    assert overlay.has_entries() is False


def test_overlay_while_loading_context_closes_on_exit() -> None:
    overlay = MaterialOverlay()

    with overlay.while_loading():
        assert overlay.has_entries() is True

    assert overlay.has_entries() is False


def test_overlay_while_loading_async_context_closes_on_exception() -> None:
    overlay = MaterialOverlay()

    async def run() -> None:
        with pytest.raises(RuntimeError, match="boom"):
            async with overlay.while_loading():
                assert overlay.has_entries() is True
                raise RuntimeError("boom")

        assert overlay.has_entries() is False

    asyncio.run(run())


async def test_basic_dialog_intent_ok_closes_its_own_entry_under_a_snackbar() -> None:
    root = Container(width=Sizing.weight(100), height=Sizing.weight(100))
    with AppHarness(root, size=(800, 600)) as app:
        overlay = MaterialOverlay.of(root, root=True)
        dialog = overlay.dialog(BasicDialogIntent(title="Saved", message="All changes are saved."))
        snackbar = overlay.snackbar("Synced")
        await app.idle()

        app.click(label="OK")
        await app.idle()

        assert dialog.done()
        assert not snackbar.done()


async def test_a_second_ok_click_on_an_exiting_intent_dialog_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    root = Container(width=Sizing.weight(100), height=Sizing.weight(100))
    with AppHarness(root, size=(800, 600)) as app:
        overlay = MaterialOverlay.of(root, root=True)
        overlay.dialog(BasicDialogIntent(title="Saved"))
        await app.idle()
        ok = app.get(label="OK").widget

        app.click(label="OK")
        assert overlay._layer_stack.layers
        with caplog.at_level("WARNING"):
            overlay.close(None, target=ok)

        assert not [r for r in caplog.records if "no active overlay entry" in r.getMessage()]
