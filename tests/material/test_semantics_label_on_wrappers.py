"""A ``semantics()`` label on a widget built around one control names that control."""

from __future__ import annotations

from typing import Any, Callable, Optional

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.material.date_picker import DockedDatePicker
from nuiitivet.material.dropdown_field import DropdownField, DropdownOption
from nuiitivet.material.fab_menu import FabMenu, FabMenuItem
from nuiitivet.material.search import DockedSearchBar, SearchBar
from nuiitivet.material.text import Text
from nuiitivet.material.text_fields import TextField
from nuiitivet.modifiers.semantics import semantics
from nuiitivet.modifiers.transform import opacity
from nuiitivet.observable import State
from nuiitivet.runtime.semantics_tree import ROOT_ID, SemanticsEntry, SemanticsTree
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.semantics import SemanticsRole


def _search_bar() -> Widget:
    return SearchBar(State(""), placeholder="Search")


def _docked_with_suggestions() -> Widget:
    return DockedSearchBar(State(""), placeholder="Search", suggestions=["Oslo"])


def _docked_with_content() -> Widget:
    return DockedSearchBar(State(""), content=Text("Recent"))


def _docked_date_picker() -> Widget:
    return DockedDatePicker(value=State(""))


def _fab_menu() -> Widget:
    return FabMenu("add", [FabMenuItem("New note", "add")])


def _text_field() -> Widget:
    return TextField(State(""))


def _dropdown_field() -> Widget:
    return DropdownField([DropdownOption("Oslo", 1)], value=1)


# The widget, the role of its control, and the name the control has with no label.
_WRAPPERS = [
    pytest.param(_search_bar, SemanticsRole.TEXT_FIELD, "Search", id="search-bar"),
    pytest.param(_docked_with_suggestions, SemanticsRole.COMBO_BOX, "Search", id="docked-search-bar"),
    pytest.param(_docked_with_content, SemanticsRole.TEXT_FIELD, None, id="docked-search-bar-content"),
    pytest.param(_docked_date_picker, SemanticsRole.TEXT_FIELD, "Date", id="docked-date-picker"),
    pytest.param(_fab_menu, SemanticsRole.BUTTON, None, id="fab-menu"),
    pytest.param(_text_field, SemanticsRole.TEXT_FIELD, None, id="text-field"),
    pytest.param(_dropdown_field, SemanticsRole.COMBO_BOX, None, id="dropdown-field"),
]


async def _tree_with_the_control_focused(nuiitivet_app: Any, widget: Widget) -> SemanticsTree:
    app = nuiitivet_app(Column([widget], padding=16), size=(600, 700))
    app.key("tab")
    await app.idle()
    tree: SemanticsTree = app.window.semantics_tree()
    return tree


def _control(tree: SemanticsTree) -> SemanticsEntry:
    # A docked bar opens its container on focus, which is an entry after it.
    return tree.entries[tree.entries[ROOT_ID].children[0]]


@pytest.mark.parametrize(("make", "role", "name"), _WRAPPERS)
async def test_without_a_label_the_control_keeps_its_own_name(
    nuiitivet_app: Any, make: Callable[[], Widget], role: SemanticsRole, name: Optional[str]
) -> None:
    entry = _control(await _tree_with_the_control_focused(nuiitivet_app, make()))

    assert (entry.semantics.role, entry.semantics.label) == (role, name)


@pytest.mark.parametrize("after_a_wrapper", [False, True], ids=["alone", "after-opacity"])
@pytest.mark.parametrize(("make", "role", "name"), _WRAPPERS)
async def test_a_label_names_the_control_and_adds_no_group(
    nuiitivet_app: Any, make: Callable[[], Widget], role: SemanticsRole, name: Optional[str], after_a_wrapper: bool
) -> None:
    widget = make().modifier(opacity(0.9)) if after_a_wrapper else make()
    tree = await _tree_with_the_control_focused(nuiitivet_app, widget.modifier(semantics(label="City")))
    entry = _control(tree)

    assert (entry.semantics.role, entry.semantics.label) == (role, "City")
    assert tree.focus == entry.id


def test_a_labelled_search_bar_is_highlighted_where_the_bar_is_drawn(nuiitivet_app: Any) -> None:
    # The bar is at most 720 wide, centred in the box.
    bar = SearchBar(State(""), width=1000)
    app = nuiitivet_app(Column([bar.modifier(semantics(label="City"))]), size=(1000, 200))

    drawn = bar._core.global_visual_rect
    assert drawn is not None and drawn[2] == 720
    assert _control(app.window.semantics_tree()).rect == tuple(float(v) for v in drawn)


def test_a_padded_fab_menu_is_highlighted_where_the_fab_is_drawn(nuiitivet_app: Any) -> None:
    menu = FabMenu("add", [FabMenuItem("New note", "add")], padding=20)
    app = nuiitivet_app(Column([menu]), size=(400, 400))

    drawn = menu._fab.global_visual_rect
    assert drawn is not None
    assert _control(app.window.semantics_tree()).rect == tuple(float(v) for v in drawn)
