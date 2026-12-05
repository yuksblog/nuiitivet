"""Snapshot & restore ``State`` values across a reload.

A reload rebuilds the whole widget tree from the factory, so no live object is
carried over. "Preserving state" therefore means: read the *values* of every
mutable ``State`` in the old tree, keyed by a structural path, then write
them back into the matching States of the freshly built tree.

Paths prefer a widget's stable ``key`` and otherwise fall back to position + type.
When the tree structure is unchanged (the common "tweak a padding" case) every
path matches and state is fully restored. A widget given a ``key`` keeps its path
across a reorder or a sibling insertion, so its state survives such edits too;
keyless widgets that move lose their state: an unmatched path keeps the new
tree's initial value.

Two holders are handled: a widget in the tree, and a ViewModel such a widget
owns. A State held anywhere else is left alone.

Work the old tree started, such as an awaited dialog, keeps running past the
reload and writes to the old States. Once the new tree is whole, each old State
forwards its reads and writes to the State at its path in the new tree.
"""

from __future__ import annotations

import logging
import weakref
from contextlib import contextmanager
from typing import Any, Callable, Iterator, Optional

from nuiitivet.observable.protocols import Disposable, MutableStateBase
from nuiitivet.observable.value import State, _StateValue
from nuiitivet.widgeting.view_model import view_models_of
from nuiitivet.widgeting.widget_lifecycle import set_mount_listener

logger = logging.getLogger(__name__)

# A structural path: a tuple of segments from the root, plus a trailing attribute
# name for the State itself.
Path = tuple[str, ...]


def _segment(node: Any, positional: str) -> str:
    """Return the path segment for ``node``, preferring its stable ``key``.

    A widget given a ``key`` anchors its state to that identifier
    rather than its position, so restore survives a reorder or the insertion of a
    sibling before it. Without a key the segment falls back to ``positional``
    (index/slot + type), the original position-based identity — so a keyless
    reorder still breaks the match rather than mis-restoring.
    """
    key = getattr(node, "key", None)
    if isinstance(key, str) and key:
        return f"@{key}:{type(node).__name__}"
    return positional


def _walk(widget: Any) -> Iterator[tuple[Path, Any]]:
    """Yield ``(path, widget)`` for every widget in the mounted tree.

    Traverses both ``children`` (containers) and ``built_child`` (the subtree a
    :class:`ComposableWidget` produced), which is where composable state lives.
    Path segments prefer a widget's stable ``key`` and otherwise fall back to the
    child index/slot plus the widget class name, so a reordering or type change of
    keyless widgets breaks the match rather than mis-restoring.
    """
    seen: set[int] = set()

    def visit(node: Any, path: Path) -> Iterator[tuple[Path, Any]]:
        if node is None or id(node) in seen:
            return
        seen.add(id(node))
        yield path, node

        children = getattr(node, "children", ()) or ()
        for index, child in enumerate(children):
            seg = _segment(child, f"{index}:{type(child).__name__}")
            yield from visit(child, path + (seg,))

        built = getattr(node, "built_child", None)
        if built is not None and built is not node and id(built) not in seen:
            seg = _segment(built, f"#built:{type(built).__name__}")
            yield from visit(built, path + (seg,))

    yield from visit(widget, ())


def path_of(root: Any, node: Any) -> Optional[Path]:
    """Return ``node``'s structural path within ``root``'s tree, or ``None``.

    The same key-preferring path :func:`snapshot_states` builds, exposed for
    anything that has to survive a reload by naming *where* a widget was rather
    than holding the object -- the comment buffer re-resolves its
    members this way, for the same reason and with the same degradation: a
    keyless widget that moves loses its match.
    """
    for candidate, widget in _walk(root):
        if widget is node:
            return candidate
    return None


def widgets_by_path(root: Any) -> dict[Path, Any]:
    """Return every widget in ``root``'s tree, keyed by its structural path.

    The lookup side of :func:`path_of`: one walk answers any number of paths, so
    re-resolving every comment after a reload costs a single traversal.
    """
    return {path: widget for path, widget in _walk(root)}


def _view_models(path: Path, widget: Any) -> Iterator[tuple[Path, Any]]:
    """Yield ``(path, view model)`` for each ViewModel ``widget`` owns.

    The segment is the ViewModel's place among its owner's, with its class name.
    """
    for index, view_model in enumerate(view_models_of(widget)):
        yield path + (f"${index}:{type(view_model).__name__}",), view_model


def _states(holder: Any) -> list[tuple[str, MutableStateBase]]:
    """The mutable States ``holder`` keeps as its own attributes.

    A list, not a view: reading or writing a State can install an attribute on
    the same holder, and the dict must not change under the loop.
    """
    attributes = getattr(holder, "__dict__", None)
    if not attributes:
        return []
    return [(attr, value) for attr, value in list(attributes.items()) if isinstance(value, MutableStateBase)]


def _read(holder: Any, path: Path, snapshot: StateSnapshot) -> None:
    for attr, state in _states(holder):
        try:
            snapshot[path + (attr,)] = state.value
        except Exception:
            # A misbehaving getter must not abort the whole snapshot.
            logger.debug("snapshot: reading %s.%s failed", type(holder).__name__, attr)
            continue
        snapshot.states[path + (attr,)] = state


def _write(holder: Any, path: Path, snapshot: dict[Path, Any], written: Optional["MountWrites"] = None) -> int:
    """Write ``holder``'s States from ``snapshot``, but for the ones in ``written``; return how many."""
    count = 0
    for attr, state in _states(holder):
        if isinstance(state, _ForwardingState):
            _stop_forwarding(state)
        key = path + (attr,)
        if key not in snapshot or (written is not None and state in written):
            continue
        try:
            state.value = snapshot[key]
            count += 1
        except Exception:
            logger.debug("restore: writing %s.%s failed", type(holder).__name__, attr)
    return count


class StateSnapshot(dict[Path, Any]):
    """The value of each State by its path, and the State the value was read from."""

    def __init__(self) -> None:
        super().__init__()
        self.states: dict[Path, MutableStateBase] = {}


def snapshot_states(root: Any) -> StateSnapshot:
    """Capture the value of every mutable State in ``root``'s tree.

    Covers the States each widget keeps as an attribute, and the States each
    ViewModel a widget owns keeps as an attribute.
    """
    snapshot = StateSnapshot()
    for path, widget in _walk(root):
        for view_model_path, view_model in _view_models(path, widget):
            _read(view_model, view_model_path, snapshot)
        _read(widget, path, snapshot)
    return snapshot


class MountWrites:
    """What :func:`restoring_at_mount` wrote: the States, and how many."""

    def __init__(self) -> None:
        self.count = 0
        # By id, with the object kept so that the id is not given to another.
        self._states: dict[int, Any] = {}
        self._widgets: dict[int, Any] = {}

    def __contains__(self, state: object) -> bool:
        return id(state) in self._states


def restore_states(root: Any, snapshot: dict[Path, Any], written: Optional[MountWrites] = None) -> int:
    """Write snapshot values back into matching States of ``root``'s tree.

    The ViewModels' States are written first, then the widgets'.

    Args:
        root: The freshly built (and mounted) root.
        snapshot: The mapping from :func:`snapshot_states`.
        written: What :func:`restoring_at_mount` wrote while the tree mounted.
            A State in it is left as it is.

    Returns:
        The number of States restored (matched paths), ``written``'s included.
    """
    if not snapshot:
        return 0
    restored = 0 if written is None else written.count
    for path, widget in _walk(root):
        for view_model_path, view_model in _view_models(path, widget):
            restored += _write(view_model, view_model_path, snapshot, written)
    for path, widget in _walk(root):
        restored += _write(widget, path, snapshot, written)
    return restored


# Per class: each State it declares in its body, its bases' included, as (name, the attribute that keeps it).
_declared: dict[type, tuple[tuple[str, str], ...]] = {}


def _create_declared_states(holder: Any, path: Path, snapshot: dict[Path, Any]) -> None:
    """Give ``holder`` the State of each ``name = State(...)`` in its class body that ``snapshot`` has a value for.

    Such a State is created at its first read, which may come as late as ``build()``.
    """
    cls = type(holder)
    declared = _declared.get(cls)
    if declared is None:
        declared = tuple(
            (name, value._storage_name())
            for base in cls.__mro__
            for name, value in vars(base).items()
            if isinstance(value, State)
        )
        _declared[cls] = declared
    for name, attr in declared:
        if path + (attr,) not in snapshot:
            continue
        try:
            getattr(holder, name)
        except Exception:
            logger.debug("restore: creating %s.%s failed", cls.__name__, name)


class _MountPaths:
    """The structural path of a widget of one tree, worked out as its mount begins."""

    def __init__(self, root: Any) -> None:
        self._root = root
        # Per parent, by id: the children tuple the indexes were read from, and the indexes.
        self._indexes: dict[int, tuple[Any, dict[int, int]]] = {}

    def path(self, widget: Any) -> Optional[Path]:
        """``widget``'s path, or ``None`` when its parents do not place it under the root."""
        segments: list[str] = []
        seen: set[int] = set()
        node = widget
        while node is not self._root:
            parent = getattr(node, "_parent", None)
            if parent is None or id(node) in seen:
                return None
            seen.add(id(node))
            segment = self._segment(parent, node)
            if segment is None:
                return None
            segments.append(segment)
            node = parent
        return tuple(reversed(segments))

    def _segment(self, parent: Any, widget: Any) -> Optional[str]:
        index = self._index(parent, widget)
        if index is not None:
            return _segment(widget, f"{index}:{type(widget).__name__}")
        if getattr(parent, "built_child", None) is widget:
            return _segment(widget, f"#built:{type(widget).__name__}")
        return None

    def _index(self, parent: Any, widget: Any) -> Optional[int]:
        children = getattr(parent, "children", ()) or ()
        known = self._indexes.get(id(parent))
        # The same tuple until the children change.
        if known is None or known[0] is not children:
            known = (children, {id(child): index for index, child in enumerate(children)})
            self._indexes[id(parent)] = known
        return known[1].get(id(widget))


@contextmanager
def restoring_at_mount(root: Any, snapshot: dict[Path, Any]) -> Iterator[MountWrites]:
    """For the length of the block, write a widget's snapshot values as its mount begins.

    A widget's ViewModels are written first, then the widget. Its hooks,
    ``on_mount`` and ``build()`` then read the values the old tree held, and
    what they write afterwards stays. A widget whose parents do not place it
    under ``root`` is left to :func:`restore_states`.

    Args:
        root: The freshly built root, not mounted yet.
        snapshot: The mapping from :func:`snapshot_states`.

    Yields:
        What was written, for :func:`restore_states`.
    """
    written = MountWrites()
    if not snapshot:
        yield written
        return
    paths = _MountPaths(root)

    def write(widget: Any) -> None:
        if id(widget) in written._widgets:
            return
        path = paths.path(widget)
        if path is None:
            return
        written._widgets[id(widget)] = widget
        holders = [*_view_models(path, widget), (path, widget)]
        for holder_path, holder in holders:
            _create_declared_states(holder, holder_path, snapshot)
            # But for a State an earlier holder shares: what ran since may have written it.
            written.count += _write(holder, holder_path, snapshot, written)
            for attr, state in _states(holder):
                if holder_path + (attr,) in snapshot:
                    written._states[id(state)] = state

    previous = set_mount_listener(write)
    try:
        yield written
    finally:
        set_mount_listener(previous)


class _ForwardingState(_StateValue[Any]):
    """An old tree's State that reads and writes the State at its path in the new tree.

    Never constructed: an old State's class is swapped for a subclass of this one.
    """

    _forward_to: _StateValue[Any]
    # The class the State had before it forwarded.
    _unforwarded: type
    # Hands the new State's values to the subscribers the old one had before it forwarded.
    _relay: Optional[Disposable]

    @property
    def value(self) -> Any:
        return self._forward_to.value

    @value.setter
    def value(self, v: Any) -> None:
        self._forward_to.value = v

    def _apply(self, v: Any) -> None:
        # A write queued for the UI thread before the reload is flushed here.
        self._forward_to.value = v

    def _latest_value(self) -> Any:
        return self._forward_to._latest_value()

    def _attach(self, cb: Callable[[Any], None]) -> Disposable:
        return self._forward_to._attach(cb)


# Per class of an old State: its forwarding subclass.
_forwarding: dict[type, type] = {}


def _relay_to_old_subscribers(old: _StateValue[Any], new: _StateValue[Any]) -> Optional[Disposable]:
    if not old._subs:
        return None
    # Weak: the relay must not keep the old tree's State, and what its subscribers hold, alive.
    old_ref = weakref.ref(old)

    def relay(value: Any) -> None:
        held = old_ref()
        if held is not None:
            held._value = value
            held._notify_subs()

    subscription = new._attach(relay)
    weakref.finalize(old, subscription.dispose)
    return subscription


def _forward(old: _StateValue[Any], new: _StateValue[Any]) -> None:
    if isinstance(old, _ForwardingState):
        _stop_forwarding(old)
    cls = type(old)
    forwarding = _forwarding.get(cls)
    if forwarding is None:
        forwarding = type(cls.__name__, (_ForwardingState, cls), {"__module__": cls.__module__, "_unforwarded": cls})
        _forwarding[cls] = forwarding
    # Set ahead of the swap: a worker thread may read the State between the two.
    old.__dict__["_forward_to"] = new
    old.__dict__["_relay"] = _relay_to_old_subscribers(old, new)
    # The object keeps its identity, so whatever holds it, such as a running coroutine, reaches the new State.
    old.__class__ = forwarding


def _stop_forwarding(state: _ForwardingState) -> None:
    """Give ``state`` its own value back, as a tree holds it again."""
    relay = state._relay
    state.__class__ = state._unforwarded
    if relay is not None:
        relay.dispose()
    state.__dict__.pop("_forward_to", None)
    state.__dict__.pop("_relay", None)


def forward_old_states(root: Any, snapshot: StateSnapshot) -> int:
    """Make each State ``snapshot`` was read from forward to the State at its path in ``root``'s tree.

    After the call, a read of an old State returns the new State's value, and a
    write or a subscription lands on the new State. A subscriber the old State
    had before the call hears the new State's values while the old State lives.
    An old State the new tree still holds, or one whose path has no match, is
    left as it is.

    Args:
        root: The freshly built root, restored by :func:`restore_states`.
        snapshot: The mapping from :func:`snapshot_states`.

    Returns:
        The number of old States that forward.
    """
    old_states = snapshot.states
    if not old_states:
        return 0
    new_states: dict[Path, MutableStateBase] = {}
    for path, widget in _walk(root):
        for holder_path, holder in [*_view_models(path, widget), (path, widget)]:
            for attr, state in _states(holder):
                new_states.setdefault(holder_path + (attr,), state)
    still_held = {id(state) for state in new_states.values()}
    count = 0
    for path, old in old_states.items():
        new = new_states.get(path)
        if not isinstance(old, _StateValue) or not isinstance(new, _StateValue) or id(old) in still_held:
            continue
        _forward(old, new)
        count += 1
    return count
