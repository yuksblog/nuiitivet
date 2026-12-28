"""
Material Design 3 Interactive Widget.

This module provides the base class for interactive widgets in Material Design 3,
handling the State Layer visualization (hover, focus, press states).
"""

from __future__ import annotations

from nuiitivet.widgeting.paint_replay import replay_safe
import logging
from typing import Optional, Tuple, Union, Any, TYPE_CHECKING

from nuiitivet.common.logging_once import exception_once
from nuiitivet.rendering.skia.color import rgba_to_skia_color
from nuiitivet.rendering.skia.geometry import make_rect, draw_round_rect
from nuiitivet.widgets.clickable import Clickable
from nuiitivet.widgets.interaction import FocusNode, FocusSource
from nuiitivet.theme.types import ColorSpec
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.theme.resolver import resolve_color_to_rgba
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.widgets.interaction import VoidCallback

if TYPE_CHECKING:
    from nuiitivet.theme.theme import Theme
    from nuiitivet.widgeting.widget import Widget

logger = logging.getLogger(__name__)


def style_skcolor(theme: "Theme", color: ColorSpec, fallback: str, alpha: float = 1.0) -> Any:
    """Return a style's ``color`` at ``alpha`` as a skia color.

    ``fallback`` takes its place when ``theme`` has no such color. A ``color``
    of ``None`` is transparent.
    """
    default = None if color is None else (fallback, alpha)
    return rgba_to_skia_color(resolve_color_to_rgba((color, alpha), default=default, theme=theme))


class InteractiveWidget(Clickable):
    """Base class for interactive Material Design 3 widgets.

    Adds the MD3 state layer, the focus ring and activation by Space and
    Enter to a ``Clickable``. The state layer lies over the container and
    under the content. The focus ring lies ``_FOCUS_RING_OFFSET`` outside the
    content rect; ``-_FOCUS_RING_THICKNESS`` draws it inside.
    """

    # MD3 State Layer Opacity Standard
    _HOVER_OPACITY = 0.08
    _FOCUS_OPACITY = 0.12
    _PRESS_OPACITY = 0.12
    _DRAG_OPACITY = 0.16

    # MD3 Focus Indicator Standard
    _FOCUS_RING_THICKNESS = 3.0
    _FOCUS_RING_OFFSET = 2.0
    _FOCUS_RING_COLOR = ColorRole.SECONDARY

    def __init__(
        self,
        child: Optional["Widget"] = None,
        on_click: Optional[VoidCallback] = None,
        state_layer_color: ColorSpec = ColorRole.ON_SURFACE,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: Union[int, Tuple[int, int], Tuple[int, int, int, int]] = 0,
        disabled: bool | Any = False,
        focusable: bool = True,
        traversable: bool = True,
        **kwargs,
    ):
        super().__init__(
            child=child,
            on_click=on_click,
            disabled=disabled,
            focusable=focusable,
            traversable=traversable,
            width=width,
            height=height,
            padding=padding,
            **kwargs,
        )
        self.state_layer_color = state_layer_color
        self._focus_from_pointer = False

    def _invalidate_on_value(self, _value: object) -> None:
        """Repaint; subscribed to an animation the widget draws from."""
        self.invalidate()

    def _create_focus_node(self) -> FocusNode:
        """Build the focus node that tells this widget its focus source and its keys."""
        return FocusNode(
            traversable=self._traversable,
            on_focus_change=self._handle_focus_change,
            on_key=self.on_key_event,
        )

    def on_key_event(self, key: str, modifier_keys: int = 0) -> bool:
        """Activate the click on Space and Enter while enabled."""
        if self.disabled:
            return False

        if key in ("space", "enter"):
            # Trigger click via PointerInputNode to ensure callbacks are invoked
            self._pointer_node._emit_click()
            return True
        return False

    def _handle_focus_change(self, focused: bool, source: FocusSource) -> None:
        """Handle focus state changes. Internal — wired to FocusNode._on_focus_change.

        Also runs when only the source changed (see ``FocusNode.notify_focus_source``),
        so the focus ring follows how the user is driving the widget right now.
        """
        self._focus_from_pointer = focused and source == FocusSource.POINTER
        self._on_focused(focused, source)
        self.invalidate()

    def _on_focused(self, focused: bool, source: FocusSource) -> None:
        """Called when the focus state changes. Override in subclasses to react."""

    @property
    def should_show_focus_ring(self) -> bool:
        """Whether the focus ring is drawn: focused, and not by the pointer.

        A keyboard or programmatic focus shows the ring. The answer follows
        the latest ``FocusSource`` the focus node was told, also when the
        focus did not move.
        """
        # MD3: Hide focus ring if focus came from pointer interaction
        return self.state.focused and not self._focus_from_pointer

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        """Return the base outsets, each side widened to the focus ring's reach past the bounds.

        The ring's reach counts while the widget is unfocused too. It does
        not count while the widget is disabled. A ring drawn inside the
        bounds reaches nothing past them.
        """
        # Get base outsets (e.g. from Box shadow)
        base = super().paint_outsets()

        # Calculate focus ring outsets if potentially visible
        # Note: We include this even if not currently focused to avoid
        # surface resizing/jank during interaction.
        ring_outset = 0
        if not self.disabled:
            # The ring's outer edge lies (offset + thickness) past the bounds; inside them for -thickness.
            import math

            val = max(0.0, self._FOCUS_RING_THICKNESS + self._FOCUS_RING_OFFSET)
            ring_outset = int(math.ceil(val))

        # Combine by taking max of each side
        return (
            max(base[0], ring_outset),
            max(base[1], ring_outset),
            max(base[2], ring_outset),
            max(base[3], ring_outset),
        )

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int):
        """Paint the container inside the padding, then the content on top.

        ``padding`` is the band between the allocated rect and this component;
        the background, state layer, border and focus ring are all drawn on the
        content rect so the band stays transparent.
        """
        self.set_last_rect(x, y, width, height)
        cx, cy, cw, ch = self.content_rect(x, y, width, height)

        self.draw_background(canvas, cx, cy, cw, ch)

        if not self.disabled:
            self.draw_state_layer(canvas, cx, cy, cw, ch)

        self.draw_children(canvas, x, y, width, height)

        self.draw_border(canvas, cx, cy, cw, ch)

        if not self.disabled and self.should_show_focus_ring:
            self.draw_focus_indicator(canvas, cx, cy, cw, ch)

    def _in_local_bounds(self, x: int, y: int) -> bool:
        # The component ends where its container ends: the padding band is
        # neither painted nor clickable, while the MD3 touch target (the
        # min_width / min_height floor) is part of the content rect.
        rect = getattr(self, "layout_rect", None)
        if not rect:
            return False
        _, _, w, h = rect
        cx, cy, cw, ch = self.content_rect(0, 0, int(w), int(h))
        return cx <= x < cx + cw and cy <= y < cy + ch

    def _get_active_state_layer_opacity(self) -> float:
        """Return the state layer's opacity: the drag's, else the press's, else the hover's, else 0.0.

        Focus adds no layer here. A subclass that shows the focus with a
        layer overrides this.
        """
        state = self.state
        if state.dragging:
            return self._DRAG_OPACITY
        elif state.pressed:
            return self._PRESS_OPACITY
        elif state.hovered:
            return self._HOVER_OPACITY
        return 0.0

    @replay_safe
    def draw_state_layer(self, canvas, x: int, y: int, width: int, height: int):
        """Draws the MD3 State Layer based on current interaction state."""
        opacity = self._get_active_state_layer_opacity()

        if opacity <= 0:
            return

        # Prepare paint
        try:
            # Resolve the base color of the state layer
            from nuiitivet.theme.theme import Theme

            color = resolve_color_to_rgba(self.state_layer_color, theme=Theme.of(self))
            if color is None:
                return

            # Apply opacity to the color or use a layer
            # Since we just want a flat fill, we can modify the alpha of the paint
            r, g, b, a = color

            # Combine alpha
            final_alpha = a * opacity

            # Draw
            from nuiitivet.rendering.skia import make_paint

            paint = make_paint(color=(r, g, b, final_alpha), style="fill")

            rect = make_rect(x, y, width, height)
            radii = list(self.corner_radii_pixels(width, height))

            # We need to respect corner radius
            # Reuse Box's clip mechanism if possible, but here we can just draw rounded rect
            # matching the container shape.

            draw_round_rect(canvas, rect, radii, paint)

        except Exception:
            exception_once(logger, "interactive_widget_state_layer_exc", "Failed to draw state layer")

    @replay_safe
    def draw_focus_indicator(self, canvas, x: int, y: int, width: int, height: int):
        """Draws the MD3 Focus Indicator (Ring) when focused."""
        self.draw_focus_ring(canvas, x, y, width, height, list(self.corner_radii_pixels(width, height)))

    def draw_focus_ring(self, canvas, x: float, y: float, width: float, height: float, radii: list[float]):
        """Draw the standard focus ring ``_FOCUS_RING_OFFSET`` outside the given rect.

        ``radii`` are the corner radii of the rect the ring hugs; pass
        ``[d / 2.0] * 4`` for a circular ring around a circle of diameter
        ``d``. Widgets whose ring should follow a shape other than their
        bounds (e.g. a state-layer circle) override ``draw_focus_indicator``
        and delegate here with their own geometry.
        """
        try:
            # Focus ring color is usually Secondary
            from nuiitivet.theme.theme import Theme

            color = resolve_color_to_rgba(self._FOCUS_RING_COLOR, theme=Theme.of(self))
            if color is None:
                return

            from nuiitivet.rendering.skia import make_paint

            # 3dp limit
            thickness = self._FOCUS_RING_THICKNESS
            offset = self._FOCUS_RING_OFFSET

            # The stroke's centre line, past the container (inside it when negative)
            inflate = offset + (thickness / 2)

            paint = make_paint(color=color, style="stroke", stroke_width=thickness)

            # Inflate rect
            rect = make_rect(x - inflate, y - inflate, width + (inflate * 2), height + (inflate * 2))

            # Adjust corner radii for the outer ring
            out_radii = [max(0.0, r + inflate) for r in radii]

            draw_round_rect(canvas, rect, out_radii, paint)

        except Exception:
            exception_once(logger, "interactive_widget_focus_ring_exc", "Failed to draw focus indicator")
