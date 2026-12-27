"""Overlay obstacles: widgets that content placed with ``avoid_obstacles`` stays off.

A widget is marked with :func:`set_overlay_obstacle`. While mounted, it is
registered with the overlay it resolves to, and :func:`obstacle_rects` reads the
rects of the registered widgets that count at that moment.
"""

from __future__ import annotations

import logging
import weakref
from typing import List, Optional

from nuiitivet._interaction.perception import is_on_screen
from nuiitivet.common.logging_once import exception_once
from nuiitivet.widgeting.shown import is_shown
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgeting.widget_kernel import Rect

logger = logging.getLogger(__name__)


class _ObstacleMark:
    """A widget's obstacle flag and the overlay it is registered with while mounted."""

    __slots__ = ("enabled", "inside_padding", "_widget", "_overlay", "__weakref__")

    def __init__(self, widget: Widget, enabled: bool) -> None:
        self.enabled = enabled
        self.inside_padding = False
        # Weak: the mark is the value of a dictionary keyed by the widget.
        self._widget: weakref.ref[Widget] = weakref.ref(widget)
        self._overlay: Optional[weakref.ref[Widget]] = None

    def register(self) -> None:
        # A mount to another window comes with no unmount before it.
        self.unregister()
        widget = self._widget()
        if widget is None:
            return
        overlay = _resolve_overlay(widget)
        if overlay is None:
            return
        _REGISTRY.setdefault(overlay, weakref.WeakSet()).add(widget)
        self._overlay = weakref.ref(overlay)

    def unregister(self) -> None:
        widget = self._widget()
        overlay = self._overlay() if self._overlay is not None else None
        self._overlay = None
        if widget is None or overlay is None:
            return
        registered = _REGISTRY.get(overlay)
        if registered is not None:
            registered.discard(widget)


_MARKS: "weakref.WeakKeyDictionary[Widget, _ObstacleMark]" = weakref.WeakKeyDictionary()
_REGISTRY: "weakref.WeakKeyDictionary[Widget, weakref.WeakSet[Widget]]" = weakref.WeakKeyDictionary()


def _resolve_overlay(widget: Widget) -> Optional[Widget]:
    # A top-level import cycles: overlay.py imports overlay_position.py, which imports this module.
    from nuiitivet.overlay.overlay import Overlay

    try:
        return Overlay.of(widget)
    except RuntimeError:
        # A tree no window owns has no overlay to keep content off it.
        return None
    except Exception:
        exception_once(logger, "overlay_obstacle_resolve_exc", "Resolving an obstacle's overlay raised")
        return None


def set_overlay_obstacle(widget: Widget, enabled: bool, *, inside_padding: Optional[bool] = None) -> None:
    """Mark ``widget`` as an overlay obstacle, or clear the mark.

    While mounted and marked, the widget's rect is one that content placed with
    ``OverlayPosition.aligned(..., avoid_obstacles=True)`` moves off. The last
    call wins, whether it comes before or after the mount.

    Args:
        widget: The widget to mark.
        enabled: Whether the widget counts as an obstacle.
        inside_padding: Whether the obstacle is the rect inside the widget's
            padding, for a widget whose padding is an empty margin. ``None``
            keeps what an earlier call set; the default is the whole rect.
    """
    mark = _MARKS.get(widget)
    if mark is None:
        mark = _ObstacleMark(widget, enabled)
        _MARKS[widget] = mark
        # Registered even while disabled: a later call only flips the flag.
        widget._add_unmount_hook(mark.unregister)
        widget._add_pre_mount_hook(mark.register)
    mark.enabled = enabled
    if inside_padding is not None:
        mark.inside_padding = inside_padding


def is_overlay_obstacle(widget: Widget) -> bool:
    """Return whether ``widget`` is marked as an overlay obstacle."""
    mark = _MARKS.get(widget)
    return mark is not None and mark.enabled


def obstacle_rects(content: Widget) -> List[Rect]:
    """Return the global rects of the obstacles the overlay holding ``content`` keeps it off.

    An obstacle counts while it is marked, laid out with an area, and on
    screen: not on a hidden ``Deck`` page, under a covered route or under
    ``visible(False)``. One inside the overlay's own entries does not count. An
    obstacle under a modal entry still counts.

    Args:
        content: A widget inside an overlay entry.
    """
    overlay = _enclosing_registered_overlay(content)
    if overlay is None:
        return []
    rects: List[Rect] = []
    for widget in list(_REGISTRY.get(overlay, ())):
        mark = _MARKS.get(widget)
        if mark is None or not mark.enabled or _is_inside(widget, overlay):
            continue
        rect = widget.global_layout_rect
        if rect is not None and mark.inside_padding:
            rect = widget.content_rect(*rect)
        if rect is None or rect[2] <= 0 or rect[3] <= 0:
            continue
        # The mark may be on a modifier's wrapper, on screen though the widget in it is hidden.
        if not is_on_screen(_tree_root(widget), widget) or not is_shown(widget):
            continue
        rects.append(rect)
    return rects


def _enclosing_registered_overlay(content: Widget) -> Optional[Widget]:
    current = content.parent
    while current is not None:
        if isinstance(current, Widget) and current in _REGISTRY:
            return current
        current = current.parent
    return None


def _is_inside(widget: Widget, ancestor: Widget) -> bool:
    current = widget.parent
    while current is not None:
        if current is ancestor:
            return True
        current = current.parent
    return False


def _tree_root(widget: Widget) -> Widget:
    root: Widget = widget
    current = widget.parent
    while current is not None:
        if isinstance(current, Widget):
            root = current
        current = current.parent
    return root


__all__ = ["is_overlay_obstacle", "obstacle_rects", "set_overlay_obstacle"]
