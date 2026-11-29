"""Tests for the ``cursor()`` modifier, its State form, and the cursor each host answers from its role."""

from __future__ import annotations

import nuiitivet as nv
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.material.buttons import Button, IconButton
from nuiitivet.material.text_fields import TextField
from nuiitivet.modifiers.cursor import CursorModifier, cursor
from nuiitivet.observable.value import State
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.clickable import Clickable
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.widgets.interaction import InteractionRegion
from nuiitivet.widgets.text import TextBase as Text
from nuiitivet.widgets.text_field import TextFieldBase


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
    assert TextFieldBase().mouse_cursor is MouseCursor.TEXT
    assert TextFieldBase(disabled=True).mouse_cursor is MouseCursor.DEFAULT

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
