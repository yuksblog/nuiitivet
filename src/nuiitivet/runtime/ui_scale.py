"""The UI scale: device pixels per logical pixel, and where it comes from."""

from __future__ import annotations

import logging
import math
from typing import Optional

from nuiitivet.common.logging_once import warning_once

logger = logging.getLogger(__name__)


def validate_ui_scale(value: Optional[float]) -> Optional[float]:
    """Return ``value`` as a float, or ``None``.

    Raises:
        TypeError: If ``value`` is not a number.
        ValueError: If ``value`` is not positive and finite.
    """
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"ui_scale must be a number or None, got {value!r}.")
    scale = float(value)
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError(f"ui_scale must be a positive number or None, got {value!r}.")
    return scale


def resolve_ui_scale(requested: Optional[float], os_scale: float) -> float:
    """Return the effective UI scale of a window.

    ``requested`` is the scale, and ``None`` is ``os_scale``. A requested
    value that is not a positive number is logged once and skipped.

    Args:
        requested: The scale the app asks for, ``None`` for the OS scale.
        os_scale: The scale the OS chose for the window's display.
    """
    fallback = os_scale if math.isfinite(os_scale) and os_scale > 0 else 1.0
    if requested is None:
        return fallback
    try:
        scale = validate_ui_scale(requested)
    except (TypeError, ValueError):
        warning_once(
            logger, "ui_scale_invalid", "App.ui_scale=%r is not a positive number; the OS scale is used", requested
        )
        return fallback
    return scale if scale is not None else fallback


__all__ = ["resolve_ui_scale", "validate_ui_scale"]
