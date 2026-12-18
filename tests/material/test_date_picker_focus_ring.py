"""The date picker's day cell, year chip and list rows draw the standard focus ring while it shows."""

from typing import Any

import pytest

from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.material.date_picker import _DayCell, _MenuListItem, _YearChip, _YearList
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.material.styles.date_picker_style import CalendarStyle, DatePickerStyle, ModalDatePickerStyle
from nuiitivet.rendering.skia import make_raster_surface
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.interaction import FocusNode, FocusSource

skia = pytest.importorskip("skia", reason="reading the painted pixels needs skia-python")

# The inline picker's year list: rows as wide as its viewport.
_LIST_WIDTH = 300
_LIST_HEIGHT = 240


def _record_focus_ring_calls(widget: InteractiveWidget) -> list[tuple]:
    calls: list[tuple] = []

    def record(canvas, x, y, width, height, radii):
        calls.append((x, y, width, height, radii))

    widget.draw_focus_ring = record  # type: ignore[method-assign]
    return calls


def _focus(widget: InteractiveWidget, source: FocusSource) -> None:
    node = widget.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    node.request_focus(source)


def _paint(widget: InteractiveWidget, width: int, height: int) -> None:
    surface = make_raster_surface(width + 20, height + 20)
    widget.paint(surface.getCanvas(), 10, 10, width, height)


@pytest.mark.parametrize(("source", "rings"), [(FocusSource.KEYBOARD, 1), (FocusSource.POINTER, 0)])
def test_year_chip_rings_its_pill_while_the_focus_ring_shows(source: FocusSource, rings: int) -> None:
    style = ModalDatePickerStyle()
    chip = _YearChip(2026, on_tap=lambda: None, style=style)
    calls = _record_focus_ring_calls(chip)
    width, height = int(style.year_chip_width), int(style.year_chip_height)

    _focus(chip, source)
    _paint(chip, width, height)

    assert len(calls) == rings
    if rings:
        assert calls[0] == (10, 10, width, height, [float(style.year_chip_radius)] * 4)


@pytest.mark.parametrize(("source", "rings"), [(FocusSource.KEYBOARD, 1), (FocusSource.POINTER, 0)])
def test_day_cell_rings_its_state_layer_circle_while_the_focus_ring_shows(source: FocusSource, rings: int) -> None:
    style = CalendarStyle()
    cell = _DayCell(12, on_tap=lambda: None, cell_width=48, style=style)
    calls = _record_focus_ring_calls(cell)
    height = int(style.date_cell_size)

    _focus(cell, source)
    _paint(cell, 48, height)

    assert len(calls) == rings
    if rings:
        radius = float(style.state_layer_size) / 2.0
        cx, cy = 10 + 48 / 2.0, 10 + height / 2.0
        assert calls[0] == (cx - radius, cy - radius, radius * 2.0, radius * 2.0, [radius] * 4)


def _year_list(nuiitivet_app: Any) -> tuple[Any, VerticalScrollable, list[_MenuListItem]]:
    """Mount a year list; return the app, the list's scroller and its rows in order."""
    year_list = _YearList(
        2026, on_select=lambda _y: None, list_height=_LIST_HEIGHT, item_width=_LIST_WIDTH, style=DatePickerStyle()
    )
    app = nuiitivet_app(year_list, size=(_LIST_WIDTH, _LIST_HEIGHT))
    scroller = year_list.built_child
    assert isinstance(scroller, VerticalScrollable)
    return app, scroller, _rows(scroller)


def _rows(widget: Widget) -> list[_MenuListItem]:
    found: list[_MenuListItem] = []
    for child in widget.children_snapshot():
        if isinstance(child, _MenuListItem):
            found.append(child)
        found.extend(_rows(child))
    return found


def _rect(widget: Widget) -> tuple[float, float, float, float]:
    rect = widget.global_visual_rect
    assert rect is not None
    x, y, w, h = rect
    return (float(x), float(y), float(w), float(h))


def _painted_bounds(row: _MenuListItem, width: int, height: int) -> tuple[int, int, int, int]:
    """Paint the row alone; return its painted pixels' bounds relative to its rect, as (left, top, right, bottom)."""
    pad = 10
    surface = skia.Surface(width + pad * 2, height + pad * 2)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorTRANSPARENT)
    row.paint(canvas, pad, pad, width, height)
    alpha = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[:, :, 3]
    rows = [y for y in range(alpha.shape[0]) if alpha[y].any()]
    cols = [x for x in range(alpha.shape[1]) if alpha[:, x].any()]
    return (cols[0] - pad, rows[0] - pad, cols[-1] + 1 - pad, rows[-1] + 1 - pad)


def _assert_ring_inside_the_list(row: _MenuListItem, scroller: VerticalScrollable) -> None:
    x, _y, width, height = _rect(row)
    sx, _sy, scroller_width, _sh = _rect(scroller)
    assert row.should_show_focus_ring
    # The row spans the list from side to side, so its ring must stay inside the row.
    assert (x, width) == (sx, scroller_width)
    assert _painted_bounds(row, int(width), int(height)) == (0, 0, int(width), int(height))
    # Nor does a reveal keep room for it past the row.
    assert row.paint_outsets() == (0, 0, 0, 0)


def test_tab_onto_the_first_year_keeps_its_focus_ring_inside_the_list(nuiitivet_app: Any) -> None:
    app, scroller, rows = _year_list(nuiitivet_app)
    first = rows[0]

    app.key("tab")

    assert first._label == "1976"
    # Nothing above the first row to scroll into: the list's top edge cuts whatever lies past the row.
    assert _rect(first)[1] == _rect(scroller)[1]
    _assert_ring_inside_the_list(first, scroller)


def test_focus_on_the_last_year_keeps_its_focus_ring_inside_the_list(nuiitivet_app: Any) -> None:
    app, scroller, rows = _year_list(nuiitivet_app)
    last = rows[-1]

    _focus(last, FocusSource.KEYBOARD)
    app.settle()

    assert last._label == "2076"
    row_y, row_h = _rect(last)[1], _rect(last)[3]
    scroller_y, scroller_h = _rect(scroller)[1], _rect(scroller)[3]
    assert row_y + row_h == scroller_y + scroller_h
    _assert_ring_inside_the_list(last, scroller)
