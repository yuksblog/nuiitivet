"""Stack layout: arrange children on top of each other."""

from __future__ import annotations

from nuiitivet.widgeting.paint_replay import replay_safe
from typing import Optional, Sequence, Tuple, Union

from ..widgeting.widget import Widget
from ..rendering.sizing import SizingLike
from .alignment import AlignmentLike, normalize_alignment
from .layout_utils import (
    expand_layout_children,
    layout_child_if_needed,
    paint_children_at_layout_rects,
    sized_by_parent,
)
from .for_each import ForEach, ItemsLike, BuilderFn, KeyFn
from .measure import preferred_size as measure_preferred_size


class Stack(Widget):
    """Layout children on top of each other.

    From a data collection, or a State of one: :meth:`builder`.
    """

    def __init__(
        self,
        children: Sequence[Widget],
        *,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: Union[int, Tuple[int, int], Tuple[int, int, int, int]] = 0,
        alignment: AlignmentLike = "top-left",
        key: Optional[str] = None,
    ) -> None:
        """Initialize the Stack layout.

        Args:
            children: List of widgets to stack on top of each other.
            width: Stack width.
            height: Stack height.
            padding: Padding around the content.
            alignment: Default alignment for children.
                (horizontal, vertical) tuple or string like "top-left", "center".
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(width=width, height=height, padding=padding, key=key)
        for c in children:
            self.add_child(c)
        self.alignment = normalize_alignment(alignment, default=("start", "start"))

    @classmethod
    def builder(
        cls,
        items: ItemsLike,
        builder: BuilderFn,
        *,
        key_fn: Optional[KeyFn] = None,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: Union[int, Tuple[int, int], Tuple[int, int, int, int]] = 0,
        alignment: AlignmentLike = "center",
        key: Optional[str] = None,
    ) -> "Stack":
        """Create a Stack whose children are built from *items*.

        Args:
            items: Source data: a collection, or a State of one -- the
                children then follow its changes.
            builder: Called as ``builder(item, index)`` for each item; returns
                the item's widget.
            key_fn: Called as ``key_fn(item, index)``; the result identifies
                the item across changes of *items*, so an item that moves keeps
                its widget. By index when omitted.
            width: Stack width.
            height: Stack height.
            padding: Padding around the content.
            alignment: Default alignment for children.
                (horizontal, vertical) tuple or string like "top-left", "center".
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        provider = ForEach(items, builder, key_fn=key_fn)
        return cls(
            children=[provider],
            width=width,
            height=height,
            padding=padding,
            alignment=alignment,
            key=key,
        )

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        return stacked_size(self, expand_layout_children(self.children_snapshot()), max_width, max_height)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        lay_out_stacked(self, expand_layout_children(self.children_snapshot()), width, height, self.alignment)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        # A child may lie outside the Stack, so the Stack inside the clip says nothing about it.
        self._take_inside_clip()
        children = expand_layout_children(self.children_snapshot())
        paint_children_at_layout_rects(children, canvas, x, y)


def stacked_size(
    container: Widget,
    children: Sequence[Widget],
    max_width: Optional[int] = None,
    max_height: Optional[int] = None,
) -> Tuple[int, int]:
    """The preferred size of ``container`` holding ``children`` on top of each other.

    The largest child on each axis plus the padding, unless the container's
    size is fixed on that axis; never more than the maximum given.

    Args:
        container: The container, whose padding and sizing are read.
        children: The children it holds.
        max_width: The most width there is.
        max_height: The most height there is.
    """
    max_w = 0
    max_h = 0

    l, t, r, b = container.padding
    inner_max_w: Optional[int] = None
    inner_max_h: Optional[int] = None
    if max_width is not None:
        inner_max_w = max(0, int(max_width) - int(l) - int(r))
    elif container.width_sizing.kind == "fixed":
        inner_max_w = max(0, int(container.width_sizing.value) - int(l) - int(r))
    if max_height is not None:
        inner_max_h = max(0, int(max_height) - int(t) - int(b))
    elif container.height_sizing.kind == "fixed":
        inner_max_h = max(0, int(container.height_sizing.value) - int(t) - int(b))

    for child in children:
        w, h = measure_preferred_size(child, max_width=inner_max_w, max_height=inner_max_h)
        if int(w) > max_w:
            max_w = int(w)
        if int(h) > max_h:
            max_h = int(h)

    content_width = max_w
    content_height = max_h

    w_dim = container.width_sizing
    h_dim = container.height_sizing

    if w_dim.kind == "fixed":
        width = int(w_dim.value)
    else:
        width = content_width + l + r
        if max_width is not None:
            width = min(width, int(max_width))

    if h_dim.kind == "fixed":
        height = int(h_dim.value)
    else:
        height = content_height + t + b
        if max_height is not None:
            height = min(height, int(max_height))

    return (width, height)


def lay_out_stacked(
    container: Widget, children: Sequence[Widget], width: int, height: int, alignment: Tuple[str, str]
) -> None:
    """Lay ``children`` out on top of each other in ``container``'s content rect, placed by ``alignment``.

    Called from the container's ``layout``, after ``super().layout``. A child
    sized by the parent takes the whole content rect, or its fixed size; a
    weight child takes the whole axis; any other child takes its preferred
    size.

    Args:
        container: The container, already given its rect.
        children: The children to lay out.
        width: The container's width.
        height: The container's height.
        alignment: ``(horizontal, vertical)``, each ``"start"``, ``"center"`` or ``"end"``.
    """
    if not children:
        return

    l, t, r, b = container.padding

    content_w = max(0, width - l - r)
    content_h = max(0, height - t - b)

    ax, ay = alignment

    def get_pos(align: str, parent_size: int, child_size: int) -> int:
        if align == "center":
            return (parent_size - child_size) // 2
        elif align == "end":
            return parent_size - child_size
        return 0  # start

    for child in children:
        parent_sized = sized_by_parent(child)
        if parent_sized:
            # Neither axis asks the child: the fixed value, or the whole extent.
            target_w = int(child.width_sizing.value) if child.width_sizing.kind == "fixed" else content_w
            target_h = int(child.height_sizing.value) if child.height_sizing.kind == "fixed" else content_h
        else:
            cw, ch = measure_preferred_size(child, max_width=content_w, max_height=content_h)

            target_w = cw
            target_h = ch

            # Flex is a weight, not a fraction of the parent. Stacked children
            # overlap instead of sharing an axis, so each weight child is the sole
            # claimant on its axis and takes the whole content extent.
            if child.width_sizing.kind == "weight":
                target_w = content_w

            if child.height_sizing.kind == "weight":
                target_h = content_h

        # Calculate position based on alignment
        x = get_pos(ax, content_w, target_w)
        y = get_pos(ay, content_h, target_h)

        layout_child_if_needed(child, target_w, target_h, sized_by_parent=parent_sized)
        child.set_layout_rect(l + x, t + y, target_w, target_h)
