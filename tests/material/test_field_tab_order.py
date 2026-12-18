"""Tab moves through a field in reading order: leading icon, then the text, then trailing icon."""

from __future__ import annotations

from typing import Any, Callable, Optional

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.material.buttons import IconButton
from nuiitivet.material.search import DockedSearchBar, SearchBar
from nuiitivet.material.text import Text
from nuiitivet.material.text_fields import TextField
from nuiitivet.widgeting.widget import Widget


def _noop() -> None:
    pass


def _text_field() -> TextField:
    return TextField(
        "abc",
        label="Label",
        leading_icon="person",
        on_tap_leading_icon=_noop,
        trailing_icon="close",
        on_tap_trailing_icon=_noop,
        width=280,
    )


def _search_bar() -> SearchBar:
    return SearchBar(
        placeholder="Search",
        on_tap_leading_icon=_noop,
        trailing_icon="close",
        on_tap_trailing_icon=_noop,
        width=440,
    )


def _parts(field: Widget) -> tuple[Widget, Widget, Widget]:
    """Return the field's leading icon, editable text and trailing icon."""
    host: Any = field if isinstance(field, TextField) else field._core  # type: ignore[attr-defined]
    leading, editable, trailing = host.leading_icon, host._editable, host.trailing_icon
    assert isinstance(leading, IconButton)
    assert isinstance(trailing, IconButton)
    return (leading, editable, trailing)


def _focused_owner(app: Any) -> Optional[object]:
    node = app.window._focused_node
    return None if node is None else node.owner


def _mount(nuiitivet_app: Any, field: Widget) -> tuple[Any, IconButton, IconButton]:
    before = IconButton("add", on_click=_noop, key="before")
    after = IconButton("add", on_click=_noop, key="after")
    app = nuiitivet_app(Column([before, field, after], padding=10, gap=8), size=(480, 400))
    return app, before, after


@pytest.mark.parametrize("build", [_text_field, _search_bar], ids=["TextField", "SearchBar"])
def test_tab_reaches_leading_icon_then_text_then_trailing_icon(
    nuiitivet_app: Any, build: Callable[[], Widget]
) -> None:
    field = build()
    app, before, after = _mount(nuiitivet_app, field)
    leading, editable, trailing = _parts(field)

    order = []
    for _ in range(5):
        app.key("tab")
        order.append(_focused_owner(app))

    assert order == [before, leading, editable, trailing, after]


@pytest.mark.parametrize("build", [_text_field, _search_bar], ids=["TextField", "SearchBar"])
def test_shift_tab_reaches_trailing_icon_then_text_then_leading_icon(
    nuiitivet_app: Any, build: Callable[[], Widget]
) -> None:
    field = build()
    app, before, after = _mount(nuiitivet_app, field)
    leading, editable, trailing = _parts(field)
    for _ in range(5):
        app.key("tab")
    assert _focused_owner(app) is after

    order = []
    for _ in range(4):
        app.key("tab", ["shift"])
        order.append(_focused_owner(app))

    assert order == [trailing, editable, leading, before]


def _docked_search_bar() -> DockedSearchBar:
    return DockedSearchBar(
        placeholder="Search",
        content=Text("Results"),
        on_tap_leading_icon=_noop,
        trailing_icon="close",
        on_tap_trailing_icon=_noop,
        width=440,
    )


def _close_container(app: Any, bar: DockedSearchBar) -> None:
    """Close the open container, leaving the text focused."""
    bar.is_open.value = False
    app.settle()


# While the container is open, Tab stays inside it, so each test closes it before
# moving on from the text.


def test_docked_search_bar_tab_reaches_the_text_before_the_trailing_icon(nuiitivet_app: Any) -> None:
    bar = _docked_search_bar()
    app, before, after = _mount(nuiitivet_app, bar)
    leading, editable, trailing = _parts(bar)

    order = []
    for _ in range(3):
        app.key("tab")
        order.append(_focused_owner(app))
    assert order == [before, leading, editable]
    assert bar.is_open.value

    _close_container(app, bar)
    assert _focused_owner(app) is editable
    order = []
    for _ in range(2):
        app.key("tab")
        order.append(_focused_owner(app))
    assert order == [trailing, after]


def test_docked_search_bar_shift_tab_reaches_the_text_before_the_leading_icon(nuiitivet_app: Any) -> None:
    bar = _docked_search_bar()
    app, before, after = _mount(nuiitivet_app, bar)
    leading, editable, trailing = _parts(bar)
    for _ in range(3):
        app.key("tab")
    _close_container(app, bar)
    app.key("tab")
    app.key("tab")
    assert _focused_owner(app) is after

    order = []
    for _ in range(2):
        app.key("tab", ["shift"])
        order.append(_focused_owner(app))
    assert order == [trailing, editable]

    _close_container(app, bar)
    order = []
    for _ in range(2):
        app.key("tab", ["shift"])
        order.append(_focused_owner(app))
    assert order == [leading, before]
