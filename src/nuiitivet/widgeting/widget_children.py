"""Child management helpers for widgets."""

from __future__ import annotations

import logging
from typing import List, Optional, Tuple

from nuiitivet.common.logging_once import exception_once

from .children_store import ChildrenStore


logger = logging.getLogger(__name__)


class ChildContainerMixin:
    """Provides ChildrenStore-backed ownership helpers."""

    def __init__(self, *args, **kwargs) -> None:  # type: ignore[override]
        max_children = kwargs.pop("max_children", None)
        overflow_policy = kwargs.pop("overflow_policy", "none")
        super().__init__(*args, **kwargs)
        policy = self._normalize_children_policy(max_children, overflow_policy)
        store = getattr(self, "_children_store", None)
        if not isinstance(store, ChildrenStore):
            self._children_store = ChildrenStore(
                self,
                max_children=policy[0],
                overflow_policy=policy[1],
            )
        else:
            try:
                store._configure(max_children=policy[0], overflow_policy=policy[1])
            except Exception:
                exception_once(logger, "children_store_configure_exc", "ChildrenStore._configure failed")
                self._children_store = ChildrenStore(
                    self,
                    max_children=policy[0],
                    overflow_policy=policy[1],
                )

    # --- Read helpers ------------------------------------------------------
    @property
    def children(self) -> Tuple:
        try:
            return self._children_store.view()
        except Exception:
            exception_once(logger, "children_store_view_exc", "ChildrenStore.view failed")
            return tuple()

    def children_snapshot(self) -> List:
        try:
            return self._children_store.snapshot()
        except Exception:
            exception_once(logger, "children_store_snapshot_exc", "ChildrenStore.snapshot failed")
            return []

    def focus_traversal_children(self) -> List:
        """Return the children keyboard traversal is allowed to descend into.

        Every child, by default. Override it in a container that keeps content
        mounted while it is off screen — a ``Deck`` showing one page, a
        ``Navigator`` whose top route covers the rest — and return only what the
        user can currently act on. ``paint`` and ``hit_test`` already narrow the
        same way; this asks the same question on the keyboard's behalf, so Tab
        stops where the eye does.

        This is the "one of N children" counterpart to
        :class:`~nuiitivet.widgets.interaction.FocusTraversalBlocker`, which
        hides a whole subtree at once.
        """
        return self.children_snapshot()

    def _shown_children(self) -> Optional[List]:
        """The children this widget shows now, or ``None`` when it hides none.

        A container that hides a child and keeps it mounted, as ``Deck`` does,
        overrides this, and calls ``shown_children_changed()`` when the answer
        changes. A child still on screen in a transition is shown. Reading it
        mounts nothing.
        """
        return None

    def _stops_input(self) -> bool:
        """Whether the pointer and Tab reach nothing inside this widget now, because it is hidden.

        ``visible()`` answers True as its condition turns ``False``, before an
        exit transition starts, and calls ``shown_children_changed()`` at each
        change. A modifier applied later asks through ``takes_input()``: it
        takes no input either. A container whose own area still takes input
        overrides ``focus_traversal_children()`` instead.
        """
        return False

    def clear_children(self) -> None:
        """Remove every child and clear its parent link. A child that has an app unmounts."""
        try:
            self._children_store.clear()
            return
        except Exception:
            exception_once(logger, "children_store_clear_exc", "ChildrenStore.clear failed")
        try:
            self._children_store._items = __import__("collections").deque()
        except Exception:
            exception_once(logger, "children_store_clear_fallback_exc", "Failed to reset ChildrenStore internal deque")

    # --- Mutation helpers --------------------------------------------------
    def add_child(self, widget) -> None:
        """Append ``widget`` to the children, with this widget as its parent.

        The child mounts at once when this widget has an app.

        Args:
            widget: The child to add.

        Raises:
            RuntimeError: If the children are at ``max_children`` and the
                overflow policy is ``"error"``. The child is left unlinked.
        """
        self._children_store.add(widget)

    def remove_child(self, widget_or_index) -> None:
        """Remove a child and clear its parent link. A child that has an app unmounts.

        Args:
            widget_or_index: The child, or its position among the children.
        """
        try:
            self._children_store.remove(widget_or_index)
            return
        except Exception:
            exception_once(logger, "children_store_remove_exc", "ChildrenStore.remove failed")
        try:
            items = list(self._children_store._items)
            items.remove(widget_or_index)
            self._children_store._items = __import__("collections").deque(items)
        except Exception:
            exception_once(logger, "children_store_remove_fallback_exc", "Fallback remove_child failed")
            return

    # --- Policy helpers ---------------------------------------------------
    @staticmethod
    def _normalize_children_policy(
        max_children: Optional[int],
        overflow_policy: Optional[str],
    ) -> Tuple[Optional[int], str]:
        normalized_max: Optional[int]
        if max_children is None:
            normalized_max = None
        else:
            try:
                normalized = int(max_children)
                normalized_max = max(1, normalized)
            except Exception:
                exception_once(
                    logger,
                    "children_policy_max_children_int_exc",
                    "Failed to normalize max_children (type=%s)",
                    type(max_children).__name__,
                )
                normalized_max = None
        normalized_policy = str(overflow_policy or "none")
        return (normalized_max, normalized_policy)
