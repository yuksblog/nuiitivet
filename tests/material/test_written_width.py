"""A width given to a Material widget that builds its content is the outer width, the padding included."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.row import Row
from nuiitivet.layout.stack import Stack
from nuiitivet.material.card import Card
from nuiitivet.material.dialogs import BasicDialog
from nuiitivet.material.dropdown_field import DropdownField, DropdownOption
from nuiitivet.material.search import DockedSearchBar, SearchBar
from nuiitivet.material.tooltip_widgets import RichTooltip, Tooltip
from nuiitivet.modifiers import on_mount, on_unmount, opacity
from nuiitivet.observable import State
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import ComposableWidget, Widget

_WINDOW = 900
_PAD = 16

Make = Callable[..., ComposableWidget]

_SIZED: Dict[str, Make] = {
    "Card": lambda **kw: Card(Container(width=20, height=20), **kw),
    "DockedSearchBar": lambda **kw: DockedSearchBar(content=Container(), **kw),
    "DropdownField": lambda **kw: DropdownField([DropdownOption("a", "A")], **kw),
    "RichTooltip": lambda **kw: RichTooltip("text", **kw),
    "SearchBar": lambda **kw: SearchBar(**kw),
    "Tooltip": lambda **kw: Tooltip("text", **kw),
}
# A dialog takes a number alone.
_ALL: Dict[str, Make] = {**_SIZED, "BasicDialog": lambda **kw: BasicDialog(title="Title", **kw)}

_every_widget = pytest.mark.parametrize("make", list(_ALL.values()), ids=list(_ALL))
_every_sized = pytest.mark.parametrize("make", list(_SIZED.values()), ids=list(_SIZED))
_every_padding = pytest.mark.parametrize("padding", [0, _PAD])

_HOLDERS: Dict[str, Callable[[Widget], Widget]] = {
    "Row": lambda widget: Row([widget], width="wt"),
    "Column": lambda widget: Column([widget], width="wt"),
    "Container": lambda widget: Container(widget, width="wt", height="wt"),
    "Row, opacity": lambda widget: Row([widget.modifier(opacity(0.5))], width="wt"),
}
_every_holder = pytest.mark.parametrize("hold", list(_HOLDERS.values()), ids=list(_HOLDERS))


def _width(widget: Widget) -> int:
    rect = widget.layout_rect
    assert rect is not None
    return rect[2]


def _widths(widget: ComposableWidget, hold: Callable[[Widget], Widget] = _HOLDERS["Row"]) -> Tuple[int, int]:
    """The width of ``widget``, and of what it built."""
    with AppHarness(lambda: hold(widget), size=(_WINDOW, 700)) as app:
        app.settle()
        built = widget.built_child
        # A Card builds itself: its padding is its own.
        inner = _width(built) if built is not None and built is not widget else _width(widget) - 2 * widget.padding[0]
        return (_width(widget), inner)


@_every_widget
@_every_holder
@_every_padding
def test_a_width_in_dp_holds_the_padding(make: Make, hold: Callable[[Widget], Widget], padding: int) -> None:
    assert _widths(make(width=300, padding=padding), hold) == (300, 300 - 2 * padding)


@_every_sized
@_every_holder
@_every_padding
def test_a_weight_fills_the_parent(make: Make, hold: Callable[[Widget], Widget], padding: int) -> None:
    assert _widths(make(width="wt", padding=padding), hold) == (_WINDOW, _WINDOW - 2 * padding)


@_every_sized
@_every_holder
@_every_padding
def test_a_state_moves_the_outer_width(make: Make, hold: Callable[[Widget], Widget], padding: int) -> None:
    width: State[Any] = State(300)
    widget = make(width=width, padding=padding)
    with AppHarness(lambda: hold(widget), size=(_WINDOW, 700)) as app:
        app.settle()
        assert _width(widget) == 300
        width.value = 350
        app.settle()
        assert _width(widget) == 350


# Not RichTooltip: its least width takes in the padding.
@pytest.mark.parametrize("width", [None, "auto"])
@pytest.mark.parametrize("name", ["Card", "DockedSearchBar", "DropdownField", "SearchBar", "Tooltip"])
def test_a_padding_lies_around_the_content_with_no_width_given(name: str, width: Any) -> None:
    bare, content = _widths(_SIZED[name](width=width))
    assert bare == content
    assert _widths(_SIZED[name](width=width, padding=_PAD)) == (content + 2 * _PAD, content)


@_every_padding
def test_the_default_width_of_a_dropdown_field_is_its_outer_width(padding: int) -> None:
    assert _widths(_SIZED["DropdownField"](padding=padding)) == (200, 200 - 2 * padding)


def test_a_dropdown_field_told_no_width_is_as_wide_as_its_text_field() -> None:
    assert _widths(_SIZED["DropdownField"](width=None))[0] > 200


def test_a_padding_lies_around_the_surface_of_a_dialog_given_no_width() -> None:
    dialog = BasicDialog(title="Title", padding=_PAD)
    assert _widths(dialog) == (280 + 2 * _PAD, 280)
    assert dialog.width == 280.0


@pytest.mark.parametrize("name", ["DockedSearchBar", "DropdownField", "SearchBar"])
@_every_padding
def test_a_field_shrinks_to_a_narrower_parent(name: str, padding: int) -> None:
    widget = _SIZED[name](width=_WINDOW + 100, padding=padding)
    assert _widths(widget, lambda field: Stack([field])) == (_WINDOW, _WINDOW - 2 * padding)


def _dialog_height(dialog: BasicDialog, *, then_width: Optional[float] = None) -> int:
    with AppHarness(lambda: Row([dialog]), size=(_WINDOW, 1200)) as app:
        app.settle()
        if then_width is not None:
            dialog.width = then_width
            app.settle()
        rect = dialog.layout_rect
        assert rect is not None
        return rect[3]


def test_the_text_of_a_padded_dialog_is_measured_at_the_width_it_gets() -> None:
    padded = BasicDialog("Title", "word " * 60, width=400, padding=60)
    bare = BasicDialog("Title", "word " * 60, width=280)
    assert _dialog_height(padded) == _dialog_height(bare) + 120


def test_a_width_assigned_to_a_shown_dialog_changes_its_height_too() -> None:
    changed = _dialog_height(BasicDialog("Title", "word " * 60), then_width=560)
    assert changed == _dialog_height(BasicDialog("Title", "word " * 60, width=560))


@pytest.mark.parametrize(
    ("wrap", "band"),
    [(lambda surface: Container(surface, padding=10), 20), (lambda surface: surface.modifier(opacity(0.9)), 0)],
    ids=["Container", "opacity"],
)
def test_a_width_assigned_reaches_the_surface_a_subclass_wraps(wrap: Callable[[Widget], Widget], band: int) -> None:
    class Wrapped(BasicDialog):
        def build(self) -> Widget:
            return wrap(super().build())

    dialog = Wrapped("Title", "word " * 60)
    height = _dialog_height(dialog, then_width=560)
    assert height == _dialog_height(BasicDialog("Title", "word " * 60, width=560 - band)) + band
    assert dialog._surface is not None and _width(dialog._surface) == 560 - band


def test_a_width_assigned_to_a_shown_dialog_keeps_its_actions_mounted() -> None:
    seen: List[str] = []
    action = Container(width=20, height=20).modifier(
        on_mount(lambda: seen.append("mount")) | on_unmount(lambda: seen.append("unmount"))
    )
    dialog = BasicDialog(title="Title", actions=[action])
    with AppHarness(lambda: Row([dialog]), size=(_WINDOW, 700)) as app:
        app.settle()
        dialog.width = 560
        app.settle()
        assert seen == ["mount"]


def test_a_shown_dialog_whose_width_is_taken_away_has_the_surface_of_one_given_none() -> None:
    dialog = BasicDialog(title="Title", width=300, padding=_PAD)
    with AppHarness(lambda: Row([dialog]), size=(_WINDOW, 700)) as app:
        app.settle()
        assert _width(dialog) == 300
        dialog.width_sizing = None  # type: ignore[assignment]
        app.settle()
        assert _width(dialog) == 280 + 2 * _PAD


def test_a_width_assigned_to_a_dialog_is_its_outer_width() -> None:
    dialog = BasicDialog(title="Title", padding=_PAD)
    dialog.width = 400
    assert _widths(dialog) == (400, 400 - 2 * _PAD)
    assert dialog.width == 400.0
