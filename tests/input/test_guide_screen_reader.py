"""What a screen reader is told of each case of the screen reader guide, without its fix and with it."""

from __future__ import annotations

from typing import Callable, Optional

import pytest

import nuiitivet.material as nv
from nuiitivet.runtime.semantics_tree import ROOT_ID

Said = tuple[str, Optional[str]]


def _close() -> None:
    pass


def _said(widget: nv.Widget) -> list[Said]:
    """The role and the label of every entry beneath the window's own, in reading order."""
    window = nv.App(nv.Window(content=lambda: nv.Column([widget])))._main_window
    window.app._build_windows()
    root = window.root
    assert root is not None
    root.mount(window)
    root.layout(400, 400)
    tree = window.semantics_tree()

    def walk(entry_id: int) -> list[Said]:
        said: list[Said] = []
        for child in tree.entries[entry_id].children:
            semantics = tree.entries[child].semantics
            said += [(semantics.role.value, semantics.label), *walk(child)]
        return said

    return walk(ROOT_ID)


@pytest.mark.parametrize(
    ("make", "role"),
    [
        (lambda: nv.IconButton("close", on_click=_close), "button"),
        (lambda: nv.IconToggleButton("close"), "button"),
        (lambda: nv.Fab("close", on_click=_close), "button"),
        (lambda: nv.Checkbox(checked=False), "checkbox"),
        (lambda: nv.Switch(checked=False), "switch"),
        (lambda: nv.RadioButton("a", group=nv.State("a")), "radio_button"),
        (lambda: nv.HorizontalSlider(value=30, min_value=0, max_value=100), "slider"),
        (lambda: nv.TextField(value="Ada"), "text_field"),
        (lambda: nv.DropdownField([nv.DropdownOption("Step", 1)], value=1), "combo_box"),
    ],
    ids=[
        "icon-button",
        "icon-toggle-button",
        "fab",
        "checkbox",
        "switch",
        "radio-button",
        "slider",
        "text-field",
        "dropdown-field",
    ],
)
def test_a_control_with_no_text_is_named_by_its_label(make, role: str) -> None:
    assert _said(make()) == [(role, None)]
    assert _said(make().modifier(nv.semantics(label="Close"))) == [(role, "Close")]


def test_the_text_beside_a_labelled_checkbox_is_read_after_it() -> None:
    agree = nv.State(False)
    row = nv.Row(
        children=[
            nv.Checkbox(checked=agree).modifier(nv.semantics(label="Agree")),
            nv.Text("I agree"),
        ],
        gap=8,
    )

    assert _said(row) == [("checkbox", "Agree"), ("text", "I agree")]


def test_the_handles_of_a_range_slider_are_named_lower_first() -> None:
    def slider() -> nv.Widget:
        return nv.HorizontalRangeSlider(value_start=20, value_end=80, min_value=0, max_value=100)

    named = slider().modifier(nv.semantics(label=["Lowest price", "Highest price"]))

    assert _said(slider()) == [("group", None), ("slider", "Range start"), ("slider", "Range end")]
    assert _said(named) == [("group", None), ("slider", "Lowest price"), ("slider", "Highest price")]


def test_an_icon_is_read_once_it_has_a_label_and_a_role() -> None:
    warning = nv.Icon("warning").modifier(nv.semantics(label="Warning", role=nv.SemanticsRole.IMAGE))

    assert _said(nv.Icon("warning")) == []
    assert _said(warning) == [("image", "Warning")]


def test_a_labelled_row_is_read_once_and_keeps_its_button() -> None:
    count = nv.State(2)

    def row() -> nv.Widget:
        return nv.Row(
            children=[
                nv.Icon("shopping_cart"),
                nv.Text(count.map(lambda n: f"{n} items")),
                nv.Button("Pay", on_click=_close),
            ],
            gap=8,
        )

    labelled = row().modifier(nv.semantics(label=count.map(lambda n: f"Cart, {n} items")))
    count.value = 3

    assert _said(row()) == [("text", "3 items"), ("button", "Pay")]
    assert _said(labelled) == [("group", "Cart, 3 items"), ("button", "Pay")]


class _CloseButton(nv.ComposableWidget):
    def __init__(self, on_click: Callable[[], None], label: Optional[str]) -> None:
        super().__init__()
        self._on_click = on_click
        self._label = label

    def build(self) -> nv.Widget:
        return nv.IconButton("close", on_click=self._on_click).modifier(nv.semantics(label=self._label))


def test_a_button_in_a_component_is_named_inside_build() -> None:
    assert _said(_CloseButton(_close, "Close")) == [("button", "Close")]
    assert _said(_CloseButton(_close, None).modifier(nv.semantics(label="Close"))) == [
        ("group", "Close"),
        ("button", None),
    ]
