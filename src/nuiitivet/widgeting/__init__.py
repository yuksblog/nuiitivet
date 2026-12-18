"""Widget kernel package.

This package contains the backend-agnostic widget foundation (build/layout/paint/lifecycle/input).
"""

from .widget import PointerEvent, Widget, layout_depends_on, paint_depends_on

__all__ = [
    "Widget",
    "PointerEvent",
    "layout_depends_on",
    "paint_depends_on",
]
