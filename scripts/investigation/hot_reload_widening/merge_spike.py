"""Spike: re-execute a module as today, then fold the new classes and functions into the old objects.

The old class object stays the one every importer and instance holds; it takes the new
methods and attributes. A class whose generated layer (metaclass, bases, slots, dataclass
fields, enum members, namedtuple fields, protocol members) changed is refused and left as
today: the module name points at the new class and old instances are stale.

An importer is re-executed only when it binds, by ``from m import NAME``, a name whose
object did not keep its identity.

Also reported (notes): a patched or merged function that is running right now (a live
frame on a thread's stack, or a suspended generator or coroutine), and a patched
``__init__`` of a class that has living instances.
"""

from __future__ import annotations

import __future__
import abc
import ast
import dataclasses
import enum
import gc
import importlib
import importlib.util
import os
import sys
import types
import weakref
from pathlib import Path
from typing import Any, Optional

from nuiitivet.dev import reloader as reloader_module
from nuiitivet.dev.patcher import Unpatchable, count_instances, patch_bodies
from nuiitivet.dev.reloader import Reloader, ReloadResult, _read_source, _refetch_factory

_SIMPLE = (int, float, complex, str, bytes, bool, type(None), tuple, frozenset)


def _functions_in(value: Any) -> list[types.FunctionType]:
    """The plain functions a class-dict value is or wraps."""
    found: list[types.FunctionType] = []
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, types.FunctionType):
            found.append(item)
            wrapped = getattr(item, "__wrapped__", None)
            if wrapped is not None:
                stack.append(wrapped)
        elif isinstance(item, (staticmethod, classmethod)):
            stack.append(item.__func__)
        elif isinstance(item, property):
            stack.extend(f for f in (item.fget, item.fset, item.fdel) if f is not None)
        elif hasattr(item, "__wrapped__"):
            stack.append(item.__wrapped__)
    return found


def _user_defined(value: Any, filename: str) -> bool:
    return any(f.__code__.co_filename == filename for f in _functions_in(value))


def _fingerprint(cls: type) -> tuple:
    """The generated layer: what the class's creation computed and an in-place fold cannot recompute."""
    fields: Any = None
    if dataclasses.is_dataclass(cls):
        params = cls.__dataclass_params__
        fields = (
            repr(params),
            tuple(
                (f.name, repr(f.type), repr(f.default), repr(f.default_factory), f.init, f.kw_only)
                for f in dataclasses.fields(cls)
            ),
        )
    members = None
    if isinstance(cls, enum.EnumMeta):
        members = tuple((name, repr(member.value)) for name, member in cls.__members__.items())
    return (
        type(cls).__qualname__,
        repr(cls.__dict__.get("__slots__")),
        fields,
        members,
        getattr(cls, "_fields", None) if issubclass(cls, tuple) else None,
        repr(sorted(getattr(cls, "__protocol_attrs__", ()) or ())),
    )


def _skip_key(cls: type, key: str, value: Any, filename: str) -> bool:
    """Keys the fold leaves alone: anything the user's source did not write directly."""
    if _user_defined(value, filename):
        return False
    if key.startswith("__") and key.endswith("__"):
        return True
    if key.startswith("_") and key.endswith("_"):
        return True
    if isinstance(cls, enum.EnumMeta) and key in cls._member_map_:
        return True
    if isinstance(value, types.MemberDescriptorType):
        return True
    return False


def _rebind_class_cells(value: Any, new_cls: type, old_cls: type) -> None:
    for function in _functions_in(value):
        if function.__closure__ is None:
            continue
        for name, cell in zip(function.__code__.co_freevars, function.__closure__):
            if name == "__class__" and cell.cell_contents is new_cls:
                cell.cell_contents = old_cls


def _transplant(old: types.FunctionType, new: types.FunctionType) -> bool:
    """Give ``old`` the behaviour of ``new`` in place, so every holder of ``old`` sees it."""
    if old.__code__.co_freevars != new.__code__.co_freevars:
        return False
    if old.__closure__ is not None and new.__closure__ is not None:
        for name, old_cell, new_cell in zip(old.__code__.co_freevars, old.__closure__, new.__closure__):
            if name != "__class__":
                return False
    old.__code__ = new.__code__
    old.__defaults__ = new.__defaults__
    old.__kwdefaults__ = new.__kwdefaults__
    old.__annotations__ = new.__annotations__
    old.__doc__ = new.__doc__
    return True


def fold_class(old: type, new: type, filename: str, unchanged: frozenset[str] = frozenset()) -> None:
    for key, value in list(new.__dict__.items()):
        if _skip_key(new, key, value, filename):
            continue
        if key in unchanged and key in old.__dict__ and not _user_defined(value, filename):
            continue
        _rebind_class_cells(value, new, old)
        current = old.__dict__.get(key)
        if isinstance(current, types.FunctionType) and isinstance(value, types.FunctionType):
            if _transplant(current, value):
                continue
        setattr(old, key, value)
        set_name = getattr(type(value), "__set_name__", None)
        if set_name is not None:
            set_name(value, old, key)
    for key, value in list(old.__dict__.items()):
        if key in new.__dict__ or _skip_key(old, key, value, filename):
            continue
        delattr(old, key)
    if isinstance(old, abc.ABCMeta):
        abc.update_abstractmethods(old)


def _from_imports(name: str, filename: str, source: str) -> dict[str, set[str]]:
    """Per module, the names ``name`` binds from it with ``from m import NAME`` (``*`` for a star import)."""
    package = name if Path(filename).name == "__init__.py" else name.rpartition(".")[0]
    found: dict[str, set[str]] = {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = importlib.util.resolve_name("." * node.level + base, package)
            found.setdefault(base, set()).update(alias.name for alias in node.names)
    return found


def _running_codes() -> set[types.CodeType]:
    codes: set[types.CodeType] = set()
    for frame in sys._current_frames().values():
        while frame is not None:
            codes.add(frame.f_code)
            frame = frame.f_back
    for obj in gc.get_objects():
        if isinstance(obj, (types.GeneratorType, types.CoroutineType, types.AsyncGeneratorType)):
            frame = getattr(obj, "gi_frame", None) or getattr(obj, "cr_frame", None) or getattr(obj, "ag_frame", None)
            if frame is not None:
                codes.add(frame.f_code)
    return codes


class MergingReloader(Reloader):
    def _apply(self, old_factory: Optional[Any], before_apply: Optional[Any] = None) -> ReloadResult:
        self.last = result = ReloadResult()
        result.notes = []  # type: ignore[attr-defined]
        files = self._files()
        sources: dict[str, str] = {}
        for name, filename in files.items():
            source = _read_source(filename)
            if source is None:
                continue
            if source != self._ran.get(name):
                sources[name] = source
        result.changed = sorted(sources)
        running_before = _running_codes()
        codes_before = {
            name: {f: f.__code__ for f in gc.get_objects() if isinstance(f, types.FunctionType)
                   and f.__code__.co_filename == files[name]}
            for name in sources
        }

        edited = {name for name in sources if not self._only_bodies_differ(name, sources[name])}
        for name in sorted(set(sources) - edited):
            try:
                patch_bodies(sys.modules[name], self._ran[name] or "", sources[name])
            except (Unpatchable, ValueError):
                edited.add(name)
            else:
                self._ran[name] = sources[name]
                result.patched.append(name)

        order = self._with_importers(edited, files)
        from_imports = {
            name: _from_imports(name, files[name], _read_source(files[name]) or "") for name in order
        }
        lost: dict[str, set[str]] = {}
        for name in order:
            if name not in edited:
                binds = from_imports[name]
                if not any(binds.get(dep, set()) & (names | {"*"}) for dep, names in lost.items()):
                    continue
            lost[name] = self._reexecute_and_fold(name, files[name], result)
        result.edited = sorted(edited)

        # Notes: code that already ran or is running keeps its old behaviour.
        for name, before in codes_before.items():
            for function, old_code in before.items():
                new_code = function.__code__
                if new_code is old_code or _same_behaviour(old_code, new_code):
                    continue
                if old_code in running_before:
                    result.notes.append(f"{function.__qualname__} is running; the edit applies from its next call")
                if function.__name__ == "__init__":
                    owner = sys.modules[name]
                    cls = getattr(owner, function.__qualname__.rsplit(".", 1)[0], None)
                    if isinstance(cls, type) and count_instances([weakref.ref(cls)]).get(cls):
                        result.notes.append(f"{function.__qualname__} already ran for living instances")
        if old_factory is not None:
            result.new_factory = _refetch_factory(old_factory)
        return result

    def _reexecute_and_fold(self, name: str, filename: str, result: ReloadResult) -> set[str]:
        """Re-execute ``name`` statement by statement, folding each class as soon as its statement ran."""
        module = sys.modules[name]
        namespace = vars(module)
        before = dict(namespace)
        old_source = self._ran.get(name) or ""
        self._ran[name] = None
        source = _read_source(filename) or ""
        tree = ast.parse(source, filename)
        flags = 0
        for stmt in tree.body:
            if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
                for alias in stmt.names:
                    flags |= getattr(__future__, alias.name).compiler_flag
        old_attrs = _class_attr_dumps(old_source)
        new_attrs = _class_attr_dumps(source)
        refused: list[weakref.ref[type]] = []
        lost: set[str] = set()
        settled: dict[str, int] = {}
        result.reloaded.append(name)
        for stmt in tree.body:
            code = compile(ast.Module(body=[stmt], type_ignores=[]), filename, "exec", flags=flags, dont_inherit=True)
            exec(code, namespace)
            for key, new in list(namespace.items()):
                if settled.get(key) == id(new):
                    continue
                old = before.get(key, _MISSING)
                if old is _MISSING or old is new:
                    settled[key] = id(new)
                    continue
                kept = self._keep(name, filename, key, old, new, old_attrs, new_attrs, refused)
                if kept is None:
                    lost.add(key)
                    settled[key] = id(new)
                else:
                    namespace[key] = kept
                    lost.discard(key)
                    settled[key] = id(kept)
        self._ran[name] = source
        lost |= set(before) - set(namespace)
        result.replaced[name] = refused
        return lost

    def _keep(self, name, filename, key, old, new, old_attrs, new_attrs, refused):
        """The old object, updated, when it can stand for ``new``; None when ``new`` replaces it."""
        if isinstance(old, type) and isinstance(new, type) and old.__module__ == name == new.__module__:
            if _fingerprint(old) == _fingerprint(new) and old.__bases__ == new.__bases__:
                a, b = old_attrs.get(old.__qualname__, {}), new_attrs.get(new.__qualname__, {})
                unchanged = frozenset(k for k in b if a.get(k) == b[k])
                fold_class(old, new, filename, unchanged)
                return old
            refused.append(weakref.ref(old))
            return None
        if isinstance(old, types.FunctionType) and isinstance(new, types.FunctionType) and \
                old.__code__.co_filename == filename == new.__code__.co_filename:
            return old if _transplant(old, new) else None
        if isinstance(old, _SIMPLE) and type(old) is type(new) and old == new:
            return old
        return None


def _class_attr_dumps(source: str) -> dict[str, dict[str, str]]:
    """Per top-level class, each attribute assigned by a plain statement in its body, with that statement's dump."""
    found: dict[str, dict[str, str]] = {}
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return found
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        attrs: dict[str, str] = {}
        for stmt in node.body:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                attrs[stmt.targets[0].id] = ast.dump(stmt)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                attrs[stmt.target.id] = ast.dump(stmt)
        found[node.name] = attrs
    return found


_MISSING = object()


def _same_behaviour(a: types.CodeType, b: types.CodeType) -> bool:
    """Equal but for line numbers."""
    return a.replace(co_firstlineno=1, co_linetable=b"") == b.replace(co_firstlineno=1, co_linetable=b"")


if __name__ == "__main__":
    import edit_catalog

    base = {r["case"].key: r for r in edit_catalog.run_all()}
    spike = edit_catalog.run_all(MergingReloader)
    width = max(len(k) for k in base)
    print(f"{'case':<{width}}  {'today':<11}  {'spike':<11}  re-executed (spike) / stale (spike) / notes")
    for r in spike:
        key = r["case"].key
        stale = ", ".join(f"{k} x{v}" for k, v in sorted(r["stale"].items())) or "-"
        print(f"{key:<{width}}  {base[key]['outcome']:<11}  {r['outcome']:<11}  "
              f"{','.join(r['reloaded']) or '-'} / {stale} / {'; '.join(r['notes']) or '-'}")
