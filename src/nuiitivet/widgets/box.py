from nuiitivet.widgeting.paint_replay import replay_safe
import inspect
import math
import logging
from typing import Optional, Tuple, Union

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc
from nuiitivet.widgeting.unlaid_child import warn_child_without_rect
from ..rendering.skia.paint_cache import CachedPaintMixin
from ..widgeting.widget import Widget
from ..theme.types import ColorSpec
from ..rendering.background_renderer import BackgroundRenderer
from ..rendering.shadow import ShadowLike, Shadows, normalize_shadows, shadow_outsets
from ..rendering.padding import PaddingLike
from ..rendering.sizing import SizingLike
from ..layout.layout_engine import LayoutEngine
from ..layout.alignment import normalize_alignment
from ..layout.measure import preferred_size as measure_preferred_size
from nuiitivet.observable.protocols import StateBase

_logger = logging.getLogger(__name__)


class Box(CachedPaintMixin, Widget):
    """(Advanced) Low-level drawing primitive.

    Note:
        Prefer using Modifiers (e.g. `.background()`, `.border()`, `.shadows()`)
        on a `Container` or other widgets. This widget is used internally
        to implement those modifiers.

    A widget that draws a box with optional background, border, and shadow.
    The border lies inside the rect and insets the child with the padding.
    With ``clip_content`` the child is painted only inside the rounded rect,
    and hit only inside the rect.
    """

    _theme_state_ready = False
    _corner_radius: Union[float, Tuple[float, float, float, float]] = 0
    _border_width = 0.0
    _align_raw: Union[str, Tuple[str, str]] = "center"
    _clip_content = False

    def __init__(
        self,
        child: Optional[Widget] = None,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: PaddingLike = 0,
        # Visual properties
        background_color: Optional[ColorSpec] = None,
        border_width: float = 0,
        border_color: Optional[ColorSpec] = None,
        corner_radius: Union[float, Tuple[float, float, float, float]] = 0,
        shadows: ShadowLike = None,
        # Alignment for the child (if present)
        alignment: Union[str, Tuple[str, str]] = "center",
        *,
        key: Optional[str] = None,
    ):
        super().__init__(width=width, height=height, padding=padding, key=key)
        self._theme_state_ready = False
        self._bgcolor: Optional[ColorSpec] = None
        self._border_color: Optional[ColorSpec] = None
        self._shadows: Shadows = ()
        if child:
            self.add_child(child)

        self.bgcolor = background_color
        self.border_width = border_width
        self.border_color = border_color
        self.corner_radius = corner_radius
        self.shadows = shadows
        self.alignment = alignment
        self.clip_content = False

        self._theme_state_ready = True

        self._renderer = BackgroundRenderer(self)
        self._layout = LayoutEngine(self)

    @property
    def bgcolor(self) -> Optional[ColorSpec]:
        return self._bgcolor

    @bgcolor.setter
    def bgcolor(self, value: Union[Optional[ColorSpec], StateBase]) -> None:
        self._follow("bgcolor", value, self._apply_bgcolor)

    def _apply_bgcolor(self, value: Optional[ColorSpec]) -> None:
        self._bgcolor = value
        self._handle_visual_state_change()

    @property
    def border_color(self) -> Optional[ColorSpec]:
        return self._border_color

    @border_color.setter
    def border_color(self, value: Union[Optional[ColorSpec], StateBase]) -> None:
        self._follow("border_color", value, self._apply_border_color)

    def _apply_border_color(self, value: Optional[ColorSpec]) -> None:
        self._border_color = value
        self._handle_visual_state_change()

    @property
    def shadows(self) -> Shadows:
        """The shadow layers this box draws, ordered back to front."""
        return self._shadows

    @shadows.setter
    def shadows(self, value: Union[ShadowLike, StateBase]) -> None:
        self._follow("shadows", value, self._apply_shadows)

    def _apply_shadows(self, value: ShadowLike) -> None:
        self._shadows = normalize_shadows(value)
        self._paint_outsets_changed()
        self._handle_visual_state_change()

    @property
    def corner_radius(self) -> Union[float, Tuple[float, float, float, float]]:
        return self._corner_radius

    @corner_radius.setter
    def corner_radius(self, value: Union[float, Tuple[float, float, float, float], StateBase]) -> None:
        self._follow("corner_radius", value, self._apply_corner_radius)

    def _apply_corner_radius(self, value: Union[float, Tuple[float, float, float, float]]) -> None:
        self._corner_radius = value
        self._handle_visual_state_change()

    @property
    def border_width(self) -> float:
        return self._border_width

    @border_width.setter
    def border_width(self, value: Union[float, StateBase]) -> None:
        self._follow("border_width", value, self._apply_border_width)

    def _apply_border_width(self, value: Optional[float]) -> None:
        self._border_width = float(value) if value is not None else 0.0
        self._handle_visual_state_change()

    @property
    def corner_radii(self) -> Tuple[float, float, float, float]:
        cr = self.corner_radius
        try:
            if isinstance(cr, (list, tuple)):
                if len(cr) == 4:
                    return (float(cr[0]), float(cr[1]), float(cr[2]), float(cr[3]))
                else:
                    return (0.0, 0.0, 0.0, 0.0)
            else:
                v = float(cr or 0.0)
                return (v, v, v, v)
        except Exception:
            exception_once(_logger, "box_corner_radii_exc", "Failed to normalize corner radii")
            return (0.0, 0.0, 0.0, 0.0)

    @property
    def clip_content(self) -> bool:
        """Whether the box clips its child to its rounded rect."""
        return self._clip_content

    @clip_content.setter
    def clip_content(self, value: bool) -> None:
        value = bool(value)
        if value == self._clip_content:
            return
        self._clip_content = value
        # The child's reach past the rect counts only while it is not clipped.
        self._paint_outsets_changed()
        self.invalidate()

    @property
    def alignment(self) -> Union[str, Tuple[str, str]]:
        return self._align_raw

    @alignment.setter
    def alignment(self, value: Union[str, Tuple[str, str]]):
        self._align_raw = value
        self._align = normalize_alignment(value, default=("start", "start"))
        try:
            self._invalidate_layout_cache()
        except Exception:
            exception_once(_logger, "box_invalidate_layout_cache_exc", "Box layout cache invalidation failed")

    def on_mount(self) -> None:
        try:
            super().on_mount()
        except Exception:
            exception_once(_logger, "box_on_mount_super_exc", "Box on_mount super call failed")

    def on_unmount(self) -> None:
        try:
            super().on_unmount()
        except Exception:
            exception_once(_logger, "box_on_unmount_super_exc", "Box on_unmount super call failed")

    def _paints_visible_surface(self) -> bool:
        """Whether this Box paints a surface that should catch pointer hits.

        Presence-based: a Box catches when it has a background,
        a border, or a shadow. Alpha is not resolved -- a deliberately
        transparent Box that must pass clicks through should defer explicitly.
        """
        if self._bgcolor is not None:
            return True
        if self.border_width > 0:
            return True
        if self._shadows:
            return True
        return False

    def _hit_self_opaque(self) -> bool:
        """Catch on the Box's own surface only when it actually paints one.

        A bare, non-painting Box defers to its children (the ``auto`` default);
        painted Boxes keep catching so "painted = clickable" is preserved.
        """
        if self._paints_visible_surface():
            return True
        return super()._hit_self_opaque()

    def visual_clip_rect(self) -> Optional[Tuple[float, float, float, float]]:
        """Return the rect content is clipped to, in this widget's local coords.

        ``None`` when the box clips nothing, which is the common case.

        This publishes, under the name geometric readers probe for (see
        ``nuiitivet._interaction.perception``), the rect :meth:`hit_test` acts
        on, the bounds of the rounded rect ``paint`` clips to. Without it a
        child laid out *outside* the box -- an oversized decorative shape
        trimmed to a corner, the idiom that fakes a gradient -- keeps its full
        layout rect as far as anything reading the tree geometrically is
        concerned, and so looks reachable at coordinates where none of it is
        painted.

        Derived from layout state rather than ``last_rect``: an action settles
        the tree by laying it out without painting, so paint state is stale
        exactly when this is needed.
        """
        if not self.clip_content:
            return None
        rect = self.layout_rect
        if rect is None:
            return None
        _x, _y, w, h = rect
        return (0.0, 0.0, float(w), float(h))

    def hit_test(self, x: int, y: int):
        # ``x``/``y`` arrive in this widget's local coordinate space, so the
        # clip is the widget's own size at the local origin -- the same answer
        # :meth:`visual_clip_rect` publishes. Read from layout state, not
        # ``last_rect``: a box that has been laid out but not yet painted is
        # still clickable (and a harness never paints at all).
        clip = self.visual_clip_rect()
        if clip is not None:
            cx, cy, cw, ch = clip
            if not (cx <= x < cx + cw and cy <= y < cy + ch):
                return None
        return super().hit_test(x, y)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        if not self.children:
            return

        child = self.children[0]
        # Calculate layout relative to self (0, 0)
        ix, iy, iw, ih = self._layout.compute_inner_rect(0, 0, width, height)
        cx, cy, child_w, child_h = self._layout.resolve_child_geometry(child, ix, iy, iw, ih)

        child.layout(child_w, child_h)
        child.set_layout_rect(cx, cy, child_w, child_h)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int):
        self.set_last_rect(x, y, width, height)
        self.draw_background(canvas, x, y, width, height)
        self.draw_children(canvas, x, y, width, height)
        self.draw_border(canvas, x, y, width, height)

    @replay_safe
    def draw_background(self, canvas, x: int, y: int, width: int, height: int):
        if canvas is None:
            return
        # Recording nothing would still blit an empty image on every visit.
        if self.bgcolor is None and not self.shadows:
            return
        if self.replay_paint_cache(canvas, x, y, width, height):
            return
        with self.paint_cache(canvas, x, y, width, height) as target:
            if target is self.PAINT_CACHE_SKIP or target is None:
                return
            self._renderer.paint_shadow_and_background(target, x, y, width, height)

    @replay_safe
    def draw_border(self, canvas, x: int, y: int, width: int, height: int):
        if canvas is None:
            return
        self._renderer.paint_border(canvas, x, y, width, height)

    @replay_safe
    def draw_children(self, canvas, x: int, y: int, width: int, height: int):
        hints = self._take_paint_hints()
        children = self.children
        if children:
            child = children[0]
            rect = child.layout_rect
            if rect is None:
                if __debug__:
                    warn_child_without_rect(child)
                return
            # A box that clips its content narrows the clip; the child must cull against it.
            if hints and not self.clip_content:
                child._give_paint_hints(hints)

            rel_x, rel_y, child_w, child_h = rect
            cx = x + rel_x
            cy = y + rel_y

            child.set_last_rect(cx, cy, child_w, child_h)

            clip_saved = False
            if self.clip_content and canvas is not None:
                try:
                    canvas.save()
                    radii = self.corner_radii_pixels(width, height)
                    if self._renderer.clip_to_shape(canvas, x, y, width, height, radii):
                        clip_saved = True
                    else:
                        canvas.restore()
                except Exception:
                    try:
                        if not clip_saved:
                            canvas.restore()
                    except Exception:
                        exception_once(_logger, "box_clip_restore_exc", "Box clip save/restore failed")

            try:
                child.paint(canvas, cx, cy, child_w, child_h)
            finally:
                if clip_saved:
                    try:
                        canvas.restore()
                    except Exception:
                        exception_once(_logger, "box_clip_restore_exc", "Box clip save/restore failed")

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        child_max_w: Optional[int] = None
        child_max_h: Optional[int] = None

        w_dim = self.width_sizing
        h_dim = self.height_sizing

        if w_dim.kind == "fixed":
            resolved_w = int(w_dim.value)
            child_max_w = resolved_w
        elif max_width is not None:
            child_max_w = int(max_width)

        if h_dim.kind == "fixed":
            resolved_h = int(h_dim.value)
            child_max_h = resolved_h
        elif max_height is not None:
            child_max_h = int(max_height)

        if child_max_w is not None or child_max_h is not None:
            pad = self.padding
            border_w = int(getattr(self, "border_width", 0) or 0)
            if child_max_w is not None:
                child_max_w = max(0, int(child_max_w) - int(pad[0]) - int(pad[2]) - border_w * 2)
            if child_max_h is not None:
                child_max_h = max(0, int(child_max_h) - int(pad[1]) - int(pad[3]) - border_w * 2)

        if self.children:
            cw, ch = measure_preferred_size(self.children[0], max_width=child_max_w, max_height=child_max_h)
        else:
            cw, ch = 0, 0

        # Calculate natural size based on child + padding/border
        layout_w, layout_h = self._layout.preferred_size(cw, ch)

        if w_dim.kind == "fixed":
            w = int(w_dim.value)
        else:
            w = int(layout_w)
            if max_width is not None:
                w = min(w, int(max_width))

        if h_dim.kind == "fixed":
            h = int(h_dim.value)
        else:
            h = int(layout_h)
            if max_height is not None:
                h = min(h, int(max_height))

        return w, h

    def corner_radii_pixels(self, width: int, height: int) -> Tuple[float, float, float, float]:
        """Return the resolved corner radii in pixels for the given size."""
        return self._renderer.corner_radii_pixels(width, height)

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        """How far this box and its child draw past the box's rect, as ``(left, top, right, bottom)``.

        Each side is the larger of the shadows' reach and the child's
        ``paint_outsets()``, taken as the child reports it: the padding and
        the border do not reduce it. A box that clips its content counts its
        shadows alone.
        """
        own = self._own_paint_outsets()
        if self.clip_content or not self.children:
            return own
        try:
            inner = self.children[0].paint_outsets()
        except Exception:
            exception_once(_logger, "box_child_paint_outsets_exc", "Box child paint_outsets failed")
            return own
        return (max(own[0], inner[0]), max(own[1], inner[1]), max(own[2], inner[2]), max(own[3], inner[3]))

    def _paint_cache_outsets(self) -> Tuple[int, int, int, int]:
        # The recording holds the shadows and the background, never the child.
        return self._own_paint_outsets()

    def _own_paint_outsets(self) -> Tuple[int, int, int, int]:
        """Return how far this box's own drawing, its shadows, reaches past its rect."""
        if not self._shadows:
            return super().paint_outsets()
        base_left, base_top, base_right, base_bottom = super().paint_outsets()
        shadow_left, shadow_top, shadow_right, shadow_bottom = self._shadow_paint_outsets()
        return (
            base_left + shadow_left,
            base_top + shadow_top,
            base_right + shadow_right,
            base_bottom + shadow_bottom,
        )

    def _shadow_paint_outsets(self) -> Tuple[int, int, int, int]:
        """Return how far this box's shadow layers paint outside its rect."""
        left, top, right, bottom = shadow_outsets(self._shadows)

        def _component(val: float) -> int:
            return int(math.ceil(max(0.0, val)))

        return (_component(left), _component(top), _component(right), _component(bottom))

    def _handle_visual_state_change(self) -> None:
        if not self._theme_state_ready:
            return
        try:
            self.invalidate_paint_cache()
        except Exception:
            exception_once(_logger, "box_invalidate_paint_cache_exc", "invalidate_paint_cache failed")


class ModifierBox(Box):
    """The Box a decoration modifier wraps a widget in.

    A later decoration sets its property on it in place, as on any ``Box``.
    It hands a back event to its child, and copies the child's
    ``cross_align`` when it is made.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Preserve cross-axis alignment override across modifier wrapping.
        child = self.children[0] if self.children else None
        if child is not None:
            try:
                self.cross_align = child.cross_align
            except Exception:
                exception_once(_logger, "modifier_box_cross_align_copy_exc", "Failed to copy child.cross_align")

    async def handle_back_event(self) -> bool:
        """Forward back events to the wrapped child.

        ``ModifierBox`` is a purely decorative wrapper, so it must be transparent
        to the back-event pipeline; otherwise a ``will_pop`` scope nested below a
        modifier (e.g. ``.modifier(corner_radius(...))``) would be silently
        bypassed. Returns ``True`` (proceed) when the child cannot intercept.
        """
        child = self.children[0] if self.children else None
        if child is None:
            return True
        handler = getattr(child, "handle_back_event", None)
        if not callable(handler):
            return True
        try:
            result = handler()
            if inspect.isawaitable(result):
                result = await result
            return bool(result)
        except Exception as exc:
            # Fail open to avoid trapping navigation.
            owner = type(child).__name__
            exception_once_per_exc(
                _logger,
                f"modifier_box_handle_back_exc:{owner}",
                "Child handle_back_event raised (child=%s)",
                owner,
            )
            report_contained(exc, owner=owner, site="handle_back_event")
            return True
