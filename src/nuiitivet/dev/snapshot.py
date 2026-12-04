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
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator, Optional

from nuiitivet.observable.protocols import MutableStateBase
from nuiitivet.observable.value import State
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


def _read(holder: Any, path: Path, snapshot: dict[Path, Any]) -> None:
    for attr, state in _states(holder):
        try:
            snapshot[path + (attr,)] = state.value
        except Exception:
            # A misbehaving getter must not abort the whole snapshot.
            logger.debug("snapshot: reading %s.%s failed", type(holder).__name__, attr)


def _write(holder: Any, path: Path, snapshot: dict[Path, Any], written: Optional["MountWrites"] = None) -> int:
    """Write ``holder``'s States from ``snapshot``, but for the ones in ``written``; return how many."""
    count = 0
    for attr, state in _states(holder):
        key = path + (attr,)
        if key not in snapshot or (written is not None and state in written):
            continue
        try:
            state.value = snapshot[key]
            count += 1
        except Exception:
            logger.debug("restore: writing %s.%s failed", type(holder).__name__, attr)
    return count


def snapshot_states(root: Any) -> dict[Path, Any]:
    """Capture the value of every mutable State in ``root``'s tree.

    Covers the States each widget keeps as an attribute, and the States each
    ViewModel a widget owns keeps as an attribute.
    """
    snapshot: dict[Path, Any] = {}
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
