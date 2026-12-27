"""Scope predicates for keyboard-shortcut dispatch.

A shortcut's ``FOREGROUND`` scope asks whether the user can act on the widget,
and this module answers it.
"""

from __future__ import annotations

import logging
from typing import Optional

from nuiitivet.common.logging_once import exception_once
from nuiitivet.overlay import Overlay
from nuiitivet.overlay.overlay import _LayerStack
from nuiitivet.widgets.interaction import FocusTraversalBlocker

from ..widgeting.shown import is_shown
from ..widgeting.widget import Widget

logger = logging.getLogger(__name__)


def is_self_or_descendant(widget: Optional[Widget], ancestor: Widget) -> bool:
    """Return True if ``widget`` is ``ancestor`` or sits below it in the tree."""
    current: Optional[Widget] = widget
    while current is not None:
        if current is ancestor:
            return True
        current = getattr(current, "_parent", None)
    return False


def is_foreground(widget: Widget) -> bool:
    """Return True if ``widget`` is on the topmost interactable layer.

    Being in the tree is not enough. A widget is *not* in the foreground when it
    is hidden by ``visible(False)``, when it sits inside something that is
    currently closed or disabled, when a container keeps it mounted while showing
    other content (a ``Deck`` on another page, a covered navigation route), or
    when an overlay entry that traps the keyboard is open above it. Each of those
    means the user cannot act on the widget, so its shortcuts must not fire.

    It asks every question the Tab sequence asks, so a widget Tab cannot reach
    is never in the foreground. Whether the pointer reaches the widget does not
    count.

    A modifier's wrapper is hidden with the widget the modifier was applied to.
    What only keeps Tab out of that widget, such as being disabled or a
    ``block_focus_traversal()`` applied before the modifier, leaves the wrapper
    in the foreground.
    """
    try:
        if _is_occluded_by_overlay(widget):
            return False
        return is_shown(widget) and _tab_reaches(widget)
    except Exception:
        exception_once(logger, "shortcut_is_foreground_exc", "Foreground check raised")
        return False


def _is_occluded_by_overlay(widget: Widget) -> bool:
    try:
        overlay = Overlay.of(widget, root=True)
    except RuntimeError:
        # No App-installed overlay (e.g. a bare widget tree in a test).
        return False

    reachable = overlay.keyboard_reachable_content_widgets()
    if reachable is None:
        return False
    return not any(is_self_or_descendant(widget, content) for content in reachable)


def _tab_reaches(widget: Widget) -> bool:
    """Walk to the root, rejecting ``widget`` when it or an ancestor keeps Tab out of it."""
    current: Optional[Widget] = widget
    while current is not None:
        # A blocker is closed, disabled, or otherwise inert — the same test that
        # drops it and its subtree out of the Tab sequence.
        if isinstance(current, FocusTraversalBlocker) and current.blocks_focus_traversal:
            return False
        parent: Optional[Widget] = getattr(current, "_parent", None)
        if parent is not None and (_covers(parent, widget) or _keeps_offstage(parent, widget)):
            return False
        current = parent
    return True


def _keeps_offstage(parent: Widget, widget: Widget) -> bool:
    """Return True if ``parent`` keeps ``widget`` mounted but off its shown content.

    ``focus_traversal_children()`` is where a container declares which of its
    children it is currently showing — a ``Deck`` narrows to the selected page,
    a ``Navigator`` to the top route. Reusing it here is what keeps a
    ``FOREGROUND`` shortcut and a Tab stop from disagreeing about the same
    widget.

    The test is descendant-of-a-shown-child rather than identity, because the
    narrowed list is post-expansion: a ``Deck`` over a ``ForEach`` names the
    fragment it shows, not the ``ForEach`` that owns it.
    """
    try:
        mounted = parent.children_snapshot()
    except Exception:
        exception_once(logger, "shortcut_children_snapshot_exc", "children_snapshot raised")
        return False
    try:
        shown = parent.focus_traversal_children()
    except Exception:
        # Tab descends into no child of a container whose narrowing raised.
        exception_once(logger, "shortcut_traversal_children_exc", "focus_traversal_children raised")
        shown = []

    if len(shown) == len(mounted) and all(a is b for a, b in zip(shown, mounted)):
        return False  # Shows everything it owns; it hides nothing.
    if not any(is_self_or_descendant(widget, child) for child in mounted):
        return False  # ``widget`` reaches ``parent`` some other way (a built child).
    return not any(is_self_or_descendant(widget, child) for child in shown)


def _covers(parent: Widget, widget: Widget) -> bool:
    """Return True if ``parent`` is the overlay and an entry above ``widget`` hides it.

    The overlay paints every entry. Only an entry that traps the keyboard
    covers the entries below it. A ``Navigator`` needs no case here: it names
    only its top route in ``focus_traversal_children()``, so
    :func:`_keeps_offstage` already hides every route below.
    """
    if isinstance(parent, _LayerStack):
        return parent.is_blocked_above(widget)
    return False
