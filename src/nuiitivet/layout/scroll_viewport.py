"""ScrollViewport: clipped scrolling surface for Scrollable and related widgets."""

from __future__ import annotations

import logging
from typing import Optional, Tuple, Union

from nuiitivet.common.logging_once import exception_once
from nuiitivet.widgeting.widget import Widget
from nuiitivet.scrolling import ScrollController, ScrollDirection
from nuiitivet.layout.metrics import normalize_padding
from nuiitivet.layout.measure import preferred_size as measure_preferred_size
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.rendering.skia import clip_rect, make_rect
from nuiitivet.widgeting.unlaid_child import warn_child_without_rect


_logger = logging.getLogger(__name__)

#: Accepted ``align`` values for :meth:`ScrollViewport.scroll_rect_into_view`.
_ALIGNMENTS = ("nearest", "start", "center", "end")


def _aligned_offset(
    position: float, extent: float, viewport_extent: float, current: float, align: str
) -> float:
    """Return the scroll offset that places ``extent`` at ``position`` per ``align``.

    ``position`` is measured from the content origin along the scroll axis, so
    the visible window is ``[current, current + viewport_extent]``. The result is
    unclamped; ``ScrollController.scroll_to`` clamps it to ``0..max_extent``.
    """
    if align == "start":
        return position
    if align == "end":
        return position + extent - viewport_extent
    if align == "center":
        return position + (extent - viewport_extent) / 2.0
    # "nearest": move only when the rect falls outside the visible window, and
    # then only far enough to bring the offending edge in. A rect longer than
    # the window lands on its start edge, where its content begins.
    before = position < current
    after = position + extent > current + viewport_extent
    if before and after:
        return current
    if before or (after and extent > viewport_extent):
        return position
    if after:
        return position + extent - viewport_extent
    return current


class ScrollViewport(Widget):
    """Applies scroll offset and clipping to a single child widget."""

    def __init__(
        self,
        child: Widget,
        controller: ScrollController,
        *,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: Union[int, Tuple[int, int], Tuple[int, int, int, int]] = 0,
        direction: ScrollDirection = ScrollDirection.VERTICAL,
    ) -> None:
        """Initialize the ScrollViewport.

        Args:
            child: The scrollable content widget.
            controller: The ScrollController managing offset and events.
            width: Viewport width.
            height: Viewport height.
            padding: Padding applied *inside* the viewport (scrolled area).
            direction: The axis along which scrolling is permitted.
        """
        super().__init__(width=width, height=height)
        if child is None:
            raise ValueError("ScrollViewport requires a child widget")
        self._content = child
        self.add_child(child)
        self._controller = controller
        self.direction = direction
        self._pad = normalize_padding(padding)
        self._viewport_rect: Optional[Tuple[int, int, int, int]] = None

    @property
    def content(self) -> Widget:
        return self._content

    @property
    def controller(self) -> ScrollController:
        """The controller whose offset this viewport applies."""
        return self._controller

    @property
    def viewport_rect(self) -> Optional[Tuple[int, int, int, int]]:
        return self._viewport_rect

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        inner_max_w: Optional[int] = None
        inner_max_h: Optional[int] = None
        if max_width is not None:
            inner_max_w = max(0, int(max_width) - int(self._pad[0]) - int(self._pad[2]))
        if max_height is not None:
            inner_max_h = max(0, int(max_height) - int(self._pad[1]) - int(self._pad[3]))

        # Don't constrain in scroll direction
        if self.direction == ScrollDirection.VERTICAL:
            cw, ch = measure_preferred_size(self._content, max_width=inner_max_w, max_height=None)
        elif self.direction == ScrollDirection.HORIZONTAL:
            cw, ch = measure_preferred_size(self._content, max_width=None, max_height=inner_max_h)
        else:
            cw, ch = measure_preferred_size(self._content, max_width=inner_max_w, max_height=inner_max_h)

        default_w = cw + self._pad[0] + self._pad[2]
        default_h = ch + self._pad[1] + self._pad[3]

        w_dim = self.width_sizing
        h_dim = self.height_sizing

        if w_dim.kind == "fixed":
            width = int(w_dim.value)
        elif w_dim.kind == "weight":
            width = self._pad[0] + self._pad[2]
        else:
            width = default_w

        if h_dim.kind == "fixed":
            height = int(h_dim.value)
        elif h_dim.kind == "weight":
            height = self._pad[1] + self._pad[3]
        else:
            height = default_h

        if max_width is not None and w_dim.kind != "fixed":
            width = min(int(width), int(max_width))
        if max_height is not None and h_dim.kind != "fixed":
            height = min(int(height), int(max_height))

        return (width, height)

    def requires_scrollbar(self, width: int, height: int) -> bool:
        inner_width = max(0, width - self._pad[0] - self._pad[2])
        inner_height = max(0, height - self._pad[1] - self._pad[3])
        if self.direction is ScrollDirection.VERTICAL:
            cw, ch = measure_preferred_size(self._content, max_width=inner_width)
        elif self.direction is ScrollDirection.HORIZONTAL:
            cw, ch = measure_preferred_size(self._content, max_height=inner_height)
        else:
            cw, ch = measure_preferred_size(self._content, max_width=inner_width, max_height=inner_height)
        if self.direction is ScrollDirection.VERTICAL:
            return ch > inner_height
        if self.direction is ScrollDirection.HORIZONTAL:
            return cw > inner_width
        return False

    def _resolve_cross_axis(
        self,
        content: Widget,
        content_w: int,
        content_h: int,
        vp_w: int,
        vp_h: int,
    ) -> Tuple[int, int]:
        """Give weight-sized content the viewport's extent on the cross axis.

        A weight is a share of what the parent offers, but ``preferred_size``
        answers with the content's own size. Laying the content out at that
        answer is what shrink-wraps a ``width="wt"`` card inside a vertical
        scrollable.

        Only a weight is substituted. ``auto`` content keeps its preferred size
        and still overflows a narrower viewport, which is what a scrollable is
        for; the scroll axis is never touched, because being content-driven there
        is the whole point.
        """
        if self.direction is not ScrollDirection.HORIZONTAL:
            width_sizing = getattr(content, "width_sizing", None)
            if width_sizing is not None and width_sizing.kind == "weight":
                content_w = vp_w

        if self.direction is not ScrollDirection.VERTICAL:
            height_sizing = getattr(content, "height_sizing", None)
            if height_sizing is not None and height_sizing.kind == "weight":
                content_h = vp_h

        return (content_w, content_h)

    def _content_size(self, content: Widget, vp_w: int, vp_h: int) -> Tuple[int, int]:
        """The size the content is laid out at: its preferred size, unconstrained along the scroll axis."""
        if self.direction is ScrollDirection.VERTICAL:
            content_w, content_h = measure_preferred_size(content, max_width=vp_w)
        elif self.direction is ScrollDirection.HORIZONTAL:
            content_w, content_h = measure_preferred_size(content, max_height=vp_h)
        else:
            content_w, content_h = measure_preferred_size(content, max_width=vp_w, max_height=vp_h)
        return self._resolve_cross_axis(content, content_w, content_h, vp_w, vp_h)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        content = self._content
        if content is None:
            return

        pad_l, pad_t, pad_r, pad_b = self._pad
        vp_w = max(0, width - pad_l - pad_r)
        vp_h = max(0, height - pad_t - pad_b)

        # Store viewport size for paint/hit_test
        self._vp_size = (vp_w, vp_h)

        content_w, content_h = self._content_size(content, vp_w, vp_h)
        content.layout(content_w, content_h)
        # A lazy container settles its item extent inside its layout; the
        # length it answers afterwards is the one to show. Any other content
        # answers from its measure cache and is laid out once.
        settled_w, settled_h = self._content_size(content, vp_w, vp_h)
        if (settled_w, settled_h) != (content_w, content_h):
            content_w, content_h = settled_w, settled_h
            content.layout(content_w, content_h)

        # Record metrics; their State publish lands between frames.
        self._update_scroll_metrics(content_w, content_h, vp_w, vp_h)

        # The content sits at (pad_l, pad_t); paint applies the scroll offset.
        content.set_layout_rect(pad_l, pad_t, content_w, content_h)

    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        self.set_last_rect(x, y, width, height)
        content = self._content
        if content is None:
            return

        pad_l, pad_t, pad_r, pad_b = self._pad

        # Reconstruct viewport rect in absolute coordinates
        vp_x = x + pad_l
        vp_y = y + pad_t

        # Use cached viewport size from layout if available, else fallback
        if hasattr(self, "_vp_size"):
            vp_w, vp_h = self._vp_size
        else:
            vp_w = max(0, width - pad_l - pad_r)
            vp_h = max(0, height - pad_t - pad_b)

        self._viewport_rect = (vp_x, vp_y, vp_w, vp_h)

        rect = content.layout_rect
        if rect is None:
            if __debug__:
                warn_child_without_rect(content)
            return
        rel_x, rel_y, content_w, content_h = rect

        offset = self._controller.get_offset(self.direction)

        # Apply scroll offset to the base position
        if self.direction is ScrollDirection.VERTICAL:
            child_x = x + rel_x
            child_y = y + rel_y - int(offset)
        elif self.direction is ScrollDirection.HORIZONTAL:
            child_x = x + rel_x - int(offset)
            child_y = y + rel_y
        else:
            child_x = x + rel_x
            child_y = y + rel_y

        if canvas is None or not hasattr(canvas, "save") or not hasattr(canvas, "restore"):
            content.paint(canvas, child_x, child_y, content_w, content_h)
            return

        canvas.save()
        try:
            clip = make_rect(vp_x, vp_y, vp_w, vp_h)
            if clip is not None:
                clip_rect(canvas, clip, anti_alias=True)
            content.set_last_rect(child_x, child_y, content_w, content_h)
            content.paint(canvas, child_x, child_y, content_w, content_h)
        finally:
            try:
                canvas.restore()
            except Exception:
                exception_once(_logger, "scroll_viewport_canvas_restore_exc", "ScrollViewport canvas.restore failed")

    def hit_test(self, x: int, y: int):
        """Hit test in viewport-local coordinates.

        The app delivers pointer coordinates in root space, but `WidgetKernel.hit_test`
        translates them into each widget's local space while descending the tree.
        This method therefore receives (x, y) in this viewport's local coordinates.

        Since content is painted with a scroll offset, we must apply the inverse
        offset before delegating to the default child hit testing.
        """

        pad_l, pad_t, pad_r, pad_b = self._pad
        if hasattr(self, "_vp_size"):
            vp_w, vp_h = self._vp_size
        else:
            rect = self.layout_rect
            if rect is None:
                return None
            _rx, _ry, w, h = rect
            vp_w = max(0, int(w) - pad_l - pad_r)
            vp_h = max(0, int(h) - pad_t - pad_b)

        if not (pad_l <= x < pad_l + vp_w and pad_t <= y < pad_t + vp_h):
            return None

        offset = int(self._controller.get_offset(self.direction))
        if self.direction is ScrollDirection.VERTICAL:
            return super().hit_test(x, y + offset)
        if self.direction is ScrollDirection.HORIZONTAL:
            return super().hit_test(x + offset, y)
        return super().hit_test(x, y)

    # --- Visual displacement (probed by name via ``getattr``) ----------------

    def visual_offset(self) -> Tuple[float, float]:
        """Return the displacement this widget applies to its painted content.

        ``paint`` places the content at ``-offset`` along the scroll axis, so a
        descendant's on-screen position is its *layout* position plus this.
        ``WidgetKernel.global_layout_rect`` accumulates layout offsets only, and
        is therefore content space; ``WidgetKernel.global_visual_rect`` -- what
        a widget's own bounds check, an overlay anchor and the dev bridge all
        read -- adds each ancestor's ``visual_offset``. Probed by name, so any
        container that paints its children off their layout position can opt in.
        """
        offset = float(self._controller.get_offset(self.direction))
        if self.direction is ScrollDirection.HORIZONTAL:
            return (-offset, 0.0)
        return (0.0, -offset)

    def visual_clip_rect(self) -> Tuple[float, float, float, float]:
        """Return the rect content is clipped to, in this widget's local coords.

        The counterpart to :meth:`visual_offset`: displacement says where the
        content moved, this says what survives ``paint``'s clip (and what
        :meth:`hit_test` rejects). Content outside it is on screen nowhere, so a
        point resolved into it cannot reach its widget.
        """
        pad_l, pad_t, pad_r, pad_b = self._pad
        size = getattr(self, "_vp_size", None)
        if size is not None:
            vp_w, vp_h = size
        else:
            rect = self.layout_rect
            if rect is None:
                return (float(pad_l), float(pad_t), 0.0, 0.0)
            _rx, _ry, w, h = rect
            vp_w = max(0, int(w) - pad_l - pad_r)
            vp_h = max(0, int(h) - pad_t - pad_b)
        return (float(pad_l), float(pad_t), float(vp_w), float(vp_h))

    def scroll_metrics(self) -> dict:
        """Report this viewport's scroll position (see ``ScrollController.metrics``)."""
        return self._controller.metrics(self.direction)

    def scroll_rect_into_view(
        self,
        rect: Tuple[float, float, float, float],
        *,
        align: str = "nearest",
    ) -> float:
        """Scroll the minimum amount that brings ``rect`` inside the viewport.

        Args:
            rect: The rect to reveal, in this viewport's *local* (content)
                coordinates -- i.e. a descendant's ``global_layout_rect`` minus
                this widget's own, which is the space :meth:`hit_test` works in.
            align: Where to land the rect: ``"nearest"`` (move as little as
                possible, the default), ``"start"``, ``"center"`` or ``"end"``.
                Under ``"nearest"``, a rect longer than the viewport lands on
                its start edge, and one that already covers it moves nothing.

        Returns:
            The signed offset change in pixels; ``0.0`` when nothing moved
            (already visible, or already clamped against an edge).

        Raises:
            ValueError: If ``align`` is not one of the four accepted values.
        """
        if align not in _ALIGNMENTS:
            raise ValueError(f"unknown align {align!r}; expected one of: {', '.join(_ALIGNMENTS)}")

        x, y, w, h = (float(value) for value in rect)
        pad_l, pad_t, vp_w, vp_h = self.visual_clip_rect()
        if self.direction is ScrollDirection.HORIZONTAL:
            position, extent, viewport_extent = x - pad_l, w, vp_w
        else:
            position, extent, viewport_extent = y - pad_t, h, vp_h

        before = float(self._controller.get_offset(self.direction))
        self._controller.scroll_to(
            _aligned_offset(position, extent, viewport_extent, before, align),
            axis=self.direction,
        )
        return float(self._controller.get_offset(self.direction)) - before

    def _update_scroll_metrics(self, content_w: int, content_h: int, vp_w: int, vp_h: int) -> None:
        if self.direction is ScrollDirection.VERTICAL:
            max_extent = max(0.0, content_h - vp_h)
            viewport_size = vp_h
            content_extent = content_h
        elif self.direction is ScrollDirection.HORIZONTAL:
            max_extent = max(0.0, content_w - vp_w)
            viewport_size = vp_w
            content_extent = content_w
        else:
            max_extent = 0.0
            viewport_size = vp_h
            content_extent = content_h
        self._controller._update_metrics(
            max_extent,
            viewport_size,
            content_extent,
            axis=self.direction,
            widget=self,
        )


def reveal_widget(widget: Widget) -> None:
    """Scroll each viewport around ``widget``, innermost first, until the widget is on screen.

    Each viewport moves the least distance that shows the part of the widget
    its inner viewports show, with what the widget paints past its rect
    (:meth:`~nuiitivet.widgeting.widget.Widget.paint_outsets`, a focus ring
    among it) as far as the viewport has room. A part longer than a viewport
    shows its start edge, unless it already fills the viewport. The scroll is
    instant.

    Args:
        widget: The widget to bring on screen.
    """
    rect = widget.global_visual_rect
    if rect is None:
        return
    left, top, right, bottom = widget.paint_outsets()
    reveal_rect(widget, rect, outsets=(float(left), float(top), float(right), float(bottom)))


def reveal_rect(
    inside: Widget,
    rect: Tuple[float, float, float, float],
    *,
    outsets: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
) -> None:
    """Scroll each viewport around ``inside``, innermost first, until ``rect`` is on screen.

    The rect is one no widget stands for yet: the slot of a lazy item not
    built. The viewports move as :func:`reveal_widget` moves them.

    Args:
        inside: The widget whose content holds the rect.
        rect: The rect to bring on screen, in the space of ``global_visual_rect``.
        outsets: How far past ``rect`` to show as well, as ``(left, top,
            right, bottom)``. A viewport with no room for all of it shows
            less, never less of ``rect``.
    """
    x, y, w, h = (float(value) for value in rect)
    left, top, right, bottom = outsets
    current = inside.parent
    while current is not None:
        if isinstance(current, ScrollViewport):
            box = current.global_visual_rect
            if box is None:
                break
            pad_l, pad_t, vp_w, vp_h = current.visual_clip_rect()
            if current.direction is ScrollDirection.HORIZONTAL:
                left, right = _fit_outsets(w, left, right, vp_w)
            else:
                top, bottom = _fit_outsets(h, top, bottom, vp_h)
            off_x, off_y = current.visual_offset()
            delta = current.scroll_rect_into_view(
                (x - left - box[0] - off_x, y - top - box[1] - off_y, w + left + right, h + top + bottom)
            )
            if current.direction is ScrollDirection.HORIZONTAL:
                x -= delta
            else:
                y -= delta
            # A viewport around this one can show only what this one shows.
            clip = (box[0] + pad_l, box[1] + pad_t, vp_w, vp_h)
            wide = _intersect((x - left, y - top, w + left + right, h + top + bottom), clip)
            x, y, w, h = _intersect((x, y, w, h), clip)
            if w < 0 or h < 0:
                break
            left, top = x - wide[0], y - wide[1]
            right, bottom = wide[0] + wide[2] - x - w, wide[1] + wide[3] - y - h
        current = current.parent


def _fit_outsets(extent: float, before: float, after: float, room: float) -> Tuple[float, float]:
    """Shrink the outsets on one axis so that they and ``extent`` fit in ``room``.

    An extent longer than ``room`` keeps them: it lands on its start edge
    either way.
    """
    spare = room - extent
    if before + after <= spare or spare < 0:
        return (before, after)
    scale = spare / (before + after)
    return (before * scale, after * scale)


def _intersect(
    a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]
) -> Tuple[float, float, float, float]:
    """Return the overlap of two rects; a negative size when they do not meet."""
    left = max(a[0], b[0])
    top = max(a[1], b[1])
    right = min(a[0] + a[2], b[0] + b[2])
    bottom = min(a[1] + a[3], b[1] + b[3])
    return (left, top, right - left, bottom - top)


__all__ = ["ScrollViewport", "reveal_rect", "reveal_widget"]
