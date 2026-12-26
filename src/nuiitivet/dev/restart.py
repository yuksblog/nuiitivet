"""Carry the screen across a restart: the agent's snapshot, and its restore in a new process.

A snapshot holds, per window open at start, the value of each ``State`` a hot
reload keeps, the window size, and on the main window the routes pushed as
intents and the dialogs shown from intents. Values are pickled one by one, so
one that does not pickle skips itself only.

A restart closes the app as a closed window does, then runs the dev runner
again in a new process. The new process restores the snapshot while ``main()``
builds the windows, so ``on_mount`` and ``build()`` read the restored values.

A value is skipped when it would make the restored screen lie: it does not
unpickle, its class changed shape, its type is unrelated to the new ``State``'s
initial value, or an event handler still running wrote it last. That handler's
write is rolled back to the value before it.
"""

from __future__ import annotations

import ast
import asyncio
import atexit
import dataclasses
import gc
import hashlib
import inspect
import io
import numbers
import os
import pickle
import subprocess
import sys
import textwrap
import time
import types
import weakref
from pathlib import Path as FilePath
from typing import Any, Callable, Iterator, Mapping, NoReturn, Optional, Sequence, Union

from nuiitivet.common.call_probe import CallKind
from nuiitivet.common.type_name import type_qualname
from nuiitivet.observable.protocols import MutableStateBase
from nuiitivet.observable.value import _StateValue, set_write_listener
from nuiitivet.overlay.overlay_aware import OverlayAware
from nuiitivet.widgeting.callbacks import set_handler_task_listener

from .patcher import _thawed
from .snapshot import (
    Path,
    StateSnapshot,
    _ForwardingState,
    restore_states,
    restoring_roots_at_mount,
    snapshot_states,
)

# Set by a restart that restores; the new process removes it at once, so the app's own children never see it.
RESTORE_ENV = "NUIITIVET_DEV_RESTORE"
# Set on Windows, where the new process starts before the old one ends and waits for it.
AFTER_PID_ENV = "NUIITIVET_DEV_AFTER_PID"
_FORMAT = 2


def _where(path: Path) -> str:
    """``Home.page at 0:Column/1:Home``: the holder's class and the attribute first, then the place."""
    holder = path[-2].split(":", 1)[-1] if len(path) > 1 else "root"
    place = "/".join(path[:-1]) or "the root"
    return f"{holder}.{path[-1]} at {place}"


@dataclasses.dataclass(frozen=True)
class _Pickled:
    """A value's pickle.

    Attributes:
        data: The pickle.
        shapes: The slot names each app class in it had when it was taken.
    """

    data: bytes
    shapes: dict[str, list[str]]


@dataclasses.dataclass(frozen=True)
class _Unpicklable:
    """Stands for a value that did not pickle.

    Attributes:
        reason: Why it did not.
    """

    reason: str


def _target(state: _StateValue[Any]) -> _StateValue[Any]:
    """The ``State`` that takes a write to ``state``: itself, or the one an old tree's ``State`` forwards to."""
    while isinstance(state, _ForwardingState):
        state = state._forward_to
    return state


class HandlerWrites:
    """Under the dev runner, the value each ``State`` held before a running event handler first wrote it.

    From a save on, such a value is kept as its pickle, so the reload's count
    of the old classes' objects finds none here. The record moves to the
    ``State`` that takes the old one's place, unless the new tree wrote that
    ``State`` itself. A value that does not pickle is lost at the save, and a
    snapshot skips it.
    """

    def __init__(self) -> None:
        # Per running handler task: its name, and per State it wrote, the State and its value before.
        self._tasks: dict[
            asyncio.Task[Any], tuple[str, dict[int, tuple["weakref.ref[_StateValue[Any]]", Any]]]
        ] = {}
        # Per State a running handler wrote last. Weak, as in _tasks: a dropped State would keep its value alive.
        self._last: dict[int, tuple["weakref.ref[_StateValue[Any]]", asyncio.Task[Any]]] = {}
        self._previous_write: Any = None
        self._previous_task: Any = None
        self._installed = False

    def install(self) -> None:
        """Start recording."""
        if self._installed:
            return
        self._installed = True
        self._previous_write = set_write_listener(self._written)
        self._previous_task = set_handler_task_listener(self._started)

    def shutdown(self) -> None:
        """Stop recording."""
        if not self._installed:
            return
        self._installed = False
        set_write_listener(self._previous_write)
        set_handler_task_listener(self._previous_task)

    def rollback(self, state: MutableStateBase) -> Optional[tuple[Any, str]]:
        """The value ``state`` held before the running handler that wrote it last, and that handler's name.

        The value is a ``_Pickled`` or an ``_Unpicklable`` when a save came
        since. ``None`` when the last write came from finished work or from
        other code.
        """
        record = self._record(state)
        return None if record is None else (record[1], self._tasks[record[0]][0])

    def _record(self, state: MutableStateBase) -> Optional[tuple[asyncio.Task[Any], Any]]:
        """The running handler that wrote ``state`` last, and the value before it."""
        if not isinstance(state, _StateValue):
            return None
        state = _target(state)
        last = self._last.get(id(state))
        if last is None or last[0]() is not state or last[1].done():
            return None
        return last[1], self._tasks[last[1]][1][id(state)][1]

    def pickle_values(self, snapshot: StateSnapshot, root: FilePath) -> dict[Path, tuple[asyncio.Task[Any], Any]]:
        """Keep each value as its pickle from here on; return the records of ``snapshot``'s States, for :meth:`carry`.

        Call it right after the snapshot, before the save is applied: an
        object of a class the save replaced does not pickle.

        Args:
            snapshot: The values of the tree about to be replaced.
            root: The app's directory.
        """
        for _name, before in self._tasks.values():
            for key, (ref, value) in before.items():
                if not isinstance(value, (_Pickled, _Unpicklable)):
                    before[key] = (ref, _pickled(value, root))
        records = ((path, self._record(state)) for path, state in snapshot.states.items())
        return {path: record for path, record in records if record is not None}

    def carry(
        self,
        snapshot: StateSnapshot,
        records: dict[Path, tuple[asyncio.Task[Any], Any]],
        new_states: Mapping[Path, MutableStateBase],
    ) -> None:
        """Give each record to the ``State`` at its path in the new tree.

        That is the old ``State`` itself when the new tree holds it too, though
        the old tree's unmount wrote it. A ``State`` that no longer holds the
        snapshot's value was written by the new tree, such as by an
        ``on_mount``; that write stays.

        Args:
            snapshot: The old tree's values.
            records: What :meth:`pickle_values` returned for ``snapshot``.
            new_states: The ``State`` at each path of the new tree.
        """
        for path, (task, before) in records.items():
            new, value = new_states.get(path), snapshot[path]
            entry = self._tasks.get(task)
            if entry is None or not isinstance(new, _StateValue):
                continue
            if new._value is value or new._is_equal(value):
                ref = weakref.ref(new)
                entry[1][id(new)] = (ref, before)
                self._last[id(new)] = (ref, task)

    def _started(self, task: asyncio.Task[Any], kind: CallKind, handler: Callable[..., Any]) -> None:
        if kind != "event handler":
            return
        self._tasks[task] = (getattr(handler, "__qualname__", repr(handler)), {})
        task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task[Any]) -> None:
        entry = self._tasks.pop(task, None)
        if entry is None:
            return
        for key in entry[1]:
            last = self._last.get(key)
            if last is not None and last[1] is task:
                del self._last[key]

    def _written(self, state: _StateValue[Any]) -> None:
        # With no handler running, ``_last`` is empty too: its entries leave with their task.
        if not self._tasks:
            return
        try:
            task = asyncio.current_task()
        except RuntimeError:
            task = None
        entry = self._tasks.get(task) if task is not None else None
        if entry is None or task is None:
            self._last.pop(id(state), None)
            return
        ref = weakref.ref(state)
        last = self._last.get(id(state))
        if last is None or last[0]() is not state or last[1] is not task:
            # The value to roll back to is the one no running handler wrote.
            earlier = self._tasks.get(last[1]) if last is not None and last[0]() is state else None
            before = earlier[1][id(state)][1] if earlier is not None else state._value
            entry[1][id(state)] = (ref, before)
        self._last[id(state)] = (ref, task)


# Per class and app directory: whether the class's module file lies under the directory.
# Weak: a class a save replaced would keep the objects it holds, which the reload counts.
_app_classes: "weakref.WeakKeyDictionary[type, dict[FilePath, bool]]" = weakref.WeakKeyDictionary()


def _is_app_class(cls: type, root: FilePath) -> bool:
    known = _app_classes.setdefault(cls, {}).get(root)
    if known is not None:
        return known
    module = sys.modules.get(cls.__module__)
    file = getattr(module, "__file__", None)
    try:
        inside = file is not None and FilePath(file).resolve().is_relative_to(root)
    except OSError:
        inside = False
    _app_classes[cls][root] = inside
    return inside


def _slot_names(cls: type) -> list[str]:
    names: set[str] = set()
    for base in cls.__mro__:
        slots = vars(base).get("__slots__", ())
        names.update([slots] if isinstance(slots, str) else slots)
    return sorted(names - {"__dict__", "__weakref__"})


class _Pickler(pickle.Pickler):
    """Records the slot names of each app class it pickles an object of."""

    def __init__(self, file: io.BytesIO, root: FilePath, shapes: dict[str, list[str]]) -> None:
        super().__init__(file, protocol=pickle.HIGHEST_PROTOCOL)
        self._root = root
        self._shapes = shapes

    def reducer_override(self, obj: Any) -> Any:
        cls = type(obj)
        if cls is not type and _is_app_class(cls, self._root):
            self._shapes.setdefault(type_qualname(cls), _slot_names(cls))
        return NotImplemented


def _dumps(value: Any, root: FilePath, shapes: dict[str, list[str]]) -> bytes:
    buffer = io.BytesIO()
    _Pickler(buffer, root, shapes).dump(value)
    return buffer.getvalue()


def _pickled(value: Any, root: FilePath) -> Union[_Pickled, _Unpicklable]:
    shapes: dict[str, list[str]] = {}
    try:
        return _Pickled(_dumps(value, root, shapes), shapes)
    except Exception as exc:
        return _Unpicklable(f"does not pickle: {type(exc).__name__}: {exc}")


class _Unpickler(pickle.Unpickler):
    """Records each class it loads."""

    def __init__(self, data: bytes) -> None:
        super().__init__(io.BytesIO(data))
        self.classes: set[type] = set()

    def find_class(self, module: str, name: str) -> Any:
        found = super().find_class(module, name)
        if isinstance(found, type):
            self.classes.add(found)
        return found


def _objects(value: Any) -> Iterator[Any]:
    """Every object reachable from ``value`` through containers, instance dicts and slots."""
    seen: set[int] = set()
    stack = [value]
    while stack:
        obj = stack.pop()
        if id(obj) in seen or isinstance(obj, (str, bytes, int, float, complex, bool, type(None), type)):
            continue
        seen.add(id(obj))
        yield obj
        if isinstance(obj, dict):
            stack.extend(obj.keys())
            stack.extend(obj.values())
        elif isinstance(obj, (list, tuple, set, frozenset)):
            stack.extend(obj)
        attributes = getattr(obj, "__dict__", None)
        if isinstance(attributes, dict):
            stack.extend(attributes.values())
        for name in _slot_names(type(obj)):
            try:
                stack.append(object.__getattribute__(obj, name))
            except AttributeError:
                continue


# Per class: the attributes its ``__init__`` assigns with ``self.x = ...`` at its top level.
_init_attributes: "weakref.WeakKeyDictionary[type, tuple[str, ...]]" = weakref.WeakKeyDictionary()


def _assigned_in_init(cls: type, root: FilePath) -> tuple[str, ...]:
    """The attributes every object of ``cls`` gets from its ``__init__``: a branch or a nested function may not run."""
    known = _init_attributes.get(cls)
    if known is not None:
        return known
    names: list[str] = []
    init = getattr(cls, "__init__", None)
    owner = next((base for base in cls.__mro__ if "__init__" in vars(base)), None)
    if inspect.isfunction(init) and owner is not None and _is_app_class(owner, root):
        try:
            tree = ast.parse(textwrap.dedent(inspect.getsource(init)))
        except (OSError, TypeError, SyntaxError):
            tree = None
        function = tree.body[0] if tree is not None and tree.body else None
        if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) and function.args.args:
            this = function.args.args[0].arg
            for node in function.body:
                targets: list[ast.expr] = []
                if isinstance(node, ast.Assign):
                    targets = list(node.targets)
                elif isinstance(node, ast.AnnAssign) and node.value is not None:
                    targets = [node.target]
                for target in targets:
                    if (
                        isinstance(target, ast.Attribute)
                        and isinstance(target.value, ast.Name)
                        and target.value.id == this
                    ):
                        names.append(target.attr)
    found = tuple(dict.fromkeys(names))
    _init_attributes[cls] = found
    return found


def _shape_problem(obj: Any, old_slots: Optional[list[str]], root: FilePath) -> Optional[str]:
    """Why ``obj``, unpickled without its ``__init__``, lacks what its class now has; ``None`` when it does not."""
    cls = type(obj)
    name = type_qualname(cls)
    if old_slots is not None and old_slots != _slot_names(cls):
        return f"{name} changed its __slots__"
    if dataclasses.is_dataclass(cls):
        missing = [field.name for field in dataclasses.fields(cls) if not hasattr(obj, field.name)]
    else:
        missing = [attr for attr in _assigned_in_init(cls, root) if not hasattr(obj, attr)]
    if missing:
        return f"{name} gained {', '.join(missing)}"
    return None


def _types_agree(value: Any, initial: Any) -> bool:
    """Whether ``value`` may stand where the new ``State`` started with ``initial``."""
    if initial is None or value is None:
        return True
    if isinstance(value, numbers.Number) and isinstance(initial, numbers.Number):
        return True
    shared = set(type(value).__mro__) & set(type(initial).__mro__)
    return bool(shared - {object})


class _Skips:
    """What a snapshot or a restore left out, and why."""

    def __init__(self) -> None:
        self.items: list[dict[str, str]] = []

    def add(self, what: str, where: str, reason: str) -> None:
        self.items.append({"what": what, "where": where, "reason": reason})


def _dialog_problem(record: Any) -> Optional[str]:
    """Why the dialog behind ``record`` cannot come back; ``None`` when it can."""
    handle = record.handle
    if handle._outcome._future is not None:
        return "its result is awaited"
    # Thawed: an object the GC pacer froze, such as a widget built at start, is no referrer otherwise.
    with _thawed():
        referrers = gc.get_referrers(handle)
    for referrer in referrers:
        if referrer is record or isinstance(referrer, types.FrameType):
            continue
        # The dialog's own content keeps its handle.
        if isinstance(referrer, OverlayAware) and referrer._overlay_handle is handle:
            continue
        if isinstance(referrer, dict) and referrer.get("_overlay_handle") is handle:
            continue
        return "its handle is held"
    return None


class Restarter:
    """The agent's snapshot and restart for one run of the dev runner."""

    def __init__(
        self,
        directory: FilePath,
        project_root: FilePath,
        writes: Optional[HandlerWrites] = None,
        *,
        target: str = "app",
    ) -> None:
        """Bind the restarter to where it keeps the snapshot.

        Args:
            directory: The dev runner's ``.nuiitivet`` directory.
            project_root: The app's directory; only its classes are checked for shape.
            writes: What tells a running handler's writes apart.
            target: The app's file or module; each target has a snapshot of its own.
        """
        self._directory = directory
        self._target = target
        self._root = project_root.resolve()
        self._writes = writes
        self._start_windows: list[Any] = []
        self.mode: Optional[str] = None
        self.restore_report: Optional[dict[str, Any]] = None

    @property
    def path(self) -> FilePath:
        """Where the snapshot of this target is written."""
        digest = hashlib.sha1(self._target.encode("utf-8")).hexdigest()[:10]
        return self._directory / f"snapshot-{digest}.pickle"

    def started(self, app: Any) -> None:
        """Note the windows open once ``main()`` has returned; later ones are not snapshotted."""
        self._start_windows = list(app.windows)

    def snapshot(self, app: Any) -> dict[str, Any]:
        """Write the snapshot; return what it holds and what it left out. Runs on the UI thread."""
        skips = _Skips()
        shapes: dict[str, list[str]] = {}
        unfinished: dict[str, list[str]] = {}
        windows: list[dict[str, Any]] = []
        values = 0
        for window in self._start_windows:
            if window not in app.windows or getattr(window, "root", None) is None:
                windows.append({"root": None, "size": None, "states": {}})
                continue
            states: dict[Path, _Pickled] = {}
            taken = snapshot_states(window.root)
            for path, value in taken.items():
                rolled = self._writes.rollback(taken.states[path]) if self._writes is not None else None
                if rolled is not None:
                    value = rolled[0]
                pickled = value if isinstance(value, (_Pickled, _Unpicklable)) else _pickled(value, self._root)
                if isinstance(pickled, _Unpicklable):
                    skips.add("value", _where(path), pickled.reason)
                    continue
                states[path] = pickled
                if rolled is not None:
                    unfinished.setdefault(rolled[1], []).append(_where(path))
                values += 1
            windows.append(
                {"root": type(window.root).__name__, "size": [window.width, window.height], "states": states}
            )
        for window in app.windows:
            if window not in self._start_windows:
                skips.add("window", str(getattr(window, "id", "?")), "opened after start")
        routes = self._routes(app, skips, shapes)
        dialogs = self._dialogs(app, skips, shapes)
        report: dict[str, Any] = {
            "path": str(self.path),
            "values": values,
            "routes": len(routes),
            "dialogs": len(dialogs),
            "skipped": skips.items,
            "unfinished": [{"handler": name, "values": paths} for name, paths in unfinished.items()],
        }
        data = {
            "format": _FORMAT,
            "windows": windows,
            "routes": routes,
            "dialogs": dialogs,
            "shapes": shapes,
            "report": report,
        }
        self._directory.mkdir(parents=True, exist_ok=True)
        partial = self.path.with_suffix(".tmp")
        partial.write_bytes(pickle.dumps(data, protocol=pickle.HIGHEST_PROTOCOL))
        os.replace(partial, self.path)
        return report

    def _routes(self, app: Any, skips: _Skips, shapes: dict[str, list[str]]) -> list[dict[str, Any]]:
        navigator = app._main_window._navigator
        descriptors = navigator.snapshot_stack() if navigator is not None else []
        routes: list[dict[str, Any]] = []
        for index, descriptor in enumerate(descriptors):
            if descriptor is None:
                skips.add("route", str(index + 1), "pushed as a widget; the routes above it are lost too")
                break
            try:
                intent = _dumps(descriptor.intent, self._root, shapes)
            except Exception as exc:
                skips.add("route", descriptor.type_qualname, f"does not pickle: {type(exc).__name__}: {exc}")
                break
            routes.append({"intent": intent, "type": descriptor.type_qualname})
        return routes

    def _dialogs(self, app: Any, skips: _Skips, shapes: dict[str, list[str]]) -> list[dict[str, Any]]:
        overlay = app._main_window._overlay
        records = overlay._intent_records() if overlay is not None else []
        dialogs: list[dict[str, Any]] = []
        for record in records:
            kind = type_qualname(type(record.intent))
            problem = _dialog_problem(record)
            if problem is not None:
                skips.add("dialog", kind, problem)
                continue
            try:
                dialogs.append(
                    {
                        "intent": _dumps(record.intent, self._root, shapes),
                        "replay": _dumps(record.replay, self._root, shapes),
                        "type": kind,
                    }
                )
            except Exception as exc:
                skips.add("dialog", kind, f"does not pickle: {type(exc).__name__}: {exc}")
        return dialogs

    def request(self, fresh: bool) -> dict[str, Any]:
        """Ask for a restart once the app has closed; return what the new process will do."""
        restore = not fresh and self.path.is_file()
        self.mode = "restore" if restore else "fresh"
        result: dict[str, Any] = {"restarting": True, "restore": restore}
        if not fresh and not restore:
            result["note"] = "No snapshot was taken; the app starts clean."
        return result

    def ended(self, error: Optional[BaseException]) -> bool:
        """Settle the snapshot once the app's loop has ended; return whether to restart.

        A requested restart happens whatever ended the loop, and keeps the
        snapshot. Otherwise a close, an interrupt or ``SystemExit`` deletes it,
        and a crash keeps it for a start and a restart once the code is fixed.

        Args:
            error: What the loop raised, or ``None``.
        """
        if self.mode is not None:
            return True
        if error is None or not isinstance(error, Exception):
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                pass
        return False

    def restoring(self) -> "_Restore":
        """Load the snapshot for a run that restores it."""
        return _Restore(self, self.path, self._root)


class _Restore:
    """A snapshot being restored into the windows ``main()`` builds."""

    def __init__(self, owner: Restarter, path: FilePath, root: FilePath) -> None:
        self._owner = owner
        self._root = root
        self._skips = _Skips()
        self._matched: set[tuple[int, Path]] = set()
        self._routes = 0
        self._dialogs = 0
        try:
            data = pickle.loads(path.read_bytes())
            if data.get("format") != _FORMAT:
                raise ValueError(f"snapshot format {data.get('format')!r}")
        except Exception as exc:
            self._skips.add("snapshot", str(path), f"cannot be read: {type(exc).__name__}: {exc}")
            data = {"windows": [], "routes": [], "dialogs": [], "shapes": {}, "report": {}}
        self._data = data
        self._shapes: dict[str, list[str]] = data["shapes"]
        self._windows: list[dict[Path, Any]] = [self._decode_states(window) for window in data["windows"]]

    def _decode(
        self, data: bytes, what: str, where: str, shapes: Optional[dict[str, list[str]]] = None
    ) -> tuple[bool, Any]:
        shapes = self._shapes if shapes is None else shapes
        unpickler = _Unpickler(data)
        try:
            value = unpickler.load()
        except Exception as exc:
            self._skips.add(what, where, f"cannot be rebuilt: {type(exc).__name__}: {exc}")
            return False, None
        app_classes = {cls for cls in unpickler.classes if _is_app_class(cls, self._root)}
        if app_classes:
            for obj in _objects(value):
                if type(obj) not in app_classes:
                    continue
                problem = _shape_problem(obj, shapes.get(type_qualname(type(obj))), self._root)
                if problem is not None:
                    self._skips.add(what, where, problem)
                    return False, None
        return True, value

    def _decode_states(self, window: dict[str, Any]) -> dict[Path, Any]:
        decoded: dict[Path, Any] = {}
        for path, pickled in window["states"].items():
            ok, value = self._decode(pickled.data, "value", _where(path), pickled.shapes)
            if ok:
                decoded[path] = value
        return decoded

    def mounting(self) -> Any:
        """The block ``main()`` runs in, writing each window's values as its widgets mount."""
        snapshots = [
            (window["root"] or "", states, self._admit(index))
            for index, (window, states) in enumerate(zip(self._data["windows"], self._windows))
        ]
        return restoring_roots_at_mount(snapshots)

    def _admit(self, window: int) -> Callable[[Path, MutableStateBase, Any], bool]:
        return lambda path, state, value: self._admits(window, path, state, value)

    def _admits(self, window: int, path: Path, state: MutableStateBase, value: Any) -> bool:
        self._matched.add((window, path))
        initial = state._value if isinstance(state, _StateValue) else None
        if _types_agree(value, initial):
            return True
        self._skips.add(
            "value", _where(path), f"holds {type(value).__name__}; the State now starts with {type(initial).__name__}"
        )
        return False

    def show(self, app: Any) -> None:
        """Push the routes and show the dialogs again; inside :meth:`mounting`, so their widgets mount restored."""
        self._routes = self._restore_routes(app)
        self._dialogs = self._restore_dialogs(app)

    def finish(self, app: Any, roots: Sequence[tuple[Any, Any]]) -> dict[str, Any]:
        """Restore what the mount did not, then the window sizes; return the report."""
        values = 0
        for index, (root, written) in enumerate(roots):
            values += restore_states(root, self._windows[index], written, self._admit(index))
        start_windows = list(app.windows)
        for window, saved in zip(start_windows, self._data["windows"]):
            if saved["size"] is not None:
                window.width, window.height = saved["size"]
        unmatched = [
            _where(path)
            for index, states in enumerate(self._windows)
            for path in states
            if (index, path) not in self._matched
        ]
        # The dev runner keeps this object: a later save would count the values in it.
        self._windows = []
        report = {
            "restored": {"values": values, "routes": self._routes, "dialogs": self._dialogs},
            "skipped": self._skips.items,
            "not_on_screen": unmatched,
            "snapshot": self._data["report"],
        }
        self._owner.restore_report = report
        return report

    def _restore_routes(self, app: Any) -> int:
        from nuiitivet.navigation.navigator import _PushDescriptor

        navigator = app._main_window._navigator
        descriptors: list[Optional[_PushDescriptor]] = []
        for route in self._data["routes"]:
            ok, intent = self._decode(route["intent"], "route", route["type"])
            if not ok:
                break
            descriptors.append(_PushDescriptor(intent=intent, type_qualname=route["type"]))
        if navigator is None or not descriptors:
            return 0
        try:
            return int(navigator.restore_stack(descriptors))
        except Exception as exc:
            self._skips.add("route", self._data["routes"][0]["type"], f"cannot be shown: {type(exc).__name__}: {exc}")
            return 0

    def _restore_dialogs(self, app: Any) -> int:
        overlay = app._main_window._overlay
        shown = 0
        for dialog in self._data["dialogs"]:
            ok, intent = self._decode(dialog["intent"], "dialog", dialog["type"])
            if not ok or overlay is None:
                continue
            ok, replay = self._decode(dialog["replay"], "dialog", dialog["type"])
            if not ok:
                continue
            try:
                replay(overlay, intent)
            except Exception as exc:
                self._skips.add("dialog", dialog["type"], f"cannot be shown: {type(exc).__name__}: {exc}")
                continue
            shown += 1
        return shown


def report_lines(report: dict[str, Any]) -> list[str]:
    """The console lines for a restore report."""
    restored = report["restored"]
    lines = [
        f"restored {restored['values']} value(s), {restored['routes']} route(s), "
        f"{restored['dialogs']} dialog(s) from the snapshot."
    ]
    snapshot = report.get("snapshot") or {}
    for item in [*snapshot.get("skipped", []), *report["skipped"]]:
        lines.append(f"skipped {item['what']} {item['where']}: {item['reason']}.")
    for work in snapshot.get("unfinished", []):
        lines.append(f"rolled back what {work['handler']} wrote while it ran: {', '.join(work['values'])}.")
    return lines


def wait_for_previous() -> None:
    """On Windows, wait until the process this one replaces has ended."""
    pid = os.environ.pop(AFTER_PID_ENV, None)
    if not pid:
        return
    from .client import _pid_alive

    # The old process exits right after it starts this one, so the wait is short.
    while _pid_alive(int(pid)):
        time.sleep(0.05)


def take_restore_request() -> bool:
    """Whether this process was started by a restart that restores; the request is consumed."""
    return os.environ.pop(RESTORE_ENV, None) == "1"


def relaunch(runner_args: Sequence[str], *, restore: bool, cwd: str) -> NoReturn:
    """End this process as a normal exit does, and run the dev runner again with ``runner_args`` from ``cwd``.

    On macOS and Linux the new runner replaces this process and keeps its pid
    and its output. On Windows it is a new process, which waits for this one
    to end.
    """
    env = dict(os.environ)
    env.pop(RESTORE_ENV, None)
    if restore:
        env[RESTORE_ENV] = "1"
    flags: list[str] = getattr(subprocess, "_args_from_interpreter_flags")()
    argv = [sys.executable, *flags, "-m", "nuiitivet.dev", *runner_args]
    getattr(atexit, "_run_exitfuncs")()
    # The runner's arguments may name the app by a path relative to where it started.
    os.chdir(cwd)
    sys.stdout.flush()
    sys.stderr.flush()
    if sys.platform == "win32":
        env[AFTER_PID_ENV] = str(os.getpid())
        subprocess.Popen(argv, env=env)
        os._exit(0)
    os.execve(sys.executable, argv, env)
