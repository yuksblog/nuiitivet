"""A widget's ``_parent`` is written by the children store and the builder only.

A link written anywhere else points a widget at an owner whose ``children``
do not hold it: a walk down misses it, and its mount and unmount are nobody's.
A widget a host paints is a child of the host instead.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Iterator, Optional

SRC = Path(__file__).parent.parent.parent / "src" / "nuiitivet"

WRITERS = {"widgeting/children_store.py", "widgeting/widget_builder.py"}

# Classes whose own ``_parent`` is not a widget's parent link.
OTHER_PARENTS = {("runtime/window.py", "Window"), ("widgets/interaction.py", "FocusNode")}


def _writes(tree: ast.AST) -> Iterator[tuple[int, Optional[str], ast.expr]]:
    """Yield the line, enclosing class and target object of each write to ``._parent``."""

    def visit(node: ast.AST, cls: Optional[str]) -> Iterator[tuple[int, Optional[str], ast.expr]]:
        if isinstance(node, ast.ClassDef):
            cls = node.name
        targets: list[ast.expr] = []
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            targets = [node.target]
        elif isinstance(node, ast.Delete):
            targets = list(node.targets)
        for target in targets:
            if isinstance(target, ast.Attribute) and target.attr == "_parent":
                yield target.lineno, cls, target.value
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "setattr"
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == "_parent"
        ):
            yield node.lineno, cls, node.args[0]
        for child in ast.iter_child_nodes(node):
            yield from visit(child, cls)

    yield from visit(tree, None)


def test_only_the_children_store_and_the_builder_write_a_parent_link() -> None:
    violations = []
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        if relative in WRITERS:
            continue
        for lineno, cls, obj in _writes(ast.parse(path.read_text(), filename=str(path))):
            own = isinstance(obj, ast.Name) and obj.id == "self" and (relative, cls) in OTHER_PARENTS
            if not own:
                violations.append(f"{relative}:{lineno}")
    assert not violations, "_parent written outside the children store and the builder:\n" + "\n".join(violations)
