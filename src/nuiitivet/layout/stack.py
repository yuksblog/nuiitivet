"""Stack layout: arrange children on top of each other."""

from __future__ import annotations

import math
from nuiitivet.widgeting.paint_replay import replay_safe
from typing import Optional, Sequence, Tuple, Union

from ..observable.protocols import ReadOnlyStateProtocol, StateBase
from ..widgeting.widget import ComposableWidget, Widget
from ..widgeting.modifier import Modifier, ModifierElement
from ..widgeting.widget_kernel import WidgetKernel
from ..rendering.sizing import Sizing, SizingLike
from .alignment import AlignmentLike, alignment_to_point, normalize_alignment
from .layout_utils import (
    expand_layout_children,
    layout_child_if_needed,
    paint_children_at_layout_rects,
    paint_laid_out_children,
    sized_by_parent,
)
from .for_each import ForEach, ItemsLike, BuilderFn, KeyFn
from .measure import preferred_size as measure_preferred_size


class Stack(Widget):
    """Layout children on top of each other.

    Each child sits where ``alignment`` puts it; a child wrapped in a
    :class:`StackItem` sits at the point the item names.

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
            alignment: Where each child that is not a ``StackItem`` sits:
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
                the item's widget, a ``StackItem`` to place it at a point.
            key_fn: Called as ``key_fn(item, index)``; the result identifies
                the item across changes of *items*, so an item that moves keeps
                its widget. By index when omitted.
            width: Stack width.
            height: Stack height.
            padding: Padding around the content.
            alignment: Where each child that is not a ``StackItem`` sits:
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
    size. A :class:`StackItem`, or a ``ComposableWidget`` that built one, is
    placed at the point the item names, not by ``alignment``.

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

        item = _stack_item_of(child)
        if item is not None:
            x, y = item._position_in(content_w, content_h, target_w, target_h)
        else:
            x = get_pos(ax, content_w, target_w)
            y = get_pos(ay, content_h, target_h)

        layout_child_if_needed(child, target_w, target_h, sized_by_parent=parent_sized)
        child.set_layout_rect(l + x, t + y, target_w, target_h)


def _stack_item_of(child: Widget) -> Optional["StackItem"]:
    """The StackItem that places ``child``: the child itself, or the one a ComposableWidget built.

    A builder's item is such a ComposableWidget.
    """
    node: Optional[Widget] = child
    while isinstance(node, ComposableWidget):
        node = node._derived_metadata_source()
    return node if isinstance(node, StackItem) else None


class StackItem(Widget):
    """A Stack child placed at a point of the Stack, then moved by an offset.

    The point ``content_anchor`` of the child goes on the point
    ``target_anchor`` of the Stack's content rect, inside its padding, and
    ``offset`` moves it from there. The child keeps its own size and takes
    pointer input where it is placed. The Stack is sized by its children's
    sizes, never by an offset. Past the edge of the Stack the child takes no
    pointer input, and it is drawn only while the Stack is in view.

    A ``ComposableWidget`` whose ``build()`` returns a ``StackItem`` is placed
    by that item, and so is the item a :meth:`Stack.builder` builder returns.
    A :class:`~nuiitivet.layout.slot.Slot` places a ``StackItem`` it builds
    the same way. In any other container the anchors and the offset do
    nothing.
    """

    def __init__(
        self,
        child: Widget,
        *,
        target_anchor: AlignmentLike = "top-left",
        content_anchor: AlignmentLike = None,
        offset: Union[Tuple[float, float], ReadOnlyStateProtocol[Tuple[float, float]]] = (0.0, 0.0),
        key: Optional[str] = None,
    ) -> None:
        """Initialize the StackItem.

        Args:
            child: The widget to place.
            target_anchor: The point of the Stack's content rect the child is
                placed on: a ``(horizontal, vertical)`` tuple or a string such
                as ``"top-left"`` or ``"center"``.
            content_anchor: The point of the child that goes on
                ``target_anchor``; the same point as ``target_anchor`` when
                omitted.
            offset: ``(dx, dy)`` in logical pixels from the anchored point,
                or a State of one: each write moves the child on the next
                frame, with nothing built again.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(max_children=1, overflow_policy="replace_last", key=key)
        self._target_anchor = normalize_alignment(target_anchor, default=("start", "start"))
        self._content_anchor = (
            self._target_anchor
            if content_anchor is None
            else normalize_alignment(content_anchor, default=self._target_anchor)
        )
        self._offset: Tuple[float, float] = (0.0, 0.0)
        self.add_child(child)
        if isinstance(offset, ReadOnlyStateProtocol):
            self._observe(offset, self._apply_offset)
        else:
            self._apply_offset(offset)

    @property
    def child(self) -> Widget:
        """The widget the item places."""
        return self.children[0]

    def modifier(self, modifier: Union[Modifier, ModifierElement]) -> Widget:
        """Apply a modifier to the child, and return this item.

        The item stays the widget the Stack places: a modifier around it would
        hide it from the Stack, which would then place the child by its
        ``alignment``.

        Args:
            modifier: The modifier (or modifier element) to apply.

        Returns:
            This item, now holding the modified child.
        """
        child = self.child
        self.remove_child(child)
        self.add_child(child.modifier(modifier))
        return self

    @property
    def offset(self) -> Tuple[float, float]:
        """The ``(dx, dy)`` the child is moved by, the State's current value when one was given."""
        return self._offset

    def _apply_offset(self, value: Tuple[float, float]) -> None:
        dx, dy = value
        offset = (float(dx), float(dy))
        if offset == self._offset:
            return
        self._offset = offset
        # The child keeps its size: only the container that places it lays out again.
        parent = self._parent
        if isinstance(parent, Widget):
            parent.mark_needs_layout()

    # The item is sized as its child is, so a "wt" child still fills the Stack.
    @property
    def width_sizing(self) -> Sizing:
        children = self.children
        return children[0].width_sizing if children else self._width_sizing

    @width_sizing.setter
    def width_sizing(self, value: Union[SizingLike, StateBase]) -> None:
        WidgetKernel.width_sizing.fset(self, value)  # type: ignore[attr-defined]

    @property
    def height_sizing(self) -> Sizing:
        children = self.children
        return children[0].height_sizing if children else self._height_sizing

    @height_sizing.setter
    def height_sizing(self, value: Union[SizingLike, StateBase]) -> None:
        WidgetKernel.height_sizing.fset(self, value)  # type: ignore[attr-defined]

    def _position_in(self, content_width: int, content_height: int, width: int, height: int) -> Tuple[int, int]:
        """The item's top-left in a content rect of the given size, for an item of the given size."""
        tx, ty = alignment_to_point(self._target_anchor, content_width, content_height)
        cx, cy = alignment_to_point(self._content_anchor, width, height)
        dx, dy = self._offset
        # The anchors round down as the Stack's alignment does; the offset to the nearest pixel.
        return (
            math.floor(tx - cx) + math.floor(dx + 0.5),
            math.floor(ty - cy) + math.floor(dy + 0.5),
        )

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        return measure_preferred_size(self.child, max_width=max_width, max_height=max_height)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        child = self.child
        layout_child_if_needed(child, width, height, sized_by_parent=sized_by_parent(child))
        child.set_layout_rect(0, 0, width, height)

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        # The child is painted in the item's rect, so what it draws beyond its rect is the item's too.
        return self.child.paint_outsets()

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        paint_laid_out_children(self, canvas, x, y)
