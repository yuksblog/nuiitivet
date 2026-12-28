"""Whether a padding drag previews the widget growing outward, as layout answers it."""

from __future__ import annotations

from typing import Callable, List

import pytest

from nuiitivet.dev import spacing
from nuiitivet.layout.container import Container
from nuiitivet.layout.cross_aligned import CrossAligned
from nuiitivet.layout.row import Row
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import ComposableWidget, Widget


class _Built(ComposableWidget):
    def build(self) -> Widget:
        return Container(width=50, height=20)


def _grows(node: Widget) -> List[bool]:
    with AppHarness(lambda: Row([node]), size=(300, 200)) as app:
        app.settle()
        return [spacing.grows(node, side) for side in ("left", "top")]


@pytest.mark.parametrize("padding", [0, 8])
@pytest.mark.parametrize(
    "make",
    [lambda pad: _Built(padding=pad), lambda pad: CrossAligned(Container(width=50, height=20), "center", padding=pad)],
    ids=["ComposableWidget", "CrossAligned"],
)
def test_a_size_read_from_the_content_grows_with_the_padding(make: Callable[[int], Widget], padding: int) -> None:
    assert _grows(make(padding)) == [True, True]


def test_a_size_fixed_on_the_widget_keeps_its_extent() -> None:
    assert _grows(_Built(width=80, padding=8)) == [False, True]
    assert _grows(Container(width=80, height=20, padding=8)) == [False, False]
