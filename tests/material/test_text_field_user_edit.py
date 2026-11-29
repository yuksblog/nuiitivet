"""``on_user_edit`` reports the user's edits and never an assignment by code; ``on_change`` reports both."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nuiitivet.input.codes import MOD_META, TEXT_MOTION_BACKSPACE
from nuiitivet.material.text_fields import TextField
from nuiitivet.observable.value import State
from nuiitivet.widgets.text_editing import TextRange


def _field(factory: str, value: State[str], edits: list[str], changes: list[str]) -> TextField:
    if factory == "multiline":
        return TextField.multiline(value, on_user_edit=edits.append, on_change=changes.append)
    return TextField(value, on_user_edit=edits.append, on_change=changes.append)


@pytest.fixture(params=["single", "multiline"])
def factory(request: pytest.FixtureRequest) -> str:
    return request.param


def _caret_at_end(field: TextField) -> None:
    editable = field._editable
    end = len(editable.value)
    editable._state_internal.value = editable._state_internal.value.copy_with(selection=TextRange(end, end))


def test_typing_reports_each_text(factory: str) -> None:
    edits: list[str] = []
    field = _field(factory, State(""), edits, [])

    field._editable._handle_text("a")
    field._editable._handle_text("b")

    assert edits == ["a", "ab"]


def test_delete_reports_the_remaining_text(factory: str) -> None:
    edits: list[str] = []
    field = _field(factory, State("ab"), edits, [])
    _caret_at_end(field)

    field._editable._handle_text_motion(TEXT_MOTION_BACKSPACE)

    assert edits == ["a"]


@patch("nuiitivet.widgets.editable_text.get_system_clipboard")
def test_paste_reports_the_pasted_text(mock_get_clipboard: MagicMock, factory: str) -> None:
    clipboard = MagicMock()
    clipboard.get_text.return_value = " world"
    mock_get_clipboard.return_value = clipboard
    edits: list[str] = []
    field = _field(factory, State("hello"), edits, [])
    _caret_at_end(field)

    field._editable._handle_key("v", MOD_META)

    assert edits == ["hello world"]


def test_ime_reports_the_composition_and_then_the_commit(factory: str) -> None:
    edits: list[str] = []
    changes: list[str] = []
    field = _field(factory, State(""), edits, changes)

    field._editable._handle_ime_composition("かんじ", 3, 0)
    field._editable._handle_text("漢字")

    assert edits == ["かんじ", "漢字"]
    assert changes == ["漢字"]


def test_an_assignment_by_code_reports_no_user_edit(factory: str) -> None:
    """The slider write-back case: on_change fires as it always has, on_user_edit stays silent."""
    edits: list[str] = []
    changes: list[str] = []
    source = State("0")
    field = _field(factory, source, edits, changes)
    field.mount(MagicMock())
    try:
        source.value = "128"
        field.value = "129"
    finally:
        field.unmount()

    assert edits == []
    assert changes == ["128", "129"]


def test_on_change_still_reports_typing(factory: str) -> None:
    changes: list[str] = []
    field = _field(factory, State(""), [], changes)

    field._editable._handle_text("a")

    assert changes == ["a"]
