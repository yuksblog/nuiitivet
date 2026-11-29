"""``TextField.deferred``: the field edits a draft and hands it over once the user is done."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from nuiitivet.input.codes import MOD_SHIFT, TEXT_MOTION_BACKSPACE
from nuiitivet.layout.column import Column
from nuiitivet.material.text_fields import TextField
from nuiitivet.observable.value import State
from nuiitivet.widgets.interaction import FocusSource
from nuiitivet.widgets.text_editing import TextEditingValue, TextRange


class _Device:
    """Owns the value; rounds what it is given to a multiple of 10 and rejects non-numbers."""

    def __init__(self, value: int = 100) -> None:
        self.value = State(value)
        self.applied: list[str] = []

    def apply(self, text: str) -> None:
        self.applied.append(text)
        try:
            self.value.value = round(int(text) / 10) * 10
        except ValueError:
            pass


def _field(device: _Device, **kwargs: Any) -> TextField:
    field = TextField.deferred(device.value.map(str), on_commit=device.apply, **kwargs)
    field.mount(MagicMock())
    return field


def _focus(field: TextField, focused: bool = True) -> None:
    field._editable._handle_focus_change(focused, FocusSource.KEYBOARD)
    field._editable.state.focused = focused


def _type(field: TextField, text: str) -> None:
    editable = field._editable
    end = len(editable.value)
    editable._state_internal.value = editable._state_internal.value.copy_with(selection=TextRange(end, end))
    for ch in text:
        editable._handle_text(ch)


# --- the draft ---------------------------------------------------------------


def test_typing_edits_a_draft_and_never_writes_the_value() -> None:
    device = _Device()
    source: State[str] = State("100")
    field = TextField.deferred(source, on_commit=device.apply)
    field.mount(MagicMock())
    _focus(field)

    _type(field, "5")

    assert field.value == "1005"
    assert source.value == "100"
    assert device.applied == []


def test_enter_commits_and_then_shows_what_the_owner_applied() -> None:
    device = _Device()
    field = _field(device)
    _focus(field)
    _type(field, "5")

    assert field._editable._handle_key("enter", 0) is True

    assert device.applied == ["1005"]
    assert field.value == "1000"


def test_a_rejected_draft_returns_to_the_old_value() -> None:
    device = _Device(1000)
    field = _field(device)
    _focus(field)
    _type(field, "x")

    field._editable._handle_key("enter", 0)

    assert device.applied == ["1000x"]
    assert field.value == "1000"


def test_a_value_change_keeps_an_open_draft() -> None:
    device = _Device()
    field = _field(device)
    _focus(field)
    _type(field, "7")

    device.value.value = 200

    assert field.value == "1007"


def test_a_focused_field_without_a_draft_follows_the_value() -> None:
    device = _Device()
    field = _field(device)
    _focus(field)

    device.value.value = 200

    assert field.value == "200"


def test_focus_leaving_after_an_edit_commits_once() -> None:
    device = _Device()
    field = _field(device)
    _focus(field)
    _type(field, "5")

    field._editable._handle_key("enter", 0)
    _focus(field, False)

    assert device.applied == ["1005"]


def test_focus_leaving_without_an_edit_commits_nothing() -> None:
    device = _Device()
    field = _field(device)
    _focus(field)

    _focus(field, False)

    assert device.applied == []


def test_a_draft_equal_to_the_value_commits_nothing() -> None:
    device = _Device()
    field = _field(device)
    _focus(field)
    _type(field, "5")
    field._editable._handle_text_motion(TEXT_MOTION_BACKSPACE)

    field._editable._handle_key("enter", 0)

    assert device.applied == []
    assert field.value == "100"


def test_editing_back_to_the_value_closes_the_draft() -> None:
    device = _Device()
    field = _field(device)
    _focus(field)
    _type(field, "5")
    field._editable._handle_text_motion(TEXT_MOTION_BACKSPACE)

    device.value.value = 200

    assert field.value == "200"
    assert field._editable._handle_key("enter", 0) is False


def test_enter_without_a_draft_is_left_for_a_shortcut() -> None:
    device = _Device()
    field = _field(device)
    _focus(field)

    assert field._editable._handle_key("enter", 0) is False


def test_a_write_by_code_commits_nothing() -> None:
    device = _Device()
    field = _field(device)

    device.value.value = 300
    _focus(field)
    _focus(field, False)

    assert device.applied == []
    assert field.value == "300"


def test_assigning_the_field_value_raises() -> None:
    field = _field(_Device())

    with pytest.raises(AttributeError):
        field.value = "1"


def test_on_user_edit_reports_the_draft() -> None:
    device = _Device()
    edits: list[str] = []
    field = _field(device, on_user_edit=edits.append)
    _focus(field)

    _type(field, "5")
    device.value.value = 200

    assert edits == ["1005"]


# --- IME ---------------------------------------------------------------------


def test_the_enter_that_confirms_a_composition_is_kept_and_commits_nothing() -> None:
    """Kept, so a dialog's default action cannot fire on the confirmation and close the draft away."""
    device = _Device()
    field = _field(device)
    _focus(field)
    field._editable._handle_ime_composition("5", 1, 0)

    assert field._editable._handle_key("enter", 0) is True
    assert device.applied == []


def test_focus_leaving_mid_composition_commits_the_provisional_text() -> None:
    device = _Device()
    field = _field(device)
    _focus(field)
    _type(field, "")
    field._editable._handle_ime_composition("5", 1, 0)

    _focus(field, False)

    assert device.applied == ["1005"]


# --- multiline and validation ------------------------------------------------


def test_multiline_commits_on_enter_and_breaks_the_line_on_shift_enter() -> None:
    device = _Device()
    field = _field(device, multiline=True, max_lines=3)
    _focus(field)
    _type(field, "1")

    field._editable._handle_key("enter", MOD_SHIFT)
    assert field.value == "1001\n"

    field._editable._handle_key("enter", 0)
    assert device.applied == ["1001\n"]
    assert field.is_multiline is True


@pytest.mark.parametrize(
    "kwargs",
    [{"min_lines": 2}, {"max_lines": 2}, {"multiline": True, "obscure_text": True}],
)
def test_contradicting_line_arguments_raise(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        TextField.deferred("x", on_commit=print, **kwargs)


def test_a_draft_open_at_unmount_is_dropped() -> None:
    """A hot reload unmounts the old tree: a half-typed draft must not reach the owner."""
    device = _Device()
    field = _field(device)
    _focus(field)
    _type(field, "5")

    field.unmount()
    _focus(field, False)

    assert device.applied == []


# --- hot reload --------------------------------------------------------------


def test_a_restored_draft_outside_a_draft_shows_the_value() -> None:
    """A reload writes the internal State back, a stale draft included; nothing is focused afterwards."""
    device = _Device()
    field = _field(device)

    field._editable._state_internal.value = TextEditingValue(text="stale", selection=TextRange(5, 5))

    assert field.value == "100"
    assert device.applied == []


# --- Escape, through the window ----------------------------------------------


async def test_escape_drops_the_draft_before_the_back_action(nuiitivet_app: Any) -> None:
    device = _Device()
    app = nuiitivet_app(
        Column(
            [
                TextField.deferred(device.value.map(str), on_commit=device.apply, key="exposure"),
                TextField(State(""), key="other"),
            ]
        ),
        size=(400, 300),
    )
    app.type("5", key="exposure")
    assert app.window.can_handle_back_event() is True

    app.key("escape")
    await app.idle()

    field = app.get(key="exposure").widget
    assert field.value == "100"
    assert device.applied == []
    assert app.window.can_handle_back_event() is False


async def test_clicking_another_field_commits(nuiitivet_app: Any) -> None:
    device = _Device()
    app = nuiitivet_app(
        Column(
            [
                TextField.deferred(device.value.map(str), on_commit=device.apply, key="exposure"),
                TextField(State(""), key="other"),
            ]
        ),
        size=(400, 300),
    )
    app.type("5", key="exposure")

    app.click(key="other")

    assert device.applied == ["1005"]
    assert app.get(key="exposure").widget.value == "1000"


async def test_escape_closes_an_overlay_the_field_is_not_inside_first(nuiitivet_app: Any) -> None:
    device = _Device()
    app = nuiitivet_app(
        TextField.deferred(device.value.map(str), on_commit=device.apply, key="exposure"),
        size=(400, 300),
    )
    app.type("5", key="exposure")
    app.window.overlay.show(Column([]), passthrough=True)

    app.key("escape")
    await app.idle()

    assert app.window.overlay.has_entries() is False
    assert app.get(key="exposure").widget.value == "1005"
