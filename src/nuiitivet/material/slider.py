"""Material Design 3 Slider widgets."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Sequence, Tuple, cast

from nuiitivet.common.logging_once import exception_once
from nuiitivet.input.codes import MOD_SHIFT
from nuiitivet.input.pointer import PointerEvent, PointerEventType
from nuiitivet.material.interactive_widget import InteractiveWidget, style_skcolor
from nuiitivet.material.motion import EXPRESSIVE_DEFAULT_EFFECTS
from nuiitivet.material.styles.slider_style import SliderStyle
from nuiitivet.observable import ReadOnlyStateProtocol, StateProtocol
from nuiitivet.rendering.sizing import Sizing, SizingLike, parse_sizing
from nuiitivet.widgeting.callbacks import ValueCallback, invoke_event_handler
from nuiitivet.widgeting.paint_replay import replay_safe
from nuiitivet.widgets.interaction import DraggableNode, FocusScope, PointerInputNode, VirtualStopPolicy
from nuiitivet.widgets.semantics import Semantics, SemanticsNode, SemanticsRole
from nuiitivet.animation import Animatable

_logger = logging.getLogger(__name__)

# Read for a range slider's handles unless semantics() names them.
_HANDLE_LABELS = ("Range start", "Range end")


class Orientation(Enum):
    """Slider orientation."""

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"


@dataclass(frozen=True, slots=True)
class _TrackGeometry:
    """The track and the handle's travel, in the coordinates of the rect they were derived from.

    ``x``, ``y``, ``width`` and ``height`` are the active track's. The inactive
    track lies ``inactive_inset`` inside its long edges, or outside when negative.
    """

    x: float
    y: float
    width: float
    height: float
    inactive_inset: float
    start: float
    end: float
    handle_start: float
    handle_end: float


def _resolve_length_sizing(length: SizingLike) -> Sizing:
    return parse_sizing(length, default=Sizing.weight(1.0))


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _range_state(end: float | ReadOnlyStateProtocol[float]) -> Optional[ReadOnlyStateProtocol[float]]:
    """Return ``end`` when it is a State, ``None`` when it is a number."""
    if hasattr(end, "subscribe") and hasattr(end, "value"):
        return cast("ReadOnlyStateProtocol[float]", end)
    return None


def _range_value(end: float | ReadOnlyStateProtocol[float]) -> float:
    state = _range_state(end)
    return float(state.value) if state is not None else float(cast(float, end))


class _SliderBase(InteractiveWidget):
    """Shared behavior for slider widgets."""

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`SliderStyle`'s presets."""
        return {"style": SliderStyle}

    def __init__(
        self,
        *,
        min_value: float | ReadOnlyStateProtocol[float],
        max_value: float | ReadOnlyStateProtocol[float],
        stops: Optional[int],
        show_value_indicator: bool,
        disabled: bool | ReadOnlyStateProtocol[bool],
        orientation: Orientation,
        length: SizingLike,
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int],
        style: Optional["SliderStyle"],
        key: Optional[str] = None,
    ) -> None:
        """Initialize shared slider state.

        Args:
            min_value: Minimum value, or a State of it.
            max_value: Maximum value, or a State of it.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            orientation: Slider orientation.
            length: Axis length sizing.
            padding: Insets from the allocated rect to the slider.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        self._min_state = _range_state(min_value)
        self._max_state = _range_state(max_value)
        self._min_value = _range_value(min_value)
        self._max_value = _range_value(max_value)
        self._stops = int(stops) if stops is not None else None
        self._show_value_indicator = bool(show_value_indicator)
        self._orientation = orientation
        self._style = style
        style_for_layout = style or SliderStyle.default()

        self._active_handle_index = 0
        self._space_accel_armed = False

        self._state_layer_anim: Animatable[float] = Animatable(0.0, motion=EXPRESSIVE_DEFAULT_EFFECTS)
        self._handle_width_anim: Animatable[float] = Animatable(
            style_for_layout.handle_width, motion=EXPRESSIVE_DEFAULT_EFFECTS
        )

        default_padding = 0 if padding is None else padding
        if orientation is Orientation.HORIZONTAL:
            resolved_width = _resolve_length_sizing(length)
            resolved_height = Sizing.fixed(int(math.ceil(self._cross_axis_size(style_for_layout))))
        else:
            resolved_width = Sizing.fixed(int(math.ceil(self._cross_axis_size(style_for_layout))))
            resolved_height = _resolve_length_sizing(length)

        super().__init__(
            width=resolved_width,
            height=resolved_height,
            padding=default_padding,
            disabled=disabled,
            focusable=True,
            key=key,
        )

        self._state_layer_anim.subscribe(self._invalidate_on_value)
        self._handle_width_anim.subscribe(self._invalidate_on_value)

        self._drag_node = DraggableNode(
            on_drag_start=self._on_drag_start,
            on_drag_update=self._on_drag_update,
            on_drag_end=self._on_drag_end,
            hit_test=self._hit_test_handle,
        )
        self.add_node(self._drag_node)

        self._track_node = PointerInputNode(hit_test=self._hit_test_track)
        self._track_node.enable_click(on_press=self._on_track_press)
        self.add_node(self._track_node)

        self._handle_count = 1

        # The handles are the scope's members: Tab roves between them and escapes
        # to the next widget past the last one. A single-handle slider is a
        # one-member scope, so Tab passes straight through it.
        self.add_node(
            FocusScope(
                VirtualStopPolicy(
                    count=lambda: self._handle_count,
                    get_current=lambda: self._active_handle_index,
                    set_current=self._set_active_handle_index,
                )
            )
        )

    @property
    def style(self) -> SliderStyle:
        if self._style is not None:
            return self._style
        try:
            from nuiitivet.material.theme.theme_data import MaterialThemeData
            from nuiitivet.theme.theme import Theme

            theme = Theme.of(self).extension(MaterialThemeData)
            if theme is not None:
                return theme.slider_style
        except Exception:
            pass
        return SliderStyle.default()

    def _cross_axis_size(self, style) -> float:
        return max(style.active_handle_height, style.state_layer_size, 48.0)

    def on_mount(self) -> None:
        super().on_mount()
        if self._min_state is not None:
            self._observe(self._min_state, lambda v: self._set_range(float(v), self._max_value))
        if self._max_state is not None:
            self._observe(self._max_state, lambda v: self._set_range(self._min_value, float(v)))

    def on_unmount(self) -> None:
        # A running animation stays on the clock's frame ticker until it lands: land it now.
        for anim in (self._state_layer_anim, self._handle_width_anim):
            anim.snap_to(anim.target)
        super().on_unmount()

    def _set_range(self, minimum: float, maximum: float) -> None:
        """Redraw for a new range; the value is not written, since an app may send each write to a device."""
        if minimum == self._min_value and maximum == self._max_value:
            return
        self._min_value = minimum
        self._max_value = maximum
        self.invalidate()

    def _drawn_value(self, value: float) -> float:
        """Return ``value`` clamped into the range, where its handle is drawn."""
        return _clamp(value, self._min_value, self._max_value)

    def _value_to_ratio(self, value: float) -> float:
        span = self._max_value - self._min_value
        if span <= 0.0:
            return 0.0
        return _clamp((value - self._min_value) / span, 0.0, 1.0)

    def _ratio_to_value(self, ratio: float) -> float:
        ratio = _clamp(ratio, 0.0, 1.0)
        if self._stops is not None and self._stops >= 2:
            steps = max(2, int(self._stops))
            idx = int(round(ratio * (steps - 1)))
            ratio = float(idx) / float(steps - 1)
        span = self._max_value - self._min_value
        return self._min_value + (span * ratio)

    def _track_ratio_from_pointer(self, event: PointerEvent) -> float:
        geometry = self._input_geometry()
        axis_value = event.x if self._orientation is Orientation.HORIZONTAL else event.y
        h_span = geometry.handle_end - geometry.handle_start
        if h_span <= 0.0:
            return 0.0
        ratio = _clamp((axis_value - geometry.handle_start) / h_span, 0.0, 1.0)
        # Vertical: invert so larger value is at the top (smaller y)
        if self._orientation is Orientation.VERTICAL:
            ratio = 1.0 - ratio
        return ratio

    def _get_active_state_layer_opacity(self) -> float:
        target = super()._get_active_state_layer_opacity()
        if abs(self._state_layer_anim.target - target) > 1e-6:
            self._state_layer_anim.target = target
        return float(self._state_layer_anim.value)

    def _on_drag_start(self, event: PointerEvent) -> None:
        self._active_handle_index = self._pick_handle_index(event)
        self._update_value_from_ratio(self._track_ratio_from_pointer(event), from_track=False)

    def _on_drag_update(self, event: PointerEvent, _dx: float, _dy: float) -> None:
        self._update_value_from_ratio(self._track_ratio_from_pointer(event), from_track=False)

    def _on_drag_end(self, _event: PointerEvent) -> None:
        pass

    def _on_track_press(self, event: PointerEvent) -> None:
        self._active_handle_index = self._pick_handle_index(event)
        self._update_value_from_ratio(self._track_ratio_from_pointer(event), from_track=True)
        # Hand off to the drag node so subsequent MOVE events continue
        # to update the handle position while the pointer is held down.
        self._drag_node.activate(event)

    def _hit_test_track(self, x: float, y: float) -> bool:
        track = self._input_geometry()
        reach = max(0.0, -track.inactive_inset)
        reach_x, reach_y = (0.0, reach) if self._orientation is Orientation.HORIZONTAL else (reach, 0.0)
        return (
            track.x - reach_x <= x <= track.x + track.width + reach_x
            and track.y - reach_y <= y <= track.y + track.height + reach_y
        )

    def _hit_test_handle(self, x: float, y: float) -> bool:
        centers = self._handle_centers(self._input_geometry())
        handle_w = self._current_handle_width()
        handle_h = float(self.style.active_handle_height)
        if self._orientation is Orientation.VERTICAL:
            handle_w, handle_h = handle_h, handle_w

        for idx, (cx, cy) in enumerate(centers):
            half_w = handle_w / 2.0 + 6.0
            half_h = handle_h / 2.0 + 6.0
            if (cx - half_w) <= x <= (cx + half_w) and (cy - half_h) <= y <= (cy + half_h):
                self._active_handle_index = idx
                return True
        return False

    def _handle_dimensions(self, handle_width: float, style: SliderStyle) -> Tuple[float, float]:
        """Return the (width, height) a handle of ``handle_width`` paints at."""
        height = float(style.active_handle_height)
        if self._orientation is Orientation.VERTICAL:
            return (height, handle_width)
        return (handle_width, height)

    def _current_handle_width(self) -> float:
        target = (
            float(self.style.handle_width_focused)
            if (self.should_show_focus_ring or self.state.pressed)
            else float(self.style.handle_width)
        )
        if abs(self._handle_width_anim.target - target) > 1e-6:
            self._handle_width_anim.target = target
        return float(self._handle_width_anim.value)

    def on_key_event(self, key: str, modifier_keys: int = 0) -> bool:
        if self.disabled:
            return False

        key_name = (key or "").lower()

        if key_name == "space":
            self._space_accel_armed = True
            return True

        inc = key_name in ("right", "up")
        dec = key_name in ("left", "down")
        if not inc and not dec:
            self._space_accel_armed = False
            return super().on_key_event(key, modifier_keys)

        step = self._keyboard_step(modifier_keys, large=self._space_accel_armed)
        delta = step if inc else -step
        self._step_active_handle(delta)
        self._space_accel_armed = False
        return True

    def _set_active_handle_index(self, index: int) -> None:
        """Make the handle at ``index`` the keyboard target. Called by the FocusScope."""
        self._active_handle_index = max(0, min(self._handle_count - 1, int(index)))
        self.invalidate()

    def _create_semantics_node(self) -> SemanticsNode:
        return SemanticsNode(self._semantics, parts=self._semantics_parts, on_adjust=self._semantics_adjust)

    def _semantics_parts(self) -> Sequence[Semantics]:
        """What each handle says, when the slider has more than one."""
        return ()

    def _semantics_adjust(self, part: int, direction: int) -> None:
        """Step the handle ``part``, or the only one, as an arrow key does."""
        if self.disabled:
            return
        if part >= 0:
            self._set_active_handle_index(part)
        self._step_active_handle(direction * self._keyboard_step(0))

    def _keyboard_step(self, modifier_keys: int, *, large: bool = False) -> float:
        span = max(1e-6, self._max_value - self._min_value)
        if self._stops is not None and self._stops >= 2:
            unit = span / float(max(1, self._stops - 1))
        else:
            unit = span * 0.01

        if large:
            unit *= 10.0

        if modifier_keys & MOD_SHIFT:
            unit *= 10.0
        return unit

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        w_dim = self.width_sizing
        h_dim = self.height_sizing
        default_cross = int(math.ceil(self._cross_axis_size(self.style)))

        width = (
            int(w_dim.value) if w_dim.kind == "fixed" else (int(max_width) if max_width is not None else default_cross)
        )
        height = (
            int(h_dim.value)
            if h_dim.kind == "fixed"
            else (int(max_height) if max_height is not None else default_cross)
        )

        l, t, r, b = self.padding
        return (int(width) + l + r, int(height) + t + b)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        try:
            from nuiitivet.material.theme.color_role import ColorRole
            from nuiitivet.material.theme.theme_data import MaterialThemeData
            from nuiitivet.rendering.skia import draw_oval, draw_round_rect, make_paint, make_rect, skcolor
            from nuiitivet.theme.theme import Theme

            self.set_last_rect(x, y, width, height)
            self.draw_background(canvas, *self.content_rect(x, y, width, height))
            track = self._track_geometry(float(x), float(y), float(width), float(height))

            style = self.style
            theme = Theme.of(self)
            mat = theme.extension(MaterialThemeData)
            roles = mat.roles if mat is not None else {}

            if self.disabled:
                active_track_color = style_skcolor(
                    theme, style.disabled_active_track_color, "#000000", style.disabled_active_track_alpha
                )
                inactive_track_color = style_skcolor(
                    theme, style.disabled_inactive_track_color, "#000000", style.disabled_inactive_track_alpha
                )
                handle_color = style_skcolor(theme, style.disabled_handle_color, "#000000", style.disabled_handle_alpha)
                active_stop_color = inactive_stop_color = inactive_track_color
            else:
                active_track_color = style_skcolor(theme, style.active_track_color, "#000000")
                inactive_track_color = style_skcolor(theme, style.inactive_track_color, "#9E9E9E")
                handle_color = style_skcolor(theme, style.handle_color, "#000000")
                active_stop_color = style_skcolor(theme, style.active_stop_indicator_color, "#FFFFFF")
                inactive_stop_color = style_skcolor(theme, style.inactive_stop_indicator_color, "#000000")

            inactive_radius = float(style.inactive_track_trailing_shape)
            active_radius = float(style.active_track_leading_shape)

            active_start, active_end = self._active_range_ratio()
            if active_end < active_start:
                active_start, active_end = active_end, active_start

            # --- Segment-based track rendering (handle gap on both sides) ---
            handle_w_now = self._current_handle_width()
            lead = float(style.handle_leading_space)
            trail = float(style.handle_trailing_space)
            centers_now = self._handle_centers(track)

            # Compute blocked (handle gap) zones in axis coordinates
            # The axis dimension of the handle is always handle_w_now (the thin/short side).
            # active_handle_height is the cross-axis dimension in both orientations.
            blocked: list[tuple[float, float]] = []
            for hx, hy in centers_now:
                half = handle_w_now / 2.0
                center_ax = hx if self._orientation is Orientation.HORIZONTAL else hy
                blocked.append((center_ax - half - lead, center_ax + half + trail))
            blocked.sort()
            h_span = track.handle_end - track.handle_start

            def _ratio_to_ax(ratio: float) -> float:
                """Map active range ratio to canvas axis coord.

                Boundary values (0 / 1) snap to the track ends so the active
                track always fills flush to the edge of the full track rect.
                Interior values map through the handle movable range.
                Vertical orientation is inverted (larger value = smaller y = top).
                """
                if self._orientation is Orientation.VERTICAL:
                    if ratio <= 0.0:
                        return track.end
                    if ratio >= 1.0:
                        return track.start
                    return track.handle_start + (1.0 - ratio) * h_span
                else:
                    if ratio <= 0.0:
                        return track.start
                    if ratio >= 1.0:
                        return track.end
                    return track.handle_start + ratio * h_span

            a_s_ax = _ratio_to_ax(active_start)
            a_e_ax = _ratio_to_ax(active_end)
            # Ensure axis ordering (vertical inversion swaps the two)
            if a_s_ax > a_e_ax:
                a_s_ax, a_e_ax = a_e_ax, a_s_ax

            # Extra gaps at active boundary points (e.g. center of CenteredSlider)
            # No handle exists at these points, so the gap is just 6dp total (3dp each side).
            center_half_gap = float(style.handle_leading_space) / 2.0
            for br in self._active_boundary_ratios():
                bax = _ratio_to_ax(br)
                blocked.append((bax - center_half_gap, bax + center_half_gap))
            blocked.sort()

            # Build cut points and draw non-blocked segments
            # Only cut at track boundaries, active range boundaries, and handle gap boundaries
            # (do NOT cut at the handle's travel ends — those are for handle movement only)
            cut_set = {
                track.start,
                track.end,
                a_s_ax,
                a_e_ax,
            }
            for bs, be in blocked:
                cut_set.update((bs, be))
            cuts = sorted(c for c in cut_set if track.start - 1e-6 <= c <= track.end + 1e-6)

            for i in range(len(cuts) - 1):
                sa, ea = cuts[i], cuts[i + 1]
                if ea - sa < 0.5:
                    continue
                mid = (sa + ea) / 2.0
                if any(bs <= mid <= be for bs, be in blocked):
                    continue  # inside handle gap
                is_active = a_s_ax - 1e-6 <= mid <= a_e_ax + 1e-6
                seg_color = active_track_color if is_active else inactive_track_color
                seg_paint = make_paint(color=seg_color, style="fill", aa=True)
                seg_radius = active_radius if is_active else inactive_radius
                inset = 0.0 if is_active else track.inactive_inset

                # Per-corner radii: only apply radius on edges at track ends.
                # Edges adjacent to handle gaps or active boundaries are flat (0).
                at_start = abs(sa - track.start) < 1.0
                at_end = abs(ea - track.end) < 1.0
                if self._orientation is Orientation.HORIZONTAL:
                    # Rect corners: [TL, TR, BR, BL]
                    # Left edge = at_start, Right edge = at_end
                    r_left = seg_radius if at_start else 0.0
                    r_right = seg_radius if at_end else 0.0
                    seg_radii = [r_left, r_right, r_right, r_left]
                    seg_rect = make_rect(sa, track.y + inset, ea - sa, track.height - 2.0 * inset)
                else:
                    # Rect corners: [TL, TR, BR, BL]
                    # Top edge = at_start, Bottom edge = at_end
                    r_top = seg_radius if at_start else 0.0
                    r_bottom = seg_radius if at_end else 0.0
                    seg_radii = [r_top, r_top, r_bottom, r_bottom]
                    seg_rect = make_rect(track.x + inset, sa, track.width - 2.0 * inset, ea - sa)
                if seg_rect is not None and seg_paint is not None:
                    draw_round_rect(canvas, seg_rect, seg_radii, seg_paint)

            # --- Stop indicators ---
            stop_r = float(style.stop_indicator_size) / 2.0
            # Inset from track ends: stop_r + trailing_space creates 4dp visible gap
            stop_inset = stop_r + float(style.stop_indicator_trailing_space)
            stop_range_s = track.start + stop_inset
            stop_range_e = track.end - stop_inset
            # Handle proximity gap: stop_r + trailing_space + half-handle (axis dim = handle_w_now)
            handle_gap = stop_inset + handle_w_now / 2.0

            if self._stops is not None and self._stops >= 2:
                steps = max(2, int(self._stops))
                stop_ts = [float(i) / float(steps - 1) for i in range(steps)]
            else:
                # stops 未指定: 終了端のみ1個表示
                stop_ts = [1.0]

            for t in stop_ts:
                # Map value ratio to axis position.
                # Vertical: t=1.0 (max value) → top = stop_range_s (small y)
                if self._orientation is Orientation.VERTICAL:
                    axis_pos = stop_range_s + (stop_range_e - stop_range_s) * (1.0 - t)
                else:
                    axis_pos = stop_range_s + (stop_range_e - stop_range_s) * t
                # t is already the value ratio, use it directly for active/inactive color
                stop_ratio = t
                if self._orientation is Orientation.HORIZONTAL:
                    sx, sy = axis_pos, track.y + track.height / 2.0
                    near_handle = any(abs(sx - hx) < handle_gap for hx, _hy in centers_now)
                else:
                    sx, sy = track.x + track.width / 2.0, axis_pos
                    near_handle = any(abs(sy - hy) < handle_gap for _hx, hy in centers_now)
                if near_handle:
                    continue
                stop_rect = make_rect(sx - stop_r, sy - stop_r, stop_r * 2.0, stop_r * 2.0)
                if stop_rect is None:
                    continue
                color = active_stop_color if active_start <= stop_ratio <= active_end else inactive_stop_color
                stop_paint = make_paint(color=color, style="fill", aa=True)
                if stop_paint is not None:
                    draw_oval(canvas, stop_rect, stop_paint)

            layer_alpha = self._get_active_state_layer_opacity()
            centers = self._handle_centers(track)
            if centers:
                active_index = max(0, min(self._active_handle_index, len(centers) - 1))
                cx, cy = centers[active_index]

                # Only the handle the user is on narrows: the others keep the
                # resting width (a RangeSlider must not shrink both handles).
                handle_w, handle_h = self._handle_dimensions(self._current_handle_width(), style)
                idle_w, idle_h = self._handle_dimensions(float(style.handle_width), style)

                if layer_alpha > 0.0:
                    # State layer: same rect and radius as the handle itself.
                    layer_rect = make_rect(cx - handle_w / 2.0, cy - handle_h / 2.0, handle_w, handle_h)
                    if layer_rect is not None:
                        layer_color = roles.get(ColorRole.PRIMARY, "#000000")
                        layer_paint = make_paint(color=skcolor(layer_color, layer_alpha), style="fill", aa=True)
                        if layer_paint is not None:
                            draw_round_rect(canvas, layer_rect, min(handle_w, handle_h) / 2.0, layer_paint)

                for idx, (hx, hy) in enumerate(centers):
                    w, h = (handle_w, handle_h) if idx == active_index else (idle_w, idle_h)
                    handle_rect = make_rect(hx - w / 2.0, hy - h / 2.0, w, h)
                    if handle_rect is None:
                        continue
                    handle_paint = make_paint(color=handle_color, style="fill", aa=True)
                    if handle_paint is not None:
                        draw_round_rect(canvas, handle_rect, min(w, h) / 2.0, handle_paint)

                if self.should_show_focus_ring:
                    focus_stroke = max(1.0, float(style.focus_stroke_ratio) * 48.0)
                    focus_offset = float(style.focus_offset_ratio) * 48.0
                    # Inflate handle rect: offset outward + half stroke so stroke center is at offset
                    inflation = focus_offset + focus_stroke / 2.0
                    f_w = handle_w + inflation * 2.0
                    f_h = handle_h + inflation * 2.0
                    f_r = min(handle_w, handle_h) / 2.0 + inflation
                    focus_rect = make_rect(cx - f_w / 2.0, cy - f_h / 2.0, f_w, f_h)
                    if focus_rect is not None:
                        focus_paint = make_paint(
                            color=style_skcolor(theme, style.focus_color, "#000000", style.focus_alpha),
                            style="stroke",
                            stroke_width=focus_stroke,
                            aa=True,
                        )
                        if focus_paint is not None:
                            draw_round_rect(canvas, focus_rect, f_r, focus_paint)

                if self._show_value_indicator and self.state.dragging:
                    active_value = self._active_value_for_indicator()
                    self._draw_value_indicator(canvas, cx, cy, active_value)

            self.draw_children(canvas, x, y, width, height)
            self.draw_border(canvas, *self.content_rect(x, y, width, height))
        except Exception:
            exception_once(_logger, "slider_paint_exc", "Slider paint raised")

    def _drawn_outsets(self) -> Optional[Tuple[int, int, int, int]]:
        # The value bubble stands far outside the track while the handle is dragged.
        if self._show_value_indicator and self.state.dragging:
            return None
        return super()._drawn_outsets()

    def _draw_value_indicator(self, canvas, cx: float, cy: float, value: float) -> None:
        from nuiitivet.rendering.skia import (
            draw_round_rect,
            get_typeface,
            make_font,
            make_paint,
            make_rect,
            make_text_blob,
            measure_text_ink_bounds,
        )
        from nuiitivet.theme.theme import Theme

        style = self.style
        theme = Theme.of(self)

        bubble_w = float(style.value_indicator_width)
        bubble_h = float(style.value_indicator_height)
        bubble_r = bubble_h / 2.0
        bottom_gap = float(style.value_indicator_bottom_space)

        if self._orientation is Orientation.HORIZONTAL:
            bx = cx - (bubble_w / 2.0)
            by = cy - (bubble_h + bottom_gap)
        else:
            bx = cx - (bubble_w + bottom_gap)
            by = cy - (bubble_h / 2.0)

        bubble_rect = make_rect(bx, by, bubble_w, bubble_h)
        if bubble_rect is None:
            return

        bubble_color = style_skcolor(theme, style.value_indicator_color, "#1F1F1F")
        bubble_paint = make_paint(color=bubble_color, style="fill", aa=True)
        if bubble_paint is None:
            return

        draw_round_rect(canvas, bubble_rect, bubble_r, bubble_paint)

        label = self._format_value_label(value)
        tf = get_typeface(fallback_to_default=True)
        if tf is None:
            return

        font_size = max(12, int(round(bubble_h * 0.38)))
        font = make_font(tf, font_size)
        if font is None:
            return

        blob = make_text_blob(label, font)
        if blob is None:
            return

        ink_left, ink_top, ink_right, ink_bottom = measure_text_ink_bounds(tf, font_size, label)
        ink_w = max(0.0, float(ink_right) - float(ink_left))
        ink_h = max(0.0, float(ink_bottom) - float(ink_top))

        tx = bx + (bubble_w - ink_w) / 2.0 - float(ink_left)
        ty = by + (bubble_h - ink_h) / 2.0 - float(ink_top)

        text_color = style_skcolor(theme, style.value_indicator_text_color, "#FFFFFF")
        text_paint = make_paint(color=text_color, style="fill", aa=True)
        if text_paint is None:
            return

        canvas.drawTextBlob(blob, tx, ty, text_paint)

    def _track_geometry(self, x: float, y: float, width: float, height: float) -> _TrackGeometry:
        """Return the track for a widget rect; ``paint`` and input derive it, neither stores it."""
        cx, cy, cw, ch = self.content_rect(int(x), int(y), int(width), int(height))
        style = self.style
        room = float(ch) if self._orientation is Orientation.HORIZONTAL else float(cw)
        track_thickness = max(1.0, min(float(style.active_track_height), room))
        inactive_thickness = max(1.0, min(float(style.inactive_track_height), room))

        if self._orientation is Orientation.HORIZONTAL:
            track_w = max(1.0, float(cw))
            track_h = track_thickness
            track_x = float(cx)
            track_y = float(cy) + (float(ch) - track_h) / 2.0
            start, end = track_x, track_x + track_w
        else:
            track_w = track_thickness
            track_h = max(1.0, float(ch))
            track_x = float(cx) + (float(cw) - track_w) / 2.0
            track_y = float(cy)
            start, end = track_y, track_y + track_h

        # Handle movable range: inset by stop indicator size + spacing from track ends
        stop_inset = float(style.stop_indicator_size) / 2.0 + float(style.stop_indicator_trailing_space)
        handle_start = start + stop_inset
        return _TrackGeometry(
            x=track_x,
            y=track_y,
            width=track_w,
            height=track_h,
            inactive_inset=(track_thickness - inactive_thickness) / 2.0,
            start=start,
            end=end,
            handle_start=handle_start,
            handle_end=max(handle_start, end - stop_inset),
        )

    def _input_geometry(self) -> _TrackGeometry:
        """Return the track in the coordinates pointer events arrive in."""
        gx, gy, gw, gh = self.global_visual_rect or (0, 0, 0, 0)
        return self._track_geometry(float(gx), float(gy), float(gw), float(gh))

    def _point_on_track(self, track: _TrackGeometry, ratio: float) -> Tuple[float, float]:
        """Return the pixel (x, y) for a given ratio within the handle movable range."""
        ratio = _clamp(ratio, 0.0, 1.0)
        h_span = track.handle_end - track.handle_start
        if self._orientation is Orientation.HORIZONTAL:
            return (track.handle_start + h_span * ratio, track.y + track.height / 2.0)
        # Vertical: invert so larger value is at the top (smaller y)
        return (track.x + track.width / 2.0, track.handle_start + h_span * (1.0 - ratio))

    def _pick_handle_index(self, event: PointerEvent) -> int:
        centers = self._handle_centers(self._input_geometry())
        if len(centers) <= 1:
            return 0
        axis_value = event.x if self._orientation is Orientation.HORIZONTAL else event.y
        distances = [
            abs((cx if self._orientation is Orientation.HORIZONTAL else cy) - axis_value) for cx, cy in centers
        ]
        return 0 if distances[0] <= distances[1] else 1

    def _format_value_label(self, value: float) -> str:
        if abs(value - round(value)) < 1e-6:
            return str(int(round(value)))
        return f"{value:.2f}".rstrip("0").rstrip(".")

    def _update_value_from_ratio(self, ratio: float, *, from_track: bool) -> None:
        raise NotImplementedError

    def _step_active_handle(self, delta: float) -> None:
        raise NotImplementedError

    def _handle_centers(self, track: _TrackGeometry) -> Sequence[Tuple[float, float]]:
        raise NotImplementedError

    def _active_range_ratio(self) -> Tuple[float, float]:
        raise NotImplementedError

    def _active_value_for_indicator(self) -> float:
        raise NotImplementedError

    def _active_boundary_ratios(self) -> Sequence[float]:
        """Return extra value ratios where a handle-sized gap must be cut in the track.

        Used by CenteredSlider to add a gap at the center (value=0) point.
        """
        return ()


class _Slider(_SliderBase):
    """Shared single-handle slider behavior.

    Orientation and axis length are internal; concrete axis-specific
    subclasses fix the orientation and expose ``width`` / ``height``.
    """

    def __init__(
        self,
        value: float | ReadOnlyStateProtocol[float] = 0.0,
        *,
        on_change: Optional[ValueCallback[float]] = None,
        on_change_end: Optional[ValueCallback[float]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = 0.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        orientation: Orientation = Orientation.HORIZONTAL,
        length: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize Slider.

        Args:
            value: Current slider value, or a State of it. A read-only State
                is never written: the handle shows it, and a move only calls
                *on_change*. Assigning the slider's ``value`` then raises
                ``AttributeError``.
            on_change: Callback invoked when value changes.
            on_change_end: Callback invoked with the value when a drag is
                released, and after each keyboard step or accessibility
                adjustment.
            min_value: Minimum value, or a State of it.
            max_value: Maximum value, or a State of it. When either end changes, the
                handle is redrawn inside the new range. The value stays as it was, and
                ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handle sits at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            orientation: Slider orientation.
            length: Axis length sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        self._on_change = on_change
        self._on_change_end = on_change_end
        self._on_commit: Optional[ValueCallback[float]] = None
        # The value the open drag last produced; ``None`` outside a drag.
        self._gesture_value: Optional[float] = None
        self._value_external: ReadOnlyStateProtocol[float] | None = None
        # The same object as ``_value_external`` when that source is writable.
        self._value_writable: StateProtocol[float] | None = None

        if hasattr(value, "subscribe") and hasattr(value, "value"):
            self._value_external = cast("ReadOnlyStateProtocol[float]", value)
            if isinstance(value, StateProtocol):
                self._value_writable = cast("StateProtocol[float]", value)
            initial = float(self._value_external.value)
        else:
            initial = float(value)

        self._value = _clamp(initial, _range_value(min_value), _range_value(max_value))

        super().__init__(
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            orientation=orientation,
            length=length,
            padding=padding,
            style=style,
            key=key,
        )

    def on_mount(self) -> None:
        super().on_mount()
        if self._value_external is not None:
            self._observe(self._value_external, lambda _v: self._sync_from_external())
            self._sync_from_external()

    def _sync_from_external(self) -> None:
        if self._value_external is None:
            return
        next_value = _clamp(float(self._value_external.value), self._min_value, self._max_value)
        if abs(next_value - self._value) <= 1e-9:
            return
        self._value = next_value
        self.invalidate()

    def _source_value(self) -> float:
        return float(self._value_external.value) if self._value_external is not None else float(self._value)

    @property
    def value(self) -> float:
        """The value the slider shows, the dragged one during a gesture with ``on_commit``."""
        if self._on_commit is not None and self._gesture_value is not None:
            return self._gesture_value
        return self._source_value()

    @value.setter
    def value(self, new_value: float) -> None:
        if self._on_commit is not None:
            raise AttributeError("a deferred slider shows its value: assign the State it shows instead")
        if self._value_external is not None and self._value_writable is None:
            raise AttributeError("the slider was given a read-only State: assign its source instead")
        self._apply(self._normalize(new_value))

    def _normalize(self, value: float) -> float:
        """Clamp *value* to the range and snap it to the nearest stop."""
        next_value = _clamp(float(value), self._min_value, self._max_value)
        if self._stops is not None and self._stops >= 2:
            next_value = self._ratio_to_value(self._value_to_ratio(next_value))
        return next_value

    def _apply(self, value: float) -> None:
        """Write *value* to the source; a read-only source is left alone."""
        if self._value_external is not None and self._value_writable is None:
            return
        if self._value_writable is not None:
            self._value_writable.value = value
        self._value = value
        self.invalidate()

    def _report(self, callback: Optional[ValueCallback[float]], value: float, name: str) -> None:
        if callback is None:
            return
        invoke_event_handler(
            callback,
            value,
            error_key=f"slider_{name}",
            error_msg=f"Slider {name} raised",
            owner_name=type(self).__name__,
        )

    def _update_value_from_ratio(self, ratio: float, *, from_track: bool) -> None:
        del from_track
        next_value = self._ratio_to_value(ratio)
        # A source the slider does not write stays put, so the drag compares against itself.
        if self._gesture_value is not None and self._value_writable is None:
            previous = self._gesture_value
        else:
            previous = self.value
        self._gesture_value = next_value
        if abs(next_value - previous) <= 1e-9:
            return
        if self._on_commit is None:
            self._apply(next_value)
        else:
            self.invalidate()
        self._report(self._on_change, next_value, "on_change")

    def _on_drag_end(self, event: PointerEvent) -> None:
        released = self._gesture_value
        self._gesture_value = None
        self.invalidate()
        if released is None or event.type is PointerEventType.CANCEL:
            return
        if self._on_commit is not None and abs(released - self._source_value()) > 1e-9:
            self._report(self._on_commit, released, "on_commit")
        self._report(self._on_change_end, released, "on_change_end")

    def _step_active_handle(self, delta: float) -> None:
        if self._on_commit is not None:
            source = self._source_value()
            target = self._normalize(self._drawn_value(source) + delta)
            if abs(target - source) > 1e-9:
                self._report(self._on_commit, target, "on_commit")
        else:
            target = self._normalize(self._drawn_value(self.value) + delta)
            self._apply(target)
            self._report(self._on_change, target, "on_change")
        self._report(self._on_change_end, target, "on_change_end")

    def _apply_disabled(self, value: bool) -> None:
        if value:
            # The release of a drag open now never arrives, so the drag ends here, uncommitted.
            self._gesture_value = None
        super()._apply_disabled(value)

    def _defer(self, on_commit: ValueCallback[float]) -> None:
        """Make the slider drag a draft and hand it to *on_commit*; see ``deferred``."""
        self._on_commit = on_commit

    def _semantics(self) -> Optional[Semantics]:
        return Semantics(
            role=SemanticsRole.SLIDER,
            disabled=self.disabled,
            numeric_value=self._drawn_value(self.value),
            min_value=self._min_value,
            max_value=self._max_value,
        )

    def _handle_centers(self, track: _TrackGeometry) -> Sequence[Tuple[float, float]]:
        return [self._point_on_track(track, self._value_to_ratio(self.value))]

    def _active_range_ratio(self) -> Tuple[float, float]:
        return (0.0, self._value_to_ratio(self.value))

    def _active_value_for_indicator(self) -> float:
        return self.value


class _CenteredSlider(_Slider):
    """Shared centered single-handle slider behavior."""

    def __init__(
        self,
        value: float | ReadOnlyStateProtocol[float] = 0.0,
        *,
        on_change: Optional[ValueCallback[float]] = None,
        on_change_end: Optional[ValueCallback[float]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = -1.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        orientation: Orientation = Orientation.HORIZONTAL,
        length: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize CenteredSlider.

        Args:
            value: Current slider value, or a State of it. A read-only State
                is never written: the handle shows it, and a move only calls
                *on_change*. Assigning the slider's ``value`` then raises
                ``AttributeError``.
            on_change: Callback invoked when value changes.
            on_change_end: Callback invoked with the value when a drag is
                released, and after each keyboard step or accessibility
                adjustment.
            min_value: Minimum value (default: -1.0), or a State of it.
            max_value: Maximum value (default: 1.0), or a State of it. When either end
                changes, the handle is redrawn inside the new range. The value stays as
                it was, and ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handle sits at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            orientation: Slider orientation.
            length: Axis length sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(
            value=value,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            orientation=orientation,
            length=length,
            padding=padding,
            style=style,
            key=key,
        )

    def _active_range_ratio(self) -> Tuple[float, float]:
        center = self._value_to_ratio(0.0)
        current = self._value_to_ratio(self.value)
        return (center, current)

    def _active_boundary_ratios(self) -> Sequence[float]:
        """Return the center ratio so a gap is cut at the center point."""
        return (self._value_to_ratio(0.0),)


class _RangeSlider(_SliderBase):
    """Shared two-handle range slider behavior."""

    def __init__(
        self,
        value_start: float | StateProtocol[float] = 0.0,
        value_end: float | StateProtocol[float] = 1.0,
        *,
        on_change: Optional[ValueCallback[Tuple[float, float]]] = None,
        on_change_end: Optional[ValueCallback[Tuple[float, float]]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = 0.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        orientation: Orientation = Orientation.HORIZONTAL,
        length: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize RangeSlider.

        Args:
            value_start: Start value, or a State of it.
            value_end: End value, or a State of it.
            on_change: Callback invoked when range changes.
            on_change_end: Callback invoked with the range when a drag is
                released, and after each keyboard step or accessibility
                adjustment.
            min_value: Minimum value, or a State of it.
            max_value: Maximum value, or a State of it. When either end changes, the
                handles are redrawn inside the new range. The values stay as they were,
                and ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handles sit at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            orientation: Slider orientation.
            length: Axis length sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        self._on_change = on_change
        self._on_change_end = on_change_end

        self._value_start_external: StateProtocol[float] | None = None
        self._value_end_external: StateProtocol[float] | None = None

        if hasattr(value_start, "subscribe") and hasattr(value_start, "value"):
            self._value_start_external = cast("StateProtocol[float]", value_start)
            start_initial = float(self._value_start_external.value)
        else:
            start_initial = float(value_start)

        if hasattr(value_end, "subscribe") and hasattr(value_end, "value"):
            self._value_end_external = cast("StateProtocol[float]", value_end)
            end_initial = float(self._value_end_external.value)
        else:
            end_initial = float(value_end)

        s0 = _clamp(start_initial, _range_value(min_value), _range_value(max_value))
        e0 = _clamp(end_initial, _range_value(min_value), _range_value(max_value))
        self._value_start = min(s0, e0)
        self._value_end = max(s0, e0)

        super().__init__(
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            orientation=orientation,
            length=length,
            padding=padding,
            style=style,
            key=key,
        )

        self._handle_count = 2

    def on_mount(self) -> None:
        super().on_mount()
        if self._value_start_external is not None:
            self._observe(self._value_start_external, lambda _v: self._sync_from_external())
        if self._value_end_external is not None:
            self._observe(self._value_end_external, lambda _v: self._sync_from_external())
        self._sync_from_external()

    def _sync_from_external(self) -> None:
        s = self._value_start
        e = self._value_end

        if self._value_start_external is not None:
            s = _clamp(float(self._value_start_external.value), self._min_value, self._max_value)
        if self._value_end_external is not None:
            e = _clamp(float(self._value_end_external.value), self._min_value, self._max_value)

        s, e = min(s, e), max(s, e)
        if abs(s - self._value_start) <= 1e-9 and abs(e - self._value_end) <= 1e-9:
            return

        self._value_start = s
        self._value_end = e
        self.invalidate()

    @property
    def value_start(self) -> float:
        if self._value_start_external is not None:
            return float(self._value_start_external.value)
        return float(self._value_start)

    @value_start.setter
    def value_start(self, new_value: float) -> None:
        s = _clamp(float(new_value), self._min_value, self._max_value)
        if self._stops is not None and self._stops >= 2:
            s = self._ratio_to_value(self._value_to_ratio(s))
        e = self._drawn_value(self.value_end)
        s = min(s, e)
        self._value_start = s
        if self._value_start_external is not None:
            self._value_start_external.value = s
        self.invalidate()

    @property
    def value_end(self) -> float:
        if self._value_end_external is not None:
            return float(self._value_end_external.value)
        return float(self._value_end)

    @value_end.setter
    def value_end(self, new_value: float) -> None:
        e = _clamp(float(new_value), self._min_value, self._max_value)
        if self._stops is not None and self._stops >= 2:
            e = self._ratio_to_value(self._value_to_ratio(e))
        s = self._drawn_value(self.value_start)
        e = max(s, e)
        self._value_end = e
        if self._value_end_external is not None:
            self._value_end_external.value = e
        self.invalidate()

    @property
    def value(self) -> Tuple[float, float]:
        """The two ends, in the order ``on_change`` delivers them."""
        return (self.value_start, self.value_end)

    @value.setter
    def value(self, new_value: Tuple[float, float]) -> None:
        s, e = float(new_value[0]), float(new_value[1])
        s, e = min(s, e), max(s, e)
        # Each end's setter clamps against the *other* end's current value, so
        # assigning in the wrong order collapses the new range onto the old one.
        # Moving right, the end has to lead; moving left, the start does.
        if s > self.value_end:
            self.value_end = e
            self.value_start = s
        else:
            self.value_start = s
            self.value_end = e

    def _update_value_from_ratio(self, ratio: float, *, from_track: bool) -> None:
        del from_track
        next_value = self._ratio_to_value(ratio)
        if self._active_handle_index == 0:
            prev = self.value_start
            self.value_start = min(next_value, self.value_end)
            changed = abs(self.value_start - prev) > 1e-9
        else:
            prev = self.value_end
            self.value_end = max(next_value, self.value_start)
            changed = abs(self.value_end - prev) > 1e-9

        if changed and self._on_change is not None:
            invoke_event_handler(
                self._on_change,
                (self.value_start, self.value_end),
                error_key="range_slider_on_change",
                error_msg="RangeSlider on_change raised",
                owner_name=type(self).__name__,
            )

    def _step_active_handle(self, delta: float) -> None:
        if self._active_handle_index == 0:
            self.value_start = self._drawn_value(self.value_start) + delta
        else:
            self.value_end = self._drawn_value(self.value_end) + delta
        if self._on_change is not None:
            invoke_event_handler(
                self._on_change,
                (self.value_start, self.value_end),
                error_key="range_slider_on_change",
                error_msg="RangeSlider on_change raised",
                owner_name=type(self).__name__,
            )
        self._report_change_end()

    def _on_drag_end(self, event: PointerEvent) -> None:
        if event.type is not PointerEventType.CANCEL:
            self._report_change_end()

    def _report_change_end(self) -> None:
        if self._on_change_end is None:
            return
        invoke_event_handler(
            self._on_change_end,
            (self.value_start, self.value_end),
            error_key="range_slider_on_change_end",
            error_msg="RangeSlider on_change_end raised",
            owner_name=type(self).__name__,
        )

    def _semantics(self) -> Optional[Semantics]:
        return Semantics(role=SemanticsRole.GROUP, disabled=self.disabled)

    def _semantics_parts(self) -> Sequence[Semantics]:
        start, end = self._drawn_value(self.value_start), self._drawn_value(self.value_end)
        start_label, end_label = _HANDLE_LABELS
        return (
            Semantics(
                role=SemanticsRole.SLIDER,
                label=start_label,
                disabled=self.disabled,
                numeric_value=start,
                min_value=self._min_value,
                max_value=end,
            ),
            Semantics(
                role=SemanticsRole.SLIDER,
                label=end_label,
                disabled=self.disabled,
                numeric_value=end,
                min_value=start,
                max_value=self._max_value,
            ),
        )

    def _handle_centers(self, track: _TrackGeometry) -> Sequence[Tuple[float, float]]:
        return [
            self._point_on_track(track, self._value_to_ratio(self.value_start)),
            self._point_on_track(track, self._value_to_ratio(self.value_end)),
        ]

    def _active_range_ratio(self) -> Tuple[float, float]:
        return (self._value_to_ratio(self.value_start), self._value_to_ratio(self.value_end))

    def _active_value_for_indicator(self) -> float:
        if self._active_handle_index == 0:
            return self.value_start
        return self.value_end


class HorizontalSlider(_Slider):
    """Material Design 3 horizontal slider. Sized with ``width``.

    For a value something else owns, handed over on release: `deferred`.
    """

    def __init__(
        self,
        value: float | ReadOnlyStateProtocol[float] = 0.0,
        *,
        on_change: Optional[ValueCallback[float]] = None,
        on_change_end: Optional[ValueCallback[float]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = 0.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize HorizontalSlider.

        Args:
            value: Current slider value, or a State of it. A read-only State
                is never written: the handle shows it, and a move only calls
                *on_change*. Assigning the slider's ``value`` then raises
                ``AttributeError``.
            on_change: Callback invoked when value changes.
            on_change_end: Callback invoked with the value when a drag is
                released, and after each keyboard step or accessibility
                adjustment.
            min_value: Minimum value, or a State of it.
            max_value: Maximum value, or a State of it. When either end changes, the
                handle is redrawn inside the new range. The value stays as it was, and
                ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handle sits at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            width: Main-axis (width) sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(
            value,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            orientation=Orientation.HORIZONTAL,
            length=width,
            padding=padding,
            style=style,
            key=key,
        )

    @classmethod
    def deferred(
        cls,
        value: float | ReadOnlyStateProtocol[float],
        *,
        on_commit: ValueCallback[float],
        on_change: Optional[ValueCallback[float]] = None,
        on_change_end: Optional[ValueCallback[float]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = 0.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> "HorizontalSlider":
        """A slider that hands its value over once the user lets go.

        The slider shows *value* and never writes it, so *value* can be
        read-only, such as ``device.exposure.map(float)``. A drag moves a
        draft with the pointer. A change of *value* during the drag does not
        move the handle. On release the slider calls *on_commit* with the draft
        when it differs from *value*, then shows *value* again: the owner's
        rounding, or the old value until the owner answers. An arrow key or an
        accessibility adjustment calls *on_commit* with *value* plus one step.
        A drag still open when the slider is disabled or leaves the tree is
        dropped.
        Assigning the slider's ``value`` raises ``AttributeError``: assign the
        State it shows.

        Args:
            value: The value the slider shows outside a drag, or the State
                holding it.
            on_commit: Callback invoked with the value the user chose, once per
                drag or step, when it differs from *value*.
            on_change: Callback invoked with the draft as a drag moves it, for
                a live preview.
            on_change_end: Callback invoked with the draft on release, and with
                the stepped value after a keyboard step or accessibility
                adjustment, whether or not *on_commit* was called.
            min_value: Minimum value, or a State of it.
            max_value: Maximum value, or a State of it. When either end changes, the
                handle is redrawn inside the new range. The value stays as it was, and
                ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handle sits at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            width: Main-axis (width) sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        slider = cls(
            value,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            width=width,
            padding=padding,
            style=style,
            key=key,
        )
        slider._defer(on_commit)
        return slider


class VerticalSlider(_Slider):
    """Material Design 3 vertical slider. Sized with ``height``.

    For a value something else owns, handed over on release: `deferred`.
    """

    def __init__(
        self,
        value: float | ReadOnlyStateProtocol[float] = 0.0,
        *,
        on_change: Optional[ValueCallback[float]] = None,
        on_change_end: Optional[ValueCallback[float]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = 0.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        height: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize VerticalSlider.

        Args:
            value: Current slider value, or a State of it. A read-only State
                is never written: the handle shows it, and a move only calls
                *on_change*. Assigning the slider's ``value`` then raises
                ``AttributeError``.
            on_change: Callback invoked when value changes.
            on_change_end: Callback invoked with the value when a drag is
                released, and after each keyboard step or accessibility
                adjustment.
            min_value: Minimum value, or a State of it.
            max_value: Maximum value, or a State of it. When either end changes, the
                handle is redrawn inside the new range. The value stays as it was, and
                ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handle sits at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            height: Main-axis (height) sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(
            value,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            orientation=Orientation.VERTICAL,
            length=height,
            padding=padding,
            style=style,
            key=key,
        )

    @classmethod
    def deferred(
        cls,
        value: float | ReadOnlyStateProtocol[float],
        *,
        on_commit: ValueCallback[float],
        on_change: Optional[ValueCallback[float]] = None,
        on_change_end: Optional[ValueCallback[float]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = 0.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        height: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> "VerticalSlider":
        """A slider that hands its value over once the user lets go.

        The slider shows *value* and never writes it, so *value* can be
        read-only, such as ``device.exposure.map(float)``. A drag moves a
        draft with the pointer. A change of *value* during the drag does not
        move the handle. On release the slider calls *on_commit* with the draft
        when it differs from *value*, then shows *value* again: the owner's
        rounding, or the old value until the owner answers. An arrow key or an
        accessibility adjustment calls *on_commit* with *value* plus one step.
        A drag still open when the slider is disabled or leaves the tree is
        dropped.
        Assigning the slider's ``value`` raises ``AttributeError``: assign the
        State it shows.

        Args:
            value: The value the slider shows outside a drag, or the State
                holding it.
            on_commit: Callback invoked with the value the user chose, once per
                drag or step, when it differs from *value*.
            on_change: Callback invoked with the draft as a drag moves it, for
                a live preview.
            on_change_end: Callback invoked with the draft on release, and with
                the stepped value after a keyboard step or accessibility
                adjustment, whether or not *on_commit* was called.
            min_value: Minimum value, or a State of it.
            max_value: Maximum value, or a State of it. When either end changes, the
                handle is redrawn inside the new range. The value stays as it was, and
                ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handle sits at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            height: Main-axis (height) sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        slider = cls(
            value,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            height=height,
            padding=padding,
            style=style,
            key=key,
        )
        slider._defer(on_commit)
        return slider


class HorizontalCenteredSlider(_CenteredSlider):
    """Material Design 3 horizontal centered slider. Sized with ``width``.

    For a value something else owns, handed over on release: `deferred`.
    """

    def __init__(
        self,
        value: float | ReadOnlyStateProtocol[float] = 0.0,
        *,
        on_change: Optional[ValueCallback[float]] = None,
        on_change_end: Optional[ValueCallback[float]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = -1.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize HorizontalCenteredSlider.

        Args:
            value: Current slider value, or a State of it. A read-only State
                is never written: the handle shows it, and a move only calls
                *on_change*. Assigning the slider's ``value`` then raises
                ``AttributeError``.
            on_change: Callback invoked when value changes.
            on_change_end: Callback invoked with the value when a drag is
                released, and after each keyboard step or accessibility
                adjustment.
            min_value: Minimum value (default: -1.0), or a State of it.
            max_value: Maximum value (default: 1.0), or a State of it. When either end
                changes, the handle is redrawn inside the new range. The value stays as
                it was, and ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handle sits at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            width: Main-axis (width) sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(
            value=value,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            orientation=Orientation.HORIZONTAL,
            length=width,
            padding=padding,
            style=style,
            key=key,
        )

    @classmethod
    def deferred(
        cls,
        value: float | ReadOnlyStateProtocol[float],
        *,
        on_commit: ValueCallback[float],
        on_change: Optional[ValueCallback[float]] = None,
        on_change_end: Optional[ValueCallback[float]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = -1.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> "HorizontalCenteredSlider":
        """A slider that hands its value over once the user lets go.

        The slider shows *value* and never writes it, so *value* can be
        read-only, such as ``device.exposure.map(float)``. A drag moves a
        draft with the pointer. A change of *value* during the drag does not
        move the handle. On release the slider calls *on_commit* with the draft
        when it differs from *value*, then shows *value* again: the owner's
        rounding, or the old value until the owner answers. An arrow key or an
        accessibility adjustment calls *on_commit* with *value* plus one step.
        A drag still open when the slider is disabled or leaves the tree is
        dropped.
        Assigning the slider's ``value`` raises ``AttributeError``: assign the
        State it shows.

        Args:
            value: The value the slider shows outside a drag, or the State
                holding it.
            on_commit: Callback invoked with the value the user chose, once per
                drag or step, when it differs from *value*.
            on_change: Callback invoked with the draft as a drag moves it, for
                a live preview.
            on_change_end: Callback invoked with the draft on release, and with
                the stepped value after a keyboard step or accessibility
                adjustment, whether or not *on_commit* was called.
            min_value: Minimum value (default: -1.0), or a State of it.
            max_value: Maximum value (default: 1.0), or a State of it. When either end
                changes, the handle is redrawn inside the new range. The value stays as
                it was, and ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handle sits at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            width: Main-axis (width) sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        slider = cls(
            value,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            width=width,
            padding=padding,
            style=style,
            key=key,
        )
        slider._defer(on_commit)
        return slider


class VerticalCenteredSlider(_CenteredSlider):
    """Material Design 3 vertical centered slider. Sized with ``height``.

    For a value something else owns, handed over on release: `deferred`.
    """

    def __init__(
        self,
        value: float | ReadOnlyStateProtocol[float] = 0.0,
        *,
        on_change: Optional[ValueCallback[float]] = None,
        on_change_end: Optional[ValueCallback[float]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = -1.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        height: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize VerticalCenteredSlider.

        Args:
            value: Current slider value, or a State of it. A read-only State
                is never written: the handle shows it, and a move only calls
                *on_change*. Assigning the slider's ``value`` then raises
                ``AttributeError``.
            on_change: Callback invoked when value changes.
            on_change_end: Callback invoked with the value when a drag is
                released, and after each keyboard step or accessibility
                adjustment.
            min_value: Minimum value (default: -1.0), or a State of it.
            max_value: Maximum value (default: 1.0), or a State of it. When either end
                changes, the handle is redrawn inside the new range. The value stays as
                it was, and ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handle sits at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            height: Main-axis (height) sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(
            value=value,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            orientation=Orientation.VERTICAL,
            length=height,
            padding=padding,
            style=style,
            key=key,
        )

    @classmethod
    def deferred(
        cls,
        value: float | ReadOnlyStateProtocol[float],
        *,
        on_commit: ValueCallback[float],
        on_change: Optional[ValueCallback[float]] = None,
        on_change_end: Optional[ValueCallback[float]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = -1.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        height: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> "VerticalCenteredSlider":
        """A slider that hands its value over once the user lets go.

        The slider shows *value* and never writes it, so *value* can be
        read-only, such as ``device.exposure.map(float)``. A drag moves a
        draft with the pointer. A change of *value* during the drag does not
        move the handle. On release the slider calls *on_commit* with the draft
        when it differs from *value*, then shows *value* again: the owner's
        rounding, or the old value until the owner answers. An arrow key or an
        accessibility adjustment calls *on_commit* with *value* plus one step.
        A drag still open when the slider is disabled or leaves the tree is
        dropped.
        Assigning the slider's ``value`` raises ``AttributeError``: assign the
        State it shows.

        Args:
            value: The value the slider shows outside a drag, or the State
                holding it.
            on_commit: Callback invoked with the value the user chose, once per
                drag or step, when it differs from *value*.
            on_change: Callback invoked with the draft as a drag moves it, for
                a live preview.
            on_change_end: Callback invoked with the draft on release, and with
                the stepped value after a keyboard step or accessibility
                adjustment, whether or not *on_commit* was called.
            min_value: Minimum value (default: -1.0), or a State of it.
            max_value: Maximum value (default: 1.0), or a State of it. When either end
                changes, the handle is redrawn inside the new range. The value stays as
                it was, and ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handle sits at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            height: Main-axis (height) sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        slider = cls(
            value,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            height=height,
            padding=padding,
            style=style,
            key=key,
        )
        slider._defer(on_commit)
        return slider


class HorizontalRangeSlider(_RangeSlider):
    """Material Design 3 horizontal range slider. Sized with ``width``."""

    def __init__(
        self,
        value_start: float | StateProtocol[float] = 0.0,
        value_end: float | StateProtocol[float] = 1.0,
        *,
        on_change: Optional[ValueCallback[Tuple[float, float]]] = None,
        on_change_end: Optional[ValueCallback[Tuple[float, float]]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = 0.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize HorizontalRangeSlider.

        Args:
            value_start: Start value, or a State of it.
            value_end: End value, or a State of it.
            on_change: Callback invoked when range changes.
            on_change_end: Callback invoked with the range when a drag is
                released, and after each keyboard step or accessibility
                adjustment.
            min_value: Minimum value, or a State of it.
            max_value: Maximum value, or a State of it. When either end changes, the
                handles are redrawn inside the new range. The values stay as they were,
                and ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handles sit at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            width: Main-axis (width) sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(
            value_start,
            value_end,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            orientation=Orientation.HORIZONTAL,
            length=width,
            padding=padding,
            style=style,
            key=key,
        )


class VerticalRangeSlider(_RangeSlider):
    """Material Design 3 vertical range slider. Sized with ``height``."""

    def __init__(
        self,
        value_start: float | StateProtocol[float] = 0.0,
        value_end: float | StateProtocol[float] = 1.0,
        *,
        on_change: Optional[ValueCallback[Tuple[float, float]]] = None,
        on_change_end: Optional[ValueCallback[Tuple[float, float]]] = None,
        min_value: float | ReadOnlyStateProtocol[float] = 0.0,
        max_value: float | ReadOnlyStateProtocol[float] = 1.0,
        stops: Optional[int] = None,
        show_value_indicator: bool = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        height: SizingLike = "wt",
        padding: Optional[Tuple[int, int] | Tuple[int, int, int, int] | int] = None,
        style: Optional["SliderStyle"] = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize VerticalRangeSlider.

        Args:
            value_start: Start value, or a State of it.
            value_end: End value, or a State of it.
            on_change: Callback invoked when range changes.
            on_change_end: Callback invoked with the range when a drag is
                released, and after each keyboard step or accessibility
                adjustment.
            min_value: Minimum value, or a State of it.
            max_value: Maximum value, or a State of it. When either end changes, the
                handles are redrawn inside the new range. The values stay as they were,
                and ``on_change`` does not run. While ``max_value`` is not above
                ``min_value``, the handles sit at the start.
            stops: Discrete stop count. ``None`` means continuous.
            show_value_indicator: Whether to show value indicator during drag.
            disabled: Disabled state.
            height: Main-axis (height) sizing.
            padding: Slider padding.
            style: Optional SliderStyle override.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(
            value_start,
            value_end,
            on_change=on_change,
            on_change_end=on_change_end,
            min_value=min_value,
            max_value=max_value,
            stops=stops,
            show_value_indicator=show_value_indicator,
            disabled=disabled,
            orientation=Orientation.VERTICAL,
            length=height,
            padding=padding,
            style=style,
            key=key,
        )


__all__ = [
    "HorizontalSlider",
    "VerticalSlider",
    "HorizontalCenteredSlider",
    "VerticalCenteredSlider",
    "HorizontalRangeSlider",
    "VerticalRangeSlider",
]
