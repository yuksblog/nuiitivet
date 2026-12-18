"""A click on a text field's icon button runs it with the focus in the field's text."""

from __future__ import annotations

from typing import Any, Optional

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.material.buttons import Button, IconButton
from nuiitivet.material.date_picker import DockedDatePicker
from nuiitivet.material.text_fields import TextField
from nuiitivet.observable import State
from nuiitivet.widgeting.widget import Widget


def _focused_owner(app: Any) -> Optional[object]:
    node = app.window._focused_node
    return None if node is None else node.owner


async def _click_icon(app: Any, icon: Optional[Widget]) -> None:
    assert isinstance(icon, IconButton)
    rect = icon.global_visual_rect
    assert rect is not None
    x, y, w, h = rect
    app.click(x=x + w / 2, y=y + h / 2)
    await app.idle()


class _ClearField:
    """A field whose trailing icon clears it, between two buttons."""

    def __init__(self, nuiitivet_app: Any) -> None:
        self.text: State[str] = State("")
        self.taps = 0
        self.field = TextField(
            self.text,
            label="Search",
            trailing_icon="close",
            on_tap_trailing_icon=self._clear,
            width=280,
            key="field",
        )
        self.app = nuiitivet_app(
            Column(
                [
                    Button("before", on_click=lambda: None, key="before"),
                    self.field,
                    Button("after", on_click=lambda: None, key="after"),
                ],
                padding=10,
                gap=8,
            ),
            size=(480, 400),
        )

    def _clear(self) -> None:
        self.taps += 1
        self.text.value = ""


class _PasswordField:
    """A password field whose trailing eye shows and hides the text."""

    def __init__(self, nuiitivet_app: Any) -> None:
        self.text: State[str] = State("")
        self.eye: State[str] = State("visibility")
        self.field = TextField(
            self.text,
            label="Password",
            obscure_text=True,
            trailing_icon=self.eye,
            on_tap_trailing_icon=self._toggle,
            width=280,
            key="field",
        )
        self.app = nuiitivet_app(Column([self.field], padding=10), size=(480, 200))

    def _toggle(self) -> None:
        self.field.obscure_text = not self.field.obscure_text
        self.eye.value = "visibility" if self.field.obscure_text else "visibility_off"


async def test_a_click_on_the_clear_icon_leaves_the_field_focused_and_typing_goes_on(nuiitivet_app: Any) -> None:
    case = _ClearField(nuiitivet_app)
    case.app.type("hello", key="field")
    await case.app.idle()

    await _click_icon(case.app, case.field.trailing_icon)

    assert case.taps == 1
    assert case.text.value == ""
    assert _focused_owner(case.app) is case.field._editable
    case.app.type("x")
    await case.app.idle()
    assert case.text.value == "x"


async def test_a_click_on_the_password_eye_toggles_it_and_leaves_the_field_focused(nuiitivet_app: Any) -> None:
    case = _PasswordField(nuiitivet_app)
    case.app.type("pw", key="field")
    await case.app.idle()

    await _click_icon(case.app, case.field.trailing_icon)

    assert case.field.obscure_text is False
    assert case.eye.value == "visibility_off"
    assert _focused_owner(case.app) is case.field._editable
    case.app.type("d")
    await case.app.idle()
    assert case.text.value == "pwd"

    await _click_icon(case.app, case.field.trailing_icon)

    assert case.field.obscure_text is True
    assert _focused_owner(case.app) is case.field._editable


async def test_tab_after_a_click_on_the_icon_reaches_the_icon_after_the_text(nuiitivet_app: Any) -> None:
    case = _ClearField(nuiitivet_app)
    case.app.type("hello", key="field")
    await case.app.idle()
    await _click_icon(case.app, case.field.trailing_icon)

    case.app.key("tab")
    await case.app.idle()

    assert _focused_owner(case.app) is case.field.trailing_icon


async def test_a_click_on_the_icon_of_an_unfocused_field_focuses_its_text_without_a_ring(nuiitivet_app: Any) -> None:
    case = _ClearField(nuiitivet_app)
    case.text.value = "hello"
    case.app.click(key="before")
    await case.app.idle()
    before = _focused_owner(case.app)
    assert before is not None and getattr(before, "key", None) == "before"

    await _click_icon(case.app, case.field.trailing_icon)

    assert case.taps == 1
    assert case.text.value == ""
    assert _focused_owner(case.app) is case.field._editable
    assert not case.field.should_show_focus_ring
    case.app.type("x")
    await case.app.idle()
    assert case.text.value == "x"


async def test_a_click_on_the_icon_of_a_keyboard_focused_field_keeps_its_ring(nuiitivet_app: Any) -> None:
    case = _ClearField(nuiitivet_app)
    case.app.click(key="before")
    case.app.key("tab")
    await case.app.idle()
    assert _focused_owner(case.app) is case.field._editable
    assert case.field.should_show_focus_ring

    await _click_icon(case.app, case.field.trailing_icon)

    assert case.taps == 1
    assert _focused_owner(case.app) is case.field._editable
    assert case.field.should_show_focus_ring


@pytest.mark.parametrize("key", ["space", "enter"])
async def test_a_tab_focused_icon_shows_its_ring_and_runs_from_the_keyboard(nuiitivet_app: Any, key: str) -> None:
    case = _ClearField(nuiitivet_app)
    case.app.type("hello", key="field")
    case.app.key("tab")
    await case.app.idle()
    icon = case.field.trailing_icon
    assert isinstance(icon, IconButton)
    assert _focused_owner(case.app) is icon
    assert icon.should_show_focus_ring

    case.app.key(key)
    await case.app.idle()

    assert case.taps == 1
    assert case.text.value == ""


@pytest.mark.parametrize("focused_first", [True, False], ids=["focused", "unfocused"])
async def test_the_calendar_a_docked_date_picker_opened_from_its_icon_gives_the_focus_back_to_the_text(
    nuiitivet_app: Any, focused_first: bool
) -> None:
    picker = DockedDatePicker(value=State(""), key="picker")
    other = Button("other", on_click=lambda: None, key="other")
    app = nuiitivet_app(Column([other, picker], padding=10, gap=8), size=(480, 700))
    field = picker._text_field
    app.click(key="picker" if focused_first else "other")
    await app.idle()
    await _click_icon(app, field.trailing_icon)
    assert picker._is_open.value
    assert _focused_owner(app) is not field._editable

    app.click(label="Cancel")
    await app.idle()

    assert not picker._is_open.value
    assert _focused_owner(app) is field._editable
