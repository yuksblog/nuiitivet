"""A weight child of a Row is measured at the width the Row gives it.

A ``"wt"`` child that wraps at that width makes the Row as tall as its lines.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.row import Row
from nuiitivet.material.text import Text
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import Widget

LONG = "a long value that wraps " * 6


def _one_line_height() -> int:
    return Text("label").preferred_size()[1]


async def test_a_wrapping_weight_text_makes_the_row_as_tall_as_its_lines() -> None:
    """The issue's reproduction."""
    root = Column(
        [
            Row([Text("label", width=64), Text(LONG, width="wt", key="in-row")], gap=8, width="wt"),
            Text("next", key="next"),
        ],
        width="wt",
    )
    with AppHarness(root, size=(400, 300)) as app:
        await app.idle()
        in_row = app.get(key="in-row").rect
        following = app.get(key="next").rect
        assert in_row[2] == 400 - 64 - 8
        assert in_row[3] > _one_line_height(), in_row
        assert in_row[3] == Text(LONG).preferred_size(max_width=in_row[2])[1]
        assert following[1] >= in_row[1] + in_row[3]


async def test_a_weight_container_holding_wrapping_text_makes_the_row_as_tall_as_its_lines() -> None:
    root = Column(
        [
            Row(
                [Text("label", width=64), Column([Text(LONG, key="wrapped")], width="wt", key="in-row")],
                gap=8,
                width="wt",
            ),
            Text("next", key="next"),
        ],
        width="wt",
    )
    with AppHarness(root, size=(400, 300)) as app:
        await app.idle()
        in_row = app.get(key="in-row").rect
        wrapped = app.get(key="wrapped").rect
        following = app.get(key="next").rect
        assert in_row[3] > _one_line_height(), in_row
        assert wrapped[3] == in_row[3]
        assert following[1] >= in_row[1] + in_row[3]


def test_the_row_measures_the_wrapped_height_under_its_own_fixed_width() -> None:
    row = Row([Text("label", width=64), Text(LONG, width="wt")], gap=8, width=400)

    assert row.preferred_size() == (400, Text(LONG).preferred_size(max_width=328)[1])


def test_a_row_without_a_wrapping_child_measures_as_before() -> None:
    short = Text("short", width="wt")
    row = Row([Container(width=64, height=10), short, Container(width=30, height=40)], gap=8, width="wt")

    one_line_w, one_line_h = Text("short").preferred_size()
    assert one_line_h < 40
    assert row.preferred_size(max_width=400) == (64 + one_line_w + 30 + 2 * 8, 40)


class _Probe(Container):
    """Records the width constraint of every measure."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self.max_widths: List[Optional[int]] = []

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        self.max_widths.append(max_width)
        return super().preferred_size(max_width=max_width, max_height=max_height)


def test_a_weight_child_that_fits_its_share_is_measured_once() -> None:
    probe = _Probe(width="wt", height=10)
    row: Widget = Row([Container(width=64, height=10), probe], width=400)

    row.preferred_size()
    row.layout(400, 10)

    assert probe.max_widths
    assert all(max_width is None for max_width in probe.max_widths)
