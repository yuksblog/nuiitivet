"""Where a subtree's paint lands, for a layer that must cover it."""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any, List, Optional, Tuple

from nuiitivet.common.logging_once import exception_once

from .widget_builder import BuilderHostMixin

if TYPE_CHECKING:
    from .widget import Widget


_logger = logging.getLogger(__name__)

PaintBounds = Tuple[float, float, float, float]

# Past this many widgets the walk costs more than the full-clip layer it saves.
_WALK_BUDGET = 64


def subtree_paint_bounds(widget: "Widget", x: float, y: float, width: float, height: float) -> Optional[PaintBounds]:
    """Return ``(left, top, right, bottom)`` of what ``widget`` and its descendants paint at this rect.

    Each widget counts at its layout rect, grown by how far its pixels reach
    past it. ``None`` when that is unknown: a widget cannot say or paints a
    child displaced, a descendant has no layout rect, or the subtree holds
    more than 64 widgets.

    Args:
        widget: The widget painted at the rect.
        x: The left edge of the rect.
        y: The top edge of the rect.
        width: The rect width.
        height: The rect height.
    """
    budget = [_WALK_BUDGET]
    try:
        return _reach(widget, x, y, width, height, budget)
    except Exception:
        exception_once(_logger, "subtree_paint_bounds_exc", "Walking a subtree for its paint bounds failed")
        return None


def _reach(
    widget: "Widget", x: float, y: float, width: float, height: float, budget: List[int]
) -> Optional[PaintBounds]:
    budget[0] -= 1
    outsets = widget._drawn_outsets() if budget[0] >= 0 else None
    if outsets is None:
        return None
    out_l, out_t, out_r, out_b = outsets
    left, top, right, bottom = x - out_l, y - out_t, x + width + out_r, y + height + out_b
    for child in _painted_children(widget):
        rect = child.layout_rect
        if rect is None:
            return None
        child_x, child_y, child_w, child_h = rect
        reach = _reach(child, x + child_x, y + child_y, child_w, child_h, budget)
        if reach is None:
            return None
        left, top = min(left, reach[0]), min(top, reach[1])
        right, bottom = max(right, reach[2]), max(bottom, reach[3])
    return (left, top, right, bottom)


def _painted_children(widget: "Widget") -> List["Widget"]:
    children = list(widget.children)
    built = widget._built if isinstance(widget, BuilderHostMixin) else None
    if built is not None and built is not widget and built not in children:
        children.append(built)
    return children


Outsets = Tuple[int, int, int, int]
# The rect size a paint was given, the widget's paint generation then, and how far the paint reached past the rect.
KeptReach = Tuple[Tuple[int, int], int, Outsets]


class DrawnReach:
    """Collects how far one paint draws past the rect it was given.

    A widget whose drawing outside its rect varies with its content, such as
    text it draws itself, starts one per paint, adds each rect it draws, keeps
    :meth:`kept`, and answers ``_drawn_outsets()`` with :func:`drawn_outsets`.
    What is kept lapses when the widget or a descendant invalidates, or when
    the widget's size changes.

    Args:
        widget: The widget that paints.
        x: The left edge of the rect the paint was given.
        y: The top edge of the rect.
        width: The rect width.
        height: The rect height.
    """

    __slots__ = ("_generation", "_rect", "_left", "_top", "_right", "_bottom")

    def __init__(self, widget: "Widget", x: float, y: float, width: float, height: float) -> None:
        self._generation = widget._paint_generation
        self._rect = (x, y, width, height)
        self._left, self._top, self._right, self._bottom = x, y, x + width, y + height

    def add(self, left: float, top: float, right: float, bottom: float) -> None:
        """Count a rect the paint drew, in the same coordinates as the paint's rect.

        Args:
            left: The drawn rect's left edge.
            top: The drawn rect's top edge.
            right: The drawn rect's right edge.
            bottom: The drawn rect's bottom edge.
        """
        self._left, self._top = min(self._left, left), min(self._top, top)
        self._right, self._bottom = max(self._right, right), max(self._bottom, bottom)

    def add_blob(self, blob: Any, x: float, y: float) -> None:
        """Count a text blob drawn with its origin at ``(x, y)``.

        Args:
            blob: The text blob, as ``make_text_blob`` returns it.
            x: The x passed to ``drawTextBlob``.
            y: The baseline passed to ``drawTextBlob``.
        """
        rect = blob.bounds()
        self.add(x + rect.fLeft, y + rect.fTop, x + rect.fRight, y + rect.fBottom)

    def kept(self) -> KeptReach:
        """The rect size, the paint generation and the outsets this paint reached."""
        x, y, width, height = self._rect
        reach = (x - self._left, y - self._top, self._right - x - width, self._bottom - y - height)
        left, top, right, bottom = (max(0, math.ceil(value)) for value in reach)
        return ((int(width), int(height)), self._generation, (left, top, right, bottom))


def drawn_outsets(widget: "Widget", kept: Optional[KeptReach]) -> Optional[Outsets]:
    """Combine ``widget``'s ``paint_outsets()`` with what its last paint reached, kept by :class:`DrawnReach`.

    ``None`` when nothing is kept for the size of ``widget``'s layout rect, or
    ``widget`` invalidated since.

    Args:
        widget: The widget that painted.
        kept: What :meth:`DrawnReach.kept` returned for its last paint.
    """
    rect = widget.layout_rect
    if rect is None or kept is None or kept[0] != (rect[2], rect[3]) or kept[1] != widget._paint_generation:
        return None
    own, drawn = widget.paint_outsets(), kept[2]
    return (max(own[0], drawn[0]), max(own[1], drawn[1]), max(own[2], drawn[2]), max(own[3], drawn[3]))


__all__ = ["DrawnReach", "drawn_outsets", "subtree_paint_bounds"]
