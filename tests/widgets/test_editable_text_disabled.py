"""A disabled EditableText, and each field built on it, takes no focus and no text.

Neither Tab, a click nor assistive technology focuses it, and typing, a paste
and an IME composition leave its text alone. Disabled while it holds the focus
it gives the focus up at once; enabled again it takes both as before.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

import pytest

from nuiitivet.input.codes import MOD_ACCEL
from nuiitivet.layout.column import Column
from nuiitivet.material.buttons import Button
from nuiitivet.material.dropdown_field import DropdownField, DropdownOption
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.text_fields import TextField
from nuiitivet.observable.value import State
from nuiitivet.runtime.semantics_tree import ROOT_ID
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.widgets.semantics import SemanticsAction
from nuiitivet.widgets.text_editing import TextRange


class _Clipboard:
    def get_text(self) -> str:
        return "pasted"

    def set_text(self, text: str) -> None:
        raise AssertionError("nothing is copied here")


def _text_field(text: State[str], disabled: State[bool]) -> Widget:
    return TextField(text, disabled=disabled, key="field")


def _deferred_field(text: State[str], disabled: State[bool]) -> Widget:
    return TextField.deferred(text, on_commit=lambda _: None, disabled=disabled, key="field")


def _dropdown(text: State[str], disabled: State[bool]) -> Widget:
    return DropdownField([DropdownOption("A", "a")], value=text, disabled=disabled, key="field")


FIELDS = [_text_field, _deferred_field, _dropdown]


def _focused(app: Any) -> Optional[Widget]:
    node = app.window._focused_node
    return node.owner if node is not None else None


async def _tab(app: Any) -> Optional[Widget]:
    app.key("tab")
    await app.idle()
    return _focused(app)


@pytest.mark.parametrize("build", FIELDS)
async def test_tab_goes_past_a_disabled_field_and_stops_on_it_once_enabled(
    nuiitivet_app, build: Callable[[State[str], State[bool]], Widget]
) -> None:
    disabled = State(True)
    first, last = Button("first"), Button("last")
    app = nuiitivet_app(Column([first, build(State(""), disabled), last], gap=8), size=(400, 300))

    assert [await _tab(app) for _ in range(3)] == [first, last, first]

    disabled.value = False
    assert isinstance(await _tab(app), EditableText)


async def test_a_disabled_field_takes_no_input(nuiitivet_app, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("nuiitivet.widgets.editable_text.get_system_clipboard", _Clipboard)
    text = State("kept")
    app = nuiitivet_app(Column([TextField(text, disabled=True, key="field")]), size=(400, 300))

    app.click(key="field")
    assert _focused(app) is None
    app.key("tab", require_handled=False)
    assert _focused(app) is None

    app.type("abc", require_handled=False)
    app.key("v", MOD_ACCEL, require_handled=False)
    app.key("backspace", require_handled=False)
    app.window._dispatch_ime_composition("にほん", 3, 0)
    await app.idle()

    assert text.value == "kept"


async def test_disabling_the_focused_field_takes_the_focus_at_once(
    nuiitivet_app, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("nuiitivet.widgets.editable_text.get_system_clipboard", _Clipboard)
    text, disabled = State(""), State(False)
    app = nuiitivet_app(Column([TextField(text, disabled=disabled, key="field")]), size=(400, 300))
    app.type("a", key="field")

    disabled.value = True

    # Before any layout: the next event of the same frame reaches nothing.
    assert _focused(app) is None
    assert app.window._dispatch_text("b") is False
    assert app.window._dispatch_ime_composition("に", 1, 0) is False
    app.key("v", MOD_ACCEL, require_handled=False)
    assert text.value == "a"

    disabled.value = False
    await app.idle()
    app.type("c", key="field")
    app.key("v", MOD_ACCEL)
    assert text.value == "acpasted"


async def test_a_composition_open_as_the_field_is_disabled_is_kept_as_text(nuiitivet_app) -> None:
    text, disabled = State(""), State(False)
    app = nuiitivet_app(Column([TextField(text, disabled=disabled, key="field")]), size=(400, 300))
    # A desktop backend that can drop the OS side, as on macOS and Windows.
    app.window._ime_discard_sink = lambda: None
    app.click(key="field")
    app.window._dispatch_ime_composition("にほん", 3, 0)

    disabled.value = True

    assert text.value == "にほん"
    assert _focused(app) is None


async def test_an_editable_text_disabled_on_its_own_gives_the_focus_up(nuiitivet_app) -> None:
    field = EditableText("abc", width=200, height=20)
    app = nuiitivet_app(Column([field]), size=(400, 300))
    field.focus()
    assert _focused(app) is field

    field.disabled = True

    assert _focused(app) is None
    assert field.state.focused is False
    field.focus()
    assert _focused(app) is None


async def test_a_dialog_gives_no_focus_back_to_a_field_disabled_meanwhile(nuiitivet_app) -> None:
    text, disabled = State(""), State(False)
    field = TextField(text, disabled=disabled, key="field")
    app = nuiitivet_app(Column([field]), size=(400, 300))
    app.click(key="field")
    overlay = MaterialOverlay.of(field)
    overlay.dialog(Button("Close", on_click=lambda: overlay.close(None), key="close"))
    await app.idle()
    assert isinstance(_focused(app), Button)

    disabled.value = True
    app.click(key="close")
    await app.wait_for(lambda: not app.open_overlays)
    app.settle()

    assert _focused(app) is None
    app.type("abc", require_handled=False)
    assert text.value == ""


async def test_a_drag_selection_ends_as_the_field_is_disabled(nuiitivet_app) -> None:
    field = EditableText("hello world", width=200, height=20)
    app = nuiitivet_app(Column([field]), size=(400, 300))
    rect = field.global_visual_rect
    assert rect is not None
    x, y = int(rect[0]), int(rect[1]) + 10
    app.window._dispatch_mouse_press(x, y)
    app.window._dispatch_mouse_motion(x + 20, y, buttons=1)
    selected = field._state_internal.value.selection
    assert selected != TextRange(0, 0)

    # The button stays down throughout.
    field.disabled = True
    field.disabled = False
    app.window._dispatch_mouse_motion(x + 60, y, buttons=1)

    assert field._state_internal.value.selection == selected
    assert field.state.dragging is False


async def test_assistive_technology_hears_a_disabled_field_and_cannot_focus_it(nuiitivet_app) -> None:
    app = nuiitivet_app(Column([TextField("abc", label="Name", disabled=True)]), size=(400, 300))
    await app.idle()

    tree = app.window.semantics_tree()
    entry_id = tree.entries[ROOT_ID].children[0]
    entry = tree.entries[entry_id]

    assert (entry.semantics.label, entry.semantics.value, entry.semantics.disabled) == ("Name", "abc", True)
    assert app.window.perform_semantics_action(entry_id, SemanticsAction.FOCUS) is False
    assert _focused(app) is None
