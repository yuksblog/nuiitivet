"""Material Design 3 Buttons.

This module contains the unified Material Design 3 button widgets:

- :class:`Button` -- standard push button. Visual variant and size are
  driven through :class:`ButtonStyle` presets
  (``ButtonStyle.filled("s")``, ``ButtonStyle.outlined("m")`` etc.).
- :class:`ToggleButton` -- toggle variant backed by
  :class:`ToggleButtonStyle` that carries both selected and unselected
  state tokens.
- :class:`IconButton`, :class:`IconToggleButton` -- icon-only variants.
- :class:`Fab` -- Floating Action Button.
- :class:`ExtendedFab` -- Extended FAB with collapse/expand (icon + label).
"""

from __future__ import annotations

from nuiitivet.widgeting.paint_replay import replay_safe
import logging
from typing import Any, List, Optional, Tuple, Type, Union, TYPE_CHECKING, cast

from nuiitivet.common.logging_once import debug_once, exception_once
from nuiitivet.overlay.obstacles import set_overlay_obstacle
from nuiitivet.observable import ReadOnlyStateProtocol, StateProtocol
from nuiitivet.widgeting.callbacks import invoke_event_handler, VoidCallback, BoolCallback
from nuiitivet.animation import Animatable, LinearMotion, RgbaTupleConverter
from nuiitivet.material.motion import (
    EXPRESSIVE_DEFAULT_SPATIAL,
    EXPRESSIVE_FAST_SPATIAL,
    SPRING_STANDARD_FAST_SPATIAL,
)
from nuiitivet.material.styles.button_style import ButtonStyle, IconButtonStyle, IconToggleButtonStyle
from nuiitivet.material.styles.button_size import EXTENDED_FAB_SIZE_TOKENS, FabSize
from nuiitivet.material.styles.fab_style import FabStyle
from nuiitivet.material.styles.toggle_button_style import ToggleButtonStyle
from nuiitivet.material.theme.form_factor import min_extent
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.widgets.semantics import Semantics, SemanticsRole, ToggleState
from nuiitivet.theme.dependency import theme_generation
from nuiitivet.theme.theme import Theme
from nuiitivet.theme.types import ColorSpec
from nuiitivet.material.theme.elevation import elevation_shadows
from nuiitivet.rendering.shadow import Shadows
from nuiitivet.layout.measure import preferred_size as measure_preferred_size
from nuiitivet.rendering.padding import PaddingLike, parse_padding
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.rendering.skia.color import save_opacity_layer
from nuiitivet.widgeting.paint_reach import subtree_paint_bounds
from nuiitivet.widgeting.widget import Widget

if TYPE_CHECKING:
    from nuiitivet.material.symbols import Symbol

logger = logging.getLogger(__name__)


_STATE_LAYER_MOTION = LinearMotion(0.1)
_COLOR_MOTION = LinearMotion(0.15)
# MD3 button shape morph: md.sys.motion.spring.fast.spatial.
_CORNER_MOTION = SPRING_STANDARD_FAST_SPATIAL

_Symbol: Optional[Type["Symbol"]] = None
_Widget: Optional[Type["Widget"]] = None
try:
    from nuiitivet.material.symbols import Symbol as _ImportedSymbol

    _Symbol = _ImportedSymbol
except Exception:
    debug_once(logger, "button_helpers_import_symbol_exc", "Failed to import nuiitivet.symbols.Symbol")
    _Symbol = None
try:
    from nuiitivet.widgeting.widget import Widget as _Widget
except Exception:
    debug_once(logger, "button_helpers_import_widget_exc", "Failed to import nuiitivet.widgeting.widget.Widget")
    _Widget = None


# --- Helpers ---


def _m3_icon_size_for_height(height: Optional[Union[int, float]]) -> int:
    """Return a sensible icon pixel size per M3-like heuristics."""
    try:
        if height is None:
            return 20
        h = int(height)
    except Exception:
        exception_once(logger, "button_m3_icon_size_exc", "Failed to coerce button height to int")
        return 20
    if h >= 56:
        return 24
    if h >= 40:
        return 20
    return 20


def _coerce_fixed_height_px(height: SizingLike) -> Optional[int]:
    """Return a fixed pixel height if it can be determined."""
    if height is None:
        return None
    try:
        from nuiitivet.rendering.sizing import parse_sizing

        parsed = parse_sizing(height, default=None)
        if getattr(parsed, "kind", None) == "fixed":
            return int(parsed.value)
    except Exception:
        pass
    if isinstance(height, (int, float)):
        return int(height)
    return None


def _resolve_color_rgba(value: ColorSpec, theme=None) -> Tuple[int, int, int, int]:
    from nuiitivet.theme.resolver import resolve_color_to_rgba

    return resolve_color_to_rgba(value, theme=theme)


_RGBA_CONVERTER = RgbaTupleConverter()


def make_child_from_label(
    label: Any,
    foreground: ColorSpec = ColorRole.ON_SURFACE,
    font_size: int = 14,
) -> Any:
    """Return a Material ``Text`` widget for the given label.

    Args:
        label: Label source (string, State, etc.).
        foreground: Foreground colour role for the label.
        font_size: Label font size in dp (M3 size token derived).
    """
    # Local import to avoid circular imports at module import time.
    from nuiitivet.material.text import Text
    from nuiitivet.material.styles.text_style import TextStyle
    from nuiitivet.theme.type_scale import TypeScaleToken

    # Material button label is always rendered via Material Text.
    return Text(
        label,
        style=TextStyle(color=foreground),
        type_scale=TypeScaleToken.from_size(font_size),
        alignment="center",
    )


def build_button_child(
    label: str | ReadOnlyStateProtocol[str] | None,
    icon: "Symbol" | str | ReadOnlyStateProtocol["Symbol"] | ReadOnlyStateProtocol[str] | None,
    foreground: ColorSpec = ColorRole.ON_SURFACE,
    button_height: Optional[Union[int, float]] = None,
    icon_position: str = "leading",
    spacing: Optional[int] = None,
    style: Optional[ButtonStyle] = None,
) -> Any:
    """Compose a child widget for a button from label/icon."""
    # Local import to avoid circular imports at module import time.
    from nuiitivet.material.icon import Icon

    icon_widget: Any = None
    base_height = button_height
    if style is not None:
        try:
            container_h = int(getattr(style, "container_height", 0) or 0)
        except Exception:
            container_h = 0
        if container_h > 0:
            base_height = container_h
    if icon is not None:
        # Accept plain strings, Symbol instances, or ReadOnlyStateProtocol sources.
        ok = (
            isinstance(icon, str)
            or (_Symbol is not None and isinstance(icon, _Symbol))
            or (hasattr(icon, "subscribe") and hasattr(icon, "value"))
        )
        if not ok:
            raise TypeError("icon must be a Symbol, string, or ReadOnlyStateProtocol")

        from nuiitivet.material.styles.icon_style import IconStyle

        if style is not None and getattr(style, "icon_size", None):
            size_px = int(style.icon_size)
        else:
            size_px = _m3_icon_size_for_height(base_height)
        icon_fill = style.icon_fill if style is not None else 0.0
        icon_widget = Icon(icon, size=size_px, style=IconStyle(color=foreground, fill=icon_fill))
    text_widget: Any = None
    if label is not None:
        label_font_size = 14
        if style is not None and getattr(style, "label_font_size", None):
            label_font_size = int(style.label_font_size)
        text_widget = make_child_from_label(label, foreground, font_size=label_font_size)
    if icon_widget is None and text_widget is None:
        raise ValueError("Button requires one of label or icon")
    if icon_widget is not None and text_widget is None:
        return icon_widget
    if icon_widget is None and text_widget is not None:
        return text_widget
    assert icon_widget is not None and text_widget is not None

    children = [icon_widget, text_widget] if icon_position == "leading" else [text_widget, icon_widget]
    if spacing is None:
        try:
            spacing_val = int(getattr(style, "spacing", 8) or 8)
        except Exception:
            spacing_val = 8
    else:
        try:
            spacing_val = int(spacing)
        except Exception:
            spacing_val = 8
    from nuiitivet.layout.row import Row

    row: Any = Row(children, gap=spacing_val, cross_alignment="center")
    return row


def resolve_button_style_params(
    style: Optional[ButtonStyle],
    padding: PaddingLike,
    height: SizingLike,
    disabled: bool | ReadOnlyStateProtocol[bool],
) -> dict[str, Any]:
    """Resolve style parameters for ButtonBase.

    ``padding`` is the caller's outer inset and never comes from the style;
    the style contributes ``content_insets``, the MD3 label inset inside the
    container.
    """

    pad = padding if padding is not None else 0
    h = height

    # Style defaults
    bg = None
    cr = None
    pressed_cr = None
    bc = None
    bw = 0.0
    fg = None
    insets: PaddingLike = 0
    icon_fill = 0.0

    if style is not None:
        icon_fill = style.icon_fill
        bg = style.background
        insets = style.content_insets
        cr = style.corner_radius
        pressed_cr = style.pressed_corner_radius
        bc = getattr(style, "border_color", None)
        bw = getattr(style, "border_width", 0.0) or 0.0
        fg = getattr(style, "foreground", None)

    # Keep height auto by default.
    # Minimum touch target is enforced by MaterialButtonBase.preferred_size.

    # Elevation -> Shadow
    shadows: Shadows = ()
    if style:
        shadows = elevation_shadows(int(getattr(style, "elevation", 0) or 0))

    # Overlay
    overlay_color = None
    hover_opacity = 0.08
    pressed_opacity = 0.12

    if style:
        ov_entry = getattr(style, "overlay", None)
        if ov_entry:
            base_token, base_alpha = ov_entry
            overlay_color = base_token
            hover_opacity = float(base_alpha) * 0.5
            pressed_opacity = float(base_alpha)
        else:
            # Try direct attributes (ButtonStyle dataclass)
            oc = getattr(style, "overlay_color", None)
            oa = getattr(style, "overlay_alpha", None)
            if oc is not None:
                overlay_color = oc
                if oa is not None:
                    base_alpha = float(oa)
                    hover_opacity = base_alpha * 0.5
                    pressed_opacity = base_alpha

    return {
        "height": h,
        "background_color": bg,
        "foreground_color": fg,
        "padding": pad,
        "content_insets": insets,
        "corner_radius": cr,
        "pressed_corner_radius": pressed_cr,
        "border_color": bc,
        "border_width": bw,
        "shadows": shadows,
        "state_layer_color": overlay_color,
        "hover_opacity": hover_opacity,
        "pressed_opacity": pressed_opacity,
        "drag_opacity": 0.16,
        "icon_fill": icon_fill,
    }


# --- Material Base Class ---


class MaterialButtonBase(InteractiveWidget):
    """
    Base class for Material Design buttons.
    Uses InteractiveWidget for state layer handling.
    """

    #: The style a hosting widget derived for this button, or ``None`` to
    #: resolve without one. Set through :meth:`_set_host_style`; each button
    #: class reads it only when it is the style type that class takes.
    _host_style: Optional[object] = None

    @property
    def style(self) -> ButtonStyle:
        """Return the style in effect: the caller's, else the host's, else the filled preset."""
        if hasattr(self, "_user_style") and self._user_style is not None:
            return self._user_style
        host = self._host_style
        if isinstance(host, ButtonStyle):
            return host
        return ButtonStyle.default()

    def _set_host_style(self, style: Optional[object]) -> None:
        """Take the style a hosting widget derives for this button.

        A toolbar pushes the style its colour scheme prescribes for each
        button it hosts. A style the caller passed still wins. Before the
        first measure the value waits for that measure; afterwards the colour
        targets are re-derived at once, so a scheme change animates the way a
        theme change does.

        Args:
            style: The derived style, or ``None`` to resolve without a host.
        """
        if style == self._host_style:
            return
        self._host_style = style
        if self._applied_theme_generation is not None:
            self._on_theme_change(Theme.of(self))

    def __init__(
        self,
        child: Widget,
        *,
        on_click: Optional[VoidCallback] = None,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: Union[int, Tuple[int, int, int, int]] = 0,
        content_insets: PaddingLike = 0,
        background_color: ColorSpec = None,
        foreground_color: ColorSpec = None,
        border_color: ColorSpec = None,
        border_width: float = 0.0,
        corner_radius: Union[float, Tuple[float, float, float, float]] = 0.0,
        pressed_corner_radius: Optional[float] = None,
        # Overlay / Feedback configuration
        state_layer_color: ColorSpec = None,
        overlay_color: ColorSpec = None,  # Backward compatibility
        hover_opacity: float = 0.08,
        pressed_opacity: float = 0.12,
        drag_opacity: float = 0.16,
        disabled_opacity: float = 0.38,
        icon_fill: float = 0.0,
        **kwargs,
    ):
        """Initialize MaterialButtonBase.

        Args:
            child: The child widget to display inside the button.
            on_click: Callback to be invoked when the button is clicked.
            disabled: Whether the button is disabled.
            width: Width specification.
            height: Height specification.
            padding: Insets from the allocated rect to the container.
            content_insets: Insets from the container to its content.
            background_color: Button container color.
            foreground_color: Button foreground color (text/icon).
            border_color: Border color for outlined buttons.
            border_width: Border width for outlined buttons.
            corner_radius: Corner radius for the button container.
            pressed_corner_radius: Corner radius the container morphs to
                while pressed. ``None`` keeps ``corner_radius``.
            state_layer_color: Color of the state layer (overlay).
            hover_opacity: Opacity of the overlay when hovered.
            pressed_opacity: Opacity of the overlay when pressed.
            drag_opacity: Opacity of the overlay when dragged.
            disabled_opacity: Opacity of the content when disabled.
            icon_fill: How filled the icon is drawn, from 0.0 (outlined) to
                1.0 (filled).
            **kwargs: Additional arguments passed to the base class.
        """
        # Support old `overlay_color` arg by mapping to `state_layer_color`
        if state_layer_color is None and overlay_color is not None:
            state_layer_color = overlay_color

        self._content_insets: Tuple[int, int, int, int] = parse_padding(content_insets)

        super().__init__(
            child=child,
            on_click=on_click,
            disabled=disabled,
            width=width,
            height=height,
            padding=padding,
            background_color=background_color,
            border_color=border_color,
            border_width=border_width,
            corner_radius=corner_radius,
            state_layer_color=state_layer_color,
            **kwargs,
        )

        # Instance-level customization of opacities for InteractiveWidget
        self._HOVER_OPACITY = hover_opacity
        self._PRESS_OPACITY = pressed_opacity
        self._DRAG_OPACITY = drag_opacity

        self.disabled_opacity = disabled_opacity

        self._state_layer_anim: Animatable[float] = Animatable(0.0, motion=_STATE_LAYER_MOTION)
        self._state_layer_anim.subscribe(self._invalidate_on_value)

        self._resting_corner_radius: Union[float, Tuple[float, float, float, float]] = corner_radius
        self._pressed_corner_radius: Optional[float] = pressed_corner_radius
        # Per-corner radii come from a caller's tuple, not from a style, and
        # only a scalar radius morphs; the tuple is drawn as given.
        self._corner_anim: Optional[Animatable[float]] = None
        if not isinstance(corner_radius, (list, tuple)):
            self._corner_anim = Animatable(float(corner_radius), motion=_CORNER_MOTION)
            self._corner_anim.subscribe(self._apply_corner_radius)

        self._foreground_targets: list[Widget] = []
        self._bg_color_anim: Optional[Animatable[Tuple[int, int, int, int]]] = None
        self._border_color_anim: Optional[Animatable[Tuple[int, int, int, int]]] = None
        self._foreground_color_anim: Optional[Animatable[Tuple[int, int, int, int]]] = None
        #: The provider's change count when the colour targets were last
        #: derived. ``None`` until the first resolve. See :meth:`_sync_theme_style`.
        self._applied_theme_generation: Optional[int] = None

        self._init_foreground_targets()
        self._apply_icon_fill(icon_fill)
        self._update_color_targets(
            background_color=background_color,
            border_color=border_color,
            foreground_color=foreground_color,
        )

    def on_unmount(self) -> None:
        # A running animation stays on the clock's frame ticker until it lands.
        # A button that leaves mid-animation lands at once, and comes back settled.
        for anim in self._animations():
            anim.snap_to(anim.target)
        self._dispose_color_animations()
        super().on_unmount()

    def _animations(self) -> List[Animatable[Any]]:
        """The animations the button runs: the state layer, the corner and the colours."""
        anims: List[Animatable[Any]] = [self._state_layer_anim]
        for anim in (self._corner_anim, self._bg_color_anim, self._border_color_anim, self._foreground_color_anim):
            if anim is not None:
                anims.append(anim)
        return anims

    def _sync_theme_style(self) -> None:
        """Re-derive the colour targets from the theme if it has moved.

        A button has no ``build()``, so it reads the theme where the style is
        consumed -- here, from :meth:`preferred_size`. The read registers a
        dependency, so a theme change re-measures the button and lands back
        here. The colour targets are therefore a write-through cache of this
        pull rather than a value that can go stale on its own.

        Unlike a chip, a button cannot compare the *derived* value to decide
        whether to re-apply: its endpoints are concrete RGBA fed into running
        animations, and re-targeting them on every measure would disturb an
        animation in flight. It compares the provider's change count instead,
        which moves even when a theme is mutated in place and re-installed on
        the same object.
        """
        theme = Theme.of(self)
        generation = theme_generation(self)
        if generation == self._applied_theme_generation:
            return
        first = self._applied_theme_generation is None
        self._applied_theme_generation = generation
        self._on_theme_change(theme)
        if first:
            # Nothing to animate from on the first resolve: the preset the
            # constructor used was never shown.
            self._snap_style_animations()

    def _on_theme_change(self, theme) -> None:
        raise NotImplementedError

    def _init_foreground_targets(self) -> None:
        if self._foreground_targets:
            return

        from nuiitivet.widgets.text import TextBase

        try:
            from nuiitivet.material.icon import Icon
        except Exception:
            Icon = None  # type: ignore

        # A loop, not a recursive closure: the closure would refer to itself and keep the button in a cycle.
        pending: list[Widget] = [c for c in reversed(self.children_snapshot()) if isinstance(c, Widget)]
        while pending:
            widget = pending.pop()
            if isinstance(widget, TextBase) or (Icon is not None and isinstance(widget, Icon)):
                self._foreground_targets.append(widget)
                continue
            pending.extend(c for c in reversed(widget.children_snapshot()) if isinstance(c, Widget))

    def _apply_foreground_rgba(self, rgba: Tuple[int, int, int, int]) -> None:
        from nuiitivet.widgets.text import TextBase

        for widget in self._foreground_targets:
            if isinstance(widget, TextBase):
                try:
                    text_style: Any = widget._style if getattr(widget, "_style", None) is not None else widget.style
                    widget._style = text_style.copy_with(color=rgba)
                    widget.invalidate()
                except Exception:
                    continue
                continue

            try:
                from nuiitivet.material.icon import Icon
            except Exception:
                Icon = None  # type: ignore

            if Icon is not None and isinstance(widget, Icon):
                try:
                    icon_style: Any = widget._style if getattr(widget, "_style", None) is not None else widget.style
                    widget._style = icon_style.copy_with(color=rgba)
                    widget.invalidate()
                except Exception:
                    continue

    def _apply_icon_fill(self, fill: float) -> None:
        """Draw the button's icon at ``fill``, keeping the rest of its style."""
        from nuiitivet.material.icon import Icon

        for widget in self._foreground_targets:
            if not isinstance(widget, Icon):
                continue
            icon_style = widget._style if widget._style is not None else widget.style
            if icon_style.fill != fill:
                widget._style = icon_style.copy_with(fill=fill)
                widget.invalidate()

    def _update_color_targets(
        self,
        *,
        background_color: ColorSpec,
        border_color: ColorSpec,
        foreground_color: ColorSpec,
        theme=None,
    ) -> None:
        resolved_bg = _resolve_color_rgba(background_color, theme=theme)
        resolved_border = _resolve_color_rgba(border_color, theme=theme)
        resolved_fg = _resolve_color_rgba(foreground_color, theme=theme)

        if self._bg_color_anim is None:
            self._bg_color_anim = Animatable.vector(
                resolved_bg,
                _RGBA_CONVERTER,
                motion=_COLOR_MOTION,
            )
            self.bind(self._bg_color_anim.subscribe(lambda rgba: setattr(self, "bgcolor", rgba)))
        else:
            self._bg_color_anim.target = resolved_bg

        if self._border_color_anim is None:
            self._border_color_anim = Animatable.vector(
                resolved_border,
                _RGBA_CONVERTER,
                motion=_COLOR_MOTION,
            )
            self.bind(self._border_color_anim.subscribe(lambda rgba: setattr(self, "border_color", rgba)))
        else:
            self._border_color_anim.target = resolved_border

        if self._foreground_color_anim is None:
            self._foreground_color_anim = Animatable.vector(resolved_fg, _RGBA_CONVERTER, motion=_COLOR_MOTION)
            self.bind(self._foreground_color_anim.subscribe(self._apply_foreground_rgba))
        else:
            self._foreground_color_anim.target = resolved_fg

    def _dispose_color_animations(self) -> None:
        if self._bg_color_anim is not None:
            self._bg_color_anim = None
        if self._border_color_anim is not None:
            self._border_color_anim = None
        if self._foreground_color_anim is not None:
            self._foreground_color_anim = None

    def _snap_style_animations(self) -> None:
        """Snap the colour and shape animations to their targets.

        Runs once, on the first theme resolve, so the button renders with the
        theme's colours instead of fading in from the values the constructor
        resolved before the app's ThemeManager was reachable.
        """
        for anim in (self._bg_color_anim, self._border_color_anim, self._foreground_color_anim):
            if anim is not None:
                anim.snap_to(anim.target)
        if self._corner_anim is not None:
            self._corner_anim.snap_to(self._corner_anim.target)

    def _apply_style_params(self, params: dict[str, Any], theme=None) -> None:
        self.padding = params["padding"]
        self._content_insets = parse_padding(params["content_insets"])
        self._resting_corner_radius = params["corner_radius"]
        self._pressed_corner_radius = params["pressed_corner_radius"]
        self._sync_corner_target()
        self.border_width = params["border_width"]
        self.shadows = params["shadows"]

        self.state_layer_color = params["state_layer_color"]
        self._HOVER_OPACITY = params["hover_opacity"]
        self._PRESS_OPACITY = params["pressed_opacity"]
        self._DRAG_OPACITY = params["drag_opacity"]
        self._apply_icon_fill(params["icon_fill"])

        self._update_color_targets(
            background_color=params["background_color"],
            border_color=params["border_color"],
            foreground_color=params["foreground_color"],
            theme=theme,
        )
        self.invalidate()

    def _corner_target(self) -> Union[float, Tuple[float, float, float, float]]:
        """Return the corner radius the container is heading for."""
        if self._pressed_corner_radius is not None and self.state.pressed and not self.disabled:
            return self._pressed_corner_radius
        return self._resting_corner_radius

    def _sync_corner_target(self) -> None:
        """Point the shape animation at the current state's corner radius."""
        target = self._corner_target()
        if self._corner_anim is None or isinstance(target, (list, tuple)):
            self.corner_radius = target
            return
        if abs(self._corner_anim.target - float(target)) > 1e-6:
            self._corner_anim.target = float(target)

    def _get_state_layer_target_opacity(self) -> float:
        """Return the opacity the state layer animates toward."""
        return float(super()._get_active_state_layer_opacity())

    def _get_active_state_layer_opacity(self) -> float:
        target = self._get_state_layer_target_opacity()
        if abs(self._state_layer_anim.target - target) > 1e-6:
            self._state_layer_anim.target = target
        return float(self._state_layer_anim.value)

    # The container rect of the paint in progress, or None outside a paint.
    _container_memo: Optional[tuple] = None

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int):
        # Handle disabled state opacity (logic ported from ButtonBase)
        layer_count = 0
        if self.disabled and self.disabled_opacity < 1.0:
            try:
                bounds = subtree_paint_bounds(self, x, y, width, height)
                if save_opacity_layer(canvas, self.disabled_opacity, bounds):
                    layer_count += 1
            except Exception:
                exception_once(logger, "button_apply_disabled_layer_exc", "Failed to apply disabled opacity layer")

        # Armed for this paint only: the style that decides the container may change between paints.
        self._container_memo = ()
        try:
            super().paint(canvas, x, y, width, height)
        finally:
            self._container_memo = None
            if layer_count > 0:
                try:
                    canvas.restore()
                except Exception:
                    exception_once(logger, "button_restore_layer_exc", "Failed to restore disabled opacity layer")

    def _container_height_pixels(self, allocated_height: int) -> int:
        try:
            style = self.style
            raw = int(getattr(style, "container_height", 40) or 40)
        except Exception:
            raw = 40
        return max(0, min(int(raw), int(allocated_height)))

    def _container_rect(self, x: int, y: int, width: int, height: int) -> Tuple[int, int, int, int]:
        """Return the visual container for the allocated rect: inside the padding, centred to ``container_height``."""
        return self._container_in(*self.content_rect(x, y, width, height))

    def _container_in(self, x: int, y: int, width: int, height: int) -> Tuple[int, int, int, int]:
        """Return the visual container for a content rect: centred to ``container_height``."""
        memo = self._container_memo
        content = (x, y, width, height)
        if memo and memo[0] == content:
            return memo[1]
        ch = self._container_height_pixels(height)
        cy = y + max(0, (int(height) - ch) // 2)
        container = (int(x), int(cy), int(width), int(ch))
        if memo is not None:
            self._container_memo = (content, container)
        return container

    def _content_extra(self) -> Tuple[int, int]:
        """Return the (width, height) the container adds around its content."""
        il, it, ir, ib = self._content_insets
        bw = int(getattr(self, "border_width", 0) or 0)
        return (il + ir + bw * 2, it + ib + bw * 2)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        if not self.children:
            return

        child = self.children[0]
        cx, cy, cw, ch = self._container_rect(0, 0, width, height)
        il, it, _ir, _ib = self._content_insets
        bw = int(getattr(self, "border_width", 0) or 0)
        extra_w, extra_h = self._content_extra()

        ix = cx + il + bw
        iy = cy + it + bw
        iw = max(0, cw - extra_w)
        ih = max(0, ch - extra_h)
        gx, gy, child_w, child_h = self._layout.resolve_child_geometry(child, ix, iy, iw, ih)

        child.layout(child_w, child_h)
        child.set_layout_rect(gx, gy, child_w, child_h)

    # The draw hooks receive the content rect; the container is centred in it.
    @replay_safe
    def draw_background(self, canvas, x: int, y: int, width: int, height: int):
        # The pressed state has no hook of its own, so the shape retargets
        # where the state layer does: on the paint the state change requested.
        self._sync_corner_target()
        return super().draw_background(canvas, *self._container_in(x, y, width, height))

    @replay_safe
    def draw_border(self, canvas, x: int, y: int, width: int, height: int):
        return super().draw_border(canvas, *self._container_in(x, y, width, height))

    @replay_safe
    def draw_state_layer(self, canvas, x: int, y: int, width: int, height: int):
        if self._get_active_state_layer_opacity() <= 0:
            return
        super().draw_state_layer(canvas, *self._container_in(x, y, width, height))

    @replay_safe
    def draw_focus_indicator(self, canvas, x: int, y: int, width: int, height: int):
        super().draw_focus_indicator(canvas, *self._container_in(x, y, width, height))

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        """Return ``container + padding``, the container floored at the style minimums."""
        self._sync_theme_style()

        min_w = 0
        min_h = 0
        try:
            style = self.style
            container_h = style.container_height
            min_w = min_extent(style.min_width, container_h, self)
            min_h = min_extent(style.min_height, container_h, self)
        except Exception as e:
            exception_once(
                logger,
                f"material_button_preferred_size_style_exc_{type(e).__name__}",
                "Failed to resolve Material button style",
            )

        pl, pt, pr, pb = self.padding
        extra_w, extra_h = self._content_extra()
        w_dim = self.width_sizing
        h_dim = self.height_sizing

        child_max_w: Optional[int] = None
        child_max_h: Optional[int] = None
        if w_dim.kind == "fixed":
            child_max_w = max(0, int(w_dim.value) - pl - pr - extra_w)
        elif max_width is not None:
            child_max_w = max(0, int(max_width) - pl - pr - extra_w)
        if h_dim.kind == "fixed":
            child_max_h = max(0, int(h_dim.value) - pt - pb - extra_h)
        elif max_height is not None:
            child_max_h = max(0, int(max_height) - pt - pb - extra_h)

        if self.children:
            cw, ch = measure_preferred_size(self.children[0], max_width=child_max_w, max_height=child_max_h)
        else:
            cw, ch = 0, 0

        if w_dim.kind == "fixed":
            w = int(w_dim.value)
        else:
            w = max(int(cw) + extra_w, min_w) + pl + pr
            if max_width is not None:
                w = min(w, int(max_width))

        if h_dim.kind == "fixed":
            h = int(h_dim.value)
        else:
            h = max(int(ch) + extra_h, min_h) + pt + pb
            if max_height is not None:
                h = min(h, int(max_height))

        return int(w), int(h)


# --- Concrete Implementations ---


class Button(MaterialButtonBase):
    """Unified Material Design 3 button.

    The visual variant (filled, outlined, text, elevated, tonal) and the
    M3 size preset (``"xs"``..``"xl"``) are both expressed through the
    ``style`` argument, which accepts any :class:`ButtonStyle` instance.
    Use the :class:`ButtonStyle` factory methods to obtain variant presets:
    ``ButtonStyle.filled("s")``, ``ButtonStyle.outlined("m")`` and so on.

    When ``style`` is not provided, :meth:`ButtonStyle.filled` with size
    ``"s"`` is used as the default.
    """

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`ButtonStyle`'s presets."""
        return {"style": ButtonStyle}

    def __init__(
        self,
        label: str | ReadOnlyStateProtocol[str] | None = None,
        icon: "Symbol" | str | ReadOnlyStateProtocol["Symbol"] | ReadOnlyStateProtocol[str] | None = None,
        *,
        on_click: Optional[VoidCallback] = None,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = None,
        padding: PaddingLike = None,
        style: Optional[ButtonStyle] = None,
        key: Optional[str] = None,
    ):
        """Initialize Button.

        The height is MD3-fixed by the style's size variant, so it is not a
        constructor parameter; select it through ``style`` (e.g.
        ``ButtonStyle.filled("m")``) — SIZE_POLICY: MD3 fixes the axis -> style
        only.

        Args:
            label: Text label for the button.
            icon: Icon glyph for the button (Symbol, string, or State).
            on_click: Callback invoked when the button is clicked.
            disabled: Whether the button is disabled.
            width: Width specification. Defaults to auto.
            padding: Insets from the allocated rect to the container.
            style: Visual style preset. Defaults to ``ButtonStyle.filled("s")``.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        effective_style = style if style is not None else ButtonStyle.filled("s")
        #: The style the caller passed, or ``None`` to follow the host or the preset.
        self._user_style: Optional[ButtonStyle] = style
        self._user_padding = padding
        self._user_height = None

        text_color = effective_style.foreground if effective_style else ColorRole.ON_PRIMARY

        child_widget = build_button_child(
            label=label,
            icon=icon,
            foreground=text_color,
            button_height=None,
            style=effective_style,
        )

        params = resolve_button_style_params(effective_style, padding, None, disabled)

        super().__init__(
            child=child_widget,
            on_click=on_click,
            width=width,
            disabled=disabled,
            key=key,
            **params,
        )

    def _on_theme_change(self, theme) -> None:
        params = resolve_button_style_params(
            self.style,
            self._user_padding,
            self._user_height,
            self.disabled,
        )
        self._apply_style_params(params, theme=theme)


class IconButton(MaterialButtonBase):
    """Material icon-only action button driven by style presets."""

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`IconButtonStyle`'s presets."""
        return {"style": IconButtonStyle}

    def __init__(
        self,
        icon: "Symbol" | str | ReadOnlyStateProtocol["Symbol"] | ReadOnlyStateProtocol[str],
        *,
        on_click: Optional[VoidCallback] = None,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        padding: PaddingLike = 0,
        style: Optional[ButtonStyle] = None,
        key: Optional[str] = None,
    ):
        """Initialize IconButton.

        Args:
            icon: Icon glyph source.
            on_click: Callback invoked when the button is clicked.
            disabled: Whether the button is disabled.
            padding: Insets from the allocated rect to the container.
            style: Icon button style preset or custom style.  Defaults to
                :meth:`IconButtonStyle.standard` (size ``"s"``, 40dp).  Use
                size-aware factories such as ``IconButtonStyle.filled("m")``
                to control container/icon sizing.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        effective_style = style if style is not None else IconButtonStyle.default()

        #: The style the caller passed, or ``None`` to follow the host or the preset.
        self._user_style: Optional[ButtonStyle] = style
        self._user_padding = padding
        # The container is MD3-fixed, so the fixed sizing carries the padding
        # band as well: allocated = container + padding.
        pl, pt, pr, pb = parse_padding(padding if padding is not None else 0)
        container = effective_style.container_height
        self._user_height = container + pt + pb

        child_widget = build_button_child(
            label=None,
            icon=icon,
            foreground=effective_style.foreground if effective_style else ColorRole.ON_SURFACE,
            button_height=effective_style.container_height,
            style=effective_style,
        )

        params = resolve_button_style_params(effective_style, padding, self._user_height, disabled)
        super().__init__(
            child=child_widget,
            on_click=on_click,
            width=container + pl + pr,
            disabled=disabled,
            key=key,
            **params,
        )

    @property
    def style(self) -> ButtonStyle:
        """Return the style in effect: the caller's, else the host's, else the standard preset."""
        if self._user_style is not None:
            return self._user_style
        host = self._host_style
        if isinstance(host, ButtonStyle):
            return host
        return IconButtonStyle.default()

    def _on_theme_change(self, theme) -> None:
        params = resolve_button_style_params(
            self.style,
            self._user_padding,
            self._user_height,
            self.disabled,
        )
        self._apply_style_params(params, theme=theme)


class ToggleButtonBase(MaterialButtonBase):
    """Internal base class for toggle buttons.

    Manages ``selected`` state (internal flag or external State) and
    wires the widget state layer to it.  Subclasses must override
    :meth:`_resolve_style_for_selected` to supply the concrete
    :class:`ButtonStyle` for the current state.
    """

    @property
    def selected(self) -> bool:
        """Return current selected state."""
        if self._selected_external is not None:
            return bool(self._selected_external.value)
        return bool(self._selected_internal)

    @selected.setter
    def selected(self, new_value: bool) -> None:
        if self._selected_external is not None:
            try:
                self._selected_external.value = bool(new_value)
            except Exception:
                pass
            return
        self._selected_internal = bool(new_value)

    def _semantics(self) -> Optional[Semantics]:
        return Semantics(
            role=SemanticsRole.BUTTON,
            toggled=ToggleState.ON if self.selected else ToggleState.OFF,
            disabled=self.disabled,
        )

    @property
    def style(self) -> ButtonStyle:
        """Return the :class:`ButtonStyle` for the current selected state."""
        return self._resolve_style_for_selected(self.selected)

    def __init__(
        self,
        label: str | ReadOnlyStateProtocol[str] | None = None,
        icon: "Symbol" | str | ReadOnlyStateProtocol["Symbol"] | ReadOnlyStateProtocol[str] | None = None,
        *,
        selected: bool | StateProtocol[bool] = False,
        on_change: Optional[BoolCallback] = None,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: PaddingLike = None,
        key: Optional[str] = None,
    ):
        """Initialize the base toggle button.

        Args:
            label: Text label for the button.
            icon: Icon glyph for the button.
            selected: Initial selected state or external State.
            on_change: Callback invoked with the new selected value.
            disabled: Whether the button is disabled.
            width: Width specification.
            height: Height specification.
            padding: Insets from the allocated rect to the container.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        self._user_padding = padding
        self._user_height = height
        self.on_change = on_change

        self._selected_external: StateProtocol[bool] | None = None
        if hasattr(selected, "subscribe") and hasattr(selected, "value"):
            self._selected_external = cast("StateProtocol[bool]", selected)
            self._selected_internal = bool(self._selected_external.value)
        else:
            self._selected_internal = bool(selected)

        # Resolved through the preset hook rather than ``self.style``: reads that
        # run before the widget is attached must not go through an accessor that
        # reaches for the theme, which is not resolvable yet. The first measure
        # re-resolves through the theme.
        effective_style = self._preset_style_for_selected(self.selected)
        text_color = effective_style.foreground if effective_style else ColorRole.ON_SURFACE
        height_px = _coerce_fixed_height_px(height)

        child_widget = build_button_child(
            label=label,
            icon=icon,
            foreground=text_color,
            button_height=height_px,
            style=effective_style,
        )

        params = resolve_button_style_params(
            effective_style,
            padding,
            height,
            disabled,
        )

        super().__init__(
            child=child_widget,
            on_click=self._handle_toggle,
            width=width,
            disabled=disabled,
            key=key,
            **params,
        )

        self.state.checked = self.selected

    def on_mount(self) -> None:
        super().on_mount()
        if self._selected_external is not None:
            self._observe(self._selected_external, self._on_selected_external_change)
            self._sync_selected_state()

    def _resolve_style_for_selected(self, selected: bool) -> ButtonStyle:
        """Return the :class:`ButtonStyle` to apply for the given state.

        Pulls from the theme when the caller gave no explicit style, so it is
        only callable once the widget can reach an ``AppScope``.  Subclasses
        must override this method.
        """
        raise NotImplementedError

    def _preset_style_for_selected(self, selected: bool) -> ButtonStyle:
        """Return the pre-mount :class:`ButtonStyle` for the given state.

        The same value :meth:`_resolve_style_for_selected` produces when no
        theme is installed, but reachable from ``__init__``.  Subclasses must
        override this method.
        """
        raise NotImplementedError

    def _on_theme_change(self, theme) -> None:
        params = resolve_button_style_params(
            self.style,
            self._user_padding,
            self._user_height,
            self.disabled,
        )
        self._apply_style_params(params, theme=theme)

    def _on_selected_external_change(self, _new_value: bool) -> None:
        self._sync_selected_state()

    def _sync_selected_state(self) -> None:
        self.state.checked = self.selected
        from nuiitivet.theme.theme import Theme

        self._on_theme_change(Theme.of(self))
        self.invalidate()

    def _handle_toggle(self) -> None:
        if self.disabled:
            return

        new_value = not self.selected
        self.selected = new_value
        self._sync_selected_state()

        if self.on_change is not None:
            invoke_event_handler(
                self.on_change,
                new_value,
                error_key="toggle_button_on_change",
                error_msg="ToggleButton on_change raised",
                owner_name=type(self).__name__,
            )


class ToggleButton(ToggleButtonBase):
    """Unified Material Design 3 toggle button.

    Visual variant and size are encoded in a :class:`ToggleButtonStyle`
    which carries both unselected- and selected-state colours.  Use
    :meth:`ToggleButtonStyle.filled`, ``.outlined``, ``.elevated`` or
    ``.tonal`` to obtain presets.  When ``style`` is ``None``, the style
    defaults to :meth:`ToggleButtonStyle.filled` at size ``"s"``.
    """

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`ToggleButtonStyle`'s presets."""
        return {"style": ToggleButtonStyle}

    def __init__(
        self,
        label: str | ReadOnlyStateProtocol[str] | None = None,
        icon: "Symbol" | str | ReadOnlyStateProtocol["Symbol"] | ReadOnlyStateProtocol[str] | None = None,
        *,
        selected: bool | StateProtocol[bool] = False,
        on_change: Optional[BoolCallback] = None,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = None,
        padding: PaddingLike = None,
        style: Optional[ToggleButtonStyle] = None,
        key: Optional[str] = None,
    ):
        """Initialize ToggleButton.

        The height is MD3-fixed by the style's size variant, so it is not a
        constructor parameter; select it through ``style`` (e.g.
        ``ToggleButtonStyle.filled("m")``) — SIZE_POLICY: MD3 fixes the axis ->
        style only.

        Args:
            label: Text label for the button.
            icon: Icon glyph for the button.
            selected: Initial selected state or external State.
            on_change: Callback invoked with the new selected value.
            disabled: Whether the button is disabled.
            width: Width specification.
            padding: Insets from the allocated rect to the container.
            style: Toggle style preset. Defaults to the theme's toggle button
                style, which itself falls back to ``ToggleButtonStyle.filled("s")``.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        #: The style the caller passed, or ``None`` to follow the theme.
        self._user_toggle_style: Optional[ToggleButtonStyle] = style

        super().__init__(
            label=label,
            icon=icon,
            selected=selected,
            on_change=on_change,
            disabled=disabled,
            width=width,
            padding=padding,
            key=key,
        )

    def _toggle_style(self) -> ToggleButtonStyle:
        """Return the toggle style in effect: the caller's, else the host's, else the theme's."""
        if self._user_toggle_style is not None:
            return self._user_toggle_style
        host = self._host_style
        if isinstance(host, ToggleButtonStyle):
            return host
        return ToggleButtonStyle.from_theme(Theme.of(self))

    def _resolve_style_for_selected(self, selected: bool) -> ButtonStyle:
        return self._toggle_style().for_selected(selected)

    def _preset_style_for_selected(self, selected: bool) -> ButtonStyle:
        style = self._user_toggle_style if self._user_toggle_style is not None else ToggleButtonStyle.default()
        return style.for_selected(selected)


class IconToggleButton(ToggleButtonBase):
    """Material icon-only toggle button driven by state-paired styles."""

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`IconToggleButtonStyle`'s presets."""
        return {"style": IconToggleButtonStyle}

    def __init__(
        self,
        icon: "Symbol" | str | ReadOnlyStateProtocol["Symbol"] | ReadOnlyStateProtocol[str],
        *,
        selected: bool | StateProtocol[bool] = False,
        on_change: Optional[BoolCallback] = None,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        padding: PaddingLike = 0,
        style: Optional[IconToggleButtonStyle] = None,
        key: Optional[str] = None,
    ):
        """Initialize IconToggleButton.

        Args:
            icon: Icon glyph source.
            selected: Selected state value or State.
            on_change: Callback invoked with the new selected state.
            disabled: Whether the button is disabled.
            padding: Insets from the allocated rect to the container.
            style: Toggle style pair for selected and unselected states.
                Defaults to the theme's icon toggle button style, which itself
                falls back to :meth:`IconToggleButtonStyle.standard` (size
                ``"s"``).  Use size-aware factories such as
                ``IconToggleButtonStyle.filled("m")`` to control sizing.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        #: The style the caller passed, or ``None`` to follow the theme.
        self._user_toggle_style: Optional[IconToggleButtonStyle] = style
        preset = style if style is not None else IconToggleButtonStyle.default()
        # Both selected/unselected share container_height per factory contract.
        # The container is sized once, from the style available at construction:
        # a theme arriving later restyles the button but does not resize it.
        self._icon_size = preset.unselected.container_height
        # The container is MD3-fixed, so the fixed sizing carries the padding
        # band as well: allocated = container + padding.
        pl, pt, pr, pb = parse_padding(padding if padding is not None else 0)

        super().__init__(
            label=None,
            icon=icon,
            selected=selected,
            on_change=on_change,
            disabled=disabled,
            width=self._icon_size + pl + pr,
            height=self._icon_size + pt + pb,
            padding=padding,
            key=key,
        )

    def _icon_toggle_style(self) -> IconToggleButtonStyle:
        """Return the icon-toggle style in effect: the caller's, else the host's, else the theme's."""
        if self._user_toggle_style is not None:
            return self._user_toggle_style
        host = self._host_style
        if isinstance(host, IconToggleButtonStyle):
            return host
        return IconToggleButtonStyle.from_theme(Theme.of(self))

    def _resolve_style_for_selected(self, selected: bool) -> ButtonStyle:
        style = self._icon_toggle_style()
        return style.selected if selected else style.unselected

    def _preset_style_for_selected(self, selected: bool) -> ButtonStyle:
        style = self._user_toggle_style if self._user_toggle_style is not None else IconToggleButtonStyle.default()
        return style.selected if selected else style.unselected


class _FabBase(MaterialButtonBase):
    """Shared behaviour for the FAB family (:class:`Fab`, :class:`ExtendedFab`).

    Centralises the elevation/state-layer token resolution and the expressive
    press-scale animation so the public widgets do not duplicate it.
    """

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`FabStyle`'s presets."""
        return {"style": FabStyle}

    #: The style the caller passed, or ``None`` to follow the host or the theme.
    _user_style: Optional[FabStyle]
    _user_padding: PaddingLike
    _user_height: Union[int, float]

    @property
    def style(self) -> FabStyle:
        """Return the FAB style in effect: the caller's, else the host's, else the theme's.

        A FAB has no ``build()``, so it reads the theme where the style is
        consumed -- :meth:`preferred_size` via ``_sync_theme_style``, and
        :meth:`paint` via :meth:`_sync_state_tokens`. The read registers a
        dependency, so a theme change re-measures and repaints the FAB and
        lands back here with the new value.
        """
        base = self._user_style
        host = self._host_style
        if base is None and isinstance(host, FabStyle):
            base = host
        if base is None:
            base = FabStyle.from_theme(Theme.of(self))
        return self._adapt_style(base)

    def _adapt_style(self, style: FabStyle) -> FabStyle:
        """Project a resolved base style onto this FAB's container tokens.

        The identity by default; :class:`ExtendedFab` overrides it to overlay
        the extended-FAB size tokens. Must stay a pure function of ``style`` --
        it also runs from ``__init__``, before the widget has any state.
        """
        return style

    def _setup_press_scale(self) -> None:
        """Create and wire the expressive press-scale animations.

        Subclasses must call this once at the end of ``__init__``.
        """
        self._press_scale_x_anim: Animatable[float] = Animatable(1.0, motion=EXPRESSIVE_FAST_SPATIAL)
        self._press_scale_y_anim: Animatable[float] = Animatable(1.0, motion=EXPRESSIVE_FAST_SPATIAL)
        self._press_scale_x_anim.subscribe(self._invalidate_on_value)
        self._press_scale_y_anim.subscribe(self._invalidate_on_value)

    def _animations(self) -> List[Animatable[Any]]:
        return [*super()._animations(), self._press_scale_x_anim, self._press_scale_y_anim]

    def _on_theme_change(self, theme) -> None:
        params = resolve_button_style_params(
            self.style,
            self._user_padding,
            self._user_height,
            self.disabled,
        )
        self._apply_style_params(params, theme=theme)
        self._sync_state_tokens()

    def _container_elevation(self, style: Optional[ButtonStyle] = None) -> int:
        style = self.style if style is None else style
        if self.state.dragging or self.state.pressed:
            return int(getattr(style, "pressed_elevation", style.elevation) or 0)
        if self.state.hovered:
            return int(getattr(style, "hovered_elevation", style.elevation) or 0)
        if self.should_show_focus_ring:
            return int(getattr(style, "focused_elevation", style.elevation) or 0)
        return int(getattr(style, "elevation", 0) or 0)

    def _sync_state_tokens(self, style: Optional[ButtonStyle] = None) -> None:
        """Push the style's state-layer opacities and shadow onto the widget.

        Args:
            style: The style to read. ``__init__`` passes the preset explicitly
                because :attr:`style` would reach for a theme the widget cannot
                resolve yet; every other caller lets it pull from the theme.
        """
        style = self.style if style is None else style

        focus_opacity = float(getattr(style, "focus_opacity", 0.1) or 0.0)
        hover_opacity = float(getattr(style, "hover_opacity", self._HOVER_OPACITY) or 0.0)
        pressed_opacity = float(getattr(style, "pressed_opacity", self._PRESS_OPACITY) or 0.0)

        self._FOCUS_OPACITY = focus_opacity
        self._HOVER_OPACITY = hover_opacity
        self._PRESS_OPACITY = pressed_opacity

        shadows = elevation_shadows(self._container_elevation(style))
        if self.shadows != shadows:
            self.shadows = shadows

    def _get_state_layer_target_opacity(self) -> float:
        """Return the base target, else the focus opacity while the focus ring shows."""
        opacity = super()._get_state_layer_target_opacity()
        if opacity <= 0.0 and self.should_show_focus_ring:
            return float(self._FOCUS_OPACITY)
        return opacity

    def _expressive_press_scale(self) -> tuple[float, float]:
        target = (0.94, 0.9) if self.state.pressed and not self.disabled else (1.0, 1.0)
        if abs(self._press_scale_x_anim.target - target[0]) > 1e-6:
            self._press_scale_x_anim.target = target[0]
        if abs(self._press_scale_y_anim.target - target[1]) > 1e-6:
            self._press_scale_y_anim.target = target[1]
        return float(self._press_scale_x_anim.value), float(self._press_scale_y_anim.value)

    def _drawn_outsets(self) -> Optional[Tuple[int, int, int, int]]:
        # The release springs past full size for a moment.
        if self._press_scale_x_anim.value > 1.0 or self._press_scale_y_anim.value > 1.0:
            return None
        return super()._drawn_outsets()

    def paint(self, canvas, x: int, y: int, width: int, height: int):
        self._sync_state_tokens()
        sx, sy = self._expressive_press_scale()
        if abs(sx - 1.0) < 1e-6 and abs(sy - 1.0) < 1e-6:
            super().paint(canvas, x, y, width, height)
            return

        if (
            canvas is None
            or not hasattr(canvas, "save")
            or not hasattr(canvas, "translate")
            or not hasattr(canvas, "scale")
        ):
            super().paint(canvas, x, y, width, height)
            return

        cx, cy, cw, ch = self._container_rect(x, y, width, height)
        ox = float(cx) + (float(cw) / 2.0)
        oy = float(cy) + (float(ch) / 2.0)
        canvas.save()
        try:
            canvas.translate(ox, oy)
            canvas.scale(float(sx), float(sy))
            canvas.translate(-ox, -oy)
            super().paint(canvas, x, y, width, height)
        finally:
            canvas.restore()


_FAB_HEIGHT_TO_SIZE: dict[int, FabSize] = {56: "s", 80: "m", 96: "l"}


def _fab_size_from_height(height: int) -> FabSize:
    """Map a FAB container height (dp) back to its size literal."""
    return _FAB_HEIGHT_TO_SIZE.get(int(height), "s")


class Fab(_FabBase):
    """Material Design 3 Floating Action Button (FAB)."""

    def __init__(
        self,
        icon: "Symbol" | str | ReadOnlyStateProtocol["Symbol"] | ReadOnlyStateProtocol[str],
        *,
        on_click: Optional[VoidCallback] = None,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        padding: PaddingLike = None,
        style: Optional[FabStyle] = None,
        key: Optional[str] = None,
    ):
        """Initialize Fab.

        Args:
            icon: Icon for the button.
            on_click: Callback to be invoked when the button is clicked.
            disabled: Whether the button is disabled.
            padding: Insets from the allocated rect to the container.
            style: FAB style preset.  Defaults to the theme's FAB style, which
                itself falls back to :meth:`FabStyle.primary` (size ``"s"``,
                56dp).  Use ``FabStyle.primary("m")`` / ``FabStyle.primary("l")``
                for the 80dp / 96dp variants, or ``FabStyle.secondary`` /
                ``FabStyle.tertiary`` for alternative tonal colour sets.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        # Held in a local for everything below ``super().__init__()``: reads that
        # run before the widget is attached must not go through ``self.style``,
        # which cannot reach the theme yet. The preset is what
        # ``FabStyle.from_theme`` falls back to, so an unthemed app sees no
        # change; a themed one adopts its style on the first measure.
        effective_style: FabStyle = style if style is not None else FabStyle.default()
        self._user_style = style
        self._user_padding = padding
        size = effective_style.container_height
        # The container is MD3-fixed, so the fixed sizing carries the padding
        # band as well: allocated = container + padding.
        pl, pt, pr, pb = parse_padding(padding if padding is not None else 0)
        self._user_height = size + pt + pb

        text_color = effective_style.foreground if effective_style else ColorRole.ON_PRIMARY_CONTAINER

        child_widget = build_button_child(
            None,
            icon,
            foreground=text_color,
            button_height=size,
            style=effective_style,
        )

        params = resolve_button_style_params(effective_style, padding, self._user_height, disabled)

        super().__init__(
            child=child_widget,
            on_click=on_click,
            width=size + pl + pr,
            disabled=disabled,
            key=key,
            **params,
        )
        self._sync_state_tokens(effective_style)
        self._setup_press_scale()
        set_overlay_obstacle(self, True, inside_padding=True)


class ExtendedFab(_FabBase):
    """Material Design 3 Extended FAB with a collapse/expand state.

    A pill-shaped FAB carrying a required ``label`` and an optional leading
    ``icon``.  The ``expanded`` State morphs the button between the
    extended pill (icon + label) and a collapsed circular FAB (icon only).
    The width is content-driven when expanded and animates down to the
    circular container footprint when collapsed.

    When ``icon`` is omitted the collapse is a no-op: the button stays a
    label pill because there is nothing to show in the circular footprint.
    """

    @property
    def expanded(self) -> bool:
        """Return whether the button is currently expanded (pill) state."""
        if self._expanded_external is not None:
            return bool(self._expanded_external.value)
        return bool(self._expanded_internal)

    @expanded.setter
    def expanded(self, new_value: bool) -> None:
        if self._expanded_external is not None:
            try:
                self._expanded_external.value = bool(new_value)
            except Exception:
                pass
        else:
            self._expanded_internal = bool(new_value)
        self._update_morph_target()

    def _adapt_style(self, style: FabStyle) -> FabStyle:
        """Overlay the extended-FAB size tokens on a circular FAB style.

        A :class:`FabStyle` carries the *circular* container tokens, so both an
        explicit style and one resolved from the theme have to be projected onto
        the pill's own metrics before it can be used.
        """
        ext = EXTENDED_FAB_SIZE_TOKENS[_fab_size_from_height(style.container_height)]
        return style.copy_with(
            label_font_size=ext["label_font_size"],
            icon_size=ext["icon_size"],
            corner_radius=ext["corner_radius"],
            container_height=ext["container_height"],
            spacing=ext["icon_label_space"],
            content_insets=(ext["leading_space"], 0, ext["trailing_space"], 0),
            min_width=ext["container_height"],
            min_height=ext["container_height"],
        )

    def __init__(
        self,
        label: str | ReadOnlyStateProtocol[str],
        *,
        icon: "Symbol" | str | ReadOnlyStateProtocol["Symbol"] | ReadOnlyStateProtocol[str] | None = None,
        on_click: Optional[VoidCallback] = None,
        expanded: bool | StateProtocol[bool] = True,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        padding: PaddingLike = 0,
        style: Optional[FabStyle] = None,
        key: Optional[str] = None,
    ):
        """Initialize ExtendedFab.

        Args:
            label: Required text label (string or State).
            icon: Optional leading icon.  When present, the collapsed state
                shows it as a circular FAB; when absent, collapse is a no-op.
            on_click: Callback invoked when the button is clicked.
            expanded: Initial expanded state or external State.  ``True``
                (default) shows the icon + label pill; ``False`` collapses to
                the circular FAB footprint.
            disabled: Whether the button is disabled.
            padding: Insets from the allocated rect to the container.
            style: FAB style preset selecting the colour mapping and size.
                Defaults to the theme's FAB style, which itself falls back to
                :meth:`FabStyle.primary` (size ``"s"``, 56dp).
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        # See ``Fab.__init__``: the preset stands in until the first measure can
        # reach the theme.
        base_style = style if style is not None else FabStyle.default()
        effective_style = self._adapt_style(base_style)
        self._container_height = effective_style.container_height
        ext = EXTENDED_FAB_SIZE_TOKENS[_fab_size_from_height(base_style.container_height)]

        self._user_style = style
        self._user_padding = padding
        pl, pt, pr, pb = parse_padding(padding if padding is not None else 0)
        # The pill height is MD3-fixed, so the fixed sizing carries the padding.
        self._user_height = self._container_height + pt + pb
        self._has_icon = icon is not None

        self._expanded_external: StateProtocol[bool] | None = None
        if hasattr(expanded, "subscribe") and hasattr(expanded, "value"):
            self._expanded_external = cast("StateProtocol[bool]", expanded)
            self._expanded_internal = bool(self._expanded_external.value)
        else:
            self._expanded_internal = bool(expanded)

        text_color = effective_style.foreground if effective_style else ColorRole.ON_PRIMARY_CONTAINER

        child_widget = build_button_child(
            label,
            icon,
            foreground=text_color,
            button_height=self._container_height,
            icon_position="leading",
            spacing=ext["icon_label_space"],
            style=effective_style,
        )

        params = resolve_button_style_params(effective_style, padding, self._user_height, disabled)

        super().__init__(
            child=child_widget,
            on_click=on_click,
            width=None,
            disabled=disabled,
            key=key,
            **params,
        )
        # Clip the label as the container shrinks toward the circular footprint.
        self.clip_content = True
        self._sync_state_tokens(effective_style)
        self._setup_press_scale()
        set_overlay_obstacle(self, True, inside_padding=True)

        from nuiitivet.widgets.text import TextBase

        self._label_widget: Optional[Widget] = next(
            (w for w in self._foreground_targets if isinstance(w, TextBase)), None
        )
        self._label_base_rgba: Optional[Tuple[int, int, int, int]] = None

        initial_t = 1.0 if self._effective_expanded() else 0.0
        self._morph_anim: Animatable[float] = Animatable(initial_t, motion=EXPRESSIVE_DEFAULT_SPATIAL)
        self._morph_anim.subscribe(self._on_morph_tick)
        self._apply_morph_label_alpha()

    def on_mount(self) -> None:
        super().on_mount()
        if self._expanded_external is not None:
            self._observe(self._expanded_external, self._on_expanded_external_change)
            self._update_morph_target()

    def _on_expanded_external_change(self, _new_value: bool) -> None:
        self._update_morph_target()

    def _effective_expanded(self) -> bool:
        """Return the resolved expanded state (collapse is a no-op without an icon)."""
        return self.expanded or not self._has_icon

    def _update_morph_target(self) -> None:
        target = 1.0 if self._effective_expanded() else 0.0
        if abs(self._morph_anim.target - target) > 1e-6:
            self._morph_anim.target = target
        self.mark_needs_layout()
        self.invalidate()

    def _animations(self) -> List[Animatable[Any]]:
        return [*super()._animations(), self._morph_anim]

    def _on_morph_tick(self, _t: float) -> None:
        self._apply_morph_label_alpha()
        self.mark_needs_layout()
        self.invalidate()

    def _apply_foreground_rgba(self, rgba: Tuple[int, int, int, int]) -> None:
        super()._apply_foreground_rgba(rgba)
        # Remember the fully-opaque foreground so the morph can re-derive the
        # faded label colour without compounding the alpha each frame.
        self._label_base_rgba = rgba
        self._apply_morph_label_alpha()

    def _apply_morph_label_alpha(self) -> None:
        """Fade the label colour alpha in step with the collapse/expand morph."""
        label = getattr(self, "_label_widget", None)
        base = getattr(self, "_label_base_rgba", None)
        morph = getattr(self, "_morph_anim", None)
        if label is None or base is None or morph is None:
            return
        t = max(0.0, min(1.0, float(morph.value)))
        r, g, b, a = base
        new_color = (int(r), int(g), int(b), int(round(int(a) * t)))
        try:
            style: Any = label._style if getattr(label, "_style", None) is not None else label.style
            label._style = style.copy_with(color=new_color)
            label.invalidate()
        except Exception:
            exception_once(logger, "extended_fab_label_alpha_exc", "Failed to apply ExtendedFab label alpha")

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        # Full pill width (icon + label + leading/trailing space), independent of
        # the current morph progress, then interpolate toward the circle. The
        # padding band is constant around both.
        pl, pt, pr, pb = self.padding
        full_w, _ = super().preferred_size(max_width=None, max_height=None)
        circle = int(self._container_height)
        t = max(0.0, min(1.0, float(self._morph_anim.value)))
        w = int(round(circle + (int(full_w) - pl - pr - circle) * t))
        w = max(circle, w) + pl + pr
        h = circle + pt + pb
        if max_width is not None:
            w = min(w, int(max_width))
        if max_height is not None:
            h = min(h, int(max_height))
        return w, h
