"""Span surgery on the file that built a widget.

Layout edit mode's edits are written here. Each one is a handful of character
spans replaced in one file -- the value of a ``width=`` keyword, a keyword
inserted after the last argument, an element moved within a ``children`` list
-- located by re-parsing the file with :mod:`ast` and matching the call at the
widget's construction site. Nothing around a span is touched, so the human's
formatting survives every edit.

The file is re-read and re-parsed for every edit rather than cached: a hand
edit or an earlier edit of this mode may have shifted every line since the
widget was built, and the site a reload captured is only exact against the file
as it is now.
"""

from __future__ import annotations

import ast
import logging
import os
import pathlib
import weakref
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping, Optional, Union

from .source import Frame, widgets_built_at

logger = logging.getLogger(__name__)

#: A landing value as it is written: a pixel count, ``"auto"``, or ``"wt"``.
Value = Union[int, str]

#: Logical pixels within which a drag lands on ``auto`` or ``wt`` rather than
#: on the integer under the pointer. Wide enough to hit by hand, narrow enough
#: that the integers it hides are ones nobody wants written.
SNAP_BAND = 6.0


@dataclass(frozen=True)
class SpanEdit:
    """Replace ``[start, end)`` of a file's text -- character offsets -- with ``text``.

    ``replaces`` is the text expected at the span before the edit, which is what
    lets an inverse edit refuse to apply when the file has moved on.
    """

    start: int
    end: int
    text: str
    replaces: str = ""


@dataclass(frozen=True)
class Refusal:
    """Why a drag could not become one deterministic edit."""

    reason: str


@dataclass
class Edit:
    """One edit layout edit mode wrote, with everything undo and the badge need."""

    kind: str
    file: str
    site: Frame
    parent_layout: str
    #: What was there before: pixels per axis, a place, or the text.
    before: Mapping[str, Value]
    #: The landing value written, per keyword.
    after: dict[str, Value]
    #: What the ghost predicted layout will give, in pixels, per axis.
    expected: dict[str, int]
    #: Widgets built from the site when the edit was made.
    instances: int
    spans: tuple[SpanEdit, ...]
    #: The class name of the widget the site builds -- the one resized, or the
    #: container reordered -- which tells its instances apart from the children
    #: it builds for itself at the same site.
    widget: str = ""
    #: For a move: the class name of the child moved, checked at its slot after
    #: the reload.
    child: str = ""
    inverse: tuple[SpanEdit, ...] = field(default_factory=tuple)
    #: For a move into another container: its site and class name, and -- when
    #: it lives in another file -- that file and the spans written there.
    destination: Optional[Frame] = None
    dest_widget: str = ""
    other_file: str = ""
    other_spans: tuple[SpanEdit, ...] = field(default_factory=tuple)
    other_inverse: tuple[SpanEdit, ...] = field(default_factory=tuple)

    @property
    def files(self) -> tuple[str, ...]:
        """The files this edit writes, the site's first."""
        return (self.file, self.other_file) if self.other_file else (self.file,)


def locate_call(text: str, site: Frame) -> Optional[ast.Call]:
    """The ``Call`` node at ``site`` in ``text``, or ``None``.

    Matched on the full span, not the start alone: ``Text("a").modifier(m)``
    holds two calls starting at one column, and each builds a widget of its own.
    Without a recorded column the line's only call is accepted; two calls on
    the line cannot be told apart, and neither is guessed.
    """
    located = _locate(text, site)
    return located[1] if located is not None else None


def _locate(text: str, site: Frame) -> Optional[tuple[ast.Module, ast.Call]]:
    """The parsed module and the call at ``site`` in it, or ``None``."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    call = _call_at(tree, site)
    return (tree, call) if call is not None else None


def _call_at(tree: ast.Module, site: Frame) -> Optional[ast.Call]:
    on_line: list[ast.Call] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or node.lineno != site.line:
            continue
        if site.column is None:
            on_line.append(node)
        elif (node.col_offset, node.end_lineno, node.end_col_offset) == (
            site.column,
            site.end_line,
            site.end_column,
        ):
            return node
    if site.column is None and len(on_line) == 1:
        return on_line[0]
    return None


def plan_keywords(text: str, site: Frame, changes: Mapping[str, Value]) -> Union[tuple[SpanEdit, ...], Refusal]:
    """The spans that set each keyword in ``changes`` on the call at ``site``.

    A literal value is replaced in place; an absent keyword is inserted after
    the last argument. A value that is not a literal -- a name, an attribute,
    an expression -- is refused, and so is a call that cannot be located.
    """
    call = locate_call(text, site)
    if call is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    offsets = _Offsets(text)
    keywords = {kw.arg: kw for kw in call.keywords if kw.arg is not None}
    splat = next((kw for kw in call.keywords if kw.arg is None), None)
    edits: list[SpanEdit] = []
    for name, value in changes.items():
        keyword = keywords.get(name)
        if keyword is None:
            if splat is not None:
                return Refusal(f"{name} may come through **{_segment(text, splat.value)}")
            at, prefix = _insertion_point(text, call, offsets)
            edits.append(SpanEdit(at, at, f"{prefix}{name}={_spell(value, None)}"))
            continue
        literal = keyword.value
        if not _is_literal(literal):
            return Refusal(f"{name} is bound to {_segment(text, literal)}")
        start = offsets.of(literal.lineno, literal.col_offset)
        end = offsets.of(literal.end_lineno or literal.lineno, literal.end_col_offset or 0)
        old = text[start:end]
        edits.append(SpanEdit(start, end, _spell(value, old), replaces=old))
    return tuple(edits)


def plan_move(text: str, site: Frame, index: int, slot: int, count: int) -> Union[tuple[SpanEdit, ...], Refusal]:
    """The spans that move the child at ``index`` of the container at ``site`` to ``slot``.

    The edit lands in the list literal that owns the children's order: the
    ``children`` list itself, or the list a comprehension or a ``ForEach``
    iterates -- inline, or bound once to a name in the enclosing function or
    module and never mentioned again. ``slot`` is the element's position in
    the list without it, and ``count`` is how many children layout saw: only
    when that literal has exactly ``count`` elements does a layout index name
    a source span, so anything else is refused. The element travels with one
    of its separators, so the list's formatting comes along.
    """
    located = _locate(text, site)
    if located is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    tree, call = located
    owner = _order_owner(text, tree, call)
    if isinstance(owner, Refusal):
        return owner
    spread = next((elt for elt in owner.elts if isinstance(elt, ast.Starred)), None)
    if spread is not None:
        return Refusal(f"the list spreads {_segment(text, spread.value)}")
    elts = owner.elts
    if len(elts) != count:
        return Refusal(f"the list holds {len(elts)} elements but layout saw {count} children")
    if not 0 <= index < len(elts) or not 0 <= slot < len(elts):
        return Refusal("the slot is outside the list")
    offsets = _Offsets(text)
    starts = [offsets.of(elt.lineno, elt.col_offset) for elt in elts]
    ends = [offsets.of(elt.end_lineno or elt.lineno, elt.end_col_offset or 0) for elt in elts]
    element = text[starts[index] : ends[index]]
    last = len(elts) - 1
    # The element leaves with the separator after it; the last element, which
    # has none, takes the one before it so a trailing comma stays where it is.
    if index < last:
        cut = (starts[index], starts[index + 1])
        separator = text[ends[index] : starts[index + 1]]
    else:
        cut = (ends[index - 1], ends[index])
        separator = text[ends[index - 1] : starts[index]]
    before = slot if slot < index else slot + 1
    if before < len(elts):
        insertion = SpanEdit(starts[before], starts[before], element + separator)
    else:
        insertion = SpanEdit(ends[last], ends[last], separator + element)
    removal = SpanEdit(cut[0], cut[1], "", replaces=text[cut[0] : cut[1]])
    return (removal, insertion)


def plan_move_across(
    text: str,
    site: Frame,
    index: int,
    count: int,
    dest_text: str,
    dest_site: Frame,
    slot: int,
    dest_count: int,
    *,
    unwrap: bool = False,
    wrap: Optional[tuple[str, str]] = None,
    from_host: bool = False,
    into_host: bool = False,
) -> Union[tuple[tuple[SpanEdit, ...], tuple[SpanEdit, ...]], Refusal]:
    """The spans that move child ``index`` of the container at ``site`` into the one at ``dest_site``.

    Returned as two span sets, one per text; when both containers live in one
    file the caller applies both to it. Both ``children`` must be list
    literals written in place: a child built from data has no expression of
    its own to move, and a data-driven list has nowhere to receive one. The
    element leaves with one of its separators, enters with one of the
    destination's, and its continuation lines take the destination's
    indentation. With ``unwrap`` the element is a ``GridItem`` call and only
    its child expression travels; ``wrap`` is the text put before and after
    the expression at the destination, a ``GridItem`` call around it. With
    ``from_host`` the source is a single-child container, and its ``child``
    argument leaves the call, which keeps everything else it was given; with
    ``into_host`` the destination is an empty one, and the expression becomes
    its ``child`` argument.
    """
    if into_host:
        placing = _host_insertion(dest_text, dest_site)
    else:
        placing = _list_insertion(dest_text, dest_site, slot, dest_count)
    if isinstance(placing, Refusal):
        return placing
    taken = _host_removal(text, site) if from_host else _list_removal(text, site, index, count, unwrap)
    if isinstance(taken, Refusal):
        return taken
    removal, moved_from, moved_to = taken
    element = _reindent(text[moved_from:moved_to], _indent_at(text, moved_from), placing.indent)
    if wrap is not None:
        element = wrap[0] + element + wrap[1]
    return ((removal,), (placing.insert(element),))


def plan_delete(
    text: str, site: Frame, index: int, count: int, *, from_host: bool = False
) -> Union[tuple[SpanEdit, ...], Refusal]:
    """The span that removes child ``index`` of the container at ``site``, or its ``child`` argument with ``from_host``.

    The element leaves with one of its separators, as a move takes it, under
    the same gates. A grid's element is the whole ``GridItem`` call: one
    without a child cannot be built.
    """
    taken = _host_removal(text, site) if from_host else _list_removal(text, site, index, count, False)
    if isinstance(taken, Refusal):
        return taken
    return (taken[0],)


# The keywords a widget's shown string is passed under; failing both, its
# first positional argument.
_TEXT_KEYWORDS = ("text", "label")


def text_literal(text: str, site: Frame) -> Union[tuple[str, str], Refusal]:
    """The string the call at ``site`` shows and its spelling, ``(value, source)``, or why it cannot be edited.

    The string is the ``text=`` / ``label=`` argument, else the first
    positional one. Refused when it is a name, an attribute, an f-string, a
    call, a triple-quoted literal, or when the call takes no text.
    """
    found = _text_node(text, site)
    if isinstance(found, Refusal):
        return found
    source = _segment(text, found)
    if source.lstrip("rRuU")[:3] in ('"""', "'''"):
        return Refusal("the text is triple-quoted")
    return (str(found.value), source)


def plan_text(text: str, site: Frame, value: str) -> Union[tuple[SpanEdit, ...], Refusal]:
    """The span that makes ``value`` the string the call at ``site`` shows, spelled as the old one was."""
    found = _text_node(text, site)
    if isinstance(found, Refusal):
        return found
    offsets = _Offsets(text)
    start, end = _span_of(offsets, found)
    old = text[start:end]
    if old.lstrip("rRuU")[:3] in ('"""', "'''"):
        return Refusal("the text is triple-quoted")
    return (SpanEdit(start, end, _spell_text(value, old), replaces=old),)


def _text_node(text: str, site: Frame) -> Union[ast.Constant, Refusal]:
    call = locate_call(text, site)
    if call is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    node = next((kw.value for name in _TEXT_KEYWORDS for kw in call.keywords if kw.arg == name), None)
    if node is None:
        node = call.args[0] if call.args else None
    if node is None:
        return Refusal(f"{_segment(text, call.func)} takes no text")
    if isinstance(node, ast.JoinedStr):
        return Refusal("the text is an f-string")
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return Refusal(f"the text is {_describe_children(text, node)}")
    return node


def _spell_text(value: str, like: str) -> str:
    """``value`` as a string literal spelled like ``like``: the same quote and prefix, escaped as needed.

    A raw prefix is dropped when the new text needs an escape, since a raw
    literal cannot carry one.
    """
    quote = like[-1]
    prefix = like[: like.index(quote)]
    if "r" in prefix.lower() and not any(ch in value for ch in ("\\", quote, "\n")):
        return f"{prefix}{quote}{value}{quote}"
    prefix = prefix.replace("r", "").replace("R", "")
    body = value.replace("\\", "\\\\").replace(quote, "\\" + quote).replace("\n", "\\n")
    return f"{prefix}{quote}{body}{quote}"


@dataclass(frozen=True)
class _Placing:
    """Where a moved expression enters a destination: how to insert it, and the indentation it takes."""

    insert: Callable[[str], SpanEdit]
    indent: str


def _list_insertion(text: str, site: Frame, slot: int, count: int) -> Union[_Placing, Refusal]:
    target = children_list(text, site, "destination")
    if isinstance(target, Refusal):
        return target
    if len(target.elts) != count:
        return Refusal(f"the destination holds {len(target.elts)} elements but layout saw {count} children")
    if not 0 <= slot <= count:
        return Refusal("the slot is outside the list")
    return _Placing(lambda element: _insert_element(text, target, slot, element), _dest_indent(text, target, slot))


def _host_insertion(text: str, site: Frame) -> Union[_Placing, Refusal]:
    """The ``child`` keyword an empty single-child container at ``site`` gains."""
    call = locate_call(text, site)
    if call is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    if _placement_argument(call, "child", 0) is not None:
        return Refusal(f"{_segment(text, call.func)} already has a child written")
    at, prefix = _insertion_point(text, call, _Offsets(text))
    return _Placing(lambda element: SpanEdit(at, at, f"{prefix}child={element}"), _indent_at(text, at))


def _list_removal(
    text: str, site: Frame, index: int, count: int, unwrap: bool
) -> Union[tuple[SpanEdit, int, int], Refusal]:
    """The span that takes element ``index`` out of the children list at ``site``, and the span of what travels."""
    source = children_list(text, site, "source")
    if isinstance(source, Refusal):
        return source
    if len(source.elts) != count:
        return Refusal(f"the list holds {len(source.elts)} elements but layout saw {count} children")
    if not 0 <= index < count:
        return Refusal("the slot is outside the list")
    offsets = _Offsets(text)
    starts = [offsets.of(elt.lineno, elt.col_offset) for elt in source.elts]
    ends = [offsets.of(elt.end_lineno or elt.lineno, elt.end_col_offset or 0) for elt in source.elts]
    moved_from, moved_to = starts[index], ends[index]
    if unwrap:
        child = _item_child(source.elts[index])
        if child is None:
            return Refusal("the element is not a GridItem call with a child to unwrap")
        moved_from = offsets.of(child.lineno, child.col_offset)
        moved_to = offsets.of(child.end_lineno or child.lineno, child.end_col_offset or 0)
    if count == 1:
        # The only element leaves with everything inside the brackets, a
        # trailing comma included, so ``[]`` is what remains.
        open_at = offsets.of(source.lineno, source.col_offset) + 1
        cut = (open_at, offsets.of(source.end_lineno or source.lineno, source.end_col_offset or 0) - 1)
    elif index < count - 1:
        cut = (starts[index], starts[index + 1])
    else:
        cut = (ends[index - 1], ends[index])
    return (SpanEdit(cut[0], cut[1], "", replaces=text[cut[0] : cut[1]]), moved_from, moved_to)


def _host_removal(text: str, site: Frame) -> Union[tuple[SpanEdit, int, int], Refusal]:
    """The span that takes the ``child`` argument off the container at ``site``, and the child's own span.

    The argument leaves with one of its separators, as a list element does;
    the call keeps every other argument.
    """
    call = locate_call(text, site)
    if call is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    child = _placement_argument(call, "child", 0)
    if child is None:
        return Refusal(f"no child is written on {_segment(text, call.func)}")
    offsets = _Offsets(text)
    arguments = [_span_of(offsets, node) for node in call.args] + [_span_of(offsets, kw) for kw in call.keywords]
    moved_from = offsets.of(child.lineno, child.col_offset)
    moved_to = offsets.of(child.end_lineno or child.lineno, child.end_col_offset or 0)
    arguments.sort()
    index = next(i for i, (start, end) in enumerate(arguments) if start <= moved_from and moved_to <= end)
    if len(arguments) == 1:
        func_end = offsets.of(call.func.end_lineno or call.func.lineno, call.func.end_col_offset or 0)
        cut = (text.index("(", func_end) + 1, offsets.of(call.end_lineno or call.lineno, call.end_col_offset or 0) - 1)
    elif index < len(arguments) - 1:
        cut = (arguments[index][0], arguments[index + 1][0])
    else:
        cut = (arguments[index - 1][1], arguments[index][1])
    return (SpanEdit(cut[0], cut[1], "", replaces=text[cut[0] : cut[1]]), moved_from, moved_to)


def _span_of(offsets: "_Offsets", node: Union[ast.expr, ast.keyword]) -> tuple[int, int]:
    """The character span of an argument: a positional expression, or a keyword with its name."""
    start = offsets.of(node.lineno, node.col_offset)
    return (start, offsets.of(node.end_lineno or node.lineno, node.end_col_offset or 0))


def host_child_refusal(text: str, site: Frame, role: str) -> Optional[Refusal]:
    """Why the box at ``site`` cannot give its child (``role`` ``"source"``) or take one, or ``None``."""
    call = locate_call(text, site)
    if call is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    written = _placement_argument(call, "child", 0) is not None
    if role == "source" and not written:
        return Refusal(f"no child is written on {_segment(text, call.func)}")
    if role == "destination" and written:
        return Refusal(f"{_segment(text, call.func)} already has a child written")
    return None


def plan_cell(text: str, site: Frame, row: int, column: int) -> Union[tuple[SpanEdit, ...], Refusal]:
    """The spans that place the ``GridItem`` at ``site`` at ``(row, column)``.

    A span written as a list or tuple of indices keeps its length and moves
    its start. A ``row`` or ``column`` that is a name or an expression, or an
    item placed by area, is refused: there is no literal to write over.
    """
    call = locate_call(text, site)
    if call is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    if _is_named_area(call):
        return Refusal("the item is placed by area; a cell has no name to write")
    offsets = _Offsets(text)
    edits: list[SpanEdit] = []
    for name, position, start in (("row", 1, row), ("column", 2, column)):
        node = _placement_argument(call, name, position)
        if node is None:
            at, prefix = _insertion_point(text, call, offsets)
            edits.append(SpanEdit(at, at, f"{prefix}{name}={start}"))
            continue
        spelled = _respell_index(text, node, start)
        if spelled is None:
            return Refusal(f"{name} is bound to {_segment(text, node)}")
        begin = offsets.of(node.lineno, node.col_offset)
        end = offsets.of(node.end_lineno or node.lineno, node.end_col_offset or 0)
        edits.append(SpanEdit(begin, end, spelled, replaces=text[begin:end]))
    return tuple(edits)


def plan_area(text: str, site: Frame, name: str) -> Union[tuple[SpanEdit, ...], Refusal]:
    """The spans that place the ``GridItem.named_area`` call at ``site`` in the area ``name``."""
    call = locate_call(text, site)
    if call is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    if not _is_named_area(call):
        return Refusal("the item is placed by row and column; the grid's areas have no cell to write")
    node = _placement_argument(call, "name", 1)
    if node is None or not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
        return Refusal(f"the area is bound to {_segment(text, node) if node is not None else 'nothing'}")
    offsets = _Offsets(text)
    begin = offsets.of(node.lineno, node.col_offset)
    end = offsets.of(node.end_lineno or node.lineno, node.end_col_offset or 0)
    old = text[begin:end]
    return (SpanEdit(begin, end, _spell(name, old), replaces=old),)


def cell_refusal(text: str, site: Frame) -> Optional[Refusal]:
    """Why the ``GridItem`` at ``site`` cannot be placed elsewhere by an edit, or ``None``.

    The gate a drag inside a grid passes before its badge: the placement must
    be written as literals -- indices, or an area name -- and the item must
    have a child expression to unwrap should it leave.
    """
    call = locate_call(text, site)
    if call is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    if _item_child(call) is None:
        return Refusal("the GridItem has no child expression of its own")
    if _is_named_area(call):
        node = _placement_argument(call, "name", 1)
        if node is None or not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            return Refusal(f"the area is bound to {_segment(text, node) if node is not None else 'nothing'}")
        return None
    for name, position in (("row", 1), ("column", 2)):
        node = _placement_argument(call, name, position)
        if node is not None and _respell_index(text, node, 0) is None:
            return Refusal(f"{name} is bound to {_segment(text, node)}")
    return None


def discarded_keywords(text: str, site: Frame) -> list[str]:
    """The keywords of the ``GridItem`` at ``site`` that unwrapping it would drop."""
    call = locate_call(text, site)
    if call is None:
        return []
    return [kw.arg for kw in call.keywords if kw.arg in ("width", "height", "padding", "alignment")]


def grid_item_name(text: str, site: Frame) -> Union[str, Refusal]:
    """How a ``GridItem`` is spelled where the grid at ``site`` is: ``nv.GridItem`` for ``nv.Grid``.

    A bare ``Grid`` gives a bare ``GridItem``, which the module must bind --
    an import or an assignment at its top level -- since the edit adds no
    import of its own.
    """
    located = _locate(text, site)
    if located is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    tree, call = located
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr == "named_areas":
        func = func.value
    if isinstance(func, ast.Attribute) and func.attr == "Grid":
        return f"{_segment(text, func.value)}.GridItem"
    if isinstance(func, ast.Name) and func.id == "Grid":
        if _binds_name(tree, "GridItem"):
            return "GridItem"
        return Refusal(f"GridItem is not imported in {os.path.basename(site.file)}")
    return Refusal(f"{_segment(text, func)} is not spelled as a Grid; the wrapper cannot be named")


def _binds_name(tree: ast.Module, name: str) -> bool:
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if any((alias.asname or alias.name.split(".")[0]) == name for alias in node.names):
                return True
        elif isinstance(node, ast.Assign):
            if any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
                return True
    return False


def _is_named_area(call: ast.Call) -> bool:
    return isinstance(call.func, ast.Attribute) and call.func.attr == "named_area"


def _item_child(node: ast.expr) -> Optional[ast.expr]:
    """The child expression of a ``GridItem`` call, or ``None`` when ``node`` is not one."""
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
    if name == "named_area":
        func = func.value if isinstance(func, ast.Attribute) else func
        name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
    if name != "GridItem":
        return None
    return _placement_argument(node, "child", 0)


def _placement_argument(call: ast.Call, keyword: str, position: int) -> Optional[ast.expr]:
    """The value of ``keyword`` on ``call``, else its positional argument at ``position``."""
    for kw in call.keywords:
        if kw.arg == keyword:
            return kw.value
    return call.args[position] if position < len(call.args) else None


def _respell_index(text: str, node: ast.expr, start: int) -> Optional[str]:
    """``node`` -- an index literal, or a list or tuple of them -- moved to ``start``, or ``None``."""
    if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        return str(start)
    if isinstance(node, (ast.List, ast.Tuple)) and node.elts:
        values = []
        for elt in node.elts:
            if not (isinstance(elt, ast.Constant) and isinstance(elt.value, int)) or isinstance(elt.value, bool):
                return None
            values.append(int(elt.value))
        shift = start - min(values)
        inside = ", ".join(str(value + shift) for value in values)
        return f"[{inside}]" if isinstance(node, ast.List) else f"({inside})"
    return None


Spelled = Union[str, tuple[str, str]]


def written_alignment(
    text: str, site: Frame, keyword: str, position: Optional[int]
) -> Union[None, Spelled, Refusal]:
    """The alignment written on the call at ``site``: a string, a pair, ``None`` when absent, or a refusal.

    The gate an alignment drag passes before its badge: a value that is a
    name or an expression has no literal to write over.
    """
    call = locate_call(text, site)
    if call is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    node = _placement_argument(call, keyword, position if position is not None else len(call.args))
    if node is None:
        return None
    spelled = _alignment_literal(node)
    if spelled is None:
        return Refusal(f"{keyword} is bound to {_segment(text, node)}")
    return spelled


def plan_alignment(
    text: str, site: Frame, keyword: str, position: Optional[int], value: Spelled
) -> Union[tuple[SpanEdit, ...], Refusal]:
    """The spans that set ``keyword`` on the call at ``site`` to ``value``, a name or an ``(h, v)`` pair.

    A literal is replaced in its own quotes; an absent keyword is inserted
    after the last argument. A value that is not a literal is refused.
    """
    call = locate_call(text, site)
    if call is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    offsets = _Offsets(text)
    node = _placement_argument(call, keyword, position if position is not None else len(call.args))
    if node is None:
        at, prefix = _insertion_point(text, call, offsets)
        return (SpanEdit(at, at, f"{prefix}{keyword}={_spell_alignment(value, None)}"),)
    if _alignment_literal(node) is None:
        return Refusal(f"{keyword} is bound to {_segment(text, node)}")
    start = offsets.of(node.lineno, node.col_offset)
    end = offsets.of(node.end_lineno or node.lineno, node.end_col_offset or 0)
    old = text[start:end]
    return (SpanEdit(start, end, _spell_alignment(value, old), replaces=old),)


def _alignment_literal(node: ast.expr) -> Optional[Spelled]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, (ast.Tuple, ast.List)) and len(node.elts) == 2:
        if all(isinstance(elt, ast.Constant) and isinstance(elt.value, str) for elt in node.elts):
            return (str(node.elts[0].value), str(node.elts[1].value))  # type: ignore[attr-defined]
    return None


def _spell_alignment(value: Spelled, like: Optional[str]) -> str:
    quote = '"'
    if like:
        inner = like.lstrip("([ ")
        if inner and inner[0] in "'\"":
            quote = inner[0]
    if isinstance(value, str):
        return f"{quote}{value}{quote}"
    return f"({quote}{value[0]}{quote}, {quote}{value[1]}{quote})"


# --- spacing and presets -----------------------------------------------------

#: A ``padding`` or ``gap`` as it is written: one int, an ``(h, v)`` pair, or
#: ``(left, top, right, bottom)``.
Spacing = Union[int, tuple[int, ...]]


def written_spacing(text: str, site: Frame, keyword: str) -> Union[None, Spacing, Refusal]:
    """The ``padding`` or ``gap`` written on the call at ``site``, ``None`` when absent, or a refusal.

    The value is an int or a tuple of ints. A value that is a name or an
    expression -- a State among them -- has no literal to write over.
    """
    found = _keyword_node(text, site, keyword)
    if isinstance(found, Refusal):
        return found
    _tree, _call, node = found
    if node is None:
        return None
    spacing = _spacing_literal(node)
    if spacing is None:
        return Refusal(f"{keyword} is bound to {_segment(text, node)}")
    return spacing


def plan_spacing(text: str, site: Frame, keyword: str, value: Spacing) -> Union[tuple[SpanEdit, ...], Refusal]:
    """The spans that set ``keyword`` on the call at ``site`` to ``value``, in the shape ``value`` has.

    An int is written bare, a tuple in the brackets the old value used. An
    absent keyword is inserted after the last argument. A value that is not
    a literal is refused.
    """
    return _plan_keyword(text, site, keyword, _spacing_literal, lambda old: spell_spacing(value, old))


@dataclass(frozen=True)
class Argument:
    """One argument a written preset passes: ``"m"``, or ``size="m"``.

    Attributes:
        value: The literal passed: a string, a number or a bool.
        name: The keyword it is passed by, or ``None`` when positional.
    """

    value: Any
    name: Optional[str] = None


@dataclass(frozen=True)
class Preset:
    """A preset as it is written: ``nv.ButtonStyle.filled("s")``, or ``nv.TypeScale.BODY_MEDIUM``.

    Attributes:
        base: The class the preset hangs off, as spelled: ``nv.ButtonStyle``.
        name: The preset's name: ``filled``.
        arguments: What the call passes, in order; positional ones first.
        called: Whether the preset is called; a type-scale role is an attribute.
    """

    base: str
    name: str
    arguments: tuple[Argument, ...] = ()
    called: bool = True

    def spell(self, like: Optional[str] = None) -> str:
        """The preset as source, its strings in the quotes ``like`` used."""
        head = f"{self.base}.{self.name}"
        if not self.called:
            return head
        quote = _quote_in(like)
        spelled = (
            f"{argument.name}={_spell_literal(argument.value, quote)}"
            if argument.name
            else _spell_literal(argument.value, quote)
            for argument in self.arguments
        )
        return f"{head}({', '.join(spelled)})"


def written_preset(text: str, site: Frame, keyword: str, companion: str) -> Union[None, Preset, Refusal]:
    """The preset of ``companion`` written as ``keyword`` on the call at ``site``, ``None`` when absent, or a refusal.

    A preset is a classmethod of ``companion`` called with literal arguments
    only (``ButtonStyle.filled("m")``), or an attribute of it
    (``TypeScale.TITLE_LARGE``); ``companion`` may carry a module prefix
    there. A name, a ``copy_with(...)`` or a constructor has no preset to
    write over.
    """
    found = _keyword_node(text, site, keyword)
    if isinstance(found, Refusal):
        return found
    _tree, _call, node = found
    if node is None:
        return None
    preset = _preset_literal(node, companion)
    if preset is None:
        return Refusal(f"{keyword} is bound to {_segment(text, node)}")
    return preset


def plan_preset(text: str, site: Frame, keyword: str, preset: Preset) -> Union[tuple[SpanEdit, ...], Refusal]:
    """The spans that set ``keyword`` on the call at ``site`` to ``preset``.

    Whatever expression the keyword holds is replaced, a written preset's
    strings in the quotes it used. An absent keyword is inserted after the
    last argument.
    """
    return _plan_keyword(text, site, keyword, lambda node: node, preset.spell)


def companion_name(text: str, site: Frame, companion: str) -> Union[str, Refusal]:
    """How ``companion``, a class beside the one called at ``site``, is spelled there.

    ``nv.Button`` gives ``nv.ButtonStyle``. A bare class name gives a bare companion, which the module must bind --
    an import or an assignment at its top level -- since the edit adds no
    import of its own.
    """
    located = _locate(text, site)
    if located is None:
        return _not_found(site)
    tree, call = located
    func = call.func
    # A constructor classmethod (``Column.builder(...)``) is called on the
    # class, one attribute up.
    if isinstance(func, ast.Attribute) and func.attr[:1].islower():
        func = func.value
    if isinstance(func, ast.Attribute):
        return f"{_segment(text, func.value)}.{companion}"
    if isinstance(func, ast.Name):
        if _binds_name(tree, companion):
            return companion
        return Refusal(f"{companion} is not imported in {os.path.basename(site.file)}")
    return Refusal(f"{_segment(text, func)} is not a class name; {companion} cannot be spelled beside it")


def _keyword_node(
    text: str, site: Frame, keyword: str
) -> Union[tuple[ast.Module, ast.Call, Optional[ast.expr]], Refusal]:
    """The module, the call at ``site``, and the value ``keyword`` is given there, ``None`` when it is not."""
    located = _locate(text, site)
    if located is None:
        return _not_found(site)
    tree, call = located
    return (tree, call, next((kw.value for kw in call.keywords if kw.arg == keyword), None))


def _plan_keyword(
    text: str,
    site: Frame,
    keyword: str,
    literal: Callable[[ast.expr], Optional[Any]],
    spell: Callable[[Optional[str]], str],
) -> Union[tuple[SpanEdit, ...], Refusal]:
    """Replace the literal ``keyword`` is given on the call at ``site`` with ``spell(old)``.

    An absent keyword is inserted after the last argument. ``literal`` reads
    the value a node spells; a node it cannot read is refused, and so is an
    absent keyword that a ``**`` splat may supply.
    """
    found = _keyword_node(text, site, keyword)
    if isinstance(found, Refusal):
        return found
    _tree, call, node = found
    offsets = _Offsets(text)
    if node is None:
        splat = next((kw for kw in call.keywords if kw.arg is None), None)
        if splat is not None:
            return Refusal(f"{keyword} may come through **{_segment(text, splat.value)}")
        at, prefix = _insertion_point(text, call, offsets)
        return (SpanEdit(at, at, f"{prefix}{keyword}={spell(None)}"),)
    if literal(node) is None:
        return Refusal(f"{keyword} is bound to {_segment(text, node)}")
    start, end = _span_of(offsets, node)
    old = text[start:end]
    return (SpanEdit(start, end, spell(old), replaces=old),)


def _not_found(site: Frame) -> Refusal:
    return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")


def _spacing_literal(node: ast.expr) -> Optional[Spacing]:
    if _is_int(node):
        return int(node.value)  # type: ignore[attr-defined]
    if isinstance(node, (ast.Tuple, ast.List)) and len(node.elts) in (2, 4) and all(_is_int(e) for e in node.elts):
        return tuple(int(e.value) for e in node.elts)  # type: ignore[attr-defined]
    return None


def _is_int(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool)


def spell_spacing(value: Spacing, like: Optional[str] = None) -> str:
    """``value`` as source: an int bare, a tuple in the brackets ``like`` used, parentheses by default."""
    if isinstance(value, int):
        return str(value)
    inside = ", ".join(str(side) for side in value)
    return f"[{inside}]" if like and like.startswith("[") else f"({inside})"


def _preset_literal(node: ast.expr, companion: str) -> Optional[Preset]:
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return Preset(base, node.attr, called=False) if base is not None and _is_class(base, companion) else None
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return None
    base = _dotted(node.func.value)
    if base is None or not _is_class(base, companion):
        return None
    arguments: list[Argument] = []
    for positional in node.args:
        if not _is_plain_literal(positional):
            return None
        arguments.append(Argument(positional.value))  # type: ignore[attr-defined]
    for keyword in node.keywords:
        if keyword.arg is None or not _is_plain_literal(keyword.value):
            return None
        arguments.append(Argument(keyword.value.value, keyword.arg))  # type: ignore[attr-defined]
    return Preset(base, node.func.attr, tuple(arguments))


def _is_plain_literal(node: ast.expr) -> bool:
    """A string, a number or a bool, written as itself."""
    return isinstance(node, ast.Constant) and isinstance(node.value, (str, int, float, bool))


def _spell_literal(value: Any, quote: str) -> str:
    """``value`` as source: a string in ``quote``, anything else as Python prints it."""
    return f"{quote}{value}{quote}" if isinstance(value, str) else repr(value)


def _is_class(base: str, companion: str) -> bool:
    """Whether ``base`` spells ``companion``, with or without a module prefix."""
    return base == companion or base.endswith(f".{companion}")


def _dotted(node: ast.expr) -> Optional[str]:
    """``a.b.c`` for a chain of names, or ``None`` for anything else -- a call in the chain included."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        head = _dotted(node.value)
        return f"{head}.{node.attr}" if head is not None else None
    return None


def _quote_in(like: Optional[str]) -> str:
    """The first quote character in ``like``, or a double quote."""
    for char in like or "":
        if char in "'\"":
            return char
    return '"'


def children_list(text: str, site: Frame, role: str) -> Union[ast.List, Refusal]:
    """The ``children`` list literal written on the call at ``site``, or why there is none.

    The gate a move across containers passes on each side, ``role`` being
    ``"source"`` or ``"destination"``: a list built by ``builder()``, a
    ``ForEach``, a comprehension or any other expression is refused with
    the reason that side has.
    """
    located = _locate(text, site)
    if located is None:
        return Refusal(f"the call at {os.path.basename(site.file)}:{site.line} could not be found")
    _tree, call = located
    name = _segment(text, call.func)
    if isinstance(call.func, ast.Attribute) and call.func.attr == "builder":
        return _data_refusal(f"{name}()", role)
    children = _argument(call, "children")
    if children is None:
        return Refusal(f"no children are written on {name}")
    if isinstance(children, ast.List) and not any(isinstance(elt, ast.Starred) for elt in children.elts):
        if not (len(children.elts) == 1 and isinstance(children.elts[0], ast.Call) and _is_for_each(children.elts[0])):
            return children
        return _data_refusal("a ForEach", role)
    return _data_refusal(_describe_children(text, children), role)


def _data_refusal(what: str, role: str) -> Refusal:
    if role == "source":
        return Refusal(f"the children come from {what}; the child has no expression of its own to move")
    return Refusal(f"the destination's children come from {what}; it cannot take a widget")


def _insert_element(text: str, target: ast.List, slot: int, element: str) -> SpanEdit:
    """Insert ``element`` at ``slot`` of ``target``, with a separator like its neighbours'."""
    offsets = _Offsets(text)
    open_at = offsets.of(target.lineno, target.col_offset) + 1
    elts = target.elts
    if not elts:
        return SpanEdit(open_at, open_at, element)
    starts = [offsets.of(elt.lineno, elt.col_offset) for elt in elts]
    ends = [offsets.of(elt.end_lineno or elt.lineno, elt.end_col_offset or 0) for elt in elts]
    if slot < len(elts):
        gap = text[(ends[slot - 1] if slot > 0 else open_at) : starts[slot]]
        return SpanEdit(starts[slot], starts[slot], element + _separator(gap))
    gap = text[(ends[-2] if len(elts) > 1 else open_at) : starts[-1]]
    return SpanEdit(ends[-1], ends[-1], _separator(gap) + element)


def _separator(gap: str) -> str:
    """A separator like the one in ``gap``: the gap itself when it holds a comma,
    a comma before it when it is a line break, ``", "`` otherwise."""
    if "," in gap:
        return gap
    return "," + gap if "\n" in gap else ", "


def _indent_at(text: str, offset: int) -> str:
    """The leading whitespace of the line holding ``offset``."""
    start = text.rfind("\n", 0, offset) + 1
    line = text[start : text.find("\n", start) if "\n" in text[start:] else len(text)]
    return line[: len(line) - len(line.lstrip())]


def _dest_indent(text: str, target: ast.List, slot: int) -> str:
    offsets = _Offsets(text)
    if target.elts:
        anchor = target.elts[slot] if slot < len(target.elts) else target.elts[-1]
        return _indent_at(text, offsets.of(anchor.lineno, anchor.col_offset))
    return _indent_at(text, offsets.of(target.lineno, target.col_offset))


def _reindent(element: str, source: str, dest: str) -> str:
    """Shift the continuation lines of ``element`` from ``source`` indentation to ``dest``."""
    if source == dest:
        return element
    lines = element.split("\n")
    for i in range(1, len(lines)):
        if lines[i].startswith(source):
            lines[i] = dest + lines[i][len(source) :]
    return "\n".join(lines)


Literal = Union[ast.List, ast.Tuple]


def _order_owner(text: str, tree: ast.Module, call: ast.Call) -> Union[Literal, Refusal]:
    """The list literal whose element order is the order of ``call``'s children."""
    if isinstance(call.func, ast.Attribute) and call.func.attr == "builder":
        items = _argument(call, "items")
        if items is None:
            return Refusal("no items are written on this call")
        return _literal_behind(text, tree, call, items, "items")
    children = _argument(call, "children")
    if children is None:
        return Refusal("no children are written on this call")
    if isinstance(children, ast.List) and len(children.elts) == 1 and isinstance(children.elts[0], ast.Call):
        provider = children.elts[0]
        if _is_for_each(provider):
            items = _argument(provider, "items")
            if items is None:
                return Refusal("no items are written on the ForEach")
            return _literal_behind(text, tree, call, items, "items")
    return _literal_behind(text, tree, call, children, "children")


def _literal_behind(text: str, tree: ast.Module, call: ast.Call, expr: ast.expr, what: str) -> Union[Literal, Refusal]:
    """``expr`` as the list literal it iterates in order, or why it has none."""
    if isinstance(expr, (ast.List, ast.Tuple)):
        return expr
    if isinstance(expr, ast.ListComp):
        if len(expr.generators) != 1:
            return Refusal("the comprehension has more than one for")
        generator = expr.generators[0]
        if generator.ifs:
            return Refusal("the comprehension filters its items")
        return _literal_behind(text, tree, call, generator.iter, what)
    if isinstance(expr, ast.Name):
        return _binding_of(text, tree, call, expr)
    return Refusal(f"{what} are {_describe_children(text, expr)}, not one list")


def _binding_of(text: str, tree: ast.Module, call: ast.Call, use: ast.Name) -> Union[Literal, Refusal]:
    """The list literal ``use`` names, or why the name's order cannot be trusted.

    The name must be bound exactly once in the innermost scope that binds it
    -- the function holding the call, else the module -- by a plain assignment
    of a literal, and mentioned nowhere else in that scope: a second binding,
    an ``append``, a parameter, or a read from another function could each put
    the order somewhere other than the literal.
    """
    name = use.id
    scope: ast.AST = tree
    function = _enclosing_function(tree, call)
    if function is not None:
        if any(arg.arg == name for arg in function.args.args + function.args.kwonlyargs):
            return Refusal(f"{name} is a parameter of {function.name}")
        if _bindings(function, name):
            scope = function
    bindings = _bindings(scope, name)
    if not bindings:
        return Refusal(f"{name} is not bound to a list literal in this file")
    if len(bindings) > 1:
        return Refusal(f"{name} is bound more than once")
    target, value = bindings[0]
    if not isinstance(value, (ast.List, ast.Tuple)):
        return Refusal(f"{name} is bound to {_segment(text, value)}, not one list")
    mentions = [node for node in ast.walk(scope) if isinstance(node, ast.Name) and node.id == name]
    if any(node is not target and node is not use for node in mentions):
        return Refusal(f"{name} is used again after {name} = [...]")
    return value


def _enclosing_function(tree: ast.Module, call: ast.Call) -> Optional[Union[ast.FunctionDef, ast.AsyncFunctionDef]]:
    """The innermost function whose body holds ``call``, or ``None`` at module level."""
    start, end = (call.lineno, call.col_offset), (call.end_lineno or call.lineno, call.end_col_offset or 0)
    innermost: Optional[Union[ast.FunctionDef, ast.AsyncFunctionDef]] = None
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if (node.lineno, node.col_offset) <= start and end <= (node.end_lineno or 0, node.end_col_offset or 0):
            if innermost is None or node.lineno >= innermost.lineno:
                innermost = node
    return innermost


def _bindings(scope: ast.AST, name: str) -> list[tuple[ast.Name, ast.expr]]:
    """Every statement in ``scope``'s own body that binds ``name``, as ``(target, value)``.

    Nested functions, classes and lambdas are scopes of their own and are not
    entered. A loop target or an augmented assignment counts as a binding too,
    with the expression it draws from as its value.
    """
    found: list[tuple[ast.Name, ast.expr]] = []
    stack: list[ast.AST] = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    found.append((target, node.value))
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
            if isinstance(node.target, ast.Name) and node.target.id == name:
                found.append((node.target, node.value or node.target))
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            if isinstance(node.target, ast.Name) and node.target.id == name:
                found.append((node.target, node.iter))
        stack.extend(ast.iter_child_nodes(node))
    return found


def _argument(call: ast.Call, keyword: str) -> Optional[ast.expr]:
    """The value of ``keyword`` on ``call``, else its first positional argument."""
    for kw in call.keywords:
        if kw.arg == keyword:
            return kw.value
    return call.args[0] if call.args else None


def _is_for_each(node: ast.Call) -> bool:
    func = node.func
    return (isinstance(func, ast.Name) and func.id == "ForEach") or (
        isinstance(func, ast.Attribute) and func.attr == "ForEach"
    )


def apply_spans(text: str, spans: Iterable[SpanEdit]) -> tuple[str, tuple[SpanEdit, ...]]:
    """Apply ``spans`` to ``text``; return the new text and the edits that undo it.

    Spans are applied front to back with a running shift, so several at one
    offset land in the order given.
    """
    ordered = sorted(enumerate(spans), key=lambda item: (item[1].start, item[0]))
    shift = 0
    out = text
    inverse: list[SpanEdit] = []
    for _index, span in ordered:
        start, end = span.start + shift, span.end + shift
        old = out[start:end]
        out = out[:start] + span.text + out[end:]
        inverse.append(SpanEdit(start, start + len(span.text), old, replaces=span.text))
        shift += len(span.text) - (end - start)
    return out, tuple(inverse)


def still_applies(text: str, spans: Iterable[SpanEdit]) -> bool:
    """Whether every span still finds the text it expects to replace."""
    return all(text[span.start : span.end] == span.replaces for span in spans)


class EditLog:
    """The edits layout edit mode wrote this process, newest last, and what each did.

    One per dev runner, shared by every window's mode. ``undo`` reverts the
    newest edit only if the text it wrote is still at its spans, and ``redo``
    reapplies the newest undone one under the same check; a new edit drops
    what was undone. ``outcome`` holds what the reload after an edit
    reported, for the mode's badge. All methods run on the UI thread.
    """

    def __init__(self) -> None:
        self._edits: list[Edit] = []
        # Undone edits, newest last, each with the spans that put it back --
        # the inverse of its inverse, so they carry the offsets and the text
        # expected at them the way a fresh plan would.
        self._undone: list[tuple[Edit, tuple[tuple[SpanEdit, ...], ...]]] = []
        # The edit whose reload has not landed yet, and whether it was an undo,
        # so the check after the reload knows which sizes to expect.
        self._pending: Optional[tuple[Edit, bool]] = None
        self.outcome: Optional[str] = None
        # Told after every reload, landed or failed, edit or not: a mode
        # holding widgets of the old tree has to re-resolve them. Weak, so a
        # closed window's mode does not outlive it here.
        self._reloaded: list[weakref.WeakMethod[Callable[[bool], None]]] = []

    @property
    def pending(self) -> Optional[Edit]:
        """The edit written but not yet reloaded, or ``None``."""
        return self._pending[0] if self._pending is not None else None

    @property
    def undoable(self) -> bool:
        """Whether there is an edit left to undo."""
        return bool(self._edits)

    @property
    def redoable(self) -> bool:
        """Whether there is an undone edit left to redo."""
        return bool(self._undone)

    def on_reloaded(self, method: Callable[[bool], None]) -> None:
        """Call ``method`` -- a bound method -- after each reload, with whether it landed."""
        self._reloaded.append(weakref.WeakMethod(method))  # type: ignore[arg-type]

    def _notify_reloaded(self, landed: bool) -> None:
        for ref in list(self._reloaded):
            method = ref()
            if method is None:
                self._reloaded.remove(ref)
                continue
            try:
                method(landed)
            except Exception:
                logger.debug("edit log: a reload listener failed", exc_info=True)

    def apply(self, edit: Edit) -> None:
        """Write ``edit`` to its file -- or its two files -- and remember how to undo it.

        A second file that cannot be written leaves the first as it was.
        """
        text = _read(edit.file)
        new_text, edit.inverse = apply_spans(text, edit.spans)
        if edit.other_file:
            other_text = _read(edit.other_file)
            new_other, edit.other_inverse = apply_spans(other_text, edit.other_spans)
            _write(edit.file, new_text)
            try:
                _write(edit.other_file, new_other)
            except OSError:
                _write(edit.file, text)
                raise
        else:
            _write(edit.file, new_text)
        self._edits.append(edit)
        self._undone.clear()
        self._pending = (edit, False)
        self.outcome = None

    def undo(self) -> tuple[Optional[Edit], str]:
        """Revert the newest edit. Returns it and a one-line notice.

        Refused, with the edit left on the stack, when the written text is no
        longer at its spans -- a hand edit has moved it, and applying the
        inverse there would corrupt whatever replaced it.
        """
        if not self._edits:
            return (None, "nothing to undo")
        edit = self._edits[-1]
        texts = [_read(path) for path in edit.files]
        inverses = (edit.inverse, edit.other_inverse)
        for path, text, inverse in zip(edit.files, texts, inverses):
            if not still_applies(text, inverse):
                return (None, f"cannot undo: {os.path.basename(path)} changed under the edit")
        forward: list[tuple[SpanEdit, ...]] = []
        for path, text, inverse in zip(edit.files, texts, inverses):
            new_text, again = apply_spans(text, inverse)
            _write(path, new_text)
            forward.append(again)
        self._edits.pop()
        self._undone.append((edit, tuple(forward)))
        self._pending = (edit, True)
        self.outcome = None
        return (edit, "undoing " + _summary(edit))

    def redo(self) -> tuple[Optional[Edit], str]:
        """Reapply the newest undone edit. Returns it and a one-line notice.

        Refused, with the edit left undone, when the text it would replace is
        no longer at its spans.
        """
        if not self._undone:
            return (None, "nothing to redo")
        edit, forward = self._undone[-1]
        texts = [_read(path) for path in edit.files]
        for path, text, spans in zip(edit.files, texts, forward):
            if not still_applies(text, spans):
                return (None, f"cannot redo: {os.path.basename(path)} changed under the edit")
        inverses: list[tuple[SpanEdit, ...]] = []
        for path, text, spans in zip(edit.files, texts, forward):
            new_text, inverse = apply_spans(text, spans)
            _write(path, new_text)
            inverses.append(inverse)
        edit.inverse = inverses[0]
        if edit.other_file:
            edit.other_inverse = inverses[1]
        self._undone.pop()
        self._edits.append(edit)
        self._pending = (edit, False)
        self.outcome = None
        return (edit, "redoing " + _summary(edit))

    def after_reload(self, roots: Iterable[Any]) -> Optional[str]:
        """Check the pending edit against the rebuilt trees; return a badge or ``None``.

        Called after every reload that landed, so the listeners hear about
        hand edits too.
        """
        pending, self._pending = self._pending, None
        try:
            outcome = self._check(pending, list(roots)) if pending is not None else None
            self.outcome = outcome
        finally:
            self._notify_reloaded(True)
        return outcome

    @staticmethod
    def _check(pending: tuple[Edit, bool], roots: list[Any]) -> Optional[str]:
        edit, undone = pending
        expected = edit.before if undone else edit.expected
        instances = [node for root in roots for node in widgets_built_at(root, edit.site, edit.widget or None)]
        if not instances:
            return f"reloaded, but no widget is built at {os.path.basename(edit.file)}:{edit.site.line}"
        if edit.kind == "move" and edit.destination is not None:
            return _check_move_across(roots, edit, undone, instances[0])
        if edit.kind == "delete":
            return _check_deleted(instances[0], edit, undone)
        if edit.kind == "text":
            return _check_text(instances[0], str(edit.before["text"] if undone else edit.after["text"]))
        if edit.kind == "move":
            return _check_placed(instances[0], expected, edit.child)
        if edit.kind == "align":
            return _check_aligned(instances[0], expected)
        if edit.kind == "spacing":
            return _check_spacing(instances[0], expected)
        if edit.kind == "preset":
            keyword = next(iter(edit.after))
            spelled = edit.before.get(keyword, "") if undone else edit.after[keyword]
            return _check_preset(instances[0], keyword, str(spelled))
        rect = getattr(instances[0], "layout_rect", None)
        if rect is None:
            return None
        got = {"width": int(rect[2]), "height": int(rect[3])}
        for axis, want in expected.items():
            if abs(got[axis] - int(want)) > SNAP_BAND:
                return f"{axis} landed at {got[axis]}, expected {want}"
        return None

    def reload_failed(self, traceback_text: str) -> Optional[str]:
        """Blame the pending edit for a failed reload; return the badge or ``None``.

        The listeners hear of the reload whether or not an edit was pending.
        """
        pending, self._pending = self._pending, None
        outcome = None
        if pending is not None:
            last = traceback_text.strip().splitlines()[-1] if traceback_text.strip() else "unknown error"
            outcome = self.outcome = f"reload failed: {last}"
        self._notify_reloaded(False)
        return outcome


def _check_aligned(host: Any, place: Mapping[str, Any]) -> Optional[str]:
    """Whether the aligned widget sits where the ghost said.

    The widget is ``host``'s child at ``index``, or ``host`` itself at ``-1``.
    """
    from nuiitivet._interaction.perception import global_visual_rect

    from .reorder import siblings

    index = int(place["index"])
    node = host
    if index >= 0:
        children = siblings(host)
        if index >= len(children):
            return f"reloaded, but {type(host).__name__} has {len(children)} children, expected {index + 1} or more"
        node = children[index]
    rect = global_visual_rect(node)
    if rect is None:
        return None
    for axis, at in (("x", rect[0]), ("y", rect[1])):
        if axis in place and abs(at - int(place[axis])) > SNAP_BAND:
            return f"{axis} landed at {int(at)}, expected {int(place[axis])}"
    return None


def _check_placed(container: Any, place: Mapping[str, Any], child: str) -> Optional[str]:
    """Whether ``container`` holds a ``child`` where ``place`` says: at a slot, or in a grid cell."""
    if "row" in place:
        return _check_cell(container, int(place["row"]), int(place["column"]), child)
    return _check_slot(container, int(place["slot"]), child)


def _check_slot(container: Any, slot: int, child: str) -> Optional[str]:
    """Whether ``container``'s child at ``slot`` is of the class the move put there.

    A class name is all the rebuilt child shares with the one that was
    dragged, so this catches a move that landed nowhere or on the wrong
    list, not one that swapped two children of a kind.
    """
    from nuiitivet.layout.layout_utils import expand_layout_children

    from .reorder import inner

    children = expand_layout_children(container.children_snapshot())
    if slot >= len(children):
        return f"reloaded, but {type(container).__name__} has {len(children)} children, expected {slot + 1} or more"
    got = type(inner(children[slot])).__name__
    if child and got != child:
        return f"position {slot + 1} holds {got}, expected {child}"
    return None


def _check_cell(grid: Any, row: int, column: int, child: str) -> Optional[str]:
    """Whether a child of class ``child`` starts at ``(row, column)`` of ``grid``."""
    from .reorder import inner, placement, siblings

    found = []
    for item in siblings(grid):
        placed = placement(grid, item)
        if placed is not None and placed[:2] == (row, column):
            found.append(type(inner(item)).__name__)
    if not found:
        return f"reloaded, but nothing starts at row {row}, column {column}"
    if child and child not in found:
        return f"row {row}, column {column} holds {', '.join(found)}, expected {child}"
    return None


def _check_move_across(roots: list[Any], edit: Edit, undone: bool, source: Any) -> Optional[str]:
    """Whether the child left its source and sits at its place in the destination, or the reverse."""
    from nuiitivet.layout.layout_utils import expand_layout_children

    if undone:
        return _check_placed(source, edit.before, edit.child)
    assert edit.destination is not None
    targets = [node for root in roots for node in widgets_built_at(root, edit.destination, edit.dest_widget or None)]
    if not targets:
        return f"reloaded, but no widget is built at {os.path.basename(edit.destination.file)}:{edit.destination.line}"
    remaining = len(expand_layout_children(source.children_snapshot()))
    if remaining != int(edit.before["count"]) - 1:
        return f"{edit.parent_layout} still has {remaining} children, expected {int(edit.before['count']) - 1}"
    return _check_placed(targets[0], edit.expected, edit.child)


def _check_deleted(container: Any, edit: Edit, undone: bool) -> Optional[str]:
    """Whether the child is gone from ``container`` -- or, after an undo, back at its place."""
    from nuiitivet.layout.layout_utils import expand_layout_children

    if undone:
        return _check_placed(container, edit.before, edit.child)
    remaining = len(expand_layout_children(container.children_snapshot()))
    expected = int(edit.before["count"]) - 1
    if remaining != expected:
        return f"{edit.parent_layout} still has {remaining} children, expected {expected}"
    return None


def _check_spacing(node: Any, expected: Mapping[str, Any]) -> Optional[str]:
    """Whether ``node``'s gap, or its padding on every side, is what the edit wrote."""
    from nuiitivet.layout.metrics import normalize_padding

    if "gap" in expected:
        gap, want = int(getattr(node, "gap", 0)), int(expected["gap"])
        return None if gap == want else f"gap landed at {gap}, expected {want}"
    sides = tuple(normalize_padding(getattr(node, "padding", 0)))
    wanted = tuple(int(expected[side]) for side in ("left", "top", "right", "bottom"))
    return None if sides == wanted else f"padding landed at {sides}, expected {wanted}"


def _check_preset(node: Any, keyword: str, spelled: str) -> Optional[str]:
    """Whether ``node`` holds the preset ``spelled`` (``filled s``: the name, then its arguments in the order
    the preset takes them) for ``keyword``. An empty name checks nothing."""
    from .presets import family_of, held, same, value_of

    family = family_of(node, keyword)
    if not spelled or family is None:
        return None
    name, *tokens = spelled.split()
    choice = family.choice(name)
    if choice is None:
        return f"{family.companion.__name__} has no preset {name}"
    arguments = {parameter.name: parameter.parse(token) for parameter, token in zip(choice.parameters, tokens)}
    value = value_of(family, name, arguments)
    if any(same(candidate, value) for candidate in held(node, keyword)):
        return None
    return f"{keyword} is not {spelled} after the reload"


def _check_text(node: Any, text: str) -> Optional[str]:
    """Whether ``node`` -- or a widget it builds for itself -- shows ``text``."""
    shown: list[str] = []
    pending = [node]
    while pending:
        current = pending.pop()
        for attr in ("label", "text", "title"):
            value = getattr(current, attr, None)
            value = getattr(value, "value", value)
            if isinstance(value, str):
                if value == text:
                    return None
                shown.append(value)
        try:
            pending.extend(current.children_snapshot())
        except Exception:
            continue
    if shown:
        return f"text landed as {shown[0]!r}, expected {text!r}"
    return f"reloaded, but nothing shows {text!r}"


def _summary(edit: Edit) -> str:
    if edit.kind == "delete":
        return f"{edit.child} removed"
    if edit.kind == "move" and edit.destination is not None:
        return f"{edit.child} → {edit.dest_widget}"
    if edit.kind == "move" and "row" in edit.after:
        return f"{edit.child} → row {edit.after['row']}, column {edit.after['column']}"
    if edit.kind == "move" and "area" in edit.after:
        return f"{edit.child} → area {edit.after['area']}"
    if edit.kind == "move":
        return f"{edit.child} → position {int(edit.after['slot']) + 1}"
    return ", ".join(f"{name} → {value}" for name, value in edit.after.items())


def _describe_children(text: str, node: ast.expr) -> str:
    if isinstance(node, (ast.ListComp, ast.GeneratorExp)):
        return "a comprehension"
    if isinstance(node, ast.Starred):
        return "a spread"
    if isinstance(node, (ast.Name, ast.Attribute)):
        return f"bound to {_segment(text, node)}"
    if isinstance(node, ast.Call):
        return f"the result of {_segment(text, node.func)}(...)"
    return "an expression"


def _is_literal(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float, str))
        and not isinstance(node.value, bool)
    )


def _segment(text: str, node: ast.expr) -> str:
    return ast.get_source_segment(text, node) or type(node).__name__


def _spell(value: Value, like: Optional[str]) -> str:
    """``value`` as source: an int bare, a string in the quotes ``like`` used."""
    if isinstance(value, int):
        return str(value)
    quote = like[0] if like and like[0] in "'\"" else '"'
    return f"{quote}{value}{quote}"


def _insertion_point(text: str, call: ast.Call, offsets: "_Offsets") -> tuple[int, str]:
    """Where a new keyword goes, and what precedes it: after the last argument,
    or straight after the opening parenthesis of an empty call."""
    last: Optional[ast.expr] = None
    for arg in (*call.args, *(kw.value for kw in call.keywords)):
        if last is None or (arg.end_lineno or 0, arg.end_col_offset or 0) > (
            last.end_lineno or 0,
            last.end_col_offset or 0,
        ):
            last = arg
    if last is not None:
        return (offsets.of(last.end_lineno or last.lineno, last.end_col_offset or 0), ", ")
    func_end = offsets.of(call.func.end_lineno or call.func.lineno, call.func.end_col_offset or 0)
    return (text.index("(", func_end) + 1, "")


class _Offsets:
    """Turn ``ast``'s line and UTF-8 byte column into a character offset."""

    def __init__(self, text: str) -> None:
        self._text = text
        starts = [0]
        for index, char in enumerate(text):
            if char == "\n":
                starts.append(index + 1)
        self._starts = starts

    def of(self, line: int, column: int) -> int:
        start = self._starts[line - 1]
        end = self._starts[line] if line < len(self._starts) else len(self._text)
        head = self._text[start:end].encode("utf-8")[:column]
        return start + len(head.decode("utf-8"))


def is_project_file(path: str, root: pathlib.Path) -> bool:
    """Whether ``path`` is the human's to edit: under ``root``, not under an install directory.

    Site directories and the standard library are refused, inside ``root``
    too, where a project-local ``.venv`` lives. A construction site keeps only
    frames that pass this, so a size is never written into a package or into a
    debugger's launcher.
    """
    from .reloader import site_directories

    try:
        resolved = pathlib.Path(path).resolve()
        root = root.resolve()
    except OSError:
        return False
    return _under(resolved, root) and not any(_under(resolved, site) for site in site_directories())


def _under(path: "pathlib.Path", directory: "pathlib.Path") -> bool:
    try:
        path.relative_to(directory)
    except ValueError:
        return False
    return True


def _read(path: str) -> str:
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def _write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


__all__ = [
    "Argument",
    "Edit",
    "EditLog",
    "Refusal",
    "SNAP_BAND",
    "Preset",
    "SpanEdit",
    "Spacing",
    "Value",
    "apply_spans",
    "cell_refusal",
    "children_list",
    "companion_name",
    "discarded_keywords",
    "grid_item_name",
    "host_child_refusal",
    "is_project_file",
    "locate_call",
    "plan_alignment",
    "plan_area",
    "plan_cell",
    "plan_keywords",
    "plan_move",
    "plan_move_across",
    "plan_preset",
    "plan_spacing",
    "spell_spacing",
    "still_applies",
    "written_alignment",
    "written_preset",
    "written_spacing",
]
