"""A container lays light children out well inside a frame's share for layout."""

from __future__ import annotations

from time import perf_counter
from typing import List

from nuiitivet.layout.column import Column
from nuiitivet.layout.layout_utils import LAYOUT_SHARE, has_pending_layout, layout_frame
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.runtime.pointer import PointerCaptureManager
from nuiitivet.widgeting.frame_clock import DEFAULT_FRAME_INTERVAL
from nuiitivet.widgets.box import Box

_ROUNDS = 7


class _App:
    def __init__(self) -> None:
        self._pointer_capture_manager = PointerCaptureManager()

    def invalidate(self, immediate: bool = False) -> None:
        del immediate


def test_a_column_lays_five_light_children_out_within_the_layout_share_of_a_frame() -> None:
    seconds: List[float] = []
    for _ in range(_ROUNDS):
        boxes = [Box(width=Sizing.fixed(50), height=Sizing.fixed(20)) for _ in range(5)]
        column = Column(boxes)
        column.mount(_App())
        started = perf_counter()
        layout_frame(column, 200, 100, root_pass=True)  # no frame under way: the pass runs to the end
        seconds.append(perf_counter() - started)
        assert all(box.layout_rect is not None for box in boxes)
        assert not has_pending_layout()
        column.unmount()

    budget = DEFAULT_FRAME_INTERVAL * LAYOUT_SHARE
    best = min(seconds)
    assert best < budget, (
        f"the fastest of {_ROUNDS} passes took {best * 1000:.2f} ms; "
        f"a 60 Hz frame gives layout {budget * 1000:.2f} ms"
    )
