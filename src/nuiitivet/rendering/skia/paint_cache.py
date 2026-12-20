"""Paint cache helpers for Skia rendering."""

from __future__ import annotations

from contextlib import contextmanager
import logging
import math
from typing import Any, Optional, Tuple, cast

from nuiitivet.common.logging_once import debug_once, exception_once
from .skia_module import get_skia


_logger = logging.getLogger(__name__)


_PAINT_CACHE_SKIP = object()


class CachedPaintMixin:
    """Reusable paint cache that records a widget's visuals into a Skia surface.

    The recording is drawn again until :meth:`invalidate_paint_cache` drops
    it, or until the rect, the outsets or the device scale differ from the
    ones it was recorded at. ``invalidate()`` leaves it in place: a change to
    what is drawn into it calls :meth:`invalidate_paint_cache`.
    """

    PAINT_CACHE_SKIP = _PAINT_CACHE_SKIP

    def __init__(self, *args: Any, **kwargs: Any) -> None:  # type: ignore[override]
        self._paint_cache_surface: Any = None
        self._paint_cache_surface_size: Optional[Tuple[int, int]] = None
        self._paint_cache_snapshot: Any = None
        self._paint_cache_snapshot_size: Optional[Tuple[int, int]] = None
        self._paint_cache_snapshot_outsets: Optional[Tuple[int, int, int, int]] = None
        self._paint_cache_snapshot_scale: Optional[float] = None
        self._paint_cache_snapshot_pixels: Optional[Tuple[int, int]] = None
        super().__init__(*args, **kwargs)

    def replay_paint_cache(self, canvas: Any, x: int, y: int, width: int, height: int) -> bool:
        """Draw the cached visuals for this rect when the cache still matches it.

        Args:
            canvas: The canvas to draw into.
            x: Left edge of the widget's rect.
            y: Top edge of the widget's rect.
            width: Width of the widget's rect.
            height: Height of the widget's rect.

        Returns:
            ``True`` when the cache was drawn. ``False`` when there is no cache
            or it was recorded for another size, outset or device scale; the
            caller then records through :meth:`paint_cache`.
        """
        snapshot = self._paint_cache_snapshot
        if snapshot is None or canvas is None:
            return False
        w = max(0, int(width))
        h = max(0, int(height))
        origin_x, origin_y, extended_w, extended_h, outsets = self._resolve_paint_cache_bounds(x, y, w, h)
        if self._paint_cache_snapshot_size != (extended_w, extended_h) or w == 0 or h == 0:
            return False
        if self._paint_cache_snapshot_outsets != outsets:
            return False
        if self._paint_cache_snapshot_scale != self._resolve_device_scale(canvas):
            return False
        return self._blit_cached_image(
            canvas, snapshot, origin_x, origin_y, extended_w, extended_h, self._paint_cache_snapshot_pixels
        )

    @contextmanager
    def paint_cache(self, canvas: Any, x: int, y: int, width: int, height: int):
        """Yield a canvas that records into an offscreen cache when possible."""

        w = max(0, int(width))
        h = max(0, int(height))
        if w == 0 or h == 0:
            yield canvas
            return

        origin_x, origin_y, extended_w, extended_h, outsets = self._resolve_paint_cache_bounds(x, y, w, h)
        if extended_w == 0 or extended_h == 0:
            yield canvas
            return

        scale = self._resolve_device_scale(canvas)

        if self._try_draw_paint_cache(canvas, origin_x, origin_y, extended_w, extended_h, outsets, scale):
            yield self.PAINT_CACHE_SKIP
            return

        recorder = self._begin_paint_cache(canvas, extended_w, extended_h, scale)
        if recorder is None:
            yield canvas
            return

        translated = self._apply_recording_transform(recorder, origin_x, origin_y, scale)
        try:
            yield recorder
        finally:
            if translated:
                self._restore_recording_transform(recorder)
            self._finalize_paint_cache(canvas, origin_x, origin_y, extended_w, extended_h, outsets, scale)

    def invalidate_paint_cache(self) -> None:
        """Explicitly clear cached visuals and request a repaint if mounted."""

        self._invalidate_paint_cache()
        invalidate = getattr(self, "invalidate", None)
        if callable(invalidate):
            try:
                invalidate()
            except Exception:
                exception_once(
                    _logger,
                    f"paint_cache_invalidate_exc:{type(self).__name__}",
                    "Exception in invalidate() after paint cache invalidation for widget=%s",
                    type(self).__name__,
                )

    def _invalidate_paint_cache(self) -> None:
        self._paint_cache_surface = None
        self._paint_cache_surface_size = None
        self._paint_cache_snapshot = None
        self._paint_cache_snapshot_size = None
        self._paint_cache_snapshot_outsets = None
        self._paint_cache_snapshot_scale = None
        self._paint_cache_snapshot_pixels = None
        try:
            super()._invalidate_paint_cache()  # type: ignore[misc]
        except AttributeError:
            debug_once(
                _logger,
                f"paint_cache_super_invalidate_missing:{type(self).__name__}",
                "Base class has no _invalidate_paint_cache (widget=%s)",
                type(self).__name__,
            )

    def _resolve_device_scale(self, canvas: Any) -> float:
        """Infer the device pixel scale baked into the canvas transform.

        The HiDPI scale (and any enclosing transform-modifier scale) is applied to
        the canvas before painting, so reading it back from the total matrix avoids
        threading a scale argument through every ``paint()`` signature.
        """

        if canvas is None:
            return 1.0
        getter = getattr(canvas, "getTotalMatrix", None)
        if not callable(getter):
            return 1.0
        try:
            matrix = getter()
            sx = abs(float(matrix.getScaleX()))
            sy = abs(float(matrix.getScaleY()))
        except Exception:
            exception_once(
                _logger,
                "paint_cache_device_scale_exc",
                "Failed to read device scale from canvas matrix; assuming 1.0",
            )
            return 1.0
        scale = max(sx, sy)
        if not math.isfinite(scale) or scale <= 0.0:
            return 1.0
        # Guard against pathological matrices blowing up offscreen allocations.
        return min(scale, 8.0)

    def _begin_paint_cache(self, canvas: Any, width: int, height: int, scale: float = 1.0):
        if canvas is None:
            return None
        skia = get_skia(raise_if_missing=False)
        if skia is None:
            return None
        phys_w = max(1, int(math.ceil(width * scale)))
        phys_h = max(1, int(math.ceil(height * scale)))
        target_size = (phys_w, phys_h)
        surface = self._paint_cache_surface
        if surface is None or self._paint_cache_surface_size != target_size:
            try:
                surface = skia.Surface(*target_size)
            except Exception:
                exception_once(
                    _logger,
                    "paint_cache_surface_create_exc",
                    "Failed to create Skia Surface for paint cache: size=%s",
                    target_size,
                )
                self._paint_cache_surface = None
                self._paint_cache_surface_size = None
                return None
            self._paint_cache_surface = surface
            self._paint_cache_surface_size = target_size
        try:
            surface_canvas = surface.getCanvas()
        except Exception:
            exception_once(
                _logger,
                "paint_cache_surface_get_canvas_exc",
                "Failed to get canvas from paint cache surface",
            )
            return None
        self._clear_surface_canvas(surface_canvas, skia)
        return surface_canvas

    def _clear_surface_canvas(self, recorder: Any, skia: Any) -> None:
        if recorder is None:
            return
        try:
            recorder.clear(skia.Color4f(0.0, 0.0, 0.0, 0.0))
            return
        except Exception:
            exception_once(
                _logger,
                "paint_cache_clear_color4f_exc",
                "Failed to clear cache canvas using skia.Color4f",
            )
        try:
            recorder.clear(0)
        except Exception:
            exception_once(
                _logger,
                "paint_cache_clear_int_exc",
                "Failed to clear cache canvas using integer clear",
            )

    def _apply_recording_transform(self, recorder: Any, x: int, y: int, scale: float = 1.0) -> bool:
        if recorder is None:
            return False
        try:
            recorder.save()
            # Scale first so the widget paints in logical coordinates while the
            # offscreen surface captures detail at physical pixel density.
            if scale != 1.0:
                recorder.scale(float(scale), float(scale))
            recorder.translate(-float(x), -float(y))
            return True
        except Exception:
            exception_once(
                _logger,
                "paint_cache_apply_transform_exc",
                "Failed to apply paint cache recording transform",
            )
            return False

    def _restore_recording_transform(self, recorder: Any) -> None:
        try:
            recorder.restore()
        except Exception:
            exception_once(
                _logger,
                "paint_cache_restore_transform_exc",
                "Failed to restore paint cache recording transform",
            )

    def _finalize_paint_cache(
        self,
        canvas: Any,
        origin_x: int,
        origin_y: int,
        width: int,
        height: int,
        outsets: Tuple[int, int, int, int],
        scale: float = 1.0,
    ) -> None:
        surface = self._paint_cache_surface
        if surface is None:
            self._paint_cache_snapshot = None
            self._paint_cache_snapshot_size = None
            self._paint_cache_snapshot_outsets = None
            self._paint_cache_snapshot_scale = None
            return
        try:
            snapshot = surface.makeImageSnapshot()
        except Exception:
            exception_once(
                _logger,
                "paint_cache_make_snapshot_exc",
                "Failed to make image snapshot for paint cache",
            )
            self._paint_cache_snapshot = None
            self._paint_cache_snapshot_size = None
            self._paint_cache_snapshot_outsets = None
            self._paint_cache_snapshot_scale = None
            return
        self._paint_cache_snapshot = snapshot
        self._paint_cache_snapshot_size = (width, height)
        self._paint_cache_snapshot_outsets = outsets
        self._paint_cache_snapshot_scale = scale
        try:
            self._paint_cache_snapshot_pixels = (int(snapshot.width()), int(snapshot.height()))
        except Exception:
            self._paint_cache_snapshot_pixels = None
        self._blit_cached_image(
            canvas, snapshot, origin_x, origin_y, width, height, self._paint_cache_snapshot_pixels
        )

    def _try_draw_paint_cache(
        self,
        canvas: Any,
        origin_x: int,
        origin_y: int,
        width: int,
        height: int,
        outsets: Tuple[int, int, int, int],
        scale: float = 1.0,
    ) -> bool:
        if canvas is None:
            return False
        if self._paint_cache_snapshot is None:
            return False
        if self._paint_cache_snapshot_size != (width, height):
            return False
        if self._paint_cache_snapshot_outsets != outsets:
            return False
        if self._paint_cache_snapshot_scale != scale:
            return False
        return self._blit_cached_image(canvas, self._paint_cache_snapshot, origin_x, origin_y, width, height)

    def _blit_cached_image(
        self,
        canvas: Any,
        image: Any,
        x: int,
        y: int,
        logical_w: Optional[int] = None,
        logical_h: Optional[int] = None,
        pixel_size: Optional[Tuple[int, int]] = None,
    ) -> bool:
        if canvas is None or image is None:
            return False
        if pixel_size is not None:
            img_w, img_h = pixel_size
        else:
            try:
                img_w = int(image.width())
                img_h = int(image.height())
            except Exception:
                img_w = int(logical_w) if logical_w is not None else 0
                img_h = int(logical_h) if logical_h is not None else 0
        dst_w = int(logical_w) if logical_w is not None else img_w
        dst_h = int(logical_h) if logical_h is not None else img_h

        # Fast path: the snapshot is already at logical (1x) resolution, so it can
        # be blitted 1:1. On HiDPI the snapshot is larger than the logical rect and
        # must be down-mapped via drawImageRect (the canvas scale restores density).
        if img_w == dst_w and img_h == dst_h:
            draw = getattr(canvas, "drawImage", None)
            if callable(draw):
                try:
                    draw(image, float(x), float(y))
                    return True
                except Exception:
                    exception_once(
                        _logger,
                        "paint_cache_draw_image_exc",
                        "Failed to draw cached image using drawImage; falling back",
                    )
        skia = get_skia(raise_if_missing=False)
        if skia is None:
            return False
        try:
            rect_src = skia.Rect.MakeXYWH(0, 0, float(img_w), float(img_h))
            rect_dst = skia.Rect.MakeXYWH(float(x), float(y), float(dst_w), float(dst_h))
            canvas.drawImageRect(image, rect_src, rect_dst)
            return True
        except Exception:
            exception_once(
                _logger,
                "paint_cache_draw_image_rect_exc",
                "Failed to draw cached image using drawImageRect",
            )
            return False

    def _resolve_paint_cache_bounds(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
    ) -> Tuple[int, int, int, int, Tuple[int, int, int, int]]:
        outsets = self._coerce_paint_outsets(self._paint_cache_outsets())
        left, top, right, bottom = outsets
        extended_w = max(0, width + left + right)
        extended_h = max(0, height + top + bottom)
        origin_x = x - left
        origin_y = y - top
        return origin_x, origin_y, extended_w, extended_h, outsets

    def _paint_cache_outsets(self) -> Tuple[int, int, int, int]:
        """Return how far what the recording holds reaches past the rect, by default ``paint_outsets()``.

        A widget whose ``paint_outsets()`` also counts drawing kept out of the
        recording, such as its child's, answers the recording's reach here.
        """
        # The mixin sits on a Widget, which defines paint_outsets.
        return cast(Any, self).paint_outsets()

    @staticmethod
    def _coerce_paint_outsets(value: Tuple[int, int, int, int]) -> Tuple[int, int, int, int]:
        try:
            left, top, right, bottom = value
        except Exception:
            exception_once(_logger, "paint_cache_outsets_unpack_exc", "Failed to unpack paint outsets")
            return (0, 0, 0, 0)
        if (
            type(left) is int
            and type(top) is int
            and type(right) is int
            and type(bottom) is int
            and left >= 0
            and top >= 0
            and right >= 0
            and bottom >= 0
        ):
            return (left, top, right, bottom)

        def _coerce(component: object) -> int:
            try:
                coerced = int(cast(Any, component))
            except Exception:
                exception_once(_logger, "paint_cache_outsets_component_exc", "Failed to coerce paint outsets component")
                return 0
            return max(0, coerced)

        return (_coerce(left), _coerce(top), _coerce(right), _coerce(bottom))
