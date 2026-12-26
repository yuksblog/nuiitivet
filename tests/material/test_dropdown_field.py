"""DropdownField: a text field that picks one value from a menu, by pointer and by keyboard."""

from __future__ import annotations

from enum import Enum
from typing import Any

import pytest

from nuiitivet.input.cursor import MouseCursor
from nuiitivet.layout.column import Column
from nuiitivet.material.dropdown_field import DropdownField, DropdownOption
from nuiitivet.material.icon import Icon
from nuiitivet.material.menu import Menu
from nuiitivet.material.styles.dropdown_field_style import DropdownFieldStyle
from nuiitivet.material.styles.menu_style import MenuStyle
from nuiitivet.material.text_fields import TextField
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.modifiers.semantics import semantics
from nuiitivet.observable.value import State
from nuiitivet.runtime.app_events import resolve_mouse_cursor
from nuiitivet.runtime.semantics_tree import ROOT_ID
from nuiitivet.theme.theme import Theme
from nuiitivet.widgets.semantics import SemanticsAction, SemanticsRole


class Rule(Enum):
    LINEAR = "linear"
    STEP = "step"
    SMOOTH = "smooth"


OPTIONS = [
    DropdownOption("Linear", Rule.LINEAR),
    DropdownOption("Step", Rule.STEP),
    DropdownOption("Smooth", Rule.SMOOTH),
]


async def _mount(nuiitivet_app: Any, dropdown: DropdownField[Any], *others: Any) -> Any:
    app = nuiitivet_app(Column([dropdown, *others], gap=16, padding=16), size=(600, 500))
    await app.idle()
    return app


def _menu(dropdown: DropdownField[Any]) -> Menu:
    return dropdown._menu


def _is_open(dropdown: DropdownField[Any]) -> bool:
    return dropdown._is_open.value and _menu(dropdown).layout_rect is not None


def _focused_label(dropdown: DropdownField[Any]) -> str | None:
    item = _menu(dropdown)._focused_item()
    return None if item is None or not item.state.focused else item.label


def _field_focused(dropdown: DropdownField[Any]) -> bool:
    return bool(dropdown._field._editable.state.focused)


# --- showing the value -----------------------------------------------------------


async def test_the_field_shows_the_chosen_option_label(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, label="Rule", key="rule")
    await _mount(nuiitivet_app, dropdown)

    assert dropdown._field.value == "Step"
    assert dropdown.value is Rule.STEP


async def test_a_value_no_option_holds_shows_an_empty_field_and_is_kept(nuiitivet_app) -> None:
    value: State[Any] = State("missing")
    dropdown: DropdownField[Any] = DropdownField(OPTIONS, value=value, key="rule")
    await _mount(nuiitivet_app, dropdown)

    assert dropdown._field.value == ""
    assert value.value == "missing"


async def test_a_change_of_the_value_state_changes_the_label(nuiitivet_app) -> None:
    value: State[Rule | None] = State(Rule.LINEAR)
    dropdown = DropdownField(OPTIONS, value=value, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    value.value = Rule.SMOOTH
    await app.idle()

    assert dropdown._field.value == "Smooth"


async def test_a_change_of_the_options_state_rebuilds_the_menu_and_the_label(nuiitivet_app) -> None:
    options: State[list[DropdownOption[Rule]]] = State(list(OPTIONS))
    dropdown = DropdownField(options, value=Rule.STEP, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    options.value = [DropdownOption("Stepwise", Rule.STEP)]
    await app.idle()

    assert dropdown._field.value == "Stepwise"
    assert [item.label for item in dropdown._items] == ["Stepwise"]


async def test_options_emptied_under_an_open_menu_close_it(nuiitivet_app) -> None:
    options: State[list[DropdownOption[Rule]]] = State(list(OPTIONS))
    dropdown = DropdownField(options, value=Rule.STEP, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    app.key("tab")
    app.key("down")
    await app.idle()
    assert _focused_label(dropdown) == "Step"

    options.value = []
    await app.idle()

    assert not _is_open(dropdown)
    assert _field_focused(dropdown)


async def test_new_options_under_an_open_menu_focus_the_chosen_one(nuiitivet_app) -> None:
    options: State[list[DropdownOption[Rule]]] = State(list(OPTIONS))
    dropdown = DropdownField(options, value=Rule.STEP, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    app.key("tab")
    app.key("down")
    await app.idle()

    options.value = [DropdownOption("Other", Rule.LINEAR), DropdownOption("Stepwise", Rule.STEP)]
    await app.idle()

    assert _is_open(dropdown)
    assert _focused_label(dropdown) == "Stepwise"


# --- pointer ------------------------------------------------------------------


async def test_a_click_opens_the_menu_with_the_chosen_option_marked(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, label="Rule", key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.click(key="rule")
    await app.idle()

    assert _is_open(dropdown)
    assert [item._selected for item in dropdown._items] == [False, True, False]
    # Opened by the pointer, nothing is highlighted: the mark shows the choice.
    assert _focused_label(dropdown) is None


async def test_clicking_an_option_writes_the_value_calls_on_change_and_closes(nuiitivet_app) -> None:
    value: State[Rule | None] = State(Rule.LINEAR)
    changes: list[Rule] = []
    dropdown = DropdownField(OPTIONS, value=value, on_change=changes.append, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.click(key="rule")
    await app.idle()
    app.click(label="Smooth")
    await app.idle()

    assert value.value is Rule.SMOOTH
    assert changes == [Rule.SMOOTH]
    assert dropdown._field.value == "Smooth"
    assert not dropdown._is_open.value
    assert _field_focused(dropdown)
    # Back on the field as a pointer focus: no ring.
    assert dropdown._field.should_show_focus_ring is False


async def test_picking_the_chosen_option_again_calls_no_on_change(nuiitivet_app) -> None:
    changes: list[Rule] = []
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, on_change=changes.append, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.click(key="rule")
    await app.idle()
    app.click(label="Step")
    await app.idle()

    assert changes == []
    assert not dropdown._is_open.value


async def test_a_read_only_value_is_not_written_and_on_change_still_hears(nuiitivet_app) -> None:
    source: State[Rule | None] = State(Rule.LINEAR)
    shown = source.map(lambda rule: rule)
    changes: list[Rule] = []
    dropdown: DropdownField[Rule] = DropdownField(OPTIONS, value=shown, on_change=changes.append, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.click(key="rule")
    await app.idle()
    app.click(label="Step")
    await app.idle()

    assert changes == [Rule.STEP]
    assert source.value is Rule.LINEAR
    assert dropdown._field.value == "Linear"


async def test_a_second_click_on_the_field_closes_the_menu(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.click(key="rule")
    await app.idle()
    assert _is_open(dropdown)

    app.click(key="rule")
    await app.idle()

    assert not dropdown._is_open.value
    assert _field_focused(dropdown)


async def test_the_menu_is_as_wide_as_the_field(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, width=360, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.click(key="rule")
    await app.idle()

    field_rect = dropdown._field.layout_rect
    menu_rect = _menu(dropdown).layout_rect
    assert field_rect is not None and menu_rect is not None
    # Wider than MenuStyle.max_width: the field's width wins over the menu's bounds.
    assert menu_rect[2] == field_rect[2] == 360


async def test_the_menu_opens_below_the_field(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.click(key="rule")
    await app.idle()

    field = dropdown._field.global_visual_rect
    menu = _menu(dropdown).global_visual_rect
    assert field is not None and menu is not None
    assert menu[1] >= field[1] + field[3]


async def test_a_disabled_dropdown_does_not_open(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, disabled=True, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.click(key="rule")
    await app.idle()

    assert not dropdown._is_open.value


async def test_disabling_an_open_dropdown_closes_it(nuiitivet_app) -> None:
    disabled = State(False)
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, disabled=disabled, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    app.click(key="rule")
    await app.idle()

    disabled.value = True
    await app.idle()

    assert not dropdown._is_open.value


# --- keyboard -----------------------------------------------------------------


@pytest.mark.parametrize("key", ["enter", "space", "down", "up"])
async def test_a_key_opens_the_menu_with_the_chosen_option_focused(nuiitivet_app, key: str) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.key("tab")
    assert _field_focused(dropdown)
    app.key(key)
    await app.idle()

    assert _is_open(dropdown)
    assert _focused_label(dropdown) == "Step"


async def test_with_no_choice_a_key_opens_on_the_first_option(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.key("tab")
    app.key("down")
    await app.idle()

    assert _focused_label(dropdown) == "Linear"


async def test_the_arrows_move_and_enter_picks(nuiitivet_app) -> None:
    value: State[Rule | None] = State(Rule.LINEAR)
    dropdown = DropdownField(OPTIONS, value=value, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.key("tab")
    app.key("enter")
    await app.idle()
    app.key("down")
    app.key("down")
    assert _focused_label(dropdown) == "Smooth"
    app.key("enter")
    await app.idle()

    assert value.value is Rule.SMOOTH
    assert not dropdown._is_open.value
    assert _field_focused(dropdown)
    assert dropdown._field.should_show_focus_ring is True


async def test_the_keyboard_picks_in_a_dropdown_inside_a_dialog(nuiitivet_app) -> None:
    value: State[Rule | None] = State(Rule.LINEAR)
    dropdown = DropdownField(OPTIONS, value=value, key="rule")
    app = nuiitivet_app(Column([]), size=(600, 500))
    app.window.overlay.show(Column([dropdown], padding=16), backdrop=True)
    await app.idle()
    assert _field_focused(dropdown)

    app.key("enter")
    await app.idle()
    assert _focused_label(dropdown) == "Linear"
    app.key("down")
    await app.idle()
    assert _focused_label(dropdown) == "Step"
    app.key("enter")
    await app.idle()

    assert value.value is Rule.STEP
    assert _field_focused(dropdown)


async def test_escape_closes_with_no_change_and_returns_the_focus(nuiitivet_app) -> None:
    value: State[Rule | None] = State(Rule.LINEAR)
    changes: list[Rule] = []
    dropdown = DropdownField(OPTIONS, value=value, on_change=changes.append, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.key("tab")
    app.key("enter")
    await app.idle()
    app.key("down")
    app.key("escape")
    await app.idle()

    assert not dropdown._is_open.value
    assert value.value is Rule.LINEAR
    assert changes == []
    assert _field_focused(dropdown)


async def test_escape_closes_a_menu_opened_by_the_pointer(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.click(key="rule")
    await app.idle()
    app.key("escape")
    await app.idle()

    assert not dropdown._is_open.value
    assert _field_focused(dropdown)


async def test_an_outside_click_closing_a_keyboard_opened_menu_returns_the_focus(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    app.key("tab")
    app.key("enter")
    await app.idle()
    assert _focused_label(dropdown) == "Linear"

    app.click(x=500, y=400)
    await app.wait_for(lambda: not dropdown._is_open.value)
    assert _field_focused(dropdown)
    # A pointer closed the menu: the field takes the focus with no ring.
    assert dropdown._field.should_show_focus_ring is False


async def test_an_outside_click_closing_a_pointer_opened_menu_leaves_no_focus(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    app.click(key="rule")
    await app.idle()
    assert _is_open(dropdown)

    app.click(x=500, y=400)
    await app.wait_for(lambda: not dropdown._is_open.value)
    assert app.window._focused_node is None


async def test_an_app_closing_a_keyboard_opened_menu_returns_the_focus(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    app.key("tab")
    app.key("enter")
    await app.idle()
    assert _focused_label(dropdown) == "Linear"

    dropdown._is_open.value = False
    await app.idle()

    assert not _is_open(dropdown)
    assert _field_focused(dropdown)
    assert dropdown._field.should_show_focus_ring is True


async def test_disabling_a_dropdown_whose_menu_holds_the_focus_leaves_no_focus(nuiitivet_app) -> None:
    disabled = State(False)
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, disabled=disabled, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    app.key("tab")
    app.key("enter")
    await app.idle()
    assert _focused_label(dropdown) == "Linear"

    disabled.value = True
    await app.idle()

    assert not _is_open(dropdown)
    assert not _field_focused(dropdown)
    assert app.window._focused_node is None


async def test_typing_changes_nothing(nuiitivet_app) -> None:
    value: State[Rule | None] = State(Rule.LINEAR)
    dropdown = DropdownField(OPTIONS, value=value, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.key("tab")
    app.type("xyz", require_handled=False)
    app.key("backspace", require_handled=False)
    await app.idle()

    assert dropdown._field.value == "Linear"
    assert value.value is Rule.LINEAR
    assert not dropdown._is_open.value


async def test_the_field_is_one_tab_stop(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, key="rule")
    after = TextField("", key="after")
    app = await _mount(nuiitivet_app, dropdown, after)

    app.key("tab")
    assert _field_focused(dropdown)
    app.key("tab")

    assert after._editable.state.focused


# --- look ---------------------------------------------------------------------


async def test_the_field_lines_up_with_a_text_field_of_the_same_style(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, label="Rule", style=DropdownFieldStyle.outlined(), key="rule")
    field = TextField(
        "Linear",
        label="Name",
        trailing_icon="arrow_drop_down",
        style=DropdownFieldStyle.outlined().field,
        key="name",
    )
    await _mount(nuiitivet_app, dropdown, field)

    assert dropdown._field.layout_rect is not None and field.layout_rect is not None
    assert dropdown._field.layout_rect[2:] == field.layout_rect[2:]
    assert dropdown._field._editable.layout_rect == field._editable.layout_rect


async def test_the_field_has_no_caret_and_the_arrow_cursor(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    app.key("tab")

    assert dropdown._field._editable._DRAWS_CARET is False
    assert dropdown._field.mouse_cursor is MouseCursor.DEFAULT
    assert resolve_mouse_cursor(dropdown._field._editable) is MouseCursor.DEFAULT


async def test_the_field_looks_focused_while_its_menu_is_open(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    arrow = dropdown._field.trailing_icon
    assert arrow is not None

    assert dropdown._field._shows_focused() is False
    assert dropdown._field._icon_tint(arrow) is None

    app.click(key="rule")
    await app.idle()

    # The focus is in the menu, yet the field keeps its focused look and arrow.
    assert not _field_focused(dropdown)
    assert dropdown._field._shows_focused() is True
    assert dropdown._field._icon_tint(arrow) == ColorRole.PRIMARY


async def test_a_field_in_error_keeps_its_arrow_in_the_error_colour_open_or_closed(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, is_error=True, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    arrow = dropdown._field.trailing_icon
    assert arrow is not None

    assert dropdown._field._icon_tint(arrow) == ColorRole.ERROR
    app.click(key="rule")
    await app.idle()
    assert dropdown._field._icon_tint(arrow) == ColorRole.ERROR


async def test_the_arrow_points_up_while_the_menu_is_open(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    arrow = dropdown._field.trailing_icon
    assert isinstance(arrow, Icon)

    assert arrow.name == "arrow_drop_down"
    app.click(key="rule")
    await app.idle()
    assert arrow.name == "arrow_drop_up"


async def test_the_style_reaches_the_field_and_the_menu(nuiitivet_app) -> None:
    style = DropdownFieldStyle.outlined().copy_with(menu=MenuStyle.vibrant())
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, style=style, key="rule")
    await _mount(nuiitivet_app, dropdown)

    assert dropdown._field.style.mode == "outlined"
    assert _menu(dropdown).style == MenuStyle.vibrant()


async def test_a_theme_change_leaves_an_open_menu_working(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, label="Rule", key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    app.click(key="rule")
    await app.idle()
    assert _focused_label(dropdown) is None  # opened by the pointer

    app.app._theme_manager.set_theme(Theme(mode="dark", extensions=[]))
    await app.idle()
    assert _is_open(dropdown)

    app.click(label="Smooth")
    await app.idle()
    assert dropdown.value is Rule.SMOOTH
    assert not _is_open(dropdown)


# --- semantics and lifetime ------------------------------------------------------


async def test_assistive_technology_hears_a_combo_box(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, label="Rule", key="rule")
    app = await _mount(nuiitivet_app, dropdown)
    node = dropdown._field.semantics_node
    assert node is not None

    said = node.describe()
    assert said is not None
    assert (said.role, said.label, said.value, said.expanded) == (SemanticsRole.COMBO_BOX, "Rule", "Step", False)

    node.activate()
    await app.idle()

    said = node.describe()
    assert said is not None and said.expanded is True


async def test_a_semantics_label_names_the_combo_box_itself(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.STEP, key="rule")
    dropdown.modifier(semantics(label="Rule"))  # written on the dropdown itself, which it returns
    app = await _mount(nuiitivet_app, dropdown)
    app.key("tab")
    await app.idle()

    tree = app.window.semantics_tree()

    (entry_id,) = tree.entries[ROOT_ID].children
    entry = tree.entries[entry_id]
    said = entry.semantics
    assert (said.role, said.label, said.value) == (SemanticsRole.COMBO_BOX, "Rule", "Step")
    assert entry.children == ()
    assert tree.focus == entry_id

    assert app.window.perform_semantics_action(entry_id, SemanticsAction.ACTIVATE)
    await app.idle()
    assert _is_open(dropdown)


async def test_the_focused_field_is_never_the_caret_source(nuiitivet_app) -> None:
    dropdown = DropdownField(OPTIONS, value=Rule.LINEAR, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    app.key("tab")
    await app.idle()
    assert _field_focused(dropdown)
    assert not app.window.ime.has_cursor_source

    app.key("enter")
    await app.idle()
    app.key("down")
    app.key("enter")
    await app.idle()
    assert dropdown.value is Rule.STEP
    assert _field_focused(dropdown)
    assert not app.window.ime.has_cursor_source


async def test_the_value_state_is_followed_again_after_a_remount(nuiitivet_app) -> None:
    value: State[Rule | None] = State(Rule.LINEAR)
    dropdown = DropdownField(OPTIONS, value=value, key="rule")
    app = await _mount(nuiitivet_app, dropdown)

    dropdown.on_unmount()
    dropdown.on_mount()
    value.value = Rule.STEP
    await app.idle()

    assert dropdown._field.value == "Step"
