"""Re-execute a user module while its living classes and functions keep their identity.

Each class and def statement of the module is followed by a fold into the object
the name held before. Statements after it, the module's importers and every
living instance then see one class, which carries the new definition.
"""

from __future__ import annotations

import abc
import ast
import dataclasses
import enum
import linecache
import typing
import weakref
from dataclasses import dataclass
from types import CodeType, FunctionType, MemberDescriptorType, ModuleType
from typing import Any, Iterator, Optional, cast

from nuiitivet.widgeting.view_model import ViewModel

# The metaclasses whose classes the fold knows how to update; any other one may keep a generated layer the fold misses.
_FOLDABLE_METACLASSES = frozenset({type, abc.ABCMeta, enum.EnumMeta, type(typing.Protocol), type(ViewModel)})
_CLASS_DECORATORS = frozenset({"dataclass", "dataclasses.dataclass"})
# A method under any other decorator may be held by what the decorator registered it with.
_METHOD_DECORATORS = frozenset({"staticmethod", "classmethod", "property"})
_ACCESSOR_DECORATORS = frozenset({"setter", "getter", "deleter"})
# The modules whose ``__init_subclass__`` keeps no reference to the new class.
_PLAIN_HOOK_MODULES = frozenset({"builtins", "abc", "enum", "typing", "collections"})
_SIMPLE = (int, float, complex, str, bytes, bool, type(None), tuple, frozenset)
# Computed by the metaclass from the members, so the new class's copy is the right one.
_RECOMPUTED = ("__protocol_attrs__", "__non_callable_proto_members__")
# What ``@dataclass`` writes into the class from its fields.
_DATACLASS_GENERATED = (
    "__init__",
    "__repr__",
    "__eq__",
    "__hash__",
    "__lt__",
    "__le__",
    "__gt__",
    "__ge__",
    "__setattr__",
    "__delattr__",
    "__replace__",
    "__match_args__",
    "__dataclass_fields__",
    "__dataclass_params__",
)
_HOOK = "__nuiitivet_fold__"
_MISSING: Any = object()


def reexecute(
    module: ModuleType,
    old_source: str,
    source: str,
    replaced: list["weakref.ref[type]"],
    rewritten: list[tuple[FunctionType, CodeType]],
) -> set[str]:
    """Execute ``source`` in ``module``'s namespace; each class and function keeps its living object when it can.

    A class keeps its object when its metaclass and class decorators are ones
    the fold knows, no base registers it on creation, and its generated layer
    is unchanged: bases, ``__slots__``, Enum members, dataclass parameters
    and fields, NamedTuple fields. The object then takes the new methods and
    attributes. Two dataclass field changes are folded: a changed default,
    and an added field with a plain default, which an object made before
    the save reads from the class.
    A function without a decorator keeps its object and takes the new code. A
    member whose statement did not change, and reads no module name whose
    statement changed, keeps its object. A name the new source no longer binds
    stays bound.

    Args:
        module: The user module to re-execute.
        old_source: The source the module last ran with. Empty when unknown.
        source: The saved source.
        replaced: Each old class a new class replaced is appended as it
            happens, so the list is filled as far as the execution got when
            it raised.
        rewritten: Each kept function is appended with the code it ran
            before, as it happens.

    Returns:
        The names whose object changed: a replaced class, any other value but
        an equal literal, a name the module deleted.

    Raises:
        Exception: Whatever the module raised.
    """
    filename = str(module.__file__)
    folder = _Folder(module, old_source, source, replaced, rewritten)
    code = compile(_instrument(ast.parse(source, filename)), filename, "exec", dont_inherit=True)
    namespace = vars(module)
    namespace[_HOOK] = folder.fold
    try:
        exec(code, namespace)
    finally:
        namespace.pop(_HOOK, None)
        linecache.checkcache(filename)
    return folder.lost()


@dataclass(frozen=True)
class _Member:
    """A name a body binds.

    Attributes:
        dump: The statement that binds the name, without its line numbers.
        reads: The names the statement reads when it runs.
        plain_decorators: Whether the class or def that binds the name carries
            only decorators the fold knows. True for any other statement.
    """

    dump: str
    reads: frozenset[str]
    plain_decorators: bool


class _Folder:
    """One re-execution: the namespace before it, the members each source wrote, the classes replaced."""

    def __init__(
        self,
        module: ModuleType,
        old_source: str,
        source: str,
        replaced: list["weakref.ref[type]"],
        rewritten: list[tuple[FunctionType, CodeType]],
    ) -> None:
        self._module_name = module.__name__
        self._filename = str(module.__file__)
        self._namespace = vars(module)
        self._before = dict(self._namespace)
        old_top, self._old_members = _members_of(old_source)
        new_top, self._new_members = _members_of(source)
        self._restated = {name for name, member in new_top.items() if old_top.get(name, member).dump != member.dump}
        self._replaced = replaced
        self._rewritten = rewritten
        # A dataclass whose fields changed: a subclass elsewhere made its own fields from the old ones.
        self._reshaped: set[str] = set()

    def fold(self, name: str, plain_decorators: bool) -> None:
        """Point ``name`` back at its old object when that object can stand for the new one.

        Runs right after the statement that bound ``name``.
        """
        old = self._before.get(name, _MISSING)
        new = self._namespace.get(name, _MISSING)
        if old is _MISSING or old is new:
            return
        if isinstance(old, type) and isinstance(new, type):
            reshaped = _dataclass_fields(old) != _dataclass_fields(new)
            if self._keep_class(old, new, plain_decorators):
                self._namespace[name] = old
                if reshaped:
                    self._reshaped.add(name)
        elif (
            plain_decorators
            and self._own_function(old)
            and self._own_function(new)
            and _transplant(old, new, self._rewritten)
        ):
            self._namespace[name] = old

    def lost(self) -> set[str]:
        """The names whose object changed; an equal literal is put back first.

        A dunder such as ``__annotate__`` is the interpreter's, and is left out.
        A kept dataclass whose fields changed counts as changed: what
        inherits its fields has to be made again.
        """
        lost = {key for key in set(self._before) - set(self._namespace) if not _is_dunder(key)}
        lost |= self._reshaped
        for key, value in self._namespace.items():
            old = self._before.get(key, _MISSING)
            if old is _MISSING or old is value or _is_dunder(key):
                continue
            if _equal_literal(old, value):
                self._namespace[key] = old
            else:
                lost.add(key)
        return lost

    def _own_function(self, value: object) -> bool:
        return isinstance(value, FunctionType) and value.__code__.co_filename == self._filename

    def _keep_class(self, old: type, new: type, plain_decorators: bool) -> bool:
        """Fold ``new`` into ``old`` when it is safe; otherwise record ``old`` as replaced."""
        if old.__module__ != self._module_name or old.__qualname__ != new.__qualname__:
            return False
        if not plain_decorators or not _same_layer(old, new):
            self._replaced.append(weakref.ref(old))
            return False
        self._fold_members(old, new)
        return True

    def _fold_members(self, old: type, new: type) -> None:
        old_written = self._old_members.get(old.__qualname__, {})
        new_written = self._new_members.get(new.__qualname__, {})
        changed = self._changed_names()
        for key, member in new_written.items():
            if _generated(new, key):
                continue
            if key not in new.__dict__:
                if key in old.__dict__ and not _generated(old, key):
                    delattr(old, key)
                continue
            unchanged = old_written.get(key) == member and not member.reads & changed
            self._fold_member(old, new, key, member, unchanged)
        for key in old_written.keys() - new_written.keys():
            if key in old.__dict__ and not _generated(old, key):
                delattr(old, key)
        _fold_implicit_hash(old, new, old_written, new_written)
        _fold_dataclass_methods(old, new, new_written)
        old.__doc__ = new.__doc__
        _copy_annotations(old, new)
        for key in _RECOMPUTED:
            if key in new.__dict__:
                setattr(old, key, new.__dict__[key])
        if isinstance(old, abc.ABCMeta):
            abc.update_abstractmethods(cast(Any, old))

    def _fold_member(self, old: type, new: type, key: str, member: _Member, unchanged: bool) -> None:
        value = new.__dict__[key]
        current = old.__dict__.get(key, _MISSING)
        if isinstance(value, type) and isinstance(current, type) and value.__qualname__ == f"{new.__qualname__}.{key}":
            if self._keep_class(current, value, member.plain_decorators):
                return
        elif not member.plain_decorators:
            pass  # the new object is the one the decorator registered
        elif current is not _MISSING and _transplant_member(current, value, self._rewritten):
            return
        elif unchanged and current is not _MISSING and not isinstance(value, _SIMPLE):
            return
        _repoint_class_cells(value, new, old)
        setattr(old, key, value)
        set_name = getattr(type(value), "__set_name__", None)
        if set_name is not None:
            set_name(value, old, key)

    def _changed_names(self) -> set[str]:
        """The module names whose statement changed, or that the execution so far rebound to a different object."""
        rebound = {
            key
            for key, value in self._namespace.items()
            if key in self._before and self._before[key] is not value and not _equal_literal(self._before[key], value)
        }
        return rebound | self._restated


def _same_layer(old: type, new: type) -> bool:
    """Whether ``new`` can be folded into ``old``: a known metaclass, the same bases, the same generated layer."""
    return (
        type(old) is type(new)
        and type(new) in _FOLDABLE_METACLASSES
        and old.__bases__ == new.__bases__
        and not _registered_on_creation(new)
        and _generated_layer(old) == _generated_layer(new)
        and _dataclass_fields_fold(old, new)
    )


def _registered_on_creation(cls: type) -> bool:
    """Whether a base's ``__init_subclass__`` may have kept the new class, which the fold would leave behind."""
    return any(
        "__init_subclass__" in vars(base) and base.__module__ not in _PLAIN_HOOK_MODULES for base in cls.__mro__[1:]
    )


def _generated_layer(cls: type) -> tuple[Any, ...]:
    """What creating the class computed from its body, which updating the class's dict cannot recompute."""
    own = cls.__dict__
    fields = own.get("__dataclass_fields__")
    members = None
    if isinstance(cls, enum.EnumMeta):
        enum_members: dict[str, Any] = dict(cast(Any, cls).__members__)
        members = tuple((name, repr(member._value_)) for name, member in enum_members.items())
    return (
        repr(own.get("__slots__")),
        None if fields is None else repr(own.get("__dataclass_params__")),
        members,
        own.get("_fields"),
        repr(own.get("_field_defaults")),
    )


def _dataclass_fields_fold(old: type, new: type) -> bool:
    """Whether the fields of ``new`` can replace those of ``old`` on the objects ``old`` made.

    Each old field stays, in its order, with its type and its flags; only its
    default may change. A field added has a plain default, which an old object
    reads from the class.
    """
    old_fields: Any = old.__dict__.get("__dataclass_fields__")
    new_fields: Any = new.__dict__.get("__dataclass_fields__")
    if old_fields is None or new_fields is None:
        return old_fields is None and new_fields is None
    if [name for name in new_fields if name in old_fields] != list(old_fields):
        return False
    for name, field in new_fields.items():
        before = old_fields.get(name)
        if before is None:
            if field.default is dataclasses.MISSING or field.default_factory is not dataclasses.MISSING:
                return False
        elif _field_shape(before) != _field_shape(field):
            return False
    return True


def _dataclass_fields(cls: type) -> Optional[tuple[str, ...]]:
    fields: Any = cls.__dict__.get("__dataclass_fields__")
    return None if fields is None else tuple(repr(field) for field in fields.values())


def _field_shape(field: Any) -> tuple[Any, ...]:
    """A dataclass field without its default."""
    return (
        repr(field.type),
        field.init,
        field.repr,
        field.hash,
        field.compare,
        repr(field.metadata),
        field.kw_only,
        repr(getattr(field, "_field_type", None)),
    )


def _fold_dataclass_methods(old: type, new: type, new_written: dict[str, _Member]) -> None:
    """Give ``old`` what ``@dataclass`` generated for ``new``; a method the body wrote is the member fold's."""
    if "__dataclass_fields__" not in new.__dict__:
        return
    for key in _DATACLASS_GENERATED:
        if key in new_written:
            continue
        if key in new.__dict__:
            value = new.__dict__[key]
            # A frozen dataclass's ``__setattr__`` closes over its class as ``cls``.
            for function in _functions_in(value):
                for cell in function.__closure__ or ():
                    if cell.cell_contents is new:
                        cell.cell_contents = old
            setattr(old, key, value)
        elif key in old.__dict__:
            delattr(old, key)


def _generated(cls: type, key: str) -> bool:
    """Whether the class's creation, not the statement that names ``key``, made the value under ``key``."""
    value = cls.__dict__.get(key)
    if key == "__slots__" or isinstance(value, MemberDescriptorType):
        return True
    if isinstance(cls, enum.EnumMeta) and (key in cls._member_map_ or _is_sunder(key)):
        return True
    return key in cls.__dict__.get("_fields", ())


def _fold_implicit_hash(old: type, new: type, old_written: dict[str, _Member], new_written: dict[str, _Member]) -> None:
    """Follow the ``__hash__ = None`` that class creation adds beside an ``__eq__``."""
    if "__hash__" in new_written:
        return
    if "__hash__" in new.__dict__:
        setattr(old, "__hash__", new.__dict__["__hash__"])
    elif "__hash__" in old.__dict__ and "__hash__" not in old_written:
        delattr(old, "__hash__")


def _is_dunder(name: str) -> bool:
    return len(name) > 4 and name.startswith("__") and name.endswith("__")


def _is_sunder(name: str) -> bool:
    return len(name) > 2 and name[0] == name[-1] == "_" and name[1] != "_" and name[-2] != "_"


def _equal_literal(old: object, new: object) -> bool:
    # ``repr`` tells ``(1, 2)`` from ``(1.0, 2.0)`` and ``0.0`` from ``-0.0``, which ``==`` does not.
    return type(old) is type(new) and isinstance(old, _SIMPLE) and old == new and repr(old) == repr(new)


def _transplant(old: object, new: object, rewritten: list[tuple[FunctionType, CodeType]]) -> bool:
    """Give the function ``old`` the code, defaults and annotations of ``new``.

    Every holder of ``old`` then runs the new code. Refused when either is not
    a plain function, when they are two functions under one name (``b = a``),
    or when ``new`` closes over anything but its class: ``old``'s cells cannot
    be swapped. A function that takes the code is appended to ``rewritten``
    with the code it ran before.
    """
    if not _can_transplant(old, new):
        return False
    assert isinstance(old, FunctionType) and isinstance(new, FunctionType)
    rewritten.append((old, old.__code__))
    old.__code__ = new.__code__
    old.__defaults__ = new.__defaults__
    old.__kwdefaults__ = new.__kwdefaults__
    old.__doc__ = new.__doc__
    _copy_annotations(old, new)
    old.__dict__.clear()
    old.__dict__.update(new.__dict__)
    return True


def _can_transplant(old: object, new: object) -> bool:
    return (
        isinstance(old, FunctionType)
        and isinstance(new, FunctionType)
        and old.__qualname__ == new.__qualname__
        and old.__code__.co_freevars == new.__code__.co_freevars
        and all(name == "__class__" for name in new.__code__.co_freevars)
    )


def _transplant_member(current: object, value: object, rewritten: list[tuple[FunctionType, CodeType]]) -> bool:
    """Transplant a method into the living one.

    A plain function takes the new code itself. A ``staticmethod``, ``classmethod`` or ``property`` keeps its object,
    and the functions it wraps take the new code.
    """
    if isinstance(current, FunctionType):
        return _transplant(current, value, rewritten)
    if type(current) is not type(value):
        return False
    if isinstance(current, (staticmethod, classmethod)):
        return _transplant(current.__func__, cast(Any, value).__func__, rewritten)
    if isinstance(current, property):
        other = cast(property, value)
        pairs = [(current.fget, other.fget), (current.fset, other.fset), (current.fdel, other.fdel)]
        if not all((a is None and b is None) or _can_transplant(a, b) for a, b in pairs):
            return False
        for a, b in pairs:
            if a is not None:
                _transplant(a, b, rewritten)
        return True
    return False


def _copy_annotations(old: Any, new: Any) -> None:
    # From 3.14 annotations are evaluated lazily; copying the function that evaluates them evaluates nothing.
    annotate = getattr(new, "__annotate__", _MISSING)
    if annotate is not _MISSING:
        old.__annotate__ = annotate
    elif isinstance(new, type):
        old.__annotations__ = dict(new.__dict__.get("__annotations__", {}))
    else:
        old.__annotations__ = new.__annotations__


def _repoint_class_cells(value: object, new: type, old: type) -> None:
    """Point the ``__class__`` cell that ``super()`` reads at the class that is kept."""
    for function in _functions_in(value):
        for name, cell in zip(function.__code__.co_freevars, function.__closure__ or ()):
            if name == "__class__" and cell.cell_contents is new:
                cell.cell_contents = old


def _functions_in(value: object) -> Iterator[FunctionType]:
    """The plain functions a class member is or wraps."""
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, FunctionType):
            yield item
        if isinstance(item, (staticmethod, classmethod)):
            pending.append(item.__func__)
        elif isinstance(item, property):
            pending.extend(f for f in (item.fget, item.fset, item.fdel) if f is not None)
        wrapped = getattr(item, "__wrapped__", None) if not isinstance(item, type) else None
        if wrapped is not None:
            pending.append(wrapped)


def _instrument(tree: ast.Module) -> ast.Module:
    """Follow each class and def statement outside a function or class body with a call to the fold."""
    tree.body = _with_hooks(tree.body)
    return ast.fix_missing_locations(tree)


def _with_hooks(body: list[ast.stmt]) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in body:
        out.append(stmt)
        if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            plain = _plain_decorators(stmt) if isinstance(stmt, ast.ClassDef) else not stmt.decorator_list
            call = ast.Call(ast.Name(_HOOK, ast.Load()), [ast.Constant(stmt.name), ast.Constant(plain)], [])
            out.append(ast.copy_location(ast.Expr(call), stmt))
            continue
        for block in _blocks(stmt):
            block[:] = _with_hooks(block)
    return out


def _blocks(stmt: ast.stmt) -> Iterator[list[ast.stmt]]:
    """The statement lists a compound statement runs in the enclosing scope."""
    for field in ("body", "orelse", "finalbody"):
        block = getattr(stmt, field, None)
        if isinstance(block, list) and block and isinstance(block[0], ast.stmt):
            yield block
    for handler in getattr(stmt, "handlers", ()):
        yield handler.body
    for case in getattr(stmt, "cases", ()):
        yield case.body


def _plain_decorators(node: ast.AST) -> bool:
    """Whether every decorator of a class or a method is one the fold knows."""
    if isinstance(node, ast.ClassDef):
        return all(_decorator_name(d) in _CLASS_DECORATORS for d in node.decorator_list)
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return all(
            _decorator_name(d) in _METHOD_DECORATORS or _decorator_name(d).rpartition(".")[2] in _ACCESSOR_DECORATORS
            for d in node.decorator_list
        )
    return True


def _decorator_name(decorator: ast.expr) -> str:
    return ast.unparse(decorator.func if isinstance(decorator, ast.Call) else decorator)


def _members_of(source: str) -> tuple[dict[str, _Member], dict[str, dict[str, _Member]]]:
    """The names the module binds at its top level, and per class outside a function, by qualified name, its names."""
    classes: dict[str, dict[str, _Member]] = {}
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {}, classes

    def body_members(body: list[ast.stmt], qualname: Optional[str]) -> dict[str, _Member]:
        members: dict[str, _Member] = {}
        for stmt in body:
            dump, reads = ast.dump(stmt), _reads(stmt)
            for name, node in _bindings(stmt).items():
                members[name] = _Member(dump, reads, _plain_decorators(node) if node is not None else True)
                if isinstance(node, ast.ClassDef):
                    inner = node.name if qualname is None else f"{qualname}.{node.name}"
                    classes[inner] = body_members(node.body, inner)
        return members

    return body_members(tree.body, None), classes


def _bindings(stmt: ast.stmt) -> dict[str, Optional[ast.AST]]:
    """The names a statement binds in its own scope, each with the class or def that binds it, if one does."""
    found: dict[str, Optional[ast.AST]] = {}

    def visit(node: ast.AST) -> None:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            found[node.name] = node
            return
        if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            found.setdefault(node.id, None)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                found.setdefault((alias.asname or alias.name).split(".")[0], None)
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            found.setdefault(node.name, None)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            found.setdefault(node.rest, None)
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(stmt)
    return found


def _reads(stmt: ast.stmt) -> frozenset[str]:
    """The names a statement reads when it runs; a def's body runs later and is left out."""
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
        nodes: list[ast.AST] = [*stmt.decorator_list, *stmt.args.defaults]
        nodes += [d for d in stmt.args.kw_defaults if d is not None]
    elif isinstance(stmt, ast.ClassDef):
        nodes = [*stmt.decorator_list, *stmt.bases, *stmt.keywords]
    else:
        nodes = [stmt]
    return frozenset(
        n.id for node in nodes for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
    )
