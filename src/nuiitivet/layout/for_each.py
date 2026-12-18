"""ForEach: build children from iterables or a State.

ForEach acts as a layout provider that materializes its children inside
scoped fragments so individual items can be invalidated without forcing
the parent layout to rebuild entirely. Embed it directly in a layout's
``children`` list (e.g. ``Row/Column/Flow(children=[ForEach(...)])``). For
the common case, prefer the ``builder()`` class method on
``Row``/``Column``/``Stack``/``Flow``/``UniformFlow``, which constructs the
layout with an embedded ForEach for you.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union, cast

from ..widgeting.widget import ComposableWidget, Widget
from nuiitivet.observable import StateProtocol
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc
from .spacer import Spacer
from nuiitivet.widgeting.paint_replay import replay_safe

logger = logging.getLogger(__name__)


ItemsLike = Union[Iterable[Any], StateProtocol, Any]
BuilderFn = Callable[[Any, int], Optional[Widget]]
KeyFn = Callable[[Any, int], Any]


@dataclass
class _TokenInfo:
    token: str
    index: int
    value: Any


@dataclass
class _ItemsHandle:
    source: ItemsLike
    owner: Optional[Any] = None
    attr_name: Optional[str] = None

    def resolve(self) -> ItemsLike:
        if self.owner is None or not self.attr_name:
            return self.source
        try:
            resolved = getattr(self.owner, self.attr_name)
        except Exception:
            exception_once(
                logger,
                "for_each_items_handle_resolve_exc",
                "Failed to resolve items handle attribute (owner=%s attr=%s)",
                type(self.owner).__name__,
                self.attr_name,
            )
            return self.source
        if resolved is None:
            return self.source
        self.source = resolved
        return resolved


@dataclass
class _ForEachEntry:
    token: str
    scope_name: str
    index: int
    value: Any
    fragment: Optional[Widget] = None
    scope_id: Optional[str] = None
    # The fragment is a placeholder: the item waits to be built.
    placeholder: bool = False


def _placeholder() -> Widget:
    """The widget that holds an unbuilt item's place: it takes no room of its own."""
    return Spacer(width=0, height=0)


class ForEach(ComposableWidget):
    """A container's children built from items, one widget per item, kept across changes by its key.

    Never laid out or painted itself: its children take its place in the
    container. A container's ``builder`` and ``lazy`` embed one.
    """

    def __init__(
        self,
        items: ItemsLike,
        builder: BuilderFn,
        *,
        key_fn: Optional[KeyFn] = None,
        key: Optional[str] = None,
    ):
        """Initialize the ForEach data provider.

        Args:
            items: The source data collection. Can be an Iterable, a State,
                or an object with a .value attribute (checking value first).
            builder: A function that takes (item, index) and returns a Widget.
            key_fn: An optional function `(item, index) -> Any` to identify items
                uniquely. Using keys improves performance by recycling widgets
                when items are reordered. If None, the index is used as the key.
            key: Stable widget identity for dev-bridge targeting and hot reload
                (this ForEach node itself — not the per-item identity, which is
                ``key_fn``'s job).
        """
        super().__init__(key=key)
        self.items = items
        self._items_handle = self._capture_items_handle(items)
        self.builder = builder
        self.key_fn = key_fn
        self._items_unsub: Optional[Callable[[], None]] = None
        self._entries_by_token: Dict[str, _ForEachEntry] = {}
        self._ordered_entries: List[_ForEachEntry] = []
        self._provider_children: List[Widget] = []
        self._pending_tokens: Optional[List[_TokenInfo]] = None
        self._window: Optional[Tuple[int, int]] = None
        # Set for the rebuild one set_window() call runs: the items it builds.
        self._build_range: Optional[Tuple[int, int]] = None
        # The last read of the items raised, and was reported.
        self._items_unreadable = False

    def build(self) -> Widget:
        self._rebuild_children()
        return self

    # ---- Public helpers ----------------------------------------------
    def provide_layout_children(self) -> List[Widget]:
        """Expose built children so parent layouts can measure/paint them."""

        if not self._provider_children:
            self._rebuild_children()
        if self._provider_children:
            return list(self._provider_children)
        return list(self.children_snapshot())

    def item_count(self) -> int:
        """The number of items in the source, built or not."""
        return len(self._materialize_items())

    def set_window(self, start: int, stop: int, *, build: Optional[Tuple[int, int]] = None) -> None:
        """Hold a widget for each item in ``range(start, stop)`` and none outside it.

        For a lazy container, which calls it from ``layout``. An item leaving
        the window is unmounted. An item entering it is built when it lies in
        ``build``; otherwise a placeholder holds its place until
        :meth:`build_item` builds it.

        Args:
            start: The first item held.
            stop: One past the last item held.
            build: The items built now, as ``(first, stop)``; every unbuilt
                item of the window when ``None``.
        """
        start = max(0, int(start))
        window = (start, max(start, int(stop)))
        unchanged = self._window == window and (self._provider_children or window[0] == window[1])
        if unchanged and not self._has_placeholder_in(build):
            return
        self._window = window
        self._pending_tokens = None
        self._build_range = build
        try:
            self._rebuild_children()
        finally:
            self._build_range = None

    def window_children(self) -> List[Widget]:
        """The widgets currently held, in item order, without building any."""
        return list(self._provider_children)

    def placeholder_indices(self) -> List[int]:
        """The items of the window a placeholder stands for, in item order."""
        return [entry.index for entry in self._ordered_entries if entry.placeholder]

    def build_item(self, index: int) -> Optional[Widget]:
        """Build the item at ``index`` in place of its placeholder.

        Returns:
            The item's widget, the one already held when it was built; ``None``
            when the index lies outside the window.
        """
        window = self._window
        if window is None:
            return None
        position = index - window[0]
        if not (0 <= position < len(self._ordered_entries)):
            return None
        entry = self._ordered_entries[position]
        if not entry.placeholder:
            return entry.fragment
        placeholder = entry.fragment
        managed_ctx = self._build_ctx is None
        if managed_ctx:
            self.create_build_context()
        if self._build_ctx is None:
            return None
        try:
            fragment = self._ensure_fragment(entry)
        finally:
            if managed_ctx:
                self._active_scope_ids.clear()
                self._build_ctx = None
        if fragment is None:
            return None
        entry.placeholder = False
        self._replace_children([fragment if child is placeholder else child for child in self._provider_children])
        return fragment

    def _has_placeholder_in(self, build: Optional[Tuple[int, int]]) -> bool:
        if build is None:
            return any(entry.placeholder for entry in self._ordered_entries)
        return any(entry.placeholder and build[0] <= entry.index < build[1] for entry in self._ordered_entries)

    def _may_build(self, index: int) -> bool:
        """Whether the rebuild under way builds the item at ``index`` now."""
        build = self._build_range
        return build is None or build[0] <= index < build[1]

    # ---- Passive widget surface --------------------------------------
    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        # ForEach itself is not rendered; its children are lifted into the parent.
        return (0, 0)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int):
        # ForEach is a provider; actual painting happens in parent layouts.
        return None

    # ---- Data helpers -------------------------------------------------
    def _materialize_items(self) -> List[Any]:
        items_obj = self._resolve_items_object()
        try:
            # Inside the try: hasattr() lets a raising ``value`` property through.
            if hasattr(items_obj, "value"):
                items_obj = items_obj.value
            items = list(items_obj) if items_obj is not None else []
        except Exception as exc:
            exception_once_per_exc(logger, "for_each_items_exc", "ForEach items could not be read")
            # Every layout pass reads the items again while none were read: one report until a read succeeds.
            if not self._items_unreadable:
                self._items_unreadable = True
                report_contained(exc, owner=type(self).__name__, site="ForEach items")
            return []
        self._items_unreadable = False
        return items

    def _consume_pending_tokens(self) -> Optional[List[_TokenInfo]]:
        if self._pending_tokens is None:
            return None
        tokens = self._pending_tokens
        self._pending_tokens = None
        return tokens

    def _enumerate_tokens(self, items: List[Any]) -> List[_TokenInfo]:
        counts: Dict[str, int] = {}
        tokens: List[_TokenInfo] = []
        indices = range(len(items))
        if self._window is not None:
            indices = range(min(self._window[0], len(items)), min(self._window[1], len(items)))
        for idx in indices:
            value = items[idx]
            label = self._key_label(value, idx)
            counter = counts.get(label, 0)
            counts[label] = counter + 1
            token = label if counter == 0 else f"{label}#{counter}"
            tokens.append(_TokenInfo(token=token, index=idx, value=value))
        return tokens

    def _key_label(self, value: Any, idx: int) -> str:
        if self.key_fn is None:
            base = f"idx{idx}"
        else:
            try:
                resolved = self.key_fn(value, idx)
            except Exception as exc:
                exception_once_per_exc(logger, "for_each_key_fn_exc", "ForEach key function failed at index %s", idx)
                report_contained(exc, owner=type(self).__name__, site="ForEach key function")
                resolved = None
            if resolved is None:
                base = "none"
            else:
                base = str(resolved)
        return self._sanitize_scope_component(base) or f"idx{idx}"

    @staticmethod
    def _sanitize_scope_component(text: str) -> str:
        if not text:
            return ""
        allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.:"
        return "".join(ch if ch in allowed else "_" for ch in text)

    def _sync_entries_from_tokens(self, tokens: List[_TokenInfo]) -> None:
        next_entries: List[_ForEachEntry] = []
        next_children: List[Widget] = []
        seen_tokens = set()
        for info in tokens:
            entry = self._entries_by_token.get(info.token)
            if entry is None:
                entry = _ForEachEntry(
                    token=info.token,
                    scope_name=f"item:{info.token}",
                    index=info.index,
                    value=info.value,
                )
                self._entries_by_token[info.token] = entry
            else:
                # Reusing an existing scope (same token). Scoped fragments now
                # rebuild only when explicitly invalidated, so a changed value
                # must be signalled rather than relying on unconditional re-entry.
                # Update the entry first: invalidation may flush synchronously
                # (unmounted host) and rebuild from entry.value immediately.
                value_changed = not self._values_equal(entry.value, info.value)
                entry.index = info.index
                entry.value = info.value
                if value_changed and entry.scope_id:
                    self.invalidate_scope_id(entry.scope_id)
            if entry.fragment is None or entry.placeholder:
                if self._may_build(info.index):
                    fragment = self._ensure_fragment(entry)
                    entry.placeholder = False
                else:
                    fragment = entry.fragment
                    if fragment is None:
                        fragment = _placeholder()
                        entry.fragment = fragment
                    entry.placeholder = True
            else:
                fragment = self._reuse_fragment(entry)
                if fragment is None:
                    fragment = self._ensure_fragment(entry)
            if fragment is not None:
                next_children.append(fragment)
            next_entries.append(entry)
            seen_tokens.add(info.token)

        stale_tokens = [token for token in list(self._entries_by_token.keys()) if token not in seen_tokens]
        for token in stale_tokens:
            entry = self._entries_by_token.pop(token)
            self._dispose_entry(entry)

        self._ordered_entries = next_entries
        self._replace_children(next_children)

    def _reuse_fragment(self, entry: _ForEachEntry) -> Optional[Widget]:
        """The entry's fragment as it stands, when nothing asks for a build.

        Rendering the scope entry again would only refresh a factory that
        captures the same entry; marking the scope active keeps it from
        the pruning that follows the rebuild.
        """
        fragment = entry.fragment
        scope_id = entry.scope_id
        if (
            fragment is None
            or scope_id is None
            or scope_id in self._dirty_scopes
            or getattr(fragment, "built_child", None) is None
            or self._scope_nodes.get(scope_id) is not fragment
        ):
            return None
        self._active_scope_ids.add(scope_id)
        return fragment

    def _ensure_fragment(self, entry: _ForEachEntry) -> Optional[Widget]:
        def factory(entry_ref: _ForEachEntry = entry) -> Widget:
            return self._build_entry_widget(entry_ref)

        if self._build_ctx is not None:
            with self.scope(entry.scope_name) as handle:
                fragment = self.render_scope_with_handle(handle, factory)
                entry.scope_id = handle.id
        else:
            fragment = self.render_scope(entry.scope_name, factory)
            entry.scope_id = getattr(fragment, "scope_id", None)
        entry.fragment = fragment
        return fragment

    def _build_entry_widget(self, entry: _ForEachEntry) -> Widget:
        try:
            built = self.builder(entry.value, entry.index)
            if not isinstance(built, Widget):
                raise TypeError(f"ForEach builder must return a Widget, got {type(built).__name__}")
        except Exception as exc:
            exception_once_per_exc(logger, "for_each_builder_exc", "ForEach builder failed at index %s", entry.index)
            report_contained(exc, owner=type(self).__name__, site="ForEach builder")
            return Spacer(width=0, height=0)
        return built

    def _replace_children(self, children: List[Widget]) -> None:
        current = self.children_snapshot()
        if len(current) == len(children) and all(a is b for a, b in zip(current, children)):
            self._provider_children = list(children)
            return
        # Reconcile incrementally: unmount only departed fragments and mount only
        # newly arrived ones, leaving surviving fragments mounted in place. This
        # avoids the mount/unmount churn a full clear + re-add would inflict on
        # survivors when a single item is appended, inserted or removed.
        try:
            self._children_store.reconcile(children)
        except Exception:
            logger.exception("failed reconciling ForEach children during sync")
            try:
                self.clear_children()
            except Exception:
                logger.exception("failed clearing ForEach children during sync")
            for child in children:
                self.add_child(child)
        self._provider_children = list(children)

    def _dispose_entry(self, entry: _ForEachEntry) -> None:
        fragment = entry.fragment
        if fragment is not None:
            try:
                self.remove_child(fragment)
            except Exception:
                logger.exception("failed removing ForEach fragment during dispose")
        entry.fragment = None
        entry.scope_id = None
        entry.placeholder = False

    # ---- Data change handling -----------------------------------------
    def _handle_items_changed(self, _value=None) -> None:
        if self._window is not None:
            # The count decides the lazy container's size and window.
            self.mark_needs_layout()
        tokens = self._enumerate_tokens(self._materialize_items())
        if not self._ordered_entries:
            self._pending_tokens = tokens
            self._rebuild_children(tokens)
            self.invalidate()
            return
        current_tokens = [entry.token for entry in self._ordered_entries]
        incoming_tokens = [info.token for info in tokens]
        if len(current_tokens) != len(incoming_tokens) or current_tokens != incoming_tokens:
            self._pending_tokens = tokens
            self._rebuild_children(tokens)
            self.invalidate()
            return
        dirty_entries: List[_ForEachEntry] = []
        for info, entry in zip(tokens, self._ordered_entries):
            if not self._values_equal(entry.value, info.value):
                entry.value = info.value
                entry.index = info.index
                dirty_entries.append(entry)
        if not dirty_entries:
            return
        for entry in dirty_entries:
            if entry.scope_id:
                self.invalidate_scope_id(entry.scope_id)
            else:
                self._pending_tokens = tokens
                self._rebuild_children(tokens)
                self.invalidate()
                break

    @staticmethod
    def _values_equal(left: Any, right: Any) -> bool:
        if left is right:
            return True
        try:
            return left == right
        except Exception:
            exception_once(logger, "for_each_values_equal_exc", "ForEach value equality check raised")
            return False

    def on_mount(self) -> None:
        super().on_mount()
        unsub = None
        state = self._state_items()
        if state is not None and hasattr(state, "subscribe"):
            try:
                disp = state.subscribe(self._handle_items_changed)
                # Normalize subscribe return: Disposable with dispose() or a callable
                if hasattr(disp, "dispose"):

                    def _unsub():
                        try:
                            disp.dispose()
                        except Exception:
                            exception_once(logger, "for_each_items_dispose_exc", "items dispose failed")

                    unsub = _unsub
                elif callable(disp):
                    unsub = disp
                else:
                    unsub = None
            except Exception:
                logger.exception("items.subscribe failed")
                unsub = None
        self._items_unsub = unsub
        # Children are normally built and mounted during build() before on_mount()
        # runs, so an unconditional invalidate() here would force a redundant
        # second build pass that re-mounts every item. Only rebuild when nothing
        # was built yet (e.g. mounted without a prior build()).
        if not self._ordered_entries:
            self.invalidate()

    def on_unmount(self) -> None:
        if self._items_unsub:
            try:
                self._items_unsub()
            except Exception:
                logger.exception("items unsubscribe failed")
            self._items_unsub = None
        self._items_unsub = None
        self._pending_tokens = None
        self._ordered_entries.clear()
        self._entries_by_token.clear()
        self._provider_children.clear()
        try:
            super().on_unmount()
        except Exception:
            logger.exception("error during ForEach.on_unmount")

    # ---- Internal rebuild driver --------------------------------------
    def _rebuild_children(self, tokens: Optional[List[_TokenInfo]] = None) -> None:
        managed_ctx = False
        if self._build_ctx is None:
            self.create_build_context()
            managed_ctx = True
        if self._build_ctx is None:
            return
        try:
            token_data = tokens or self._consume_pending_tokens()
            if token_data is None:
                token_data = self._enumerate_tokens(self._materialize_items())
            self._sync_entries_from_tokens(token_data)
        finally:
            if managed_ctx:
                try:
                    self._prune_unused_scopes()
                finally:
                    self._active_scope_ids.clear()
                    self._build_ctx = None

    # ---- State canonicalization helpers -------------------------
    def _capture_items_handle(self, items: ItemsLike) -> _ItemsHandle:
        owner = getattr(items, "_owner", None)
        attr_name = getattr(items, "_name", None)
        if owner is not None and attr_name:
            try:
                resolved = getattr(owner, attr_name)
            except Exception:
                exception_once(
                    logger,
                    "for_each_capture_items_getattr_exc",
                    "Failed to read items attribute (owner=%s attr=%s)",
                    type(owner).__name__,
                    attr_name,
                )
                resolved = None
            if resolved is not None:
                return _ItemsHandle(source=resolved, owner=owner, attr_name=str(attr_name))
            return _ItemsHandle(source=items, owner=owner, attr_name=str(attr_name))
        return _ItemsHandle(source=items)

    def _resolve_items_object(self) -> ItemsLike:
        handle = getattr(self, "_items_handle", None)
        if handle is None:
            return self.items
        resolved = handle.resolve()
        self.items = resolved
        return resolved

    def _state_items(self) -> Optional[StateProtocol]:
        candidate = self._resolve_items_object()
        if hasattr(candidate, "subscribe") and callable(getattr(candidate, "subscribe")):
            return cast(StateProtocol, candidate)
        return None
