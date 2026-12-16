"""The date picker's day cell and year chip draw the standard focus ring while it shows."""

import pytest

from nuiitivet.material.date_picker import _DayCell, _YearChip
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.material.styles.date_picker_style import CalendarStyle, ModalDatePickerStyle
from nuiitivet.rendering.skia import make_raster_surface
from nuiitivet.widgets.interaction import FocusNode, FocusSource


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
