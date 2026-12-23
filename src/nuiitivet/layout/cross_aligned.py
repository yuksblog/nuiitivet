from __future__ import annotations

from nuiitivet.widgeting.paint_replay import replay_safe
import logging
from typing import Optional, Tuple

from nuiitivet.rendering.padding import PaddingLike
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once_per_exc
from nuiitivet.widgeting.unlaid_child import warn_child_without_rect

from ..widgeting.widget import Widget
from ..widgeting.widget_children import ChildContainerMixin
from .measure import preferred_size as measure_preferred_size


_logger = logging.getLogger(__name__)


class CrossAligned(Widget):
    """Layout wrapper that overrides cross-axis alignment in Row/Column.

    This sets `cross_align` metadata on the wrapper. Row/Column may read
    this to override their `cross_alignment` for this child only.
    """

    def __init__(
        self,
        child: Optional[Widget],
        alignment: str,
        *,
        padding: PaddingLike = 0,
        key: Optional[str] = None,
    ) -> None:
        """Initialize the CrossAligned wrapper.

        Args:
            child: The child widget to wrap.
            alignment: The cross-axis alignment to apply to this child.
                One of "start", "center" or "end".
            padding: Insets from the allocated rect to the child.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(
            width=child.width_sizing if child is not None else None,
            height=child.height_sizing if child is not None else None,
            padding=padding,
            max_children=1,
            overflow_policy="replace_last",
            key=key,
        )
        self.cross_align = str(alignment)
        if child is not None:
            self.add_child(child)

    def add_child(self, w: "Widget") -> None:
        ChildContainerMixin.add_child(self, w)

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        l, t, r, b = self.padding
        if not self.children:
            return (l + r, t + b)
        inner_w = None if max_width is None else max(0, int(max_width) - l - r)
        inner_h = None if max_height is None else max(0, int(max_height) - t - b)
        w, h = measure_preferred_size(self.children[0], max_width=inner_w, max_height=inner_h)
        return (int(w) + l + r, int(h) + t + b)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        if not self.children:
            return
        child = self.children[0]
        cx, cy, cw, ch = self.content_rect(0, 0, width, height)
        child.layout(cw, ch)
        child.set_layout_rect(cx, cy, cw, ch)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        self.set_last_rect(x, y, width, height)
        if not self.children:
            return

        child = self.children[0]
        rect = child.layout_rect
        if rect is None:
            if __debug__:
                warn_child_without_rect(child)
            self._take_paint_hints()
            return
        rel_x, rel_y, child_w, child_h = rect
        abs_x = x + int(rel_x)
        abs_y = y + int(rel_y)

        try:
            child.set_last_rect(abs_x, abs_y, child_w, child_h)
            self._pass_paint_hints(child)
            child.paint(canvas, abs_x, abs_y, child_w, child_h)
        except Exception as exc:
            owner = type(child).__name__
            exception_once_per_exc(
                _logger, f"cross_aligned_child_paint_exc:{owner}", "CrossAligned child paint failed (child=%s)", owner
            )
            report_contained(exc, owner=owner, site="paint()")

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        if not self.children:
            return super().paint_outsets()
        child = self.children[0]
        try:
            return child.paint_outsets()
        except Exception as exc:
            owner = type(child).__name__
            exception_once_per_exc(
                _logger,
                f"cross_aligned_child_paint_outsets_exc:{owner}",
                "CrossAligned child paint_outsets failed (child=%s)",
                owner,
            )
            report_contained(exc, owner=owner, site="paint_outsets()")
            return super().paint_outsets()


__all__ = ["CrossAligned"]
