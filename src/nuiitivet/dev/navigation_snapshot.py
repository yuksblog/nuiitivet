"""Snapshot & restore the declarative navigation stack across a reload.

A reload rebuilds the whole widget tree from the factory, so the freshly built
``Navigator`` starts at its initial route and every pushed route is lost. This is
the navigation analogue of the ``State`` restore in :mod:`.snapshot`:
capture the *descriptors* of routes the author pushed declaratively (intents /
route-table keys) before the swap, then replay them onto the rebuilt navigator.

Only the main window's navigator is handled. A screen pushed as a widget instance is
opaque — it cannot be rebuilt against the new code — and stops the replay,
leaving the rest collapsed. Overlay entries are handled by :mod:`.overlay_snapshot`.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from nuiitivet.navigation.navigator import _PushDescriptor
    from nuiitivet.runtime.window import Window

logger = logging.getLogger(__name__)


def snapshot_navigation(app: "Window") -> list["_PushDescriptor | None"]:
    """Capture the window navigator's pushed-route descriptors, or ``[]`` if none.

    Args:
        app: The main window being reloaded. Read *before* the rebuild, so this
            is still the navigator that is on screen.

    Returns:
        The descriptors to hand to :func:`restore_navigation`. Safe to call in
        any reload state: a window with no navigator yet yields an empty snapshot
        rather than raising, so a reload is never aborted by it.
    """
    navigator = app._navigator
    if navigator is None:
        return []
    try:
        return navigator.snapshot_stack()
    except Exception:
        logger.debug("navigation snapshot failed", exc_info=True)
        return []


def restore_navigation(app: "Window", descriptors: Sequence["_PushDescriptor | None"]) -> int:
    """Replay pushed-route descriptors onto the freshly committed navigator.

    Args:
        app: The main window being reloaded. Must be called *after* the rebuilt
            content root has been committed, so this is the new navigator.
        descriptors: The list from :func:`snapshot_navigation`, captured before
            the reload rebuilt the tree.

    Returns:
        The number of routes restored. Zero when there is nothing to restore or
        the window has no navigator.
    """
    if not descriptors:
        return 0

    navigator = app._navigator
    if navigator is None:
        return 0
    try:
        return navigator.restore_stack(descriptors)
    except Exception:
        logger.debug("navigation restore failed", exc_info=True)
        return 0
