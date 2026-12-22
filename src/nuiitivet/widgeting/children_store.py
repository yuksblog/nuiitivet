from collections import deque
import logging
from typing import Any, Deque, Iterable, List, Optional, Sequence, Tuple, Union

from nuiitivet.common.back_reference import back_reference
from nuiitivet.common.logging_once import debug_once, exception_once
from nuiitivet.common.call import safe_call  # centralized error-handling helper


_logger = logging.getLogger(__name__)


def _detach_parent(child, owner, *, context: str) -> None:
    """Clear ``child._parent``, but only while it still points at ``owner``.

    A child can be handed to a new parent before the old one gets around to
    dropping it -- a ComposableWidget that re-parents its child into a scoped
    fragment and then clears its own child list does exactly that. Clearing
    unconditionally would steal the newer link and leave a live widget with no
    way to reach its ancestors, so ``X.of(context)`` would fail on a widget that
    is genuinely attached.

    Args:
        child: The child being evicted, removed, or cleared.
        owner: The store's owner, i.e. the parent this store is allowed to drop.
        context: Short label naming the call site, used in the error key.
    """
    try:
        if getattr(child, "_parent", None) is owner:
            child._parent = None
    except Exception:
        exception_once(
            _logger,
            f"children_store_{context}_clear_parent_exc:{type(owner).__name__}",
            "Failed to clear _parent on child (context=%s owner=%s)",
            context,
            type(owner).__name__,
        )


def tell_if_moved(child, owner) -> None:
    """Say that what is shown may change when ``child``, mounted already, is about to get ``owner`` as its parent.

    No mount says so: a widget mounted to the same app does not mount again.
    """
    if getattr(child, "_mounted", False) and getattr(child, "_parent", None) is not owner:
        from .shown import shown_children_changed  # shown imports the widget, which imports this module

        shown_children_changed()


class ChildrenStore:
    """Ownership container for Widget children.

    Responsibilities:
    - Store children in a deque for efficient head/tail ops.
    - Manage parent pointers and mount/unmount lifecycle relative to owner.
    - Provide snapshot() (list) and view() (immutable sequence) helpers.
    - Optional capacity with eviction policies.
    """

    def __init__(
        self,
        owner,
        max_children: Optional[int] = None,
        overflow_policy: str = "none",
    ) -> None:
        self._owner_ref = back_reference(owner)
        self._items: Deque = deque()
        self.max_children: Optional[int] = None
        self.overflow_policy: str = "none"
        self._configure(max_children=max_children, overflow_policy=overflow_policy)
        self._dirty_snapshot = True
        self._snapshot_cache: Optional[Tuple[Any, ...]] = None

    @property
    def owner(self) -> Any:
        """The widget whose children these are, while it lives."""
        return self._owner_ref()

    # NOTE: use module-level safe_call imported above to keep lifecycle calls
    # concise and consistent. Avoid assigning to instance attributes at module
    # scope (that caused a scoping bug previously).

    # --- basic inspection ---------------------------------
    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self):
        return iter(self._items)

    def __getitem__(self, idx: int):
        return list(self._items)[idx]

    def snapshot(self) -> List:
        """Return a list copy of the children, safe to mutate."""
        return list(self.view())

    def view(self) -> Tuple[Any, ...]:
        """Return the children as a tuple, the same object until the next mutation."""
        if self._dirty_snapshot or self._snapshot_cache is None:
            self._snapshot_cache = tuple(self._items)
            self._dirty_snapshot = False
        return self._snapshot_cache

    def _configure(self, *, max_children: Optional[int] = None, overflow_policy: Optional[str] = None) -> None:
        if max_children is not None:
            self.max_children = None if max_children is None else max(1, int(max_children))
        if overflow_policy is not None:
            self.overflow_policy = str(overflow_policy)

    # --- mutation -----------------------------------------
    def _mark_dirty(self) -> None:
        self._dirty_snapshot = True
        mark_layout = getattr(self.owner, "mark_needs_layout", None)
        if callable(mark_layout):
            try:
                mark_layout()
            except Exception:
                exception_once(
                    _logger,
                    f"children_store_mark_needs_layout_exc:{type(self.owner).__name__}",
                    "Exception in owner.mark_needs_layout() for owner=%s",
                    type(self.owner).__name__,
                )

    def add(self, w) -> None:
        """Append a child, enforcing capacity and lifecycle semantics."""
        owner = self.owner

        # Enforce capacity
        if self.max_children is not None and len(self._items) >= self.max_children:
            if self.overflow_policy == "evict_oldest":
                try:
                    old = self._items.popleft()
                    # unmount old child if mounted
                    try:
                        if getattr(old, "_app", None) is not None:
                            safe_call(
                                getattr(old, "unmount"),
                                default=None,
                                exc_msg="children_store: unmount failed for evicted child",
                            )
                    except Exception:
                        # keep best-effort semantics
                        exception_once(
                            _logger,
                            f"children_store_evict_unmount_exc:{type(owner).__name__}",
                            "Exception while unmounting evicted child (owner=%s)",
                            type(owner).__name__,
                        )
                    _detach_parent(old, owner, context="evict")
                except Exception:
                    # fallback: convert to list replacement
                    try:
                        items = list(self._items)
                        old = items.pop(0)
                        try:
                            if getattr(old, "_app", None) is not None:
                                safe_call(
                                    getattr(old, "unmount"),
                                    default=None,
                                    exc_msg="children_store: unmount failed for evicted child (fallback)",
                                )
                        except Exception:
                            exception_once(
                                _logger,
                                f"children_store_evict_unmount_fallback_exc:{type(owner).__name__}",
                                "Exception while unmounting evicted child in fallback path (owner=%s)",
                                type(owner).__name__,
                            )
                        _detach_parent(old, owner, context="evict_fallback")
                        self._items = deque(items)
                    except Exception:
                        # last-resort: clear
                        self._items = deque()
            elif self.overflow_policy == "replace_last":
                try:
                    old = self._items.pop()
                    try:
                        if getattr(old, "_app", None) is not None:
                            safe_call(
                                getattr(old, "unmount"),
                                default=None,
                                exc_msg="children_store: unmount failed for evicted child (replace_last)",
                            )
                    except Exception:
                        exception_once(
                            _logger,
                            f"children_store_replace_last_unmount_exc:{type(owner).__name__}",
                            "Exception while unmounting replaced child (owner=%s)",
                            type(owner).__name__,
                        )
                    _detach_parent(old, owner, context="replace_last")
                except Exception:
                    try:
                        self._items.clear()
                    except Exception:
                        self._items = deque()
            elif self.overflow_policy == "error":
                raise RuntimeError("capacity exceeded")
            else:
                # 'none' means unbounded
                pass

        # append new child
        try:
            self._items.append(w)
        except Exception:
            # fall back to reassigning deque
            try:
                self._items = deque(list(self._items) + [w])
            except Exception:
                self._items = deque([w])
        # Ahead of the mount: the child, as it mounts, is among its parent's children.
        self._dirty_snapshot = True
        self._link_and_mount(w)
        self._mark_dirty()

    def _link_and_mount(self, w) -> None:
        """Point ``w`` at the owner, and mount it when the owner has an app."""
        owner = self.owner
        tell_if_moved(w, owner)
        try:
            w._parent = owner
        except Exception:
            exception_once(
                _logger,
                f"children_store_set_parent_exc:{type(owner).__name__}",
                "Failed to set _parent on child (owner=%s child=%s)",
                type(owner).__name__,
                type(w).__name__,
            )
        try:
            if getattr(owner, "_app", None) is not None:
                # mount in safe way
                safe_call(
                    getattr(w, "mount"),
                    owner._app,
                    default=None,
                    exc_msg="children_store: mount failed for added child",
                )
        except Exception:
            exception_once(
                _logger,
                f"children_store_mount_added_child_exc:{type(owner).__name__}",
                "Exception while mounting added child (owner=%s child=%s)",
                type(owner).__name__,
                type(w).__name__,
            )

    def remove(self, w_or_idx: Union[object, int]) -> None:
        """Remove a child by object or index; unmount and clear parent."""
        try:
            if isinstance(w_or_idx, int):
                # index-based
                items = list(self._items)
                target = items.pop(w_or_idx)
                self._items = deque(items)
            else:
                # object-based
                try:
                    self._items.remove(w_or_idx)
                    target = w_or_idx
                except ValueError:
                    debug_once(
                        _logger,
                        f"children_store_remove_missing:{type(self.owner).__name__}",
                        "Child not found while removing by object (owner=%s child=%s)",
                        type(self.owner).__name__,
                        type(w_or_idx).__name__,
                    )
                    return
        except Exception:
            exception_once(
                _logger,
                f"children_store_remove_exc:{type(self.owner).__name__}",
                "Unexpected error while removing child (owner=%s)",
                type(self.owner).__name__,
            )
            return

        try:
            if getattr(target, "_app", None) is not None:
                safe_call(
                    getattr(target, "unmount"), default=None, exc_msg="children_store: unmount failed for removed child"
                )
        except Exception:
            try:
                safe_call(
                    getattr(target, "unmount"),
                    default=None,
                    exc_msg="children_store: unmount failed for removed child (fallback)",
                )
            except Exception:
                exception_once(
                    _logger,
                    f"children_store_remove_unmount_fallback_exc:{type(self.owner).__name__}",
                    "Exception while unmounting removed child in fallback path (owner=%s)",
                    type(self.owner).__name__,
                )
        _detach_parent(target, self.owner, context="remove")

        self._mark_dirty()

    def clear(self) -> None:
        # unmount all
        try:
            for c in list(self._items):
                try:
                    if getattr(c, "_app", None) is not None:
                        safe_call(
                            getattr(c, "unmount"), default=None, exc_msg="children_store: unmount_all failed for child"
                        )
                except Exception:
                    try:
                        safe_call(
                            getattr(c, "unmount"),
                            default=None,
                            exc_msg="children_store: unmount_all failed for child (fallback)",
                        )
                    except Exception:
                        exception_once(
                            _logger,
                            f"children_store_clear_unmount_fallback_exc:{type(self.owner).__name__}",
                            "Exception while unmounting child in clear fallback (owner=%s)",
                            type(self.owner).__name__,
                        )
                _detach_parent(c, self.owner, context="clear")
        except Exception:
            exception_once(
                _logger,
                f"children_store_clear_iter_exc:{type(self.owner).__name__}",
                "Exception while iterating children during clear (owner=%s)",
                type(self.owner).__name__,
            )
        try:
            self._items.clear()
        except Exception:
            self._items = deque()
        self._mark_dirty()

    def unmount_all(self) -> None:
        """Unmount all children but keep them attached (do not remove from store).

        This preserves the collection while clearing their mounted state. Useful
        when the owner itself is being unmounted and we want to keep the child
        objects for later rebuild without losing the objects.
        """
        try:
            for c in list(self._items):
                try:
                    if getattr(c, "_app", None) is not None:
                        safe_call(
                            getattr(c, "unmount"), default=None, exc_msg="children_store: unmount_all failed for child"
                        )
                except Exception:
                    try:
                        safe_call(
                            getattr(c, "unmount"),
                            default=None,
                            exc_msg="children_store: unmount_all failed for child (fallback)",
                        )
                    except Exception:
                        exception_once(
                            _logger,
                            f"children_store_unmount_all_fallback_exc:{type(self.owner).__name__}",
                            "Exception while unmounting child in unmount_all fallback (owner=%s)",
                            type(self.owner).__name__,
                        )
        except Exception:
            exception_once(
                _logger,
                f"children_store_unmount_all_iter_exc:{type(self.owner).__name__}",
                "Exception while iterating children during unmount_all (owner=%s)",
                type(self.owner).__name__,
            )

    def extend(self, items: Iterable) -> None:
        for it in items:
            self.add(it)

    def reconcile(self, desired: Sequence) -> None:
        """Reconcile children to ``desired``, mounting/unmounting only the diff.

        Children already present keep their mounted state and are merely
        reordered to match ``desired``. Children absent from ``desired`` are
        removed (and unmounted); children newly present are added (and mounted).
        This avoids the unmount/remount churn of ``clear()`` + re-add when only
        a few items enter or leave.
        """
        desired_list = list(desired)
        desired_ids = {id(w) for w in desired_list}

        # Remove (and unmount) children that are no longer wanted.
        for child in list(self._items):
            if id(child) not in desired_ids:
                self.remove(child)

        current_ids = {id(child) for child in self._items}
        arrivals = [widget for widget in desired_list if id(widget) not in current_ids]
        if self.max_children is not None:
            # ``add`` applies the capacity.
            for widget in arrivals:
                self.add(widget)
            self._items = deque(desired_list)
            self._mark_dirty()
            return

        # In the desired order ahead of the mounts: an arrival, as it mounts, is at its place among the children.
        self._items = deque(desired_list)
        self._dirty_snapshot = True
        mounted: set[int] = set()
        for widget in arrivals:
            if id(widget) not in mounted:
                mounted.add(id(widget))
                self._link_and_mount(widget)
        self._mark_dirty()
