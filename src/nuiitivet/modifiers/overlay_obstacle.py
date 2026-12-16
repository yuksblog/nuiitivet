"""overlay_obstacle() modifier - mark a widget that overlay content stays off."""

from __future__ import annotations

from dataclasses import dataclass

from nuiitivet.overlay.obstacles import set_overlay_obstacle
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.widget import Widget


@dataclass(slots=True)
class OverlayObstacleModifier(ModifierElement):
    """Set whether a widget is an overlay obstacle."""

    enabled: bool = True

    def apply(self, widget: Widget) -> Widget:
        set_overlay_obstacle(widget, self.enabled)
        return widget


def overlay_obstacle(enabled: bool = True) -> OverlayObstacleModifier:
    """Keep overlay content such as a snackbar off the widget, or stop doing so.

    The widget is changed in place; nothing wraps it. The setting wins over
    the widget's own: FABs and floating and docked toolbars are obstacles
    unless this turns them off. Only content placed to avoid obstacles moves,
    and only while the widget is on screen and the two would overlap.

    Args:
        enabled: Whether the widget is an obstacle.

    Returns:
        An :class:`OverlayObstacleModifier` to attach via ``.modifier(...)``.
    """
    return OverlayObstacleModifier(enabled=enabled)
