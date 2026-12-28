"""Overlay positioning.

:class:`OverlayPosition` is the single abstraction for "where does this overlay
content go". Instances are built through its named constructors, never by
calling the class directly:

===========================  ===========================================
Constructor                  Places content relative to
===========================  ===========================================
:meth:`~OverlayPosition.aligned`     the overlay root (the whole window)
:meth:`~OverlayPosition.anchored`    a widget's screen rect
:meth:`~OverlayPosition.at_point`    a screen point
:meth:`~OverlayPosition.at_pointer`  a :class:`PointerEvent`'s screen point
===========================  ===========================================

Every kind exposes the same :meth:`~OverlayPosition.make_position_content` hook,
so :meth:`Overlay.show` takes one position argument and never
branch on which kind they were handed.
"""

from __future__ import annotations

from typing import Callable, Optional, Tuple

from nuiitivet.input.pointer import PointerEvent
from nuiitivet.layout.alignment import (
    AlignmentLike,
    NINE_POINT_ALIGNMENTS,
    alignment_to_point as _alignment_to_point,
    normalize_alignment,
)
from nuiitivet.layout.layout_utils import unwatch_placement_inputs, watch_placement_inputs
from nuiitivet.layout.measure import preferred_size as _measure_preferred_size
from nuiitivet.overlay.obstacles import obstacle_rects
from nuiitivet.widgeting.widget import Widget


_Side = str  # "above" | "below" | "left" | "right"


def _placement_side(target: Tuple[str, str], content: Tuple[str, str]) -> Optional[_Side]:
    """Return which side of the anchor the content sits on, if any.

    A side exists only when the two anchors name *opposing* edges on one axis:
    the anchor's bottom against the content's top is "below", and so on. When
    they do not (a point placement, or a deliberate overlap), there is no side
    to mirror across and no anchor area to avoid.
    """
    th, tv = target
    ch, cv = content
    if tv == "end" and cv == "start":
        return "below"
    if tv == "start" and cv == "end":
        return "above"
    if th == "end" and ch == "start":
        return "right"
    if th == "start" and ch == "end":
        return "left"
    return None


def _mirror_axis(value: str) -> str:
    return {"start": "end", "end": "start"}.get(value, value)


def _mirrored_placement(
    side: _Side,
    target: Tuple[str, str],
    content: Tuple[str, str],
    offset: Tuple[float, float],
) -> Tuple[Tuple[str, str], Tuple[str, str], Tuple[float, float]]:
    """Return the placement mirrored to the opposite side of the anchor.

    Both anchors mirror together — flipping one alone would land the content
    inside the anchor instead of against its other edge. The offset mirrors with
    them: it is an absolute pixel vector here, not a placement-relative one, so
    a gap below the anchor has to become a gap *above* it rather than an
    intrusion of the same size.
    """
    dx, dy = offset
    if side in ("above", "below"):
        return (
            (target[0], _mirror_axis(target[1])),
            (content[0], _mirror_axis(content[1])),
            (dx, -dy),
        )
    return (
        (_mirror_axis(target[0]), target[1]),
        (_mirror_axis(content[0]), content[1]),
        (-dx, dy),
    )


def _fits(side: _Side, px: int, py: int, cw: int, ch: int, width: int, height: int) -> bool:
    """Whether content placed at ``(px, py)`` stays inside the viewport on its side."""
    if side == "below":
        return py + ch <= height
    if side == "above":
        return py >= 0
    if side == "right":
        return px + cw <= width
    return px >= 0


def _shift_into_view(pos: int, size: int, extent: int) -> int:
    """Slide ``pos`` so the span fits inside ``extent``; oversized content pins to 0."""
    if size > extent:
        return 0
    return max(0, min(pos, extent - size))


class OverlayPosition:
    """Where overlay content is placed within the overlay root.

    Build one with :meth:`aligned`, :meth:`anchored`, :meth:`at_point` or
    :meth:`at_pointer`; this base class is not instantiated directly.
    """

    @staticmethod
    def aligned(
        alignment: str = "center",
        *,
        offset: Tuple[float, float] = (0.0, 0.0),
        avoid_obstacles: bool = False,
    ) -> "OverlayPosition":
        """Place content relative to the overlay root.

        Args:
            alignment: One of the nine-point placements (``"center"``,
                ``"bottom-center"``, ...) within the overlay root.
            offset: Additional ``(dx, dy)`` pixel offset.
            avoid_obstacles: Move the content off the overlay obstacles it
                would overlap, such as a floating toolbar or a FAB. A
                ``bottom-*`` placement moves up and a ``top-*`` one moves down,
                until it is ``abs(dy)`` clear of the obstacles. Where that
                leaves the overlay root, the content stays where it was placed.
                The rect is placed again on each layout pass.

        Raises:
            ValueError: If *alignment* is not a nine-point placement, or if
                *avoid_obstacles* is set with a ``center-*`` placement.
        """
        return _AlignedOverlayPosition(alignment, offset=offset, avoid_obstacles=avoid_obstacles)

    @staticmethod
    def anchored(
        rect_provider: Callable[[], Optional[Tuple[float, float, float, float]]],
        target_anchor: AlignmentLike = "bottom-left",
        content_anchor: AlignmentLike = "top-left",
        offset: Tuple[float, float] = (0.0, 0.0),
        *,
        flip: bool = True,
        shift: bool = True,
    ) -> "OverlayPosition":
        """Place content relative to a widget's screen rect.

        ``content_anchor`` on the content is lined up with ``target_anchor`` on
        the anchor widget. The content is placed again in any frame whose
        layout moved the anchor or changed its size, so it follows an anchor
        that animates. Content wider than the window is given the window's
        width, unless its own width is fixed.

        Args:
            rect_provider: Callable returning the anchor widget's absolute screen
                rect ``(x, y, width, height)``, or ``None`` if not yet known.
            target_anchor: Reference point on the anchor widget.
            content_anchor: Reference point on the content widget.
            offset: Additional ``(dx, dy)`` offset in screen pixels.
            flip: Place the content against the anchor's opposite edge when it
                does not fit against the anchored one. If neither side fits the
                anchored side is kept and the content overflows.
            shift: Slide the content along the *cross* axis to keep it inside
                the viewport. It is never moved along the placement axis, so it
                cannot end up covering the anchor.
        """
        return _AnchoredOverlayPosition(
            rect_provider,
            target_anchor,
            content_anchor,
            offset,
            flip=flip,
            shift=shift,
        )

    @staticmethod
    def at_point(
        x: float,
        y: float,
        *,
        content_anchor: AlignmentLike = "top-left",
        offset: Tuple[float, float] = (0.0, 0.0),
        shift: bool = True,
    ) -> "OverlayPosition":
        """Place content relative to a fixed screen point.

        A point has no extent, so there is no ``target_anchor`` to choose:
        ``content_anchor`` alone decides which corner of the content lands on
        ``(x, y)``. Content wider than the window is given the window's width,
        unless its own width is fixed.

        Args:
            x: Screen x coordinate.
            y: Screen y coordinate.
            content_anchor: Reference point on the content widget.
            offset: Additional ``(dx, dy)`` offset in screen pixels.
            shift: Slide the content to keep it inside the viewport. A point has
                no area, so there is nothing for the content to cover and it
                shifts on both axes — which also makes ``flip`` meaningless
                here, since sliding already achieves what mirroring would.
        """
        point = (int(round(x)), int(round(y)), 0, 0)
        return _AnchoredOverlayPosition(
            lambda: point,
            "top-left",
            content_anchor,
            offset,
            flip=False,
            shift=shift,
        )

    @staticmethod
    def at_pointer(
        event: PointerEvent,
        *,
        content_anchor: AlignmentLike = "top-left",
        offset: Tuple[float, float] = (0.0, 0.0),
        shift: bool = True,
    ) -> "OverlayPosition":
        """Place content at the screen point a pointer event occurred at.

        Prefer this over ``at_point(event.x, event.y)``: a ``PointerEvent``
        carries both screen (``x``/``y``) and widget-relative
        (``local_x``/``local_y``) coordinates, and only the screen pair is
        meaningful to an overlay. Passing the event lets this method pick.

        Args:
            event: The pointer event to place the content at.
            content_anchor: Reference point on the content widget.
            offset: Additional ``(dx, dy)`` offset in screen pixels.
            shift: Slide the content to keep it inside the viewport.
        """
        return OverlayPosition.at_point(
            event.x,
            event.y,
            content_anchor=content_anchor,
            offset=offset,
            shift=shift,
        )

    def make_position_content(self, content: Widget) -> Widget:
        """Wrap *content* in a full-screen widget that places it.

        Called by :meth:`Overlay.show` for every position kind.

        Args:
            content: The overlay content widget to position.

        Returns:
            A widget spanning the overlay root that places *content*.
        """
        raise NotImplementedError


class _AlignedPositionedContent(Widget):
    """Full-screen widget that aligns its child within the overlay root."""

    def __init__(
        self,
        child: Widget,
        *,
        alignment: str,
        offset: Tuple[float, float],
        avoid_obstacles: bool = False,
    ) -> None:
        super().__init__(width="wt", height="wt")
        self._child = child
        self._alignment = str(alignment)
        dx, dy = offset
        self._offset = (float(dx), float(dy))
        self._avoid_obstacles = avoid_obstacles
        # The obstacle rects the last layout placed the child against.
        self._obstacles_read: Tuple[Tuple[int, int, int, int], ...] = ()
        self.add_child(child)

    def on_mount(self) -> None:
        super().on_mount()
        if self._avoid_obstacles:
            watch_placement_inputs(self)

    def on_unmount(self) -> None:
        unwatch_placement_inputs(self)
        super().on_unmount()

    def placement_inputs_changed(self) -> bool:
        """Whether the obstacles have moved, come or gone since the last layout."""
        return tuple(obstacle_rects(self)) != self._obstacles_read

    def preferred_size(
        self,
        max_width: Optional[int] = None,
        max_height: Optional[int] = None,
    ) -> Tuple[int, int]:
        # This widget expands; preferred size is irrelevant.
        return (0, 0)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)

        child = self._child
        cw, ch = child.preferred_size(max_width=width, max_height=height)
        target_w = int(cw)
        target_h = int(ch)

        # Flex is a weight, not a fraction of the parent. The overlay content is
        # the sole claimant on both axes, so a weight child fills the available
        # extent.
        if hasattr(child, "width_sizing") and child.width_sizing.kind == "weight":
            target_w = width
        if hasattr(child, "height_sizing") and child.height_sizing.kind == "weight":
            target_h = height

        ax, ay = normalize_alignment(self._alignment, default=("center", "center"))

        def get_pos(align: str, parent_size: int, child_size: int) -> int:
            if align == "center":
                return (parent_size - child_size) // 2
            if align == "end":
                return parent_size - child_size
            return 0

        dx, dy = self._offset
        x = int(get_pos(ax, width, target_w) + dx)
        y = int(get_pos(ay, height, target_h) + dy)
        if self._avoid_obstacles:
            y = self._clear_of_obstacles(x, y, target_w, target_h, height, move_up=(ay == "end"))

        child.layout(target_w, target_h)
        child.set_layout_rect(x, y, target_w, target_h)

    def _clear_of_obstacles(self, x: int, y: int, w: int, h: int, extent: int, *, move_up: bool) -> int:
        """Return the ``y`` that keeps a ``w`` by ``h`` rect at ``(x, y)`` off every obstacle it overlaps."""
        obstacles = obstacle_rects(self)
        self._obstacles_read = tuple(obstacles)
        if not obstacles:
            return y
        # The obstacles are global; the wrapper sits below an app menu bar or a CustomChrome header.
        origin = self.global_layout_rect
        ox, oy = (origin[0], origin[1]) if origin is not None else (0, 0)
        local = [(rx - ox, ry - oy, rw, rh) for rx, ry, rw, rh in obstacles]
        gap = int(abs(self._offset[1]))
        placed = y
        # Each step moves past at least one obstacle, so it ends within len(local) + 1 steps.
        for _ in range(len(local) + 1):
            hits = [r for r in local if _overlaps((x, placed, w, h), r)]
            if not hits:
                break
            if move_up:
                placed = min(r[1] for r in hits) - gap - h
            else:
                placed = max(r[1] + r[3] for r in hits) + gap
        if placed < 0 or placed + h > extent:
            return y
        return placed

    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        child = self._child
        rect = child.layout_rect
        if rect is None:
            return
        cx, cy, cw, ch = rect
        child.paint(canvas, int(x) + cx, int(y) + cy, cw, ch)
        setter = getattr(child, "set_last_rect", None)
        if callable(setter):
            setter(int(x) + cx, int(y) + cy, cw, ch)


def _overlaps(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> bool:
    """Whether two ``(x, y, w, h)`` rects share an area; touching edges do not."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


class _AlignedOverlayPosition(OverlayPosition):
    """Positions content relative to the overlay root."""

    def __init__(
        self,
        alignment: str,
        *,
        offset: Tuple[float, float] = (0.0, 0.0),
        avoid_obstacles: bool = False,
    ) -> None:
        key = str(alignment).strip().lower().replace("_", "-")
        if key not in NINE_POINT_ALIGNMENTS:
            allowed = ", ".join(sorted(NINE_POINT_ALIGNMENTS))
            raise ValueError(f"Invalid alignment: {alignment!r}. Allowed: {allowed}")
        if avoid_obstacles and normalize_alignment(key, default=("center", "center"))[1] == "center":
            raise ValueError(
                f"avoid_obstacles needs a top-* or bottom-* alignment, not {alignment!r}: "
                "a center row has no edge to move away from."
            )
        dx, dy = offset
        self.alignment_key = key
        self.offset = (float(dx), float(dy))
        self.avoid_obstacles = bool(avoid_obstacles)

    def make_position_content(self, content: Widget) -> Widget:
        """Wrap *content* so it is aligned within the overlay root."""
        return _AlignedPositionedContent(
            content,
            alignment=self.alignment_key,
            offset=self.offset,
            avoid_obstacles=self.avoid_obstacles,
        )


class _AnchoredPositionedContent(Widget):
    """Full-screen widget that positions its child based on a lazily resolved anchor rect."""

    def __init__(
        self,
        child: Widget,
        *,
        rect_provider: Callable[[], Optional[Tuple[float, float, float, float]]],
        target_anchor: Tuple[str, str],
        content_anchor: Tuple[str, str],
        offset: Tuple[float, float],
        flip: bool,
        shift: bool,
    ) -> None:
        super().__init__(width="wt", height="wt")
        self._child = child
        self._rect_provider = rect_provider
        self._target_anchor = target_anchor
        self._content_anchor = content_anchor
        self._offset = offset
        self._flip = flip
        self._shift = shift
        # The anchor rect the last layout placed the child against.
        self._anchor_read: Optional[Tuple[float, float, float, float]] = None
        self.add_child(child)

    def on_mount(self) -> None:
        super().on_mount()
        watch_placement_inputs(self)

    def on_unmount(self) -> None:
        unwatch_placement_inputs(self)
        super().on_unmount()

    def placement_inputs_changed(self) -> bool:
        """Whether the anchor has moved or changed size since the last layout; an anchor with no rect has not."""
        rect = self._rect_provider()
        return rect is not None and rect != self._anchor_read

    def preferred_size(
        self,
        max_width: Optional[int] = None,
        max_height: Optional[int] = None,
    ) -> Tuple[int, int]:
        return (0, 0)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        child = self._child
        cw, ch = _measure_preferred_size(child)
        if cw > width:
            # Only now: some content, such as a UniformFlow, takes all of a width it is told.
            cw, ch = _measure_preferred_size(child, max_width=width)
        rect = self._anchor_read = self._rect_provider()
        if rect is None:
            child.layout(cw, ch)
            child.set_layout_rect(0, 0, cw, ch)
            return

        # The anchor rect is in root (global) coordinates, but the child is
        # placed in coordinates local to this wrapper — and the wrapper does
        # not necessarily sit at the window origin: the overlay stack starts
        # below an app menu bar or a CustomChrome header. Convert.
        origin = self.global_layout_rect
        if origin is not None:
            rect = (rect[0] - origin[0], rect[1] - origin[1], rect[2], rect[3])

        # ``width``/``height`` are the overlay root's extent, i.e. the viewport.
        side = _placement_side(self._target_anchor, self._content_anchor)
        if rect[2] == 0 and rect[3] == 0:
            # A point anchor has no area to cover, so there is no side to
            # protect: sliding on both axes is both safe and what a context
            # menu wants near a corner.
            side = None
        px, py = self._place(rect, cw, ch, self._target_anchor, self._content_anchor, self._offset)

        if self._flip and side is not None and not _fits(side, px, py, cw, ch, width, height):
            target, content, offset = _mirrored_placement(
                side, self._target_anchor, self._content_anchor, self._offset
            )
            fx, fy = self._place(rect, cw, ch, target, content, offset)
            mirrored = {"below": "above", "above": "below", "left": "right", "right": "left"}[side]
            if _fits(mirrored, fx, fy, cw, ch, width, height):
                px, py = fx, fy
            # Neither side fits: keep the anchored one and let it overflow.
            # Choosing "whichever has more room" instead would make placement
            # depend on content the caller cannot see.

        if self._shift:
            # Cross axis only. Sliding along the placement axis is what would
            # push the content over the anchor, so it is never done here. With
            # no side (a point placement) there is no anchor area to cover and
            # both axes shift.
            if side in ("below", "above"):
                px = _shift_into_view(px, cw, width)
            elif side in ("left", "right"):
                py = _shift_into_view(py, ch, height)
            else:
                px = _shift_into_view(px, cw, width)
                py = _shift_into_view(py, ch, height)

        child.layout(cw, ch)
        child.set_layout_rect(px, py, cw, ch)

    def _place(
        self,
        rect: Tuple[float, float, float, float],
        cw: int,
        ch: int,
        target: Tuple[str, str],
        content: Tuple[str, str],
        offset: Tuple[float, float],
    ) -> Tuple[int, int]:
        """Line ``content``'s anchor point up with ``target``'s on the rect."""
        ax, ay, aw, ah = rect
        tx, ty = _alignment_to_point(target, aw, ah)
        cx, cy = _alignment_to_point(content, cw, ch)
        dx, dy = offset
        return (int(round(ax + tx - cx + dx)), int(round(ay + ty - cy + dy)))

    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        child = self._child
        rect = child.layout_rect
        if rect is None:
            return
        cx, cy, cw, ch = rect
        child.paint(canvas, int(x) + cx, int(y) + cy, cw, ch)
        setter = getattr(child, "set_last_rect", None)
        if callable(setter):
            setter(int(x) + cx, int(y) + cy, cw, ch)

    # No hit_test override needed: this is a transparent full-screen positioning
    # wrapper, so the ``auto`` default (defer to children) already passes hits
    # through to the positioned content and never catches on self.


class _AnchoredOverlayPosition(OverlayPosition):
    """Positions content relative to a lazily resolved anchor rect.

    A point-anchored position is the degenerate case: a zero-size rect at the
    point, which makes every ``target_anchor`` equivalent.
    """

    def __init__(
        self,
        rect_provider: Callable[[], Optional[Tuple[float, float, float, float]]],
        target_anchor: AlignmentLike,
        content_anchor: AlignmentLike,
        offset: Tuple[float, float],
        *,
        flip: bool = True,
        shift: bool = True,
    ) -> None:
        self._rect_provider = rect_provider
        self._target_anchor = normalize_alignment(target_anchor, default=("start", "end"))
        self._content_anchor = normalize_alignment(content_anchor, default=("start", "start"))
        self._offset = (float(offset[0]), float(offset[1]))
        self._flip = bool(flip)
        self._shift = bool(shift)

    def make_position_content(self, content: Widget) -> Widget:
        """Wrap *content* in a full-screen container that places it at the anchor."""
        return _AnchoredPositionedContent(
            content,
            rect_provider=self._rect_provider,
            target_anchor=self._target_anchor,
            content_anchor=self._content_anchor,
            offset=self._offset,
            flip=self._flip,
            shift=self._shift,
        )
