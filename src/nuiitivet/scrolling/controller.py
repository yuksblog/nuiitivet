"""ScrollController: multi-axis scroll state manager.

Inspired by Jetpack Compose's ScrollState, this centralizes scroll state for
multiple axes, not just a single axis.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, Mapping, Tuple

from nuiitivet.common.logging_once import exception_once
from nuiitivet.observable import State
from nuiitivet.widgeting.widget_size_change import queue_deferred_publish

from .types import ScrollDirection, ScrollPhysics


_logger = logging.getLogger(__name__)


class ScrollAxisState:
    """Holds scroll metrics for a single axis.

    ``offset`` and the metrics are per-instance ``State`` fields (class-
    level descriptors), so callers use ``.value`` and ``.subscribe(...)``.
    Layout must not write a State, so :meth:`set_metrics` records metrics
    in plain fields — read same-frame by paint, hit-testing and clamping — and
    :meth:`publish_metrics` writes the States between frames; subscribers
    see metrics one frame after the layout that measured them. The
    scroll position stays within ``0 .. max_extent``: :attr:`clamped_offset`
    clamps ``offset`` against the metrics the latest layout recorded, and
    :meth:`publish_metrics` writes the clamped value back. Content that
    shrinks below the offset leaves the viewport at its new end in the same
    frame. An initial offset waits for the first layout to learn its upper
    bound.
    """

    offset = State(0.0)
    max_extent = State(0.0)
    viewport_size = State(0)
    content_size = State(0)

    def __init__(self, axis: ScrollDirection, initial: float = 0.0) -> None:
        self.axis = axis
        self._max_extent: float = 0.0
        self._viewport_size: int = 0
        self._content_size: int = 0
        self._measured = False
        try:
            setattr(self, "offset", max(0.0, float(initial)))
        except Exception:
            exception_once(
                _logger,
                "scroll_axis_state_init_offset_exc",
                "ScrollAxisState offset initialization failed",
            )

    @property
    def clamped_offset(self) -> float:
        """``offset`` within ``0 .. max_extent``, the position paint and hit tests use.

        Before a layout records the metrics, ``max_extent`` is unknown and
        only the lower bound applies.
        """
        offset = max(0.0, float(self.offset.value))
        if not self._measured:
            return offset
        return min(offset, self._max_extent)

    def set_metrics(self, max_extent: float, viewport_size: int, content_size: int) -> bool:
        """Record the metrics synchronously; report whether anything changed."""
        recorded = (float(max_extent), int(viewport_size), int(content_size))
        changed = not self._measured or recorded != (self._max_extent, self._viewport_size, self._content_size)
        self._max_extent, self._viewport_size, self._content_size = recorded
        self._measured = True
        return changed

    def publish_metrics(self) -> None:
        """Publish the recorded metrics and the clamped offset to the States (call between frames)."""
        self.max_extent.value = self._max_extent
        self.viewport_size.value = self._viewport_size
        self.content_size.value = self._content_size
        clamped = self.clamped_offset
        if clamped != self.offset.value:
            self.offset.value = clamped


class ScrollController:
    """Manages scroll state and provides scroll operations.

    ScrollController is used together with VerticalScrollable /
    HorizontalScrollable. When one is not supplied, those widgets create one
    internally. Scroll behavior (``physics``) and wheel sensitivity
    (``scroll_multiplier``) are held by the controller.

    Examples:
        Basic usage (auto-created):
            VerticalScrollable(child=Column([...]))

        Controlled externally:
            controller = ScrollController()
            VerticalScrollable(child=..., controller=controller)
            controller.scroll_to_end()

        Observing the scroll position:
            controller = ScrollController()
            axis = controller.axis_state(controller.primary_axis)
            axis.offset.subscribe(lambda pos: print(f"At {pos}"))
            VerticalScrollable(child=..., controller=controller)
    """

    def __init__(
        self,
        *,
        axes: Iterable[ScrollDirection] | None = None,
        primary_axis: ScrollDirection | None = None,
        initial_offsets: Mapping[ScrollDirection, float] | None = None,
        physics: ScrollPhysics | str = ScrollPhysics.CLAMP,
        scroll_multiplier: float = 20.0,
    ):
        """Initialize the ScrollController.

        Args:
            axes: The set of managed axes (defaults to vertical only).
            primary_axis: The axis referenced by helpers like get_offset()/is_at_start.
            initial_offsets: Per-axis initial offset overrides, clamped to
                ``0 .. max_extent`` once the first layout measures the axis.
            physics: Scroll behavior (clamp / disabled). See :class:`ScrollPhysics`.
            scroll_multiplier: Scroll amount in pixels per mouse-wheel step.
        """
        axis_list: Tuple[ScrollDirection, ...]
        if axes is None:
            axis_list = (ScrollDirection.VERTICAL,)
        else:
            deduped = []
            for axis in axes:
                axis = axis if isinstance(axis, ScrollDirection) else ScrollDirection(axis)
                if axis not in deduped:
                    deduped.append(axis)
            if not deduped:
                raise ValueError("ScrollController requires at least one axis")
            axis_list = tuple(deduped)

        if primary_axis is None:
            primary_axis = axis_list[0]
        elif primary_axis not in axis_list:
            raise ValueError("primary_axis must be part of axes")

        self._axes: Tuple[ScrollDirection, ...] = axis_list
        self._primary_axis: ScrollDirection = primary_axis
        self._physics: ScrollPhysics = physics if isinstance(physics, ScrollPhysics) else ScrollPhysics(physics)
        self._scroll_multiplier: float = float(scroll_multiplier)

        offsets: Dict[ScrollDirection, float] = {}
        if initial_offsets:
            offsets = {ScrollDirection(k): float(v) for k, v in initial_offsets.items()}

        self._axis_states: Dict[ScrollDirection, ScrollAxisState] = {}
        for axis in self._axes:
            axis_initial = offsets.get(axis, 0.0)
            self._axis_states[axis] = ScrollAxisState(axis, initial=float(axis_initial))

    @property
    def axes(self) -> Tuple[ScrollDirection, ...]:
        return self._axes

    @property
    def primary_axis(self) -> ScrollDirection:
        return self._primary_axis

    @property
    def physics(self) -> ScrollPhysics:
        """Scroll behavior (clamp / disabled)."""
        return self._physics

    @property
    def scroll_multiplier(self) -> float:
        """Scroll amount in pixels per mouse-wheel step."""
        return self._scroll_multiplier

    def has_axis(self, axis: ScrollDirection) -> bool:
        return axis in self._axis_states

    def axis_state(self, axis: ScrollDirection) -> ScrollAxisState:
        try:
            return self._axis_states[axis]
        except KeyError as exc:  # pragma: no cover
            raise ValueError(f"ScrollController does not manage axis {axis}") from exc

    def _resolve_axis(self, axis: ScrollDirection | None) -> ScrollAxisState:
        if axis is None:
            axis = self._primary_axis
        return self.axis_state(axis)

    def _primary_axis_state(self) -> ScrollAxisState:
        return self.axis_state(self._primary_axis)

    @property
    def max_extent(self) -> float:
        """Maximum scrollable distance in pixels.

        Computed as content_size - viewport_size. Updated by the layout of
        the ``ScrollViewport`` that applies this controller.
        """
        return self._primary_axis_state()._max_extent

    def axis_max_extent(self, axis: ScrollDirection) -> float:
        return self.axis_state(axis)._max_extent

    @property
    def viewport_size(self) -> int:
        """Viewport size in pixels."""
        return self._primary_axis_state()._viewport_size

    def axis_viewport_size(self, axis: ScrollDirection) -> int:
        return self.axis_state(axis)._viewport_size

    @property
    def content_size(self) -> int:
        """Total content size in pixels."""
        return self._primary_axis_state()._content_size

    def axis_content_size(self, axis: ScrollDirection) -> int:
        return self.axis_state(axis)._content_size

    @property
    def is_at_start(self) -> bool:
        return self.get_offset() <= 0

    @property
    def is_at_end(self) -> bool:
        return self.get_offset() >= self.max_extent

    def get_offset(self, axis: ScrollDirection | None = None) -> float:
        """Return the scroll position of ``axis`` (the primary axis by default), within ``0 .. max_extent``."""
        return self._resolve_axis(axis).clamped_offset

    def metrics(self, axis: ScrollDirection | None = None) -> Dict[str, Any]:
        """Report one axis's scroll position as plain, JSON-safe values.

        For observers outside the scroll machinery -- the dev bridge's
        ``scroll`` action -- which need to tell "the region moved" from "it was
        already at the end", a distinction a bare success reply cannot carry.

        Returns:
            ``{"axis", "offset", "max_extent", "at_start", "at_end"}``.
        """
        state = self._resolve_axis(axis)
        offset = state.clamped_offset
        max_extent = float(state._max_extent)
        return {
            "axis": state.axis.value,
            "offset": offset,
            "max_extent": max_extent,
            "at_start": offset <= 0.0,
            "at_end": offset >= max_extent,
        }

    def scroll_to(self, offset: float, *, axis: ScrollDirection | None = None) -> None:
        """Scroll to the given offset.

        The offset is clamped to the range 0 .. max_extent.

        Args:
            offset: Target scroll position in pixels.
        """
        axis_state = self._resolve_axis(axis)
        clamped = max(0.0, min(float(offset), axis_state._max_extent))
        try:
            axis_state.offset.value = clamped
        except Exception:
            try:
                axis_state.offset.value = clamped
            except Exception:
                exception_once(
                    _logger,
                    "scroll_controller_scroll_to_set_offset_exc",
                    "ScrollController scroll_to failed to set offset",
                )

    def scroll_by(self, delta: float, *, axis: ScrollDirection | None = None) -> None:
        """Scroll relative to the current position."""
        axis_state = self._resolve_axis(axis)
        self.scroll_to(axis_state.clamped_offset + delta, axis=axis_state.axis)

    def scroll_to_start(self, *, axis: ScrollDirection | None = None) -> None:
        axis_state = self._resolve_axis(axis)
        try:
            axis_state.offset.value = 0.0
        except Exception:
            try:
                axis_state.offset.value = 0.0
            except Exception:
                exception_once(
                    _logger,
                    "scroll_controller_scroll_to_start_set_offset_exc",
                    "ScrollController scroll_to_start failed to set offset",
                )

    def scroll_to_end(self, *, axis: ScrollDirection | None = None) -> None:
        axis_state = self._resolve_axis(axis)
        try:
            axis_state.offset.value = axis_state._max_extent
        except Exception:
            try:
                axis_state.offset.value = axis_state._max_extent
            except Exception:
                exception_once(
                    _logger,
                    "scroll_controller_scroll_to_end_set_offset_exc",
                    "ScrollController scroll_to_end failed to set offset",
                )

    def _update_metrics(
        self,
        max_extent: float,
        viewport_size: int,
        content_size: int,
        *,
        axis: ScrollDirection | None = None,
        widget: Any = None,
    ) -> None:
        """Record scroll metrics and queue their State publish.

        For ``ScrollViewport`` only. Called from ``layout()``, where a
        State write is forbidden; *widget* has a frame requested for the
        flush.
        """
        state = self._resolve_axis(axis)
        if state.set_metrics(max_extent, viewport_size, content_size):
            queue_deferred_publish(state, state.publish_metrics, affects_layout=True, widget=widget)


__all__ = ["ScrollAxisState", "ScrollController"]
