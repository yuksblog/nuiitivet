"""Enforce the public import policy.

Invariants:
1. Every symbol in ``nuiitivet.material.__all__`` is actually reachable.
2. Every core symbol (``nuiitivet.__all__``) is re-exported from the design
   system root ``nuiitivet.material``.
3. ``__all__`` lists contain no duplicates.
4. Samples import *only* ``import nuiitivet.material as nv`` — no deep imports.
5. A class that a root class's ``__init__`` or a root function takes is
   reachable from the root, itself or a subclass.
6. Importing either root imports no matplotlib; a name the core root binds on
   first access is the same object on the design system root.
7. A type checker reads every name of either root's ``__all__``: an import binds
   each, and ``__all__`` is written in forms mypy and pyright read.

Invariant 4 binds application code — ``samples/`` here, and apps in the wild. The
suite deliberately does not follow it: a test imports from the module that
*defines* the symbol (``from nuiitivet.layout.column import Column``), so that
moving a symbol breaks the test that owns it, and so that a broken re-export is
distinguishable from a broken widget. ``nv`` appears in a test only where the
public surface is itself what is asserted on — this file, and the namespace-alias
tests next to it.
"""
from __future__ import annotations

import ast
import builtins
import functools
import importlib
import importlib.util
import inspect
import pathlib
import sys
import types
import typing
from collections.abc import Callable, Iterator

import pytest

import nuiitivet as core
import nuiitivet.material as md

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SAMPLES = _ROOT / "samples"


def test_material_all_symbols_resolve() -> None:
    unresolved = [name for name in md.__all__ if not hasattr(md, name)]
    assert unresolved == [], f"material.__all__ names that do not resolve: {unresolved}"


def test_material_dir_names_resolve() -> None:
    """Every name in ``dir(md)`` resolves.

    ``__dir__`` includes the lazy-export table, whose entries can go stale
    without appearing in ``__all__`` — so this sweep, not the ``__all__``
    check above, is what catches a stale entry.
    """
    unresolved: list[str] = []
    for name in dir(md):
        try:
            getattr(md, name)
        except Exception as exc:  # noqa: BLE001 — report all, fail once
            unresolved.append(f"{name}: {type(exc).__name__}: {exc}")
    assert unresolved == [], "dir(nuiitivet.material) names that do not resolve:\n" + "\n".join(
        unresolved
    )


def test_core_all_symbols_resolve() -> None:
    unresolved = [name for name in core.__all__ if not hasattr(core, name)]
    assert unresolved == [], f"nuiitivet.__all__ names that do not resolve: {unresolved}"


def test_material_reexports_every_core_symbol() -> None:
    missing = [name for name in core.__all__ if not hasattr(md, name)]
    assert missing == [], (
        "Material root must re-export every core symbol; missing: " + ", ".join(missing)
    )


def _is_type_checking_block(node: ast.stmt) -> bool:
    return isinstance(node, ast.If) and ast.unparse(node.test) in ("TYPE_CHECKING", "_typing.TYPE_CHECKING")


def _static_imports(module: types.ModuleType) -> list[tuple[str, str, str]]:
    """``(module, name, bound as)`` of each name the module's top level or ``if TYPE_CHECKING:`` imports."""
    tree = ast.parse(inspect.getsource(module))
    statements = list(tree.body)
    for node in tree.body:
        if _is_type_checking_block(node):
            statements.extend(node.body)  # type: ignore[attr-defined]
    imports: list[tuple[str, str, str]] = []
    for node in statements:
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            source = importlib.util.resolve_name("." * node.level + node.module, module.__name__)
            imports.extend((source, alias.name, alias.asname or alias.name) for alias in node.names)
    return imports


@pytest.mark.parametrize("module", [core, md], ids=["nuiitivet", "nuiitivet.material"])
def test_an_import_binds_each_name_of_all(module: types.ModuleType) -> None:
    """A type checker reads a name's type from the import that binds it, never from a loop or ``__getattr__``."""
    bound = {
        bound_as: (source, name)
        for source, name, bound_as in _static_imports(module)
        if name != "__all__"
    }
    unbound = [name for name in module.__all__ if name not in bound]
    assert unbound == [], (
        f"{module.__name__}.__all__ names no import binds; add each to the import list near the top: {unbound}"
    )
    if any(name.startswith("Matplotlib") for name in module.__all__):
        pytest.importorskip("matplotlib")
    other = [
        bound_as
        for bound_as, (source, name) in bound.items()
        if bound_as in module.__all__
        and getattr(importlib.import_module(source), name) is not getattr(module, bound_as)
    ]
    assert other == [], f"Names a type checker reads as another object than the one bound at run time: {other}"


def test_material_imports_every_core_name_it_does_not_replace() -> None:
    """A name added to the core root's ``__all__`` fails here until the Material root imports it by name."""
    imported = {bound_as for source, name, bound_as in _static_imports(md) if source == "nuiitivet"} - {"__all__"}
    expected = set(core.__all__) - md._EXPORTS.keys()
    assert sorted(expected - imported) == [], "Import these from nuiitivet in nuiitivet/material/__init__.py"
    assert sorted(imported - expected) == [], "These are not core names Material leaves to the core root"


def test_mypy_and_pyright_each_read_every_name_of_material_all() -> None:
    """Both read the literal list; mypy the core root's names from an import, pyright from ``extend``.

    The import is ``from nuiitivet import __all__ as __all__``. Both forms sit
    under ``if TYPE_CHECKING:``.
    """
    tree = ast.parse(inspect.getsource(md))
    literal: list[str] = []
    type_checking: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "__all__":
            literal = ast.literal_eval(node.value)
        elif _is_type_checking_block(node):
            type_checking.extend(ast.unparse(statement) for statement in node.body)  # type: ignore[attr-defined]
    assert "from nuiitivet import __all__ as __all__" in type_checking
    assert "__all__.extend(_core.__all__)" in type_checking
    assert set(literal) | set(core.__all__) == set(md.__all__)


def test_the_wheel_ships_the_typed_marker() -> None:
    """Without ``py.typed`` a type checker reads every name of an installed nuiitivet as ``Any``."""
    import tomllib

    pyproject = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "py.typed" in pyproject["tool"]["setuptools"]["package-data"]["nuiitivet"]
    assert (_ROOT / "src" / "nuiitivet" / "py.typed").is_file()


@pytest.mark.parametrize("module", [core, md], ids=["nuiitivet", "nuiitivet.material"])
@pytest.mark.parametrize("name", ["Sizing", "SizingKind", "SizingLike"])
def test_sizing_vocabulary_is_public(module: object, name: str) -> None:
    """`width=` / `height=` accept a `SizingLike`, so users must be able to name it."""

    assert hasattr(module, name), f"{module.__name__}.{name} is not exported"  # type: ignore[attr-defined]


@pytest.mark.parametrize("module", [core, md], ids=["nuiitivet", "nuiitivet.material"])
@pytest.mark.parametrize(
    "name", ["WindowSizing", "WindowSizingLike", "WindowPosition", "WindowPositionLike"]
)
def test_window_vocabulary_is_public(module: object, name: str) -> None:
    """`Window(width=..., window_position=...)` accept these types, so users must be able to name them."""

    assert hasattr(module, name), f"{module.__name__}.{name} is not exported"  # type: ignore[attr-defined]


@pytest.mark.parametrize("module", [core, md], ids=["nuiitivet", "nuiitivet.material"])
@pytest.mark.parametrize("name", ["OverlayHandle", "OverlayResult", "OverlayDismissReason", "OverlayPosition"])
def test_overlay_vocabulary_is_public(module: object, name: str) -> None:
    """An overlay call returns and takes these types, so users must be able to name them."""

    assert hasattr(module, name), f"{module.__name__}.{name} is not exported"  # type: ignore[attr-defined]


def test_material_root_reexports_the_core_tooltip() -> None:
    """A modifier belongs to no design system, so the Material root does not rebind `tooltip`."""
    from nuiitivet.modifiers.tooltip import tooltip

    assert md.tooltip is tooltip


def test_core_root_imports_no_design_system() -> None:
    """Importing the core root loads no module of ``nuiitivet.material``."""
    import subprocess

    probe = "import sys, nuiitivet; print(any(m.startswith('nuiitivet.material') for m in sys.modules))"
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False"


@pytest.mark.parametrize("root", ["nuiitivet", "nuiitivet.material"])
def test_importing_a_root_imports_no_matplotlib(root: str) -> None:
    """The matplotlib widgets are bound on first access, so a root's import leaves matplotlib unloaded."""
    import subprocess

    pytest.importorskip("matplotlib")
    probe = f"import sys, {root}; print(any(m.split('.')[0] == 'matplotlib' for m in sys.modules))"
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False"


_IMAGE_AND_CHART_NAMES = ["Image", "Raster", "RasterSurface", "MatplotlibFigure", "MatplotlibController"]


@pytest.mark.parametrize("name", _IMAGE_AND_CHART_NAMES)
def test_core_root_lists_and_binds_an_image_or_chart_name(name: str) -> None:
    if name.startswith("Matplotlib"):
        pytest.importorskip("matplotlib")
    assert name in core.__all__
    assert name in dir(core)
    assert getattr(core, name).__name__ == name


@pytest.mark.parametrize("name", _IMAGE_AND_CHART_NAMES)
def test_material_root_binds_an_image_or_chart_name_to_the_core_object(name: str) -> None:
    if name.startswith("Matplotlib"):
        pytest.importorskip("matplotlib")
    assert name in md.__all__
    assert name in dir(md)
    assert getattr(md, name) is getattr(core, name)


@pytest.mark.parametrize("name", ["get_system_file_dialog_backend", "get_system_notification_backend"])
def test_platform_package_does_not_export_a_backend_getter(name: str) -> None:
    """An app reaches a backend through ``FileDialog`` or ``Desktop.notify``, never through its getter."""
    import nuiitivet.platform

    assert name not in nuiitivet.platform.__all__
    assert not hasattr(nuiitivet.platform, name)


@functools.cache
def _module_namespace(module_name: str) -> dict[str, object]:
    """The module's globals plus the names its ``if TYPE_CHECKING:`` blocks import."""
    module = sys.modules[module_name]
    namespace = dict(vars(module))
    tree = ast.parse(inspect.getsource(module))
    imports: list[ast.stmt] = [
        statement
        for node in ast.walk(tree)
        if isinstance(node, ast.If) and ast.unparse(node.test) in ("TYPE_CHECKING", "typing.TYPE_CHECKING")
        for statement in node.body
        if isinstance(statement, (ast.Import, ast.ImportFrom))
    ]
    exec(compile(ast.Module(body=imports, type_ignores=[]), module.__file__ or module_name, "exec"), namespace)
    return namespace


def _annotation_namespace(cls: type) -> dict[str, object]:
    """The names the annotations of ``cls.__init__`` may use, inherited fields included."""
    namespace: dict[str, object] = {}
    for klass in reversed(cls.__mro__):
        if klass.__module__.split(".")[0] == "nuiitivet":
            namespace.update(_module_namespace(klass.__module__))
    return namespace


class _UnresolvedName(Exception):
    pass


def _classes_in_value(value: object, namespace: dict[str, object]) -> Iterator[type]:
    """The classes inside a resolved annotation: a class, a generic alias, a union."""
    if isinstance(value, str):
        yield from _classes_in_source(value, namespace)
    elif isinstance(value, typing.ForwardRef):
        yield from _classes_in_source(value.__forward_arg__, namespace)
    elif typing.get_origin(value) is typing.Literal:
        return
    elif isinstance(value, (list, tuple)):
        # The parameter list of ``Callable[[Event], None]``.
        for element in value:
            yield from _classes_in_value(element, namespace)
    elif inspect.isclass(value) and not isinstance(value, types.GenericAlias):
        yield value
    else:
        origin = typing.get_origin(value)
        if inspect.isclass(origin):
            yield origin
        for arg in typing.get_args(value):
            yield from _classes_in_value(arg, namespace)


def _classes_in_source(source: str, namespace: dict[str, object]) -> Iterator[type]:
    """The classes an annotation string names, walked name by name.

    A whole-string ``eval`` fails on ``"'Symbol' | str"``, which mixes a string
    and a class under ``|``.
    """

    def visit(node: ast.expr) -> Iterator[type]:
        if isinstance(node, ast.Subscript):
            value = resolve(node.value)
            if value is typing.Literal:
                return
            yield from _classes_in_value(value, namespace)
            yield from visit(node.slice)
        elif isinstance(node, (ast.Name, ast.Attribute)):
            value = resolve(node)
            if isinstance(node, ast.Name) and not inspect.isclass(value):
                yield from _classes_in_value(value, _alias_namespace(node.id, namespace))
            else:
                yield from _classes_in_value(value, namespace)
        elif isinstance(node, ast.BinOp):
            yield from visit(node.left)
            yield from visit(node.right)
        elif isinstance(node, (ast.Tuple, ast.List)):
            for element in node.elts:
                yield from visit(element)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield from _classes_in_source(node.value, namespace)

    def resolve(node: ast.expr) -> object:
        try:
            return eval(ast.unparse(node), {"__builtins__": builtins}, namespace)
        except NameError as exc:
            raise _UnresolvedName(f"{ast.unparse(node)} in {source!r}") from exc

    yield from visit(ast.parse(source, mode="eval").body)


@functools.cache
def _assigned_names(module_name: str) -> frozenset[str]:
    """The names a module assigns at its top level, imports excluded."""
    module = sys.modules[module_name]
    names: set[str] = set()
    for statement in ast.parse(inspect.getsource(module)).body:
        if isinstance(statement, ast.Assign):
            names.update(target.id for target in statement.targets if isinstance(target, ast.Name))
        elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
            names.add(statement.target.id)
    return frozenset(names)


def _alias_namespace(name: str, namespace: dict[str, object]) -> dict[str, object]:
    """``namespace``, widened by the module that assigns the alias ``name``.

    A forward reference inside an alias (``SizingLike`` holds ``"Sizing"``)
    resolves in the module that defines the alias, not in the module using it.
    """
    alias = namespace.get(name)
    if not typing.get_args(alias):
        return namespace
    widened: dict[str, object] = {}
    for module_name, module in sorted(sys.modules.items()):
        if module_name.split(".")[0] != "nuiitivet" or vars(module).get(name) is not alias:
            continue
        if name in _assigned_names(module_name):
            widened.update(_module_namespace(module_name))
    widened.update(namespace)
    return widened


def _root_classes() -> list[type]:
    return [obj for obj in (getattr(md, name) for name in md.__all__) if inspect.isclass(obj)]


def _is_protocol(cls: type) -> bool:
    is_protocol = getattr(typing, "is_protocol", None)  # Python 3.13+
    if is_protocol is not None:
        return bool(is_protocol(cls))
    return bool(getattr(cls, "_is_protocol", False))


def _is_reachable(cls: type, root_classes: list[type]) -> bool:
    return any(issubclass(root_class, cls) for root_class in root_classes)


def _root_callables(root_classes: list[type]) -> Iterator[tuple[str, Callable[..., object], dict[str, object]]]:
    """Each root class's ``__init__`` and each root function, with its annotation namespace."""
    for cls in root_classes:
        init = getattr(cls, "__init__")
        if (getattr(init, "__module__", None) or "").split(".")[0] == "nuiitivet":
            yield cls.__name__, init, _annotation_namespace(cls)
    for name in md.__all__:
        function = getattr(md, name)
        if inspect.isfunction(function) and function.__module__.split(".")[0] == "nuiitivet":
            yield name, function, _module_namespace(function.__module__)


def test_every_class_a_root_callable_takes_is_on_the_root() -> None:
    """An app passes `style=NavigationRailStyle(...)` only if it can name the class.

    A Protocol is exempt: the app satisfies it with a value it already holds,
    such as a `State` for a `ReadOnlyStateProtocol`.
    """
    root_classes = _root_classes()
    missing: dict[str, set[str]] = {}
    unresolved: list[str] = []
    for owner, function, namespace in _root_callables(root_classes):
        for parameter in inspect.signature(function).parameters.values():
            if parameter.annotation is inspect.Parameter.empty:
                continue
            try:
                taken = list(_classes_in_value(parameter.annotation, namespace))
            except _UnresolvedName as exc:
                unresolved.append(f"{owner}.{parameter.name}: {exc}")
                continue
            for taken_class in taken:
                if taken_class.__module__.split(".")[0] != "nuiitivet":
                    continue
                if _is_protocol(taken_class):
                    continue
                if not _is_reachable(taken_class, root_classes):
                    name = f"{taken_class.__module__}.{taken_class.__qualname__}"
                    missing.setdefault(name, set()).add(f"{owner}.{parameter.name}")
    assert unresolved == [], "Annotations the check cannot resolve:\n" + "\n".join(unresolved)
    assert missing == {}, "Classes a root callable takes but the root lacks:\n" + "\n".join(
        f"{name} <- {', '.join(sorted(users))}" for name, users in sorted(missing.items())
    )


def test_the_constructor_check_reads_the_parameters_of_a_callable() -> None:
    from nuiitivet.input.pointer import PointerEvent

    handler = typing.Optional[typing.Callable[[PointerEvent], None]]
    assert PointerEvent in list(_classes_in_value(handler, {}))
    namespace = vars(typing) | {"PointerEvent": PointerEvent}
    assert PointerEvent in list(_classes_in_source("Callable[[PointerEvent], None]", namespace))


def test_the_constructor_check_resolves_an_alias_where_it_is_defined() -> None:
    """`SizingLike` holds the forward reference `"Sizing"`, a name its user need not import."""
    from nuiitivet.rendering.sizing import Sizing, SizingLike

    assert Sizing in list(_classes_in_source("SizingLike", {"SizingLike": SizingLike}))


@pytest.mark.parametrize("module", [core, md], ids=["nuiitivet", "nuiitivet.material"])
def test_all_has_no_duplicates(module: object) -> None:
    names = list(module.__all__)  # type: ignore[attr-defined]
    dupes = sorted({n for n in names if names.count(n) > 1})
    assert dupes == [], f"{module.__name__} has duplicate __all__ entries: {dupes}"  # type: ignore[attr-defined]


def _sample_files() -> list[pathlib.Path]:
    return [
        f
        for f in sorted(_SAMPLES.rglob("*.py"))
        if "__pycache__" not in f.parts and f.name != "__init__.py"
    ]


def test_samples_use_only_the_single_root() -> None:
    """No sample may import from a nuiitivet submodule; only the material root."""
    offenders: list[str] = []
    for f in _sample_files():
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.module and node.module.split(".")[0] == "nuiitivet":
                    offenders.append(f"{f.relative_to(_ROOT)}:{node.lineno} from {node.module}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] != "nuiitivet":
                        continue
                    if alias.name != "nuiitivet.material":
                        offenders.append(
                            f"{f.relative_to(_ROOT)}:{node.lineno} import {alias.name}"
                        )
    assert offenders == [], "Samples must use only `import nuiitivet.material as nv`:\n" + "\n".join(
        offenders
    )


# Chart libraries a sample shows the glue for. No dependency group installs
# them, so a sample that needs one is checked only where it is present.
_OPTIONAL_CHART_LIBRARIES = {"pandas", "plotly", "seaborn"}


def test_samples_import_cleanly() -> None:
    """Every sample module imports (module-level symbols resolve against the root).

    A sample's directory is on the path while it imports, as it is when the
    sample runs as a script, so a sample of several files finds its siblings.
    A file inside a package of the sample is imported through the package,
    by its dotted name from the sample's directory.
    """
    import importlib
    import importlib.util
    import sys

    from nuiitivet.remote import function as remote

    failures: list[str] = []
    unloaded: set[str] = set()
    for i, f in enumerate(_sample_files()):
        root = f.parent
        while (root / "__init__.py").exists():
            root = root.parent
        sys.path.insert(0, str(root))
        loaded_before = set(sys.modules)
        try:
            if root == f.parent:
                name = f"_sample_import_check_{i}"
                spec = importlib.util.spec_from_file_location(name, f)
                assert spec and spec.loader
                mod = importlib.util.module_from_spec(spec)
                sys.modules[name] = mod
                spec.loader.exec_module(mod)
            else:
                importlib.import_module(".".join(f.relative_to(root).with_suffix("").parts))
        except ModuleNotFoundError as exc:
            if (exc.name or "").split(".")[0] not in _OPTIONAL_CHART_LIBRARIES:
                failures.append(f"{f.relative_to(_ROOT)}: {type(exc).__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001 — report all, fail once
            failures.append(f"{f.relative_to(_ROOT)}: {type(exc).__name__}: {exc}")
        finally:
            sys.path.remove(str(root))
            for loaded in set(sys.modules) - loaded_before:
                module_file = getattr(sys.modules[loaded], "__file__", None) or ""
                if module_file.startswith(str(root)):
                    del sys.modules[loaded]
                    unloaded.add(loaded)
            # A process pool started later would have its children import the modules gone from here.
            for name, registered in list(remote._functions.items()):
                if registered.fn.__module__ in unloaded:
                    del remote._functions[name]
    assert failures == [], "Samples failed to import:\n" + "\n".join(failures)
    assert not [f.name for f in remote.registered() if f.fn.__module__ in unloaded]
