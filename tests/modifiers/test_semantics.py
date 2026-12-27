"""``semantics()`` names the widget the app wrote, wherever it stands among the modifiers."""

from __future__ import annotations

from typing import Any, Callable, Optional

import pytest

from nuiitivet.input.cursor import MouseCursor
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.row import Row
from nuiitivet.material.buttons import Button, IconButton
from nuiitivet.material.icon import Icon
from nuiitivet.material.lists import ExpandableListItem, ListGroup, ListItem
from nuiitivet.material.slider import HorizontalRangeSlider, HorizontalSlider
from nuiitivet.material.split_button import SplitButton
from nuiitivet.material.text import Text
from nuiitivet.material.text_fields import TextField
from nuiitivet.material.tooltip_widgets import Tooltip
from nuiitivet.modifiers.absorb_pointer import absorb_pointer
from nuiitivet.modifiers.background import background
from nuiitivet.modifiers.block_focus_traversal import block_focus_traversal
from nuiitivet.modifiers.block_pointer import block_pointer
from nuiitivet.modifiers.clickable import clickable
from nuiitivet.modifiers.context_menu import context_menu
from nuiitivet.modifiers.cursor import cursor
from nuiitivet.modifiers.defer_pointer import defer_pointer
from nuiitivet.modifiers.drop_target import drop_target
from nuiitivet.modifiers.focus import focusable
from nuiitivet.modifiers.hover import hoverable
from nuiitivet.modifiers.key_shortcut import key_shortcut
from nuiitivet.modifiers.passthrough_pointer import passthrough_pointer
from nuiitivet.modifiers.pointer_input import pointer_input
from nuiitivet.modifiers.popup import popup
from nuiitivet.modifiers.semantics import semantics
from nuiitivet.modifiers.stick import stick
from nuiitivet.modifiers.tooltip import tooltip
from nuiitivet.modifiers.transform import opacity, scale
from nuiitivet.modifiers.visible import visible
from nuiitivet.observable import State
from nuiitivet.runtime.semantics_tree import ROOT_ID, SemanticsEntry, SemanticsTree
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.clickable import Clickable
from nuiitivet.widgets.semantics import SemanticsAction, SemanticsRole

MakeModifier = Callable[[], ModifierElement]
Said = tuple[SemanticsRole, Optional[str]]

SIZE = (400, 300)

_WRAPPING: dict[str, MakeModifier] = {
    "tooltip": lambda: tooltip(Tooltip("Hint")),
    "popup": lambda: popup(Text("Popup"), is_open=State(False)),
    "context_menu": lambda: context_menu(Text("Menu"), is_open=State(False)),
    "cursor": lambda: cursor(MouseCursor.TEXT),
    "visible": lambda: visible(True),
    "opacity": lambda: opacity(0.9),
    "scale": lambda: scale(1.1),
    "background": lambda: background("#FF0000"),
    "hoverable": lambda: hoverable(lambda _hovered: None),
    "key_shortcut": lambda: key_shortcut("Accel+S", on_trigger=lambda: None),
    "stick": lambda: stick(Container(width=4, height=4)),
    "clickable": lambda: clickable(on_click=lambda: None),
    "focusable": lambda: focusable(),
    "drop_target": lambda: drop_target(on_drop=lambda _event: None),
    "pointer_input": lambda: pointer_input(on_press=lambda _event: None),
    "block_focus_traversal": lambda: block_focus_traversal(False),
    "block_pointer": lambda: block_pointer(False),
    "absorb_pointer": lambda: absorb_pointer(False),
    "passthrough_pointer": lambda: passthrough_pointer(False),
    "defer_pointer": lambda: defer_pointer(),
}

_every_wrapping = pytest.mark.parametrize("make", list(_WRAPPING.values()), ids=list(_WRAPPING))


def _entries(tree: SemanticsTree, parent: int = ROOT_ID) -> list[SemanticsEntry]:
    return [tree.entries[child] for child in tree.entries[parent].children]


def _said(tree: SemanticsTree, parent: int = ROOT_ID) -> list[Said]:
    return [(entry.semantics.role, entry.semantics.label) for entry in _entries(tree, parent)]


def _icon_button() -> Widget:
    return IconButton("close", on_click=lambda: None)


def _tree(nuiitivet_app: Any, widget: Widget) -> SemanticsTree:
    tree: SemanticsTree = nuiitivet_app(Column([widget]), size=SIZE).window.semantics_tree()
    return tree


# --- which widget the label names ---------------------------------------------


@_every_wrapping
def test_a_label_after_a_wrapping_modifier_names_the_control(nuiitivet_app: Any, make: MakeModifier) -> None:
    app = nuiitivet_app(Column([_icon_button().modifier(make() | semantics(label="Close"))]), size=SIZE)
    app.key("tab")
    tree = app.window.semantics_tree()

    (entry,) = _entries(tree)
    assert (entry.semantics.role, entry.semantics.label) == (SemanticsRole.BUTTON, "Close")
    assert entry.children == ()
    assert entry.actions == {SemanticsAction.FOCUS, SemanticsAction.ACTIVATE}
    assert tree.focus == entry.id


def test_a_label_in_a_modifier_call_of_its_own_names_the_control(nuiitivet_app: Any) -> None:
    button = _icon_button().modifier(tooltip(Tooltip("Hint"))).modifier(opacity(0.9))

    tree = _tree(nuiitivet_app, button.modifier(semantics(label="Close")))

    assert _said(tree) == [(SemanticsRole.BUTTON, "Close")]


@_every_wrapping
def test_a_label_after_a_wrapping_modifier_keeps_a_text_a_text(nuiitivet_app: Any, make: MakeModifier) -> None:
    tree = _tree(nuiitivet_app, Text("5").modifier(make() | semantics(label="5 stars")))

    assert _said(tree) == [(SemanticsRole.TEXT, "5 stars")]


@_every_wrapping
def test_a_label_on_a_layout_is_a_group_in_either_order(nuiitivet_app: Any, make: MakeModifier) -> None:
    def row() -> Widget:
        return Row([Text("3 items"), Button("Pay", on_click=lambda: None)])

    for modifier in (semantics(label="Cart") | make(), make() | semantics(label="Cart")):
        tree = _tree(nuiitivet_app, row().modifier(modifier))

        assert _said(tree) == [(SemanticsRole.GROUP, "Cart")]
        assert _said(tree, _entries(tree)[0].id) == [(SemanticsRole.BUTTON, "Pay")]


def test_the_text_of_a_badge_is_read_after_the_label_in_either_order(nuiitivet_app: Any) -> None:
    for modifier in (semantics(label="Inbox") | stick(Text("3")), stick(Text("3")) | semantics(label="Inbox")):
        tree = _tree(nuiitivet_app, _icon_button().modifier(modifier))

        assert _said(tree) == [(SemanticsRole.BUTTON, "Inbox"), (SemanticsRole.TEXT, "3")]


def test_the_later_label_wins_and_a_part_left_out_stays(nuiitivet_app: Any) -> None:
    icon = Icon("star").modifier(
        semantics(label="First", role=SemanticsRole.IMAGE) | opacity(0.9) | semantics(label="Second")
    )

    assert _said(_tree(nuiitivet_app, icon)) == [(SemanticsRole.IMAGE, "Second")]


def test_a_name_for_a_range_slider_after_the_names_of_its_handles_replaces_them(nuiitivet_app: Any) -> None:
    # As with no wrapper between the two: they are two labels on one widget.
    for between in (opacity(0.9), None):
        named = HorizontalRangeSlider(value_start=0.1, value_end=0.9).modifier(semantics(label=["Low", "High"]))
        if between is not None:
            named = named.modifier(between)
        tree = _tree(nuiitivet_app, named.modifier(semantics(label="Price")))

        assert _said(tree) == [(SemanticsRole.GROUP, "Price")]
        assert [label for _role, label in _said(tree, _entries(tree)[0].id)] == ["Range start", "Range end"]


def test_a_kept_widget_keeps_its_label_and_a_state_changes_it(nuiitivet_app: Any) -> None:
    label = State("Loading")
    kept = Text("Total 5")
    kept.modifier(opacity(0.9) | semantics(label=label))
    app = nuiitivet_app(Column([kept.modifier(opacity(0.9))]), size=SIZE)
    assert _said(app.window.semantics_tree()) == [(SemanticsRole.TEXT, "Loading")]

    label.value = "Total 5"
    assert _said(app.window.semantics_tree()) == [(SemanticsRole.TEXT, "Total 5")]


def test_a_component_takes_the_label_itself(nuiitivet_app: Any) -> None:
    class CloseButton(ComposableWidget):
        def build(self) -> Widget:
            return _icon_button()

    for modifier in (semantics(label="Close"), opacity(0.9) | semantics(label="Close")):
        tree = _tree(nuiitivet_app, CloseButton().modifier(modifier))

        assert _said(tree) == [(SemanticsRole.GROUP, "Close")]
        assert _said(tree, _entries(tree)[0].id) == [(SemanticsRole.BUTTON, None)]


def test_a_label_on_a_split_button_names_the_group_around_its_two_buttons(nuiitivet_app: Any) -> None:
    for modifier in (semantics(label="Send"), opacity(0.9) | semantics(label="Send")):
        tree = _tree(nuiitivet_app, SplitButton("Now", on_click=lambda: None).modifier(modifier))

        assert _said(tree) == [(SemanticsRole.GROUP, "Send")]
        assert [role for role, _label in _said(tree, _entries(tree)[0].id)] == [SemanticsRole.BUTTON] * 2


def test_a_label_on_an_expandable_item_names_the_group_around_its_rows(nuiitivet_app: Any) -> None:
    item = ExpandableListItem("Supplies", [ListItem("Board", on_click=lambda: None)], expanded=True)
    item.modifier(semantics(label="Shopping"))
    tree = _tree(nuiitivet_app, ListGroup([item]))

    group = next(entry for entry in tree.entries.values() if entry.semantics.label == "Shopping")
    assert group.semantics.role is SemanticsRole.GROUP
    assert [label for _role, label in _said(tree, group.id)] == ["Supplies", "Board"]


@pytest.mark.parametrize("make", [_icon_button, lambda: Icon("star"), lambda: Row([Text("3 items")])])
def test_a_label_after_visible_false_is_not_read(nuiitivet_app: Any, make: Callable[[], Widget]) -> None:
    shown = State(False)
    app = nuiitivet_app(Column([make().modifier(visible(shown) | semantics(label="Hidden"))]), size=SIZE)
    assert _said(app.window.semantics_tree()) == []

    shown.value = True
    assert [label for _role, label in _said(app.window.semantics_tree())] == ["Hidden"]


def test_a_label_on_a_blocked_subtree_is_not_read_in_either_order(nuiitivet_app: Any) -> None:
    for modifier in (
        semantics(label="Preview") | block_focus_traversal(),
        block_focus_traversal() | semantics(label="Preview"),
    ):
        assert _said(_tree(nuiitivet_app, Row([Text("a")]).modifier(modifier))) == []


# --- the focus a modifier gives a widget ---------------------------------------


_FOCUSABLE: dict[str, MakeModifier] = {
    "after": lambda: focusable() | semantics(label="Star"),
    "before": lambda: semantics(label="Star") | focusable(),
    "past-another-wrapper": lambda: focusable() | tooltip(Tooltip("Hint")) | semantics(label="Star"),
    "between-two-wrappers": lambda: hoverable(lambda _hovered: None) | semantics(label="Star") | focusable(),
}


@pytest.mark.parametrize("modifier", list(_FOCUSABLE.values()), ids=list(_FOCUSABLE))
@pytest.mark.parametrize(
    ("make", "role"),
    [
        pytest.param(lambda: Icon("star"), SemanticsRole.GROUP, id="icon"),
        pytest.param(lambda: Text("5"), SemanticsRole.TEXT, id="text"),
        pytest.param(lambda: Row([Text("5"), Icon("star")]), SemanticsRole.GROUP, id="row"),
    ],
)
def test_the_entry_of_a_focusable_widget_is_focused_and_takes_the_focus(
    nuiitivet_app: Any, modifier: MakeModifier, make: Callable[[], Widget], role: SemanticsRole
) -> None:
    app = nuiitivet_app(
        Column([Button("Other", on_click=lambda: None), make().modifier(modifier())]),
        size=SIZE,
    )
    window = app.window
    entry = _entries(window.semantics_tree())[1]
    assert (entry.semantics.role, entry.semantics.label) == (role, "Star")
    assert entry.actions == {SemanticsAction.FOCUS}

    assert window.perform_semantics_action(entry.id, SemanticsAction.FOCUS) is True
    assert window.semantics_tree().focus == entry.id


@pytest.mark.parametrize("make", [_FOCUSABLE["between-two-wrappers"], lambda: tooltip(Tooltip("Hint")) | focusable()])
def test_focusable_after_a_wrapper_reports_the_control_from_the_first_tab(
    nuiitivet_app: Any, make: MakeModifier
) -> None:
    app = nuiitivet_app(Column([_icon_button().modifier(make() | semantics(label="Star"))]), size=SIZE)
    app.key("tab")
    tree = app.window.semantics_tree()

    (entry,) = _entries(tree)
    assert (entry.semantics.role, entry.semantics.label) == (SemanticsRole.BUTTON, "Star")
    assert tree.focus == entry.id


def test_a_focusable_text_in_a_labelled_row_is_an_entry_of_its_own(nuiitivet_app: Any) -> None:
    star = Text("5").modifier(focusable() | semantics(label="5 stars"))
    app = nuiitivet_app(Column([Row([star, Text("of 5")]).modifier(semantics(label="Rating"))]), size=SIZE)
    app.key("tab")
    tree = app.window.semantics_tree()

    (row,) = _entries(tree)
    assert _said(tree, row.id) == [(SemanticsRole.TEXT, "5 stars")]
    assert tree.focus == row.children[0]


def test_a_role_and_a_label_after_focusable_make_a_focusable_button(nuiitivet_app: Any) -> None:
    app = nuiitivet_app(
        Column([Icon("star").modifier(focusable() | semantics(label="Star", role=SemanticsRole.BUTTON))]), size=SIZE
    )
    app.key("tab")
    tree = app.window.semantics_tree()

    (entry,) = _entries(tree)
    assert entry.semantics.role is SemanticsRole.BUTTON
    assert entry.actions == {SemanticsAction.FOCUS}
    assert tree.focus == entry.id


@pytest.mark.parametrize("disabled", [False, True])
def test_a_focusable_around_a_labelled_field_reports_the_field(nuiitivet_app: Any, disabled: bool) -> None:
    # focusable() gives a text field a Tab stop beside the field's own.
    field = TextField(State(""), disabled=disabled).modifier(focusable() | semantics(label="City"))
    app = nuiitivet_app(Column([field]), size=SIZE)
    app.key("tab")
    tree = app.window.semantics_tree()

    (entry,) = _entries(tree)
    assert (entry.semantics.role, entry.semantics.label) == (SemanticsRole.TEXT_FIELD, "City")
    assert tree.focus == entry.id


@pytest.mark.parametrize(
    "modifier",
    [
        lambda: block_focus_traversal() | focusable() | semantics(label="Rating"),
        lambda: semantics(label="Rating") | block_focus_traversal() | focusable(),
    ],
    ids=["after", "before"],
)
@pytest.mark.parametrize(
    ("make", "role"),
    [
        pytest.param(lambda: Row([Text("5"), _icon_button()]), SemanticsRole.GROUP, id="row"),
        pytest.param(_icon_button, SemanticsRole.BUTTON, id="button"),
        pytest.param(
            lambda: HorizontalSlider(value=0.5), SemanticsRole.SLIDER, id="slider"
        ),
        pytest.param(
            lambda: HorizontalRangeSlider(value_start=0.1, value_end=0.9), SemanticsRole.GROUP, id="range-slider"
        ),
    ],
)
def test_a_blocked_widget_made_one_tab_stop_is_read_by_its_label(
    nuiitivet_app: Any, make: Callable[[], Widget], role: SemanticsRole, modifier: MakeModifier
) -> None:
    other = Button("Other", on_click=lambda: None)
    window = nuiitivet_app(Column([other, make().modifier(modifier())]), size=SIZE).window
    entry = _entries(window.semantics_tree())[1]

    assert (entry.semantics.role, entry.semantics.label) == (role, "Rating")
    assert entry.children == ()
    assert entry.actions == {SemanticsAction.FOCUS}
    assert window.perform_semantics_action(entry.id, SemanticsAction.FOCUS) is True
    assert window._focused_node in window._collect_focus_nodes()
    assert window.semantics_tree().focus == entry.id


@pytest.mark.parametrize(
    "modifier",
    [
        lambda: visible(False) | focusable() | semantics(label="Hidden"),
        lambda: semantics(label="Hidden") | visible(False) | focusable(),
        lambda: visible(False) | block_focus_traversal() | focusable() | semantics(label="Hidden"),
    ],
)
def test_a_hidden_widget_is_not_read_for_a_focusable_around_it(nuiitivet_app: Any, modifier: MakeModifier) -> None:
    assert _said(_tree(nuiitivet_app, _icon_button().modifier(modifier()))) == []


@pytest.mark.parametrize(
    "make",
    [
        lambda: IconButton("close", on_click=lambda: None, disabled=True),
        lambda: TextField(State(""), disabled=True),
    ],
    ids=["icon-button", "text-field"],
)
def test_a_disabled_control_made_a_tab_stop_takes_the_focus_and_nothing_else(
    nuiitivet_app: Any, make: Callable[[], Widget]
) -> None:
    control = make().modifier(opacity(0.9) | focusable() | semantics(label="Close"))
    window = nuiitivet_app(Column([control]), size=SIZE).window
    (entry,) = _entries(window.semantics_tree())

    assert entry.semantics.disabled is True
    assert entry.actions == {SemanticsAction.FOCUS}
    assert window.perform_semantics_action(entry.id, SemanticsAction.FOCUS) is True
    assert window.semantics_tree().focus == entry.id


def test_a_handle_of_a_disabled_range_slider_takes_no_focus_from_a_wrapper(nuiitivet_app: Any) -> None:
    slider = HorizontalRangeSlider(value_start=0.1, value_end=0.9, disabled=True)
    tree = _tree(nuiitivet_app, slider.modifier(opacity(0.9) | focusable() | semantics(label="Price")))

    (group,) = _entries(tree)
    assert group.actions == {SemanticsAction.FOCUS}
    assert [entry.actions for entry in _entries(tree, group.id)] == [frozenset(), frozenset()]


@pytest.mark.parametrize("disabled", [False, True])
def test_a_text_made_one_stop_names_its_button_disabled_or_not(nuiitivet_app: Any, disabled: bool) -> None:
    text = Text("5").modifier(block_focus_traversal() | focusable())
    button = Clickable(child=text, on_click=lambda: None, disabled=disabled)

    assert _said(_tree(nuiitivet_app, button)) == [(SemanticsRole.BUTTON, "5")]


def test_a_hidden_text_is_not_part_of_the_name_of_what_blocks_it(nuiitivet_app: Any) -> None:
    def row() -> Widget:
        return Row([Text("Save"), Text("secret").modifier(visible(False))])

    disabled = Clickable(child=row(), on_click=lambda: None, disabled=True)
    one_stop = row().modifier(semantics(role=SemanticsRole.BUTTON) | block_focus_traversal() | focusable())

    for widget in (disabled, one_stop):
        assert _said(_tree(nuiitivet_app, widget)) == [(SemanticsRole.BUTTON, "Save")]


def test_a_focusable_text_in_a_labelled_row_of_a_button_has_no_entry(nuiitivet_app: Any) -> None:
    row = Row([Text("5").modifier(focusable()), Text("stars")]).modifier(semantics(label="Five stars"))
    tree = _tree(nuiitivet_app, Clickable(child=row, on_click=lambda: None))

    (button,) = _entries(tree)
    assert _said(tree, button.id) == [(SemanticsRole.GROUP, "Five stars")]
    assert _entries(tree, button.id)[0].children == ()


def test_a_focusable_text_still_names_the_button_around_it(nuiitivet_app: Any) -> None:
    button = Clickable(child=Row([Text("5").modifier(focusable()), Text("stars")]), on_click=lambda: None)
    tree = _tree(nuiitivet_app, button)

    (entry,) = _entries(tree)
    assert (entry.semantics.role, entry.semantics.label) == (SemanticsRole.BUTTON, "5 stars")
    assert entry.children == ()


def test_a_focusable_row_with_no_label_leaves_the_focus_to_what_holds_it(nuiitivet_app: Any) -> None:
    row = Row([Text("5")]).modifier(focusable())
    app = nuiitivet_app(Column([Column([row]).modifier(semantics(label="Rating"))]), size=SIZE)
    app.key("tab")
    tree = app.window.semantics_tree()

    (group,) = _entries(tree)
    assert group.semantics.label == "Rating"
    assert tree.focus == group.id


@pytest.mark.parametrize(
    ("modifier", "name"),
    [
        (lambda: visible(False) | stick(Text("3")), "3 Mail"),
        (lambda: visible(False) | stick(Text("3")) | hoverable(), "3 Mail"),
        (lambda: visible(True) | stick(Text("3")), "secret 3 Mail"),
        (lambda: stick(Text("3")) | visible(False), "Mail"),
        (lambda: visible(False) | hoverable(), "Mail"),
    ],
    ids=["badge_outside", "badge_inside_another_wrapper", "shown", "badge_hidden_too", "no_badge"],
)
def test_a_badge_on_a_hidden_text_is_part_of_a_disabled_buttons_name(
    nuiitivet_app: Any, modifier: MakeModifier, name: str
) -> None:
    row = Row([Text("secret").modifier(modifier()), Text("Mail")])
    button = Clickable(child=row, on_click=lambda: None, disabled=True)

    assert _said(_tree(nuiitivet_app, button)) == [(SemanticsRole.BUTTON, name)]
