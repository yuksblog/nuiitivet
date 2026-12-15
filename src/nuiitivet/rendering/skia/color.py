"""Color resolution and paint utilities for the Skia backend."""

from __future__ import annotations

import logging
import sys
from typing import Any, Optional, Tuple

from nuiitivet.colors.utils import hex_to_rgba
from nuiitivet.common.logging_once import exception_once

from .skia_module import get_skia


_logger = logging.getLogger(__name__)


def skcolor(hexstr: str, alpha: float = 1.0):
    """Return a skia color when possible, otherwise an (r,g,b,a) tuple."""
    rgba = hex_to_rgba(hexstr, alpha)
    skia = get_skia(raise_if_missing=False)
    if skia is None:
        return rgba
    try:
        return skia.ColorSetARGB(rgba[3], rgba[0], rgba[1], rgba[2])
    except Exception:
        exception_once(
            _logger,
            "skia_color_set_argb_exc",
            "skia.ColorSetARGB failed; falling back to RGBA tuple",
        )
        return rgba


def rgba_to_skia_color(rgba: Tuple[int, int, int, int]):
    """Convert an (r,g,b,a) tuple to a skia color object or return the tuple if skia missing."""
    skia = get_skia(raise_if_missing=False)
    if skia is None:
        return rgba
    try:
        r, g, b, a = rgba
        return skia.ColorSetARGB(int(a), int(r), int(g), int(b))
    except Exception:
        exception_once(
            _logger,
            "rgba_to_skia_color_exc",
            "Failed to convert RGBA tuple to skia color; falling back to tuple",
        )
        return rgba


def make_paint(
    color=None,
    style: str = "fill",
    stroke_width: float = 1.0,
    aa: bool = True,
    stroke_cap: str | None = None,
):
    """Create and return a configured skia.Paint (or None if unavailable)."""
    skia = get_skia(raise_if_missing=False)
    if skia is None:
        return None

    try:
        paint = skia.Paint()
        paint.setAntiAlias(bool(aa))

        style_const = getattr(skia.Paint, "kStroke_Style" if style == "stroke" else "kFill_Style", None)
        if style_const is not None:
            try:
                paint.setStyle(style_const)
            except Exception:
                exception_once(
                    _logger,
                    "skia_paint_set_style_exc",
                    "skia.Paint.setStyle failed",
                )

        try:
            paint.setStrokeWidth(float(stroke_width))
        except Exception:
            exception_once(
                _logger,
                "skia_paint_set_stroke_width_exc",
                "skia.Paint.setStrokeWidth failed",
            )

        if style == "stroke" and stroke_cap:
            cap_name = str(stroke_cap).strip().lower()
            cap_attr = {
                "butt": "kButt_Cap",
                "round": "kRound_Cap",
                "square": "kSquare_Cap",
            }.get(cap_name)
            if cap_attr is not None:
                cap_const = getattr(skia.Paint, cap_attr, None)
                if cap_const is None:
                    cap_enum = getattr(skia.Paint, "Cap", None)
                    if cap_enum is not None:
                        cap_const = getattr(cap_enum, cap_attr, None)
                if cap_const is not None:
                    try:
                        paint.setStrokeCap(cap_const)
                    except Exception:
                        exception_once(
                            _logger,
                            "skia_paint_set_stroke_cap_exc",
                            "skia.Paint.setStrokeCap failed",
                        )

        if color is not None:
            try:
                # Accept primitive RGBA tuples directly.
                if isinstance(color, (list, tuple)) and len(color) == 4:
                    paint.setColor(rgba_to_skia_color(tuple(color)))
                # Accept integer color values (ARGB/ABGR ints) directly.
                elif isinstance(color, int):
                    paint.setColor(int(color))
                # Accept hex string for convenience.
                elif isinstance(color, str):
                    paint.setColor(skcolor(color))
                else:
                    # Unsupported high-level color types (ColorRole etc.)
                    # should be resolved at the theme layer. Ignore to avoid
                    # creating import cycles and to keep this backend strictly
                    # accepting primitive colors.
                    pass
            except Exception:
                exception_once(
                    _logger,
                    "skia_paint_set_color_exc",
                    "Failed to set paint color; ignoring",
                )

        return paint
    except Exception:
        exception_once(
            _logger,
            "skia_make_paint_exc",
            "Failed to create/configure skia.Paint",
        )
        return None


# Alpha has 256 steps, so an animated colour adds a bounded number of entries.
_SHARED_PAINT_LIMIT = 4096
_shared_paints: dict[tuple, Any] = {}


def shared_paint(
    color: int,
    style: str = "fill",
    stroke_width: float = 1.0,
    aa: bool = True,
    stroke_cap: Optional[str] = None,
):
    """Return a ``skia.Paint`` shared by every caller that asks for the same settings.

    The paint must not be changed after it is returned: the next caller with
    the same arguments receives the same object. Use :func:`make_paint` for a
    paint that is configured further.

    Args:
        color: A skia colour, as :func:`rgba_to_skia_color` or :func:`skcolor`
            returns it.
        style: ``"fill"`` or ``"stroke"``.
        stroke_width: Stroke width in pixels.
        aa: Whether the paint is anti-aliased.
        stroke_cap: ``"butt"``, ``"round"`` or ``"square"`` for a stroke.

    Returns:
        The paint, or ``None`` when skia is unavailable.
    """
    # The module is part of the key so that a test double never serves a real canvas.
    key = (sys.modules.get("skia"), color, style, stroke_width, aa, stroke_cap)
    try:
        paint = _shared_paints.get(key)
    except TypeError:
        return make_paint(color=color, style=style, stroke_width=stroke_width, aa=aa, stroke_cap=stroke_cap)
    if paint is None:
        paint = make_paint(color=color, style=style, stroke_width=stroke_width, aa=aa, stroke_cap=stroke_cap)
        if paint is not None:
            if len(_shared_paints) >= _SHARED_PAINT_LIMIT:
                _shared_paints.clear()
            _shared_paints[key] = paint
    return paint


def make_opacity_paint(opacity: float):
    """Create a paint that applies uniform opacity to a saveLayer.

    This is used by widgets to apply a disabled-opacity layer without
    importing skia directly.
    """

    skia = get_skia(raise_if_missing=False)
    if skia is None:
        return None

    try:
        paint = skia.Paint()
        # Prefer Color4f if available.
        color4f = getattr(skia, "Color4f", None)
        if callable(color4f):
            paint.setColor(color4f(1.0, 1.0, 1.0, float(opacity)))
        else:
            # Fallback: keep white and set alpha when possible.
            try:
                set_alphaf = getattr(paint, "setAlphaf", None)
                if callable(set_alphaf):
                    set_alphaf(float(opacity))
            except Exception:
                exception_once(
                    _logger,
                    "skia_paint_set_alphaf_exc",
                    "skia.Paint.setAlphaf failed",
                )
        return paint
    except Exception:
        exception_once(
            _logger,
            "skia_make_opacity_paint_exc",
            "Failed to create opacity paint",
        )
        return None


def save_opacity_layer(
    canvas: Any, opacity: float, bounds: Optional[Tuple[float, float, float, float]]
) -> bool:
    """Save a layer that composites what is drawn until the matching ``restore`` at ``opacity``.

    Args:
        canvas: The canvas to save the layer on.
        opacity: The layer's opacity, 0 to 1.
        bounds: ``(left, top, right, bottom)`` in the canvas's current
            coordinates; drawing outside it is cut, so a fade passes
            ``subtree_paint_bounds`` of what it fades. ``None`` covers the
            clip.

    Returns:
        Whether a layer was saved; the caller restores only then.
    """
    paint = make_opacity_paint(opacity)
    if paint is None:
        return False
    rect = None
    if bounds is not None:
        skia = get_skia(raise_if_missing=False)
        if skia is not None:
            rect = skia.Rect.MakeLTRB(*bounds)
    canvas.saveLayer(rect, paint)
    return True


def make_tint_paint(rgba: Tuple[int, int, int, int]):
    """Create a saveLayer paint that recolours what the layer holds to one colour.

    Each pixel takes *rgba*, with its alpha scaled by the pixel's own, so a
    glyph keeps its anti-aliased edge.

    Args:
        rgba: The colour as an ``(r, g, b, a)`` tuple.

    Returns:
        The paint, or ``None`` when skia is unavailable.
    """
    skia = get_skia(raise_if_missing=False)
    if skia is None:
        return None
    try:
        paint = skia.Paint()
        paint.setColorFilter(skia.ColorFilters.Blend(rgba_to_skia_color(rgba), skia.BlendMode.kSrcIn))
        return paint
    except Exception:
        exception_once(_logger, "skia_make_tint_paint_exc", "Failed to create tint paint")
        return None


__all__ = [
    "skcolor",
    "make_paint",
    "shared_paint",
    "rgba_to_skia_color",
    "make_opacity_paint",
    "save_opacity_layer",
    "make_tint_paint",
]
