"""A lazy container builds a view of light rows well inside a frame's share for layout."""

from __future__ import annotations

from time import perf_counter
from typing import List

from nuiitivet.layout.column import Column
from nuiitivet.layout.layout_utils import LAYOUT_SHARE
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.runtime.pointer import PointerCaptureManager
from nuiitivet.widgeting.frame_clock import DEFAULT_FRAME_INTERVAL
from nuiitivet.widgets.box import Box

_ROUNDS = 7
_ROWS_IN_VIEW = 5


class _App:
    def __init__(self) -> None:
        self._pointer_capture_manager = PointerCaptureManager()

    def invalidate(self, immediate: bool = False) -> None:
        del immediate


def test_a_view_of_light_rows_is_built_within_the_layout_share_of_a_frame() -> None:
    built: List[int] = []

    def builder(item: int, index: int) -> Box:
        built.append(index)
        return Box(width=Sizing.fixed(60), height=Sizing.fixed(20))

    column = Column.lazy(list(range(10_000)), builder, item_height=20)
    scroller = VerticalScrollable(column, width=200, height=100)
    scroller.mount(_App())
    scroller.layout(200, 100)

    seconds: List[float] = []
    for round_ in range(1, _ROUNDS + 1):
        before = len(built)
        scroller._controller.scroll_to(round_ * 2000)  # a view no earlier round built
        started = perf_counter()
        scroller.layout(200, 100)  # no frame under way: the pass builds the whole view
        seconds.append(perf_counter() - started)
        assert len(built) - before == _ROWS_IN_VIEW, "the pass measured built one view of rows"

    budget = DEFAULT_FRAME_INTERVAL * LAYOUT_SHARE
    best = min(seconds)
    assert best < budget, (
        f"the fastest of {_ROUNDS} passes took {best * 1000:.2f} ms; "
        f"a 60 Hz frame gives layout {budget * 1000:.2f} ms"
    )
