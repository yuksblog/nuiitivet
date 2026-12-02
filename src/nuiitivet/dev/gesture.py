"""Mechanics shared by the dev input layers.

Comment mode, layout edit mode and the source jump sit on the same real
input handlers and ask the same questions: is the runner's ``Ctrl+Shift``
prefix down, did a press travel far enough to be a drag, which widget is
under the pointer, which widget is a step up, down or along from it, and
which windows entering or leaving a mode reaches.
The answers live here so the three agree.
"""

from __future__ import annotations

import logging
import weakref
from typing import Any, Callable, Optional

from nuiitivet._interaction.perception import _visible_children as visible_children
from nuiitivet._interaction.perception import ancestors, pick_at
from nuiitivet.input.codes import MOD_CTRL, MOD_META, MOD_SHIFT, resolve_modifiers

logger = logging.getLogger(__name__)

#: Pointer travel, in logical pixels, below which a press/release pair is a
#: click rather than a drag.
DRAG_THRESHOLD = 4.0


def travelled(press: tuple[float, float], x: float, y: float) -> bool:
    """Whether the pointer moved from ``press`` by more than :data:`DRAG_THRESHOLD`."""
    return abs(float(x) - press[0]) > DRAG_THRESHOLD or abs(float(y) - press[1]) > DRAG_THRESHOLD


def accel_held(modifier_keys: int) -> bool:
    """Whether the platform accelerator is down: Ctrl, or Cmd on macOS."""
    return bool(resolve_modifiers(int(modifier_keys)) & (MOD_CTRL | MOD_META))


def chord_held(modifier_keys: int) -> bool:
    """Whether the dev runner's prefix, ``Ctrl+Shift`` (``Cmd+Shift``), is down."""
    physical = resolve_modifiers(int(modifier_keys))
    return bool(physical & (MOD_CTRL | MOD_META)) and bool(physical & MOD_SHIFT)


def pick(app: Any, x: float, y: float) -> Optional[Any]:
    """The widget a human pointing at ``(x, y)`` in ``app``'s window means, or ``None``."""
    root = getattr(app, "root", None)
    if root is None:
        return None
    try:
        return pick_at(root, float(x), float(y))
    except Exception:
        logger.debug("dev input: pick_at failed", exc_info=True)
        return None


def parent_of(node: Any) -> Optional[Any]:
    """``node``'s parent, or ``None`` at the root."""
    chain = ancestors(node)
    return chain[0] if chain else None


def sibling_of(current: Any, step: int) -> Optional[Any]:
    """The sibling ``step`` places along from ``current``, or ``None`` past either end.

    Siblings are the parent's children a pick may descend into, in their
    traversal order, so a hidden page of a ``Deck`` is skipped as a click
    would skip it.
    """
    parent = parent_of(current) if current is not None else None
    if parent is None:
        return None
    kids = visible_children(parent)
    for index, kid in enumerate(kids):
        if kid is current:
            target = index + step
            return kids[target] if 0 <= target < len(kids) else None
    return None


def child_toward(current: Any, anchor: Any) -> Optional[Any]:
    """The child of ``current`` on the path down to ``anchor``, or ``None``.

    Only that child can be meant: a node has many children, and one lies on
    the path back to where the walk started.
    """
    if current is None or anchor is None or anchor is current:
        return None
    previous = anchor
    for node in ancestors(anchor):
        if node is current:
            return previous
        previous = node
    return None


def invalidate(app: Any) -> None:
    """Ask for a frame, so an overlay reflects the change that just happened.

    The tree is left clean: a mode changes what is drawn over it, never the
    tree, so the renderer redraws the glass over the tree it last painted.
    """
    try:
        app.invalidate(content=False)
    except Exception:
        logger.debug("dev input: invalidate failed", exc_info=True)


def window_of(app: Any) -> tuple[float, float]:
    """The window's size, ``(0, 0)`` when the app does not say."""
    return (float(getattr(app, "width", 0) or 0), float(getattr(app, "height", 0) or 0))


def app_windows(app: Any) -> tuple[Any, ...]:
    """``app``, then every other open window of the app it belongs to; ``(app,)`` when it belongs to none."""
    try:
        windows = tuple(app.app.windows)
    except (AttributeError, RuntimeError):
        return (app,)
    return (app, *(window for window in windows if window is not app))


def weak(obj: Any) -> Optional[Callable[[], Any]]:
    """A weak reference to ``obj``, or ``None`` for ``None`` and the unreferenceable."""
    if obj is None:
        return None
    try:
        return weakref.ref(obj)
    except TypeError:
        return None


__all__ = [
    "DRAG_THRESHOLD",
    "accel_held",
    "app_windows",
    "child_toward",
    "chord_held",
    "invalidate",
    "parent_of",
    "pick",
    "travelled",
    "weak",
    "window_of",
]
