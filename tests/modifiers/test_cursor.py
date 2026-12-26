"""Tests for the ``cursor()`` modifier, its State form, and the cursor each host answers from its role."""

from __future__ import annotations

from typing import Callable

import pytest

import nuiitivet as nv
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.layout.container import Container
from nuiitivet.material.buttons import Button, IconButton
from nuiitivet.material.dropdown_field import DropdownField, DropdownOption
from nuiitivet.material.search import SearchBar
from nuiitivet.material.selection_controls import Checkbox
from nuiitivet.material.text_fields import TextField
from nuiitivet.modifiers.cursor import CursorModifier, cursor
from nuiitivet.observable.value import State
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.runtime.app_events import resolve_mouse_cursor
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.clickable import Clickable
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.widgets.interaction import InteractionRegion
from nuiitivet.widgets.text import TextBase as Text


def test_exported_from_modifiers_and_root() -> None:
    from nuiitivet.modifiers import cursor as from_modifiers

    assert nv.cursor is from_modifiers
    assert nv.MouseCursor is MouseCursor


def test_wraps_a_plain_widget_in_one_region() -> None:
    wrapped = Box(width=Sizing.fixed(100), height=Sizing.fixed(50)).modifier(cursor(MouseCursor.CROSSHAIR))
    assert isinstance(wrapped, InteractionRegion)
    assert wrapped.mouse_cursor is MouseCursor.CROSSHAIR

    again = wrapped.modifier(cursor(MouseCursor.TEXT))
    assert again is wrapped
    assert wrapped.mouse_cursor is MouseCursor.TEXT


def test_composes_with_clickable_on_the_same_region() -> None:
    wrapped = Box().modifier(nv.clickable(on_click=lambda: None) | cursor(MouseCursor.DEFAULT))
    assert isinstance(wrapped, InteractionRegion)
    assert wrapped.mouse_cursor is MouseCursor.DEFAULT


def test_modifier_is_a_dataclass_element() -> None:
    assert cursor(MouseCursor.TEXT) == CursorModifier(cursor=MouseCursor.TEXT)


def test_a_plain_widget_defers_to_its_parent() -> None:
    assert Text("label").mouse_cursor is None
    assert Box().mouse_cursor is None


def test_a_clickable_answers_from_its_handlers_and_disabled_state() -> None:
    assert Clickable(on_click=lambda: None).mouse_cursor is MouseCursor.POINTER
    assert Clickable(on_press=lambda e: None).mouse_cursor is MouseCursor.POINTER
    assert Clickable().mouse_cursor is None

    button = Clickable(on_click=lambda: None)
    button.disabled = True
    assert button.mouse_cursor is MouseCursor.DEFAULT
    button.disabled = False
    assert button.mouse_cursor is MouseCursor.POINTER


def test_an_explicit_cursor_wins_over_the_role_even_while_disabled() -> None:
    button = Clickable(on_click=lambda: None)
    button.mouse_cursor = MouseCursor.NOT_ALLOWED
    assert button.mouse_cursor is MouseCursor.NOT_ALLOWED
    button.disabled = True
    assert button.mouse_cursor is MouseCursor.NOT_ALLOWED

    button.mouse_cursor = None
    assert button.mouse_cursor is MouseCursor.DEFAULT


def test_material_buttons_show_the_pointer() -> None:
    assert Button("OK", on_click=lambda: None).mouse_cursor is MouseCursor.POINTER
    assert IconButton("search", on_click=lambda: None).mouse_cursor is MouseCursor.POINTER
    assert Button("OK", on_click=lambda: None, disabled=True).mouse_cursor is MouseCursor.DEFAULT


def test_editable_text_shows_the_i_beam() -> None:
    assert EditableText().mouse_cursor is MouseCursor.TEXT
    assert EditableText(disabled=True).mouse_cursor is MouseCursor.DEFAULT


def test_text_fields_show_the_i_beam_over_the_whole_field() -> None:
    field = TextField(label="Name")
    assert field.mouse_cursor is MouseCursor.TEXT
    field.disabled = True
    assert field.mouse_cursor is MouseCursor.DEFAULT


def test_a_tappable_text_field_icon_shows_the_pointer() -> None:
    field = TextField(label="Password", trailing_icon="visibility", on_tap_trailing_icon=lambda: None)
    assert isinstance(field.trailing_icon, IconButton)
    assert field.trailing_icon.mouse_cursor is MouseCursor.POINTER
    field.disabled = True
    assert field.trailing_icon.mouse_cursor is MouseCursor.DEFAULT


def test_a_state_is_read_when_the_modifier_is_applied() -> None:
    shape = State(MouseCursor.CROSSHAIR)
    wrapped = Box().modifier(cursor(shape))
    assert isinstance(wrapped, InteractionRegion)
    assert wrapped.mouse_cursor is MouseCursor.CROSSHAIR


def test_a_state_is_followed_only_while_mounted() -> None:
    shape = State(MouseCursor.DEFAULT)
    wrapped = Box().modifier(cursor(shape))

    shape.value = MouseCursor.TEXT
    assert wrapped.mouse_cursor is MouseCursor.DEFAULT

    wrapped.mount(None)
    assert wrapped.mouse_cursor is MouseCursor.TEXT
    shape.value = MouseCursor.CROSSHAIR
    assert wrapped.mouse_cursor is MouseCursor.CROSSHAIR

    wrapped.unmount()
    shape.value = MouseCursor.NOT_ALLOWED
    assert wrapped.mouse_cursor is MouseCursor.CROSSHAIR


def test_a_remount_subscribes_once() -> None:
    shape = State(MouseCursor.DEFAULT)
    wrapped = Box().modifier(cursor(shape))

    wrapped.mount(None)
    wrapped.unmount()
    wrapped.mount(None)
    assert len(shape._subs) == 1
    shape.value = MouseCursor.TEXT
    assert wrapped.mouse_cursor is MouseCursor.TEXT
    wrapped.unmount()
    assert shape._subs == []


def test_reapplying_on_a_mounted_region_keeps_one_subscription() -> None:
    shape = State(MouseCursor.DEFAULT)
    other = State(MouseCursor.TEXT)
    wrapped = Box().modifier(cursor(shape))
    wrapped.mount(None)

    wrapped.modifier(cursor(shape))
    wrapped.modifier(cursor(shape))
    assert len(shape._subs) == 1

    wrapped.modifier(cursor(other))
    assert shape._subs == []
    assert len(other._subs) == 1

    wrapped.modifier(cursor(MouseCursor.CROSSHAIR))
    assert other._subs == []
    wrapped.unmount()


def test_a_write_from_code_lasts_until_the_next_change_of_the_state() -> None:
    shape = State(MouseCursor.DEFAULT)
    wrapped = Box().modifier(cursor(shape))
    assert isinstance(wrapped, InteractionRegion)
    wrapped.mount(None)

    wrapped.mouse_cursor = MouseCursor.NOT_ALLOWED
    assert wrapped.mouse_cursor is MouseCursor.NOT_ALLOWED
    shape.value = MouseCursor.CROSSHAIR
    assert wrapped.mouse_cursor is MouseCursor.CROSSHAIR
    wrapped.unmount()


def test_a_later_cursor_replaces_a_state_before_and_after_mount() -> None:
    first = State(MouseCursor.CROSSHAIR)
    wrapped = Box().modifier(cursor(first) | cursor(MouseCursor.TEXT))
    wrapped.mount(None)
    first.value = MouseCursor.NOT_ALLOWED
    assert wrapped.mouse_cursor is MouseCursor.TEXT

    second = State(MouseCursor.RESIZE_UP_DOWN)
    wrapped.modifier(cursor(first) | cursor(second))
    assert wrapped.mouse_cursor is MouseCursor.RESIZE_UP_DOWN
    first.value = MouseCursor.CROSSHAIR
    assert wrapped.mouse_cursor is MouseCursor.RESIZE_UP_DOWN
    second.value = MouseCursor.POINTER
    assert wrapped.mouse_cursor is MouseCursor.POINTER

    wrapped.modifier(cursor(MouseCursor.DEFAULT))
    second.value = MouseCursor.TEXT
    assert wrapped.mouse_cursor is MouseCursor.DEFAULT
    wrapped.unmount()


# --- cursor() on a control ------------------------------------------------------


def _save(disabled: bool = False) -> Button:
    return Button("Save", on_click=lambda: None, disabled=disabled)


class _SaveButton(ComposableWidget):
    """An app's own component, which is a button."""

    def build(self) -> Widget:
        return _save()


def _shown_at(app: AppHarness, widget: Widget, fraction: float = 0.5) -> MouseCursor:
    """The cursor over the point ``fraction`` of the way across ``widget``, at half its height."""
    rect = widget.global_visual_rect
    assert rect is not None
    x, y, width, height = rect
    return resolve_mouse_cursor(app.window.root.hit_test(int(x + width * fraction), int(y + height / 2)))


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(_save, id="button"),
        pytest.param(lambda: _save(disabled=True), id="disabled-button"),
        pytest.param(lambda: Checkbox(checked=False), id="checkbox"),
        pytest.param(lambda: TextField(label="Name", width=200), id="text-field"),
        pytest.param(lambda: DropdownField([DropdownOption("A", 1)], value=1), id="dropdown"),
        pytest.param(lambda: SearchBar(width=300), id="search-bar"),
        pytest.param(_SaveButton, id="component"),
        pytest.param(lambda: _save().modifier(nv.background("#FF0000")), id="after-background"),
        pytest.param(lambda: _save().modifier(nv.tooltip(Text("Saves"))), id="after-tooltip"),
        pytest.param(lambda: _save().modifier(nv.visible(True) | nv.opacity(0.5)), id="after-visible"),
    ],
)
def test_a_cursor_on_a_control_replaces_its_own(build: Callable[[], Widget]) -> None:
    control = build().modifier(cursor(MouseCursor.NOT_ALLOWED))
    with AppHarness(control, size=(400, 200)) as app:
        assert _shown_at(app, control) is MouseCursor.NOT_ALLOWED


def test_a_modifier_after_the_cursor_keeps_it() -> None:
    control = _save().modifier(cursor(MouseCursor.NOT_ALLOWED) | nv.background("#FF0000") | nv.opacity(0.5))
    with AppHarness(control, size=(400, 200)) as app:
        assert _shown_at(app, control) is MouseCursor.NOT_ALLOWED


def test_a_state_on_a_control_changes_the_cursor_shown() -> None:
    shape = State(MouseCursor.NOT_ALLOWED)
    control = _save().modifier(cursor(shape))
    with AppHarness(control, size=(400, 200)) as app:
        assert _shown_at(app, control) is MouseCursor.NOT_ALLOWED
        shape.value = MouseCursor.CROSSHAIR
        assert _shown_at(app, control) is MouseCursor.CROSSHAIR


def test_a_button_in_a_container_keeps_its_own() -> None:
    button = _save()
    card = Container(button, padding=40).modifier(nv.background("#FF0000") | cursor(MouseCursor.NOT_ALLOWED))
    with AppHarness(card, size=(400, 200)) as app:
        assert _shown_at(app, button) is MouseCursor.POINTER
        assert _shown_at(app, card, 0.02) is MouseCursor.NOT_ALLOWED


def test_a_tappable_icon_keeps_its_own_in_a_field_with_a_cursor() -> None:
    field = TextField(label="Name", width=200, trailing_icon="close", on_tap_trailing_icon=lambda: None)
    control = field.modifier(cursor(MouseCursor.NOT_ALLOWED))
    assert field.trailing_icon is not None
    with AppHarness(control, size=(400, 200)) as app:
        assert _shown_at(app, field.trailing_icon) is MouseCursor.POINTER
        assert _shown_at(app, control) is MouseCursor.NOT_ALLOWED


def test_the_inner_of_two_cursors_wins() -> None:
    inner = cursor(MouseCursor.CROSSHAIR) | nv.background("#FF0000")
    control = _save().modifier(inner).modifier(cursor(MouseCursor.NOT_ALLOWED))
    with AppHarness(control, size=(400, 200)) as app:
        assert _shown_at(app, control) is MouseCursor.CROSSHAIR


def test_text_fields_without_a_cursor_show_the_i_beam_over_their_text() -> None:
    field = TextField(label="Name", width=200)
    with AppHarness(field, size=(400, 200)) as app:
        assert _shown_at(app, field) is MouseCursor.TEXT
