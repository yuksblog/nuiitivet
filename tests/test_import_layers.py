"""Packages that must not import each other, at module top level or lazily.

Navigator and Overlay are siblings over the transition kernel. An import from
one into the other would make one depend on the other again, and an import from
the kernel into either would put the kernel on top of what it serves.

Modifiers sit above the overlay: popup, tooltip and context_menu are its
clients, so an overlay import of a modifier closes a cycle.

The widget base sits below the modifiers, which wrap widgets; the overlay
imports the widget base, so an import of a modifier into it closes the same
cycle.

The input package holds the values every backend and widget names input
in; an import of either, or of the widget base, into it closes a cycle. The
interaction nodes are widgets the window drives; an import of the runtime
into them would close the same cycle.

The containers, the item providers and the scrolling sit below the window
and every design system, which import them: an import of the runtime, a
backend or a design system into them would close a cycle. A container may
import the runtime inside a function, which runs after both are loaded:
``Scrollable.layout`` asks it whether it runs on the UI thread.

The modifiers wrap widgets and serve every design system: a package below
them that imports them, or a design system's package they import, closes a
cycle.

The menu model is shared by the menu bar, the tray and the design systems'
menus: an import of any of them into it would tie it to that one. Under the
menu bar only the in-app bar draws with a design system's widgets.

The test harness drives the framework from outside: a module outside it that
imports it would load pytest's harness into every app.

The remote package is the app's API for server functions and runs on both
targets; the web package is the tooling that serves and builds the page. An
import from remote into web would load the tooling into every desktop app.

A Topic asks a widget whether it is mounted through ``Listener``, which the
observable package defines and the widget inherits. An import of widgeting into
the modules that deliver would turn that question into a dependency.

The widget base, the visual bounds, the overlay, the text with its fonts,
the box with its painter, the theme and the matplotlib figure serve every
design system. An import of one design system's package into them would make
the others depend on it.

The animated values and the transitions sit below every widget that moves:
``ONLY`` lists the framework packages each may import besides itself.
The edits of a text are plain functions over a string and its selection:
``ONLY`` keeps them to the key codes, ``common`` and one another.

AccessKit is a native library for the desktop backend only: the bridge and the
three platform installers import it, and an import anywhere else would load it
in the browser, which has none, and tie the semantics tree to one backend.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "nuiitivet"

# (importing package or module, imported package)
FORBIDDEN: list[tuple[str, str]] = [
    ("overlay", "navigation"),
    ("navigation", "overlay"),
    ("transition", "navigation"),
    ("transition", "overlay"),
    ("overlay", "modifiers"),
    ("remote", "web"),
    ("observable/topic.py", "widgeting"),
    ("observable/_notify.py", "widgeting"),
    ("observable/protocols.py", "widgeting"),
    ("widgeting", "material"),
    ("rendering/visual_bounds.py", "material"),
    ("overlay", "material"),
    ("widgeting", "modifiers"),
    ("input", "widgets"),
    ("input", "modifiers"),
    ("input", "runtime"),
    ("input", "backends"),
    ("input", "widgeting"),
    ("widgets/interaction.py", "runtime"),
    ("widgets/text.py", "material"),
    ("widgets/text_style.py", "material"),
    ("rendering/fonts.py", "material"),
    ("rendering/skia/font.py", "material"),
    ("widgets/box.py", "material"),
    ("rendering/background_renderer.py", "material"),
    ("rendering/shadow.py", "material"),
    ("rendering/skia/paint_cache.py", "material"),
    ("theme", "material"),
    ("matplotlib", "material"),
    ("navigation", "material"),
    ("runtime/app.py", "material"),
    ("runtime/window.py", "material"),
    ("runtime/title_bar.py", "material"),
    ("runtime/proxy.py", "material"),
    ("widgets/editable_text.py", "material"),
    ("layout", "material"),
    ("layout", "backends"),
    ("scrolling", "material"),
    ("scrolling", "runtime"),
    ("scrolling", "backends"),
    ("widgets/scrollbar.py", "material"),
    ("widgets/scrollbar.py", "runtime"),
    ("widgets/scrollbar.py", "backends"),
    ("modifiers", "material"),
    ("widgets", "modifiers"),
    ("layout", "modifiers"),
    ("rendering", "modifiers"),
    ("observable", "modifiers"),
    ("theme", "modifiers"),
    ("common", "modifiers"),
    ("menus", "menubar"),
    ("menus", "platform"),
    ("menus", "material"),
    ("menubar/__init__.py", "material"),
    ("menubar/controller.py", "material"),
    ("menubar/focus.py", "material"),
    ("menubar/model.py", "material"),
    ("menubar/nsmenu.py", "material"),
    ("menubar/slots.py", "material"),
    ("menubar/style.py", "material"),
    ("menubar/theme_data.py", "material"),
    ("_interaction", "dev"),
    ("common/call_probe.py", "dev"),
]

# (importing package or module, imported package), for the imports at module top level only
FORBIDDEN_AT_TOP_LEVEL: list[tuple[str, str]] = [
    ("layout", "runtime"),
]

# (importing package, the framework packages it may import besides itself)
_EDITS = frozenset({"input/codes.py", "common"})

# (importing package or module, the packages and modules it may import besides itself)
ONLY: list[tuple[str, frozenset[str]]] = [
    ("animation", frozenset({"observable"})),
    ("transition", frozenset({"animation", "observable"})),
    ("widgets/text_editing.py", _EDITS | {"widgets/text_lines.py", "widgets/input_filter.py"}),
    ("widgets/text_lines.py", _EDITS | {"widgets/text_editing.py", "widgets/input_filter.py"}),
    ("widgets/input_filter.py", _EDITS | {"widgets/text_editing.py", "widgets/text_lines.py"}),
]


def _dotted(path: str) -> str:
    return "nuiitivet." + path.removesuffix(".py").replace("/", ".")


def _sources(importer: str) -> list[Path]:
    path = SRC / importer
    return [path] if path.is_file() else sorted(path.rglob("*.py"))


def _imported_modules(path: Path, *, top_level_only: bool = False) -> list[tuple[int, str]]:
    package = ".".join(("nuiitivet", *path.relative_to(SRC).parent.parts))
    tree = ast.parse(path.read_text(), filename=str(path))
    in_functions = (
        {
            id(inner)
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            for statement in node.body
            for inner in ast.walk(statement)
        }
        if top_level_only
        else set()
    )
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if id(node) in in_functions:
            continue
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")[: len(package.split(".")) - node.level + 1]
                module = ".".join(base + ([node.module] if node.module else []))
            else:
                module = node.module or ""
            found.append((node.lineno, module))
    return found


@pytest.mark.parametrize(("importer", "imported"), FORBIDDEN, ids=lambda v: v)
def test_package_does_not_import(importer: str, imported: str) -> None:
    target = f"nuiitivet.{imported}"
    violations = [
        f"{path.relative_to(SRC)}:{lineno}: {module}"
        for path in _sources(importer)
        for lineno, module in _imported_modules(path)
        if module == target or module.startswith(target + ".")
    ]
    assert not violations, f"nuiitivet.{importer} must not import {target}:\n" + "\n".join(violations)


@pytest.mark.parametrize(("importer", "imported"), FORBIDDEN_AT_TOP_LEVEL, ids=lambda v: v)
def test_package_does_not_import_at_top_level(importer: str, imported: str) -> None:
    target = f"nuiitivet.{imported}"
    violations = [
        f"{path.relative_to(SRC)}:{lineno}: {module}"
        for path in _sources(importer)
        for lineno, module in _imported_modules(path, top_level_only=True)
        if module == target or module.startswith(target + ".")
    ]
    assert not violations, f"nuiitivet.{importer} must not import {target} at module top level:\n" + "\n".join(
        violations
    )


@pytest.mark.parametrize(("importer", "allowed"), ONLY, ids=lambda v: v if isinstance(v, str) else "")
def test_package_imports_only(importer: str, allowed: frozenset[str]) -> None:
    permitted = [_dotted(p) for p in (importer, *allowed)]
    violations = [
        f"{path.relative_to(SRC)}:{lineno}: {module}"
        for path in _sources(importer)
        for lineno, module in _imported_modules(path)
        if module.startswith("nuiitivet.")
        and not any(module == p or module.startswith(p + ".") for p in permitted)
    ]
    assert not violations, f"nuiitivet.{importer} may import only {sorted(allowed)}:\n" + "\n".join(violations)


def test_nothing_outside_testing_imports_testing() -> None:
    target = "nuiitivet.testing"
    violations = [
        f"{path.relative_to(SRC)}:{lineno}: {module}"
        for path in sorted(SRC.rglob("*.py"))
        if path.relative_to(SRC).parts[0] != "testing"
        for lineno, module in _imported_modules(path)
        if module == target or module.startswith(target + ".")
    ]
    assert not violations, f"only nuiitivet.testing may import {target}:\n" + "\n".join(violations)


_ACCESSKIT_IMPORTERS = frozenset(
    {
        "backends/pyglet/accessibility.py",
        "backends/pyglet/accessibility_macos.py",
        "backends/pyglet/accessibility_windows.py",
        "backends/pyglet/accessibility_linux.py",
    }
)


def test_only_the_accessibility_bridge_imports_accesskit() -> None:
    violations = [
        f"{path.relative_to(SRC)}:{lineno}: {module}"
        for path in sorted(SRC.rglob("*.py"))
        if path.relative_to(SRC).as_posix() not in _ACCESSKIT_IMPORTERS
        for lineno, module in _imported_modules(path)
        if module == "accesskit" or module.startswith("accesskit.")
    ]
    assert not violations, f"only {sorted(_ACCESSKIT_IMPORTERS)} may import accesskit:\n" + "\n".join(violations)
