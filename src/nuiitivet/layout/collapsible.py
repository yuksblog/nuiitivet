"""Collapsible - animate a child's layout size as it opens and closes.

``Collapsible`` participates in the *layout* phase: it interpolates the
allocated width/height it reports to its parent so that a child growing or
collapsing does so smoothly instead of snapping.

This is the layout-aware counterpart of the paint-only ``visible()`` modifier.
Use ``visible()`` for opacity/scale fades that keep their layout space; use
``Collapsible`` when the layout footprint itself must animate (side sheets,
expandable panels, etc.).

Clipping is applied internally at all times; no ``clip()`` modifier is needed::

    Collapsible(panel, opened=vm.is_open)

Usage::

    # Simple vertical expand/collapse driven by a State.
    Collapsible(my_panel, opened=vm.is_open)

    # Horizontal axis with distinct exit timing.
    Collapsible(
        my_panel,
        opened=vm.is_open,
        axis="horizontal",
        motion=EXPRESSIVE_DEFAULT_SPATIAL,
        motion_out=EXPRESSIVE_FAST_SPATIAL,
    )
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, List, Literal, Optional, Tuple, Union

from nuiitivet.rendering.padding import PaddingLike
from nuiitivet.animation.animatable import Animatable
from nuiitivet.animation.motion import BezierMotion, Motion
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc
from nuiitivet.layout.alignment import normalize_alignment
from nuiitivet.layout.measure import preferred_size as measure_preferred_size
from nuiitivet.observable.protocols import StateBase
from nuiitivet.rendering.skia.geometry import clip_rect, make_rect
from nuiitivet.widgets.interaction import FocusTraversalBlocker
from nuiitivet.widgeting.shown import shown_children_changed
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgeting.paint_replay import replay_safe

if TYPE_CHECKING:
    from nuiitivet.observable.protocols import Disposable

logger = logging.getLogger(__name__)


Axis = Literal["both", "horizontal", "vertical"]

# Sub-pixel changes below this threshold do not trigger a retarget.
_EPSILON = 0.5

# Default size motion. Defined locally so this widget depends only on the
# animation layer (avoids a layout -> material cross dependency). Design
# layers may pass an explicit ``motion`` to apply M3 expressive curves.
_DEFAULT_MOTION: Motion = BezierMotion(0.38, 1.21, 0.22, 1.00, 0.50)


def _read_opened(opened: Union[bool, StateBase[bool]], owner: str) -> bool:
    if isinstance(opened, StateBase):
        try:
            return bool(opened.value)
        except Exception as exc:
            exception_once_per_exc(
                logger,
                f"collapsible_opened_read_exc:{owner}",
                "Failed to read Collapsible opened State (owner=%s)",
                owner,
            )
            report_contained(exc, owner=owner, site="opened read")
            return True
    return bool(opened)


def _contain_child(exc: Exception, child: Widget, site: str) -> None:
    owner = type(child).__name__
    exception_once_per_exc(
        logger, f"collapsible_child_exc:{site}:{owner}", "Collapsible child %s raised (child=%s)", site, owner
    )
    report_contained(exc, owner=owner, site=site)


class Collapsible(FocusTraversalBlocker, Widget):
    """Single-child widget that animates its layout size open and closed.

    The child is always mounted and laid out at its own natural size; the
    *allocated* rectangle reported to the parent is interpolated per axis.
    The animated rectangle is clipped internally, so the child never overflows
    its allocated bounds. A looping indicator and a ``RasterSurface`` in it
    pause once it has closed, until it opens.

    ``preferred_size`` only *reports* that interpolated rectangle: measuring is
    speculative and repeated, so it never retargets. ``layout`` owns the
    animation -- both the retarget and the first-layout snap to the initial
    state.
    """

    def __init__(
        self,
        child: Optional[Widget] = None,
        *,
        opened: Union[bool, StateBase[bool]] = True,
        motion: Motion = _DEFAULT_MOTION,
        motion_out: Optional[Motion] = None,
        axis: Axis = "both",
        alignment: Union[str, Tuple[str, str]] = "top-left",
        padding: PaddingLike = 0,
        key: Optional[str] = None,
    ) -> None:
        """Initialize a Collapsible.

        Args:
            child: The ``Widget`` whose layout size is animated.
            opened: ``bool`` / ``State[bool]``. When ``False`` the child
                collapses to zero size along the animated axes; when ``True``
                it expands to the child's natural size.
            motion: Base motion used for both open (enter) and close (exit).
            motion_out: Optional motion that overrides only the close (exit)
                direction. When omitted, ``motion`` is used for both.
            axis: Which axis/axes to animate (``"both"``, ``"horizontal"``,
                ``"vertical"``). Axes that are not animated pass the child's
                natural size through unchanged.
            alignment: Alignment of the child within the animated rectangle.
            padding: Insets from the allocated rect to the animated area.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(max_children=1, overflow_policy="replace_last", padding=padding, key=key)
        self._opened: Union[bool, StateBase[bool]] = opened
        self._motion_in = motion
        self._motion_out = motion_out if motion_out is not None else motion
        self._axis: Axis = axis
        self._align = normalize_alignment(alignment, default=("start", "start"))

        self._width_anim: Animatable[float] = Animatable(0.0, motion=self._motion_in)
        self._height_anim: Animatable[float] = Animatable(0.0, motion=self._motion_in)
        self._width_sub: Optional["Disposable"] = None
        self._height_sub: Optional["Disposable"] = None
        self._initialized = False
        # Constraints of the most recent measure pass. ``layout`` reuses them
        # so the child is measured identically on both paths and the animation
        # target cannot depend on which pass asked.
        self._measure_constraints: Tuple[Optional[int], Optional[int]] = (None, None)

        if child is not None:
            self.add_child(child)

    # --- Child access ------------------------------------------------------
    def _child(self) -> Optional[Widget]:
        if not self.children:
            return None
        child = self.children[0]
        return child if isinstance(child, Widget) else None

    def _animates_width(self) -> bool:
        return self._axis in ("both", "horizontal")

    def _animates_height(self) -> bool:
        return self._axis in ("both", "vertical")

    # --- Focus traversal ---------------------------------------------------
    @property
    def blocks_focus_traversal(self) -> bool:
        """Keep the child out of the Tab sequence while the collapsible is closed.

        The child stays mounted and laid out at its natural size while closed,
        so without this its focusable widgets would remain Tab stops behind the
        clip. Traversal follows the ``opened`` flag rather than the size
        animation: the content becomes reachable as soon as it starts expanding
        (it is on screen by then) and unreachable as soon as it starts
        collapsing.
        """
        return not _read_opened(self._opened, type(self).__name__)

    # --- Being shown -------------------------------------------------------
    @property
    def _is_closed(self) -> bool:
        """Whether it is closed and its closing motion has ended; its size and its room do not count."""
        if _read_opened(self._opened, type(self).__name__):
            return False
        # Both rest at zero before the first layout, and the one of an axis not animated always does.
        # Within the tolerance ``_retarget`` leaves alone: a stopped motion may rest just off zero.
        return all(
            anim.target <= _EPSILON and anim.value == anim.target for anim in (self._width_anim, self._height_anim)
        )

    def _shown_children(self) -> Optional[List[Widget]]:
        return [] if self._is_closed else None

    def focus_traversal_children(self) -> List[Widget]:
        """Return no child from the moment it starts to close, as ``hit_test`` reaches none."""
        return [] if self.blocks_focus_traversal else super().focus_traversal_children()

    # --- Lifecycle ---------------------------------------------------------
    def on_mount(self) -> None:
        super().on_mount()
        # Only the animated axes drive relayout; the other Animatable is never
        # retargeted, so subscribing to it would keep a dead callback alive.
        if self._animates_width():
            self._width_sub = self._width_anim.subscribe(self._on_tick)
        if self._animates_height():
            self._height_sub = self._height_anim.subscribe(self._on_tick)
        if isinstance(self._opened, StateBase):
            self._observe(self._opened, self._on_opened_changed)

    def on_unmount(self) -> None:
        self._dispose_subscription(self._width_sub)
        self._dispose_subscription(self._height_sub)
        self._width_sub = None
        self._height_sub = None
        try:
            self._width_anim.stop()
            self._height_anim.stop()
        except Exception:
            exception_once(
                logger,
                "collapsible_stop_exc",
                "Collapsible failed to stop animatables on unmount",
            )
        super().on_unmount()

    def _dispose_subscription(self, sub: Optional["Disposable"]) -> None:
        if sub is None:
            return
        dispose = getattr(sub, "dispose", None)
        if callable(dispose):
            try:
                dispose()
            except Exception:
                exception_once(
                    logger,
                    "collapsible_unsubscribe_exc",
                    "Collapsible failed to dispose subscription",
                )

    def _on_tick(self, _: float) -> None:
        if self._is_closed:
            shown_children_changed()
        self.mark_needs_layout()
        self.invalidate()

    def _on_opened_changed(self, _: bool) -> None:
        shown_children_changed()
        # Re-measure and retarget on the next layout pass.
        self.mark_needs_layout()
        self.invalidate()

    # --- Target resolution -------------------------------------------------
    def _child_constraints(self) -> Tuple[Optional[int], Optional[int]]:
        """Constraints to measure the child under, on both passes.

        Taken from the latest measure pass, minus every axis this widget
        animates. A parent derives what it offers from the size we last
        reported, which on an animated axis is the interpolated one -- feeding
        that back in would let an axis that reached zero measure its child as
        zero and never reopen. Axes that merely pass through carry the parent's
        constraint as usual, so a child that reflows (wrapping text) is still
        measured against the width it will really get.
        """
        max_width, max_height = self._measure_constraints
        return (
            None if self._animates_width() else max_width,
            None if self._animates_height() else max_height,
        )

    def _natural_size(self, max_width: Optional[int], max_height: Optional[int]) -> Tuple[int, int]:
        child = self._child()
        if child is None:
            return (0, 0)
        return measure_preferred_size(child, max_width=max_width, max_height=max_height)

    def _retarget(self, anim: Animatable[float], target: float) -> None:
        if abs(anim.target - target) <= _EPSILON:
            return
        motion = self._motion_in if target >= anim.target else self._motion_out
        anim.set_motion(motion)
        anim.target = target
        # A target set where the value already rests brings no tick that says so.
        shown_children_changed()

    def _sync_targets(self, natural_w: int, natural_h: int) -> None:
        """Sync animation targets to current natural size / opened state.

        Called from ``layout`` only: retargeting is a command, and measuring
        must not perform it.
        """
        open_ = _read_opened(self._opened, type(self).__name__)

        width_target = float(natural_w) if open_ else 0.0
        height_target = float(natural_h) if open_ else 0.0

        if not self._initialized:
            # Snap to the initial state without animating on the first layout.
            self._initialized = True
            if self._animates_width():
                self._width_anim.snap_to(width_target)
            if self._animates_height():
                self._height_anim.snap_to(height_target)
            return

        if self._animates_width():
            self._retarget(self._width_anim, width_target)
        if self._animates_height():
            self._retarget(self._height_anim, height_target)

    def _resolve_size(self, natural_w: int, natural_h: int) -> Tuple[int, int]:
        """Return the outer size implied by the current animation state.

        Read-only: animated axes report their interpolated value, other axes
        pass the natural size through. Before the first layout no target has
        been resolved yet, so report the size that layout is about to snap to.
        """
        if not self._initialized:
            open_ = _read_opened(self._opened, type(self).__name__)
            out_w = natural_w if open_ or not self._animates_width() else 0
            out_h = natural_h if open_ or not self._animates_height() else 0
            return (max(0, out_w), max(0, out_h))

        out_w = int(round(self._width_anim.value)) if self._animates_width() else natural_w
        out_h = int(round(self._height_anim.value)) if self._animates_height() else natural_h
        return (max(0, out_w), max(0, out_h))

    # --- Layout / measure --------------------------------------------------
    def preferred_size(
        self,
        max_width: Optional[int] = None,
        max_height: Optional[int] = None,
    ) -> Tuple[int, int]:
        """Report the current (possibly interpolated) outer size.

        Measuring never touches the animation: the reported size follows
        whatever ``layout`` last resolved. The constraints are remembered so
        the following ``layout`` measures the child the same way.
        """
        l, t, r, b = self.padding
        self._measure_constraints = (
            None if max_width is None else max(0, int(max_width) - l - r),
            None if max_height is None else max(0, int(max_height) - t - b),
        )
        natural_w, natural_h = self._natural_size(*self._child_constraints())
        out_w, out_h = self._resolve_size(natural_w, natural_h)
        return (out_w + l + r, out_h + t + b)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        child = self._child()
        if child is None:
            return

        # Child is always laid out at its natural size; only the outer
        # allocation animates. The child is then aligned within `width`/
        # `height` and clipped to those bounds. The natural size is measured
        # under the constraints of the preceding measure pass so that the
        # target matches the size the parent was told about.
        natural_w, natural_h = self._natural_size(*self._child_constraints())
        self._sync_targets(natural_w, natural_h)

        cx, cy, width, height = self.content_rect(0, 0, width, height)
        child_w = natural_w if self._animates_width() else width
        child_h = natural_h if self._animates_height() else height
        try:
            child.layout(child_w, child_h)
        except Exception as exc:
            _contain_child(exc, child, "layout()")
            return

        fx = {"start": 0.0, "center": 0.5, "end": 1.0}.get(self._align[0], 0.0)
        fy = {"start": 0.0, "center": 0.5, "end": 1.0}.get(self._align[1], 0.0)
        child.set_layout_rect(
            cx + int(round((width - child_w) * fx)),
            cy + int(round((height - child_h) * fy)),
            child_w,
            child_h,
        )

    def visual_clip_rect(self) -> Optional[Tuple[float, float, float, float]]:
        """Return the animated area the child is clipped to, in this widget's local coords.

        ``None`` before the first layout.
        """
        rect = self.layout_rect
        if rect is None:
            return None
        _x, _y, width, height = rect
        cx, cy, cw, ch = self.content_rect(0, 0, int(width), int(height))
        return (float(cx), float(cy), float(cw), float(ch))

    def hit_test(self, x: int, y: int) -> Optional[Widget]:
        # As for the Tab sequence: the content is out of reach from the moment it starts collapsing.
        if not _read_opened(self._opened, type(self).__name__):
            return None
        # The child keeps its natural size behind the clip; a point outside the animated area reaches nothing.
        clip = self.visual_clip_rect()
        if clip is not None:
            cx, cy, cw, ch = clip
            if not (cx <= x < cx + cw and cy <= y < cy + ch):
                return None
        return super().hit_test(x, y)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        self.set_last_rect(x, y, width, height)
        child = self._child()
        if child is None:
            return

        # The animated area is the content rect; the padding stays around it.
        clip_x, clip_y, clip_w, clip_h = self.content_rect(x, y, width, height)

        # When the animated area has zero size the child is fully hidden.
        # Skip painting entirely; do not rely on the clip below because the
        # clip is only established when width > 0 and height > 0.
        if clip_w <= 0 or clip_h <= 0:
            return

        rect = child.layout_rect
        if rect is None:
            cx, cy, cw, ch = x, y, width, height
        else:
            rx, ry, rw, rh = rect
            cx, cy, cw, ch = x + rx, y + ry, rw, rh

        clip_saved = False
        if canvas is not None:
            clip_area = make_rect(clip_x, clip_y, clip_w, clip_h)
            try:
                canvas.save()
                if clip_area is not None and clip_rect(canvas, clip_area, True):
                    clip_saved = True
                else:
                    canvas.restore()
            except Exception:
                exception_once(
                    logger,
                    "collapsible_clip_save_exc",
                    "Collapsible clip save failed",
                )

        try:
            child.set_last_rect(cx, cy, cw, ch)
            child.paint(canvas, cx, cy, cw, ch)
        except Exception as exc:
            _contain_child(exc, child, "paint()")
        finally:
            if clip_saved:
                try:
                    canvas.restore()
                except Exception:
                    exception_once(
                        logger,
                        "collapsible_clip_restore_exc",
                        "Collapsible clip restore failed",
                    )


__all__ = ["Collapsible"]
