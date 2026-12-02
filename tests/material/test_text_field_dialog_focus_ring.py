"""A TextField focused by a modal follows how the modal was opened.

A dialog focuses its first Tab stop with the input source that opened it. A click
gives the field focus with no ring, as MD3 asks; the keyboard gives it the ring.
"""

from __future__ import annotations

from nuiitivet.layout.column import Column
from nuiitivet.material.buttons import Button
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.text_fields import TextField
from nuiitivet.modifiers.background import background
from nuiitivet.observable.value import State
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import ComposableWidget, Widget


class _DialogScreen(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.name = State("")
        self.field: TextField | None = None

    def _open(self) -> None:
        overlay = MaterialOverlay.of(self)
        self.field = TextField(self.name, label="Name", key="name")
        overlay.dialog(
            Column(
                [self.field, Button("Close", on_click=lambda: overlay.close(None), key="close")],
                gap=16,
                padding=24,
            ).modifier(background("#FFFFFF"))
        )

    def build(self) -> Widget:
        return Column([Button("Open dialog", on_click=self._open, key="open")], padding=16)


async def _show_dialog(app: AppHarness, screen: _DialogScreen) -> TextField:
    await app.idle()
    # The window runs the modal focus trap when it paints, and the harness never paints.
    app.window._release_focus_if_blocked()
    field = screen.field
    assert field is not None
    assert field._editable.state.focused
    return field


async def test_a_dialog_opened_by_a_click_focuses_its_field_with_no_ring(nuiitivet_app) -> None:
    screen = _DialogScreen()
    app = nuiitivet_app(screen, size=(400, 300))

    app.click(key="open")
    field = await _show_dialog(app, screen)

    assert field.should_show_focus_ring is False


async def test_a_dialog_opened_from_the_keyboard_focuses_its_field_with_the_ring(nuiitivet_app) -> None:
    screen = _DialogScreen()
    app = nuiitivet_app(screen, size=(400, 300))

    app.key("tab")
    app.key("enter")
    field = await _show_dialog(app, screen)

    assert field.should_show_focus_ring is True


async def test_clicking_a_keyboard_focused_field_hides_the_ring(nuiitivet_app) -> None:
    screen = _DialogScreen()
    app = nuiitivet_app(screen, size=(400, 300))
    app.key("tab")
    app.key("enter")
    field = await _show_dialog(app, screen)

    app.click(key="name")

    assert field._editable.state.focused
    assert field.should_show_focus_ring is False


async def test_a_key_that_moves_focus_shows_the_ring_after_a_click(nuiitivet_app) -> None:
    screen = _DialogScreen()
    app = nuiitivet_app(screen, size=(400, 300))
    app.click(key="open")
    field = await _show_dialog(app, screen)

    app.key("tab", ["shift"])
    app.key("tab")

    assert field._editable.state.focused
    assert field.should_show_focus_ring is True
