"""Tests for span surgery on a widget's construction site.

What has to hold: the edit lands on exactly the call that built the widget --
even when a line holds several -- replaces or inserts one keyword without
touching anything around it, refuses whatever it cannot write as a literal,
and can be undone only while the text it wrote is still there.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any, Iterator

import pytest

from nuiitivet.dev import source
from nuiitivet.dev.source import Frame
from nuiitivet.dev.source_edit import (
    Argument,
    Edit,
    EditLog,
    Preset,
    Refusal,
    SpanEdit,
    apply_spans,
    cell_refusal,
    companion_name,
    discarded_keywords,
    grid_item_name,
    locate_call,
    plan_alignment,
    plan_area,
    plan_cell,
    plan_delete,
    plan_keywords,
    plan_move,
    plan_move_across,
    plan_preset,
    plan_spacing,
    plan_text,
    still_applies,
    text_literal,
    written_alignment,
    written_preset,
    written_spacing,
)
from nuiitivet.layout.column import Column
from nuiitivet.testing import mount
from nuiitivet.widgets.text import TextBase as Text


def _site(text: str, snippet: str, *, file: str = "app.py") -> Frame:
    """The frame of the call whose source is exactly ``snippet``."""
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Call) and ast.get_source_segment(text, node) == snippet:
            return Frame(file, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, "build")
    raise AssertionError(f"no call {snippet!r} in the text")


def _edited(text: str, snippet: str, **changes: Any) -> str:
    planned = plan_keywords(text, _site(text, snippet), changes)
    assert not isinstance(planned, Refusal), planned.reason
    return apply_spans(text, planned)[0]


# --- locating ----------------------------------------------------------------


def test_the_call_is_matched_on_its_full_span() -> None:
    """``Text("a").modifier(m)`` holds two calls starting at one column, each
    building a widget of its own."""
    text = 'x = Text("a", width=1).modifier(m)\n'

    inner = locate_call(text, _site(text, 'Text("a", width=1)'))
    outer = locate_call(text, _site(text, 'Text("a", width=1).modifier(m)'))

    assert inner is not None and outer is not None
    assert ast.get_source_segment(text, inner) == 'Text("a", width=1)'
    assert ast.get_source_segment(text, outer) == 'Text("a", width=1).modifier(m)'


def test_without_a_column_the_lines_only_call_is_accepted() -> None:
    text = 'x = Text("a")\ny = [Text("b"), Text("c")]\n'

    assert locate_call(text, Frame("app.py", 1, None, None, None, "f")) is not None
    assert locate_call(text, Frame("app.py", 2, None, None, None, "f")) is None


def test_a_site_that_matches_nothing_is_refused() -> None:
    text = 'x = Text("a")\n'

    planned = plan_keywords(text, Frame("app.py", 1, 40, 1, 50, "f"), {"width": 1})

    assert isinstance(planned, Refusal)
    assert "app.py:1" in planned.reason


def test_a_file_that_does_not_parse_is_refused() -> None:
    planned = plan_keywords("x = Text(\n", Frame("app.py", 1, 4, 1, 9, "f"), {"width": 1})

    assert isinstance(planned, Refusal)


# --- replacing and inserting -----------------------------------------------


def test_an_int_literal_is_replaced_in_place() -> None:
    assert _edited('Text("a", width=180)\n', 'Text("a", width=180)', width=240) == 'Text("a", width=240)\n'


def test_a_string_literal_keeps_its_quotes() -> None:
    assert _edited("Text('a', width='wt')\n", "Text('a', width='wt')", width="auto") == "Text('a', width='auto')\n"


def test_an_int_becomes_a_double_quoted_string() -> None:
    assert _edited("Text('a', width=180)\n", "Text('a', width=180)", width="wt") == "Text('a', width=\"wt\")\n"


def test_an_absent_keyword_is_inserted_after_the_last_argument() -> None:
    assert _edited('Text("a")\n', 'Text("a")', width=240) == 'Text("a", width=240)\n'


def test_an_absent_keyword_goes_after_an_existing_keyword() -> None:
    assert _edited('Text("a", key="k")\n', 'Text("a", key="k")', height=40) == 'Text("a", key="k", height=40)\n'


def test_an_empty_call_gets_its_first_keyword() -> None:
    assert _edited("Spacer()\n", "Spacer()", width=240) == "Spacer(width=240)\n"


def test_two_absent_keywords_land_in_the_order_given() -> None:
    assert _edited('Text("a")\n', 'Text("a")', width=240, height=40) == 'Text("a", width=240, height=40)\n'


def test_a_replacement_and_an_insertion_combine() -> None:
    assert (
        _edited('Text("a", width=180)\n', 'Text("a", width=180)', width=240, height=40)
        == 'Text("a", width=240, height=40)\n'
    )


def test_a_multi_line_call_is_edited_where_its_last_argument_ends() -> None:
    text = 'Text(\n    "a",\n    key="k",\n)\n'

    assert _edited(text, text.strip(), width=240) == 'Text(\n    "a",\n    key="k", width=240,\n)\n'


def test_non_ascii_text_before_the_keyword_does_not_shift_the_span() -> None:
    """``ast`` columns are UTF-8 bytes; the file is edited in characters."""
    text = 'Text("こんにちは", width=180)\n'

    assert _edited(text, text.strip(), width=240) == 'Text("こんにちは", width=240)\n'


def test_only_the_call_at_the_site_is_edited_when_a_line_holds_two() -> None:
    text = 'Row([Text("a", width=1), Text("b", width=1)])\n'

    assert _edited(text, 'Text("b", width=1)', width=2) == 'Row([Text("a", width=1), Text("b", width=2)])\n'


def test_the_chained_wrapper_is_edited_without_touching_the_inner_call() -> None:
    text = 'Text("a", width=1).modifier(m)\n'

    assert _edited(text, text.strip(), width=2) == 'Text("a", width=1).modifier(m, width=2)\n'


# --- refusals ----------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    ["self.card_w", "w * 2", "width", "some_call()", "-1", "True", "None"],
)
def test_a_value_that_is_not_a_literal_is_refused_by_name(value: str) -> None:
    text = f'Text("a", width={value})\n'

    planned = plan_keywords(text, _site(text, text.strip()), {"width": 240})

    assert isinstance(planned, Refusal)
    assert value in planned.reason


def test_a_keyword_that_may_come_through_a_splat_is_refused() -> None:
    text = 'Text("a", **opts)\n'

    planned = plan_keywords(text, _site(text, text.strip()), {"width": 240})

    assert isinstance(planned, Refusal)
    assert "**opts" in planned.reason


# --- spans -------------------------------------------------------------------


def test_applying_the_inverse_restores_the_text() -> None:
    text = 'Text("a", width=180)\n'
    spans = plan_keywords(text, _site(text, text.strip()), {"width": 240, "height": 40})
    assert not isinstance(spans, Refusal)

    edited, inverse = apply_spans(text, spans)
    restored, _forward = apply_spans(edited, inverse)

    assert restored == text
    assert still_applies(edited, inverse)


def test_an_inverse_no_longer_applies_once_the_text_moved() -> None:
    text = 'Text("a", width=180)\n'
    spans = plan_keywords(text, _site(text, text.strip()), {"width": 240})
    assert not isinstance(spans, Refusal)
    edited, inverse = apply_spans(text, spans)

    assert not still_applies("# added\n" + edited, inverse)
    assert not still_applies(edited.replace("240", "250"), inverse)


# --- the edit log ------------------------------------------------------------


# --- moving a list element ---------------------------------------------------


def _moved(text: str, snippet: str, index: int, slot: int, count: int = 3) -> str:
    planned = plan_move(text, _site(text, snippet), index, slot, count)
    assert not isinstance(planned, Refusal), planned.reason
    return apply_spans(text, planned)[0]


def _refused(text: str, snippet: str, index: int, slot: int, count: int = 3) -> str:
    planned = plan_move(text, _site(text, snippet), index, slot, count)
    assert isinstance(planned, Refusal)
    return planned.reason


_LIST = "Column(children=[a(), b(), c()])"


def test_a_middle_element_moves_to_the_front() -> None:
    assert _moved(_LIST, _LIST, 1, 0) == "Column(children=[b(), a(), c()])"


def test_the_first_element_moves_to_the_end() -> None:
    assert _moved(_LIST, _LIST, 0, 2) == "Column(children=[b(), c(), a()])"


def test_the_last_element_moves_to_the_front() -> None:
    assert _moved(_LIST, _LIST, 2, 0) == "Column(children=[c(), a(), b()])"


def test_a_positional_children_list_is_edited_too() -> None:
    text = "Row([a(), b()])"
    assert _moved(text, text, 0, 1, count=2) == "Row([b(), a()])"


def test_a_multi_line_list_keeps_its_indentation_and_trailing_comma() -> None:
    text = "Column(\n    children=[\n        a(),\n        b(),\n        c(),\n    ],\n)"

    moved = _moved(text, text, 2, 0)

    assert moved == "Column(\n    children=[\n        c(),\n        a(),\n        b(),\n    ],\n)"


def test_the_inverse_of_a_move_restores_the_text() -> None:
    planned = plan_move(_LIST, _site(_LIST, _LIST), 0, 2, 3)
    assert not isinstance(planned, Refusal)
    moved, inverse = apply_spans(_LIST, planned)

    assert still_applies(moved, inverse)
    assert apply_spans(moved, inverse)[0] == _LIST


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Column(children=[a() for _ in items])", "items is not bound to a list literal in this file"),
        ("Column(children=items)", "items is not bound to a list literal in this file"),
        ("Column(children=head + tail)", "children are an expression, not one list"),
        ("Column(children=make())", "children are the result of make(...), not one list"),
        ("Column(children=[a(), *rest])", "the list spreads rest"),
        ("Column(gap=0)", "no children are written on this call"),
    ],
)
def test_children_that_are_not_one_list_literal_are_refused(text: str, reason: str) -> None:
    assert _refused(text, text, 0, 1, count=2) == reason


def test_a_list_whose_length_disagrees_with_layout_is_refused() -> None:
    assert _refused(_LIST, _LIST, 0, 1, count=2) == "the list holds 3 elements but layout saw 2 children"


# --- moving between two lists -----------------------------------------------


def _across(text: str, source: str, index: int, count: int, dest: str, slot: int, dest_count: int) -> str:
    """Move within one text; both span sets apply to it."""
    planned = plan_move_across(text, _site(text, source), index, count, text, _site(text, dest), slot, dest_count)
    assert not isinstance(planned, Refusal), planned.reason
    removal, insertion = planned
    return apply_spans(text, removal + insertion)[0]


_TWO = "Column(children=[Row(children=[a(), b()]), Row(children=[c()])])"


def test_an_element_moves_from_one_list_to_another_with_the_destinations_separator() -> None:
    moved = _across(_TWO, "Row(children=[a(), b()])", 0, 2, "Row(children=[c()])", 1, 1)
    assert moved == "Column(children=[Row(children=[b()]), Row(children=[c(), a()])])"


def test_an_element_moves_to_the_front_of_another_list() -> None:
    moved = _across(_TWO, "Row(children=[a(), b()])", 1, 2, "Row(children=[c()])", 0, 1)
    assert moved == "Column(children=[Row(children=[a()]), Row(children=[b(), c()])])"


def test_the_only_element_leaves_an_empty_list_behind() -> None:
    text = "Column(children=[Row(children=[a(),]), Row(children=[c()])])"
    moved = _across(text, "Row(children=[a(),])", 0, 1, "Row(children=[c()])", 1, 1)
    assert moved == "Column(children=[Row(children=[]), Row(children=[c(), a()])])"


def test_an_empty_list_takes_the_element_bare() -> None:
    text = "Column(children=[Row(children=[a(), b()]), Row(children=[])])"
    moved = _across(text, "Row(children=[a(), b()])", 0, 2, "Row(children=[])", 0, 0)
    assert moved == "Column(children=[Row(children=[b()]), Row(children=[a()])])"


def test_a_multi_line_element_takes_the_destinations_indentation() -> None:
    text = (
        "Column(\n"
        "    children=[\n"
        "        Row(children=[\n"
        "            a(\n"
        "                1,\n"
        "            ),\n"
        "            b(),\n"
        "        ]),\n"
        "        Row(\n"
        "            children=[\n"
        "                c(),\n"
        "            ],\n"
        "        ),\n"
        "    ],\n"
        ")"
    )
    source = "Row(children=[\n            a(\n                1,\n            ),\n            b(),\n        ])"
    dest = "Row(\n            children=[\n                c(),\n            ],\n        )"

    moved = _across(text, source, 0, 2, dest, 1, 1)

    assert moved == (
        "Column(\n"
        "    children=[\n"
        "        Row(children=[\n"
        "            b(),\n"
        "        ]),\n"
        "        Row(\n"
        "            children=[\n"
        "                c(),\n"
        "                a(\n"
        "                    1,\n"
        "                ),\n"
        "            ],\n"
        "        ),\n"
        "    ],\n"
        ")"
    )


def test_a_move_between_files_yields_one_span_set_per_file() -> None:
    src = "Row(children=[a(), b()])"
    dst = "Row(children=[c()])"
    planned = plan_move_across(src, _site(src, src), 0, 2, dst, _site(dst, dst, file="side.py"), 0, 1)
    assert not isinstance(planned, Refusal)
    removal, insertion = planned

    assert apply_spans(src, removal)[0] == "Row(children=[b()])"
    assert apply_spans(dst, insertion)[0] == "Row(children=[a(), c()])"


@pytest.mark.parametrize(
    ("text", "source", "dest", "reason"),
    [
        (
            "Column(children=[Row(children=[a() for a in items]), Row(children=[c()])])",
            "Row(children=[a() for a in items])",
            "Row(children=[c()])",
            "the children come from a comprehension; the child has no expression of its own to move",
        ),
        (
            "Column(children=[Row(children=[a(), b()]), Row.builder(items, make)])",
            "Row(children=[a(), b()])",
            "Row.builder(items, make)",
            "the destination's children come from Row.builder(); it cannot take a widget",
        ),
        (
            "Column(children=[Row(children=[a(), b()]), Row(children=[ForEach(items, make)])])",
            "Row(children=[a(), b()])",
            "Row(children=[ForEach(items, make)])",
            "the destination's children come from a ForEach; it cannot take a widget",
        ),
    ],
)
def test_a_list_not_written_in_place_cannot_give_or_take(text: str, source: str, dest: str, reason: str) -> None:
    planned = plan_move_across(text, _site(text, source), 0, 2, text, _site(text, dest), 0, 1)
    assert isinstance(planned, Refusal) and planned.reason == reason


# --- the literal that owns the order ----------------------------------------

_COMP = "Column(children=[Text(t) for t in tags])"
_LOCAL = 'def build():\n    tags = ["a", "b", "c"]\n    return ' + _COMP + "\n"
_BUILDER = "Column.builder(TAGS, make)"
_MODULE = 'TAGS = ["a", "b", "c"]\n\n\ndef build():\n    return ' + _BUILDER + "\n"


def test_a_comprehension_over_a_name_bound_in_the_function_moves_the_element_there() -> None:
    assert _moved(_LOCAL, _COMP, 0, 2) == 'def build():\n    tags = ["b", "c", "a"]\n    return ' + _COMP + "\n"


def test_a_builder_over_a_module_level_literal_moves_the_element_there() -> None:
    assert _moved(_MODULE, _BUILDER, 2, 0).startswith('TAGS = ["c", "a", "b"]\n')


def test_a_comprehension_over_an_inline_list_moves_the_element_in_it() -> None:
    text = 'Column(children=[Text(t) for t in ["a", "b", "c"]])'
    assert _moved(text, text, 1, 0) == 'Column(children=[Text(t) for t in ["b", "a", "c"]])'


def test_a_tuple_literal_owns_an_order_too() -> None:
    text = 'Row(children=[Text(t) for t in ("a", "b", "c")])'
    assert _moved(text, text, 0, 2) == 'Row(children=[Text(t) for t in ("b", "c", "a")])'


def test_builder_items_may_be_a_keyword() -> None:
    call = "Column.builder(items=TAGS, builder=make)"
    text = 'TAGS = ["a", "b", "c"]\n' + call + "\n"
    assert _moved(text, call, 0, 1).startswith('TAGS = ["b", "a", "c"]\n')


def test_an_explicit_for_each_child_is_read_like_a_builder() -> None:
    call = "Column(children=[ForEach(TAGS, make)])"
    text = 'TAGS = ["a", "b", "c"]\n' + call + "\n"
    assert _moved(text, call, 0, 1).startswith('TAGS = ["b", "a", "c"]\n')


_FILTERED = "Column(children=[Text(t) for t in tags if t])"
_NESTED = "Column(children=[Text(t) for row in tags for t in row])"
_CALLED = "Column.builder(load(), make)"


@pytest.mark.parametrize(
    ("text", "call", "reason"),
    [
        ("def build(tags):\n    return " + _COMP + "\n", _COMP, "tags is a parameter of build"),
        (
            'def build():\n    tags = ["a"]\n    tags = ["a", "b", "c"]\n    return ' + _COMP + "\n",
            _COMP,
            "tags is bound more than once",
        ),
        (
            'def build():\n    tags = ["a", "b", "c"]\n    tags.append("d")\n    return ' + _COMP + "\n",
            _COMP,
            "tags is used again after tags = [...]",
        ),
        ("def build():\n    tags = load()\n    return " + _COMP + "\n", _COMP, "tags is bound to load(), not one list"),
        (
            "def build():\n    for tags in rows:\n        pass\n    return " + _COMP + "\n",
            _COMP,
            "tags is bound to rows, not one list",
        ),
        ("def build():\n    return " + _COMP + "\n", _COMP, "tags is not bound to a list literal in this file"),
        (
            'TAGS = ["a", "b", "c"]\n\n\ndef other():\n    return TAGS\n\n\ndef build():\n    return '
            + _BUILDER
            + "\n",
            _BUILDER,
            "TAGS is used again after TAGS = [...]",
        ),
        ('tags = ["a", "b", "c"]\n' + _FILTERED, _FILTERED, "the comprehension filters its items"),
        ('tags = ["a", "b", "c"]\n' + _NESTED, _NESTED, "the comprehension has more than one for"),
        (_CALLED, _CALLED, "items are the result of load(...), not one list"),
    ],
)
def test_an_order_that_is_not_in_one_literal_is_refused_by_name(text: str, call: str, reason: str) -> None:
    assert _refused(text, call, 0, 1) == reason


@pytest.fixture
def app_file(tmp_path: Path) -> Path:
    path = tmp_path / "app.py"
    path.write_text('root = Text("a", width=180)\n', encoding="utf-8")
    return path


def _edit(path: Path, **changes: Any) -> Edit:
    text = path.read_text(encoding="utf-8")
    site = _site(text, 'Text("a", width=180)', file=str(path))
    spans = plan_keywords(text, site, changes)
    assert not isinstance(spans, Refusal)
    return Edit("resize", str(path), site, "Column", {"width": 180}, changes, {"width": 240}, 1, spans)


def test_apply_writes_the_file_and_leaves_the_edit_pending(app_file: Path) -> None:
    log = EditLog()
    edit = _edit(app_file, width=240)

    log.apply(edit)

    assert app_file.read_text(encoding="utf-8") == 'root = Text("a", width=240)\n'
    assert log.pending is edit


def test_undo_restores_the_file(app_file: Path) -> None:
    log = EditLog()
    log.apply(_edit(app_file, width=240))

    undone, notice = log.undo()

    assert undone is not None
    assert "width → 240" in notice
    assert app_file.read_text(encoding="utf-8") == 'root = Text("a", width=180)\n'
    assert log.undo() == (None, "nothing to undo")


def test_redo_reapplies_what_undo_reverted(app_file: Path) -> None:
    log = EditLog()
    edit = _edit(app_file, width=240)
    log.apply(edit)
    log.undo()
    assert log.redoable is True

    redone, notice = log.redo()

    assert redone is edit
    assert "redoing" in notice and "width → 240" in notice
    assert app_file.read_text(encoding="utf-8") == 'root = Text("a", width=240)\n'
    assert log.pending is edit and log.redoable is False and log.undoable is True
    assert log.redo() == (None, "nothing to redo")


def test_a_redone_edit_undoes_again(app_file: Path) -> None:
    log = EditLog()
    log.apply(_edit(app_file, width=240))
    log.undo()
    log.redo()

    undone, _notice = log.undo()

    assert undone is not None
    assert app_file.read_text(encoding="utf-8") == 'root = Text("a", width=180)\n'


def test_a_new_edit_drops_what_could_be_redone(app_file: Path) -> None:
    log = EditLog()
    log.apply(_edit(app_file, width=240))
    log.undo()

    log.apply(_edit(app_file, width=300))

    assert log.redoable is False
    assert log.redo() == (None, "nothing to redo")


def test_redo_is_refused_once_the_reverted_text_has_moved(app_file: Path) -> None:
    log = EditLog()
    log.apply(_edit(app_file, width=240))
    log.undo()
    app_file.write_text('# a hand edit\nroot = Text("a", width=180)\n', encoding="utf-8")

    redone, notice = log.redo()

    assert redone is None
    assert "cannot redo" in notice
    assert log.redoable is True, "left for after the hand edit is reverted"


def test_undoable_follows_the_stack(app_file: Path) -> None:
    log = EditLog()
    assert log.undoable is False

    log.apply(_edit(app_file, width=240))
    assert log.undoable is True

    log.undo()
    assert log.undoable is False


def test_undo_is_refused_once_the_written_text_has_moved(app_file: Path) -> None:
    """Applying the inverse to text that moved would corrupt whatever replaced it."""
    log = EditLog()
    log.apply(_edit(app_file, width=240))
    app_file.write_text('# a hand edit\nroot = Text("a", width=240)\n', encoding="utf-8")

    undone, notice = log.undo()

    assert undone is None
    assert "cannot undo" in notice
    assert app_file.read_text(encoding="utf-8").endswith('width=240)\n')


def test_a_failed_reload_is_blamed_on_the_pending_edit(app_file: Path) -> None:
    log = EditLog()
    log.apply(_edit(app_file, width=240))

    outcome = log.reload_failed("Traceback...\nSyntaxError: invalid syntax")

    assert outcome == "reload failed: SyntaxError: invalid syntax"
    assert log.pending is None
    assert log.reload_failed("again") is None, "nothing pending, nothing to blame"


class _Listener:
    def __init__(self) -> None:
        self.heard: list[bool] = []

    def reloaded(self, landed: bool) -> None:
        self.heard.append(landed)


def test_the_listeners_hear_of_a_failed_reload_with_or_without_a_pending_edit(app_file: Path) -> None:
    log, listener = EditLog(), _Listener()
    log.on_reloaded(listener.reloaded)
    log.apply(_edit(app_file, width=240))

    log.reload_failed("Traceback...\nSyntaxError: invalid syntax")
    log.reload_failed("again")
    log.after_reload([])

    assert listener.heard == [False, False, True]


def test_the_listeners_hear_of_a_landed_reload_whose_check_raised(app_file: Path, monkeypatch: Any) -> None:
    log, listener = EditLog(), _Listener()
    log.on_reloaded(listener.reloaded)
    log.apply(_edit(app_file, width=240))

    def failing(pending: Any, roots: Any) -> None:
        raise RuntimeError("check failed")

    monkeypatch.setattr(EditLog, "_check", staticmethod(failing))
    with pytest.raises(RuntimeError):
        log.after_reload([])

    assert listener.heard == [True]


@pytest.fixture
def recording() -> Iterator[None]:
    source.install(Path(__file__).parent)
    try:
        yield
    finally:
        source.uninstall()


def test_after_reload_is_quiet_when_the_widget_measures_as_expected(recording: None) -> None:
    leaf = Text("AAA", width=100, height=40)
    site = source.site_of(leaf)[0]
    log = EditLog()
    log._pending = (Edit("resize", site.file, site, "Column", {}, {"width": 100}, {"width": 100}, 1, ()), False)

    with mount(Column(children=[leaf])) as host:
        host.layout(300, 200)

        assert log.after_reload([host.root]) is None
    assert log.pending is None


def test_after_reload_reports_a_size_that_missed(recording: None) -> None:
    leaf = Text("AAA", width=100, height=40)
    site = source.site_of(leaf)[0]
    log = EditLog()
    log._pending = (Edit("resize", site.file, site, "Column", {}, {"width": 50}, {"width": 50}, 1, ()), False)

    with mount(Column(children=[leaf])) as host:
        host.layout(300, 200)

        assert log.after_reload([host.root]) == "width landed at 100, expected 50"
    assert log.outcome == "width landed at 100, expected 50"


def test_after_reload_reports_a_site_that_built_nothing(recording: None) -> None:
    site = Frame("gone.py", 1, 0, 1, 10, "build")
    log = EditLog()
    log._pending = (Edit("resize", "gone.py", site, "", {}, {"width": 50}, {"width": 50}, 1, ()), False)

    with mount(Column(children=[Text("AAA")])) as host:
        host.layout(300, 200)

        outcome = log.after_reload([host.root])

    assert outcome is not None and "gone.py:1" in outcome


def test_after_reload_checks_the_class_at_the_slot_of_a_move(recording: None) -> None:
    column = Column(children=[Text("AAA"), Column(children=[])])
    site = source.site_of(column)[0]
    log = EditLog()
    edit = Edit("move", site.file, site, "Column", {"slot": 0}, {"slot": 1}, {"slot": 1}, 1, (), "Column", "Text")
    log._pending = (edit, False)

    with mount(column) as host:
        host.layout(300, 200)

        assert log.after_reload([host.root]) == "position 2 holds Column, expected Text"


def test_only_files_under_the_root_and_outside_the_install_directories_are_the_humans_to_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nuiitivet.dev import reloader
    from nuiitivet.dev.source_edit import is_project_file

    root = tmp_path / "project"
    venv = root / ".venv" / "lib" / "site-packages"
    monkeypatch.setattr(reloader, "site_directories", lambda: (venv.resolve(),))

    assert is_project_file(str(root / "app.py"), root) is True
    assert is_project_file(str(tmp_path / "launcher" / "cli.py"), root) is False
    assert is_project_file(str(venv / "dep" / "core.py"), root) is False


def test_span_edit_is_a_value() -> None:
    assert SpanEdit(1, 2, "x") == SpanEdit(1, 2, "x")


# --- text ----------------------------------------------------------------------


def _retexted(text: str, snippet: str, value: str) -> str:
    planned = plan_text(text, _site(text, snippet), value)
    assert not isinstance(planned, Refusal), planned.reason
    return apply_spans(text, planned)[0]


def test_the_first_positional_string_is_the_text() -> None:
    text = 'root = Text("AAA", width=100)\n'

    assert text_literal(text, _site(text, 'Text("AAA", width=100)')) == ("AAA", '"AAA"')
    assert _retexted(text, 'Text("AAA", width=100)', "Save") == 'root = Text("Save", width=100)\n'


def test_a_text_or_label_keyword_wins_over_the_positional_argument() -> None:
    text = "root = Button(icon, label='Go')\n"

    assert _retexted(text, "Button(icon, label='Go')", "Stop") == "root = Button(icon, label='Stop')\n"


def test_the_quote_is_kept_and_escaped_when_the_text_needs_it() -> None:
    text = 'root = Text("a")\n'

    assert _retexted(text, 'Text("a")', 'say "hi"') == 'root = Text("say \\"hi\\"")\n'


def test_a_raw_prefix_is_kept_until_the_text_needs_an_escape() -> None:
    text = 'root = Text(r"a")\n'

    assert _retexted(text, 'Text(r"a")', "b") == 'root = Text(r"b")\n'
    assert _retexted(text, 'Text(r"a")', "a\\b") == 'root = Text("a\\\\b")\n'


@pytest.mark.parametrize(
    "call, reason",
    [
        ("Text(title)", "bound to title"),
        ("Text(vm.title)", "bound to vm.title"),
        ('Text(f"{n} items")', "an f-string"),
        ('Text(tr("save"))', "the result of tr(...)"),
        ("Container(width=1)", "Container takes no text"),
        ('Text("""a""")', "triple-quoted"),
    ],
)
def test_text_that_is_not_one_plain_literal_is_refused(call: str, reason: str) -> None:
    text = f"root = {call}\n"

    found = text_literal(text, _site(text, call))
    planned = plan_text(text, _site(text, call), "x")

    assert isinstance(found, Refusal) and reason in found.reason
    assert isinstance(planned, Refusal) and reason in planned.reason


# --- deleting ------------------------------------------------------------------


def _deleted(text: str, snippet: str, index: int, count: int, *, from_host: bool = False) -> str:
    planned = plan_delete(text, _site(text, snippet), index, count, from_host=from_host)
    assert not isinstance(planned, Refusal), planned.reason
    return apply_spans(text, planned)[0]


def test_a_middle_element_leaves_with_the_separator_after_it() -> None:
    text = 'root = Column(children=[Text("a"), Text("b"), Text("c")])\n'

    assert _deleted(text, 'Column(children=[Text("a"), Text("b"), Text("c")])', 1, 3) == (
        'root = Column(children=[Text("a"), Text("c")])\n'
    )


def test_the_last_element_leaves_with_the_separator_before_it() -> None:
    text = 'root = Column(children=[Text("a"), Text("b")])\n'

    assert _deleted(text, 'Column(children=[Text("a"), Text("b")])', 1, 2) == 'root = Column(children=[Text("a")])\n'


def test_the_only_element_leaves_an_empty_list() -> None:
    text = 'root = Column(children=[\n    Text("a"),\n])\n'

    assert _deleted(text, 'Column(children=[\n    Text("a"),\n])', 0, 1) == "root = Column(children=[])\n"


def test_a_grid_element_leaves_as_the_whole_item() -> None:
    text = 'root = Grid(children=[GridItem(Text("a"), row=0, column=0), GridItem(Text("b"), row=1, column=0)])\n'

    assert _deleted(text, text[7:-1], 0, 2) == 'root = Grid(children=[GridItem(Text("b"), row=1, column=0)])\n'


def test_a_hosts_child_leaves_the_call_with_its_other_arguments() -> None:
    text = 'root = Container(child=Text("a"), width=100)\n'

    assert _deleted(text, 'Container(child=Text("a"), width=100)', 0, 1, from_host=True) == (
        "root = Container(width=100)\n"
    )


def test_a_delete_from_a_comprehension_is_refused() -> None:
    text = 'root = Column(children=[Text(t) for t in tags])\n'

    planned = plan_delete(text, _site(text, "Column(children=[Text(t) for t in tags])"), 0, 1)

    assert isinstance(planned, Refusal) and "comprehension" in planned.reason


# --- grids --------------------------------------------------------------------


_GRID = "Grid(children=[GridItem(a(), row=0, column=0), GridItem(b(), row=1, column=[0, 1])], rows=[40, 40], columns=[100, 100])"  # noqa: E501


def _placed(text: str, snippet: str, row: int, column: int) -> str:
    planned = plan_cell(text, _site(text, snippet), row, column)
    assert not isinstance(planned, Refusal), planned.reason
    return apply_spans(text, planned)[0]


def test_a_cell_move_rewrites_row_and_column_in_place() -> None:
    assert "GridItem(a(), row=1, column=1)" in _placed(_GRID, "GridItem(a(), row=0, column=0)", 1, 1)


def test_a_span_keeps_its_length_and_moves_its_start() -> None:
    assert "GridItem(b(), row=0, column=[1, 2])" in _placed(_GRID, "GridItem(b(), row=1, column=[0, 1])", 0, 1)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("GridItem(a(), 0, 0)", "GridItem(a(), 1, 2)"),
        ("GridItem(a(), row=(0, 1), column=0)", "GridItem(a(), row=(1, 2), column=2)"),
        ("GridItem(a())", "GridItem(a(), row=1, column=2)"),
    ],
)
def test_positional_tuple_and_absent_placements_are_written_too(text: str, expected: str) -> None:
    assert _placed(text, text, 1, 2) == expected


def test_a_placement_bound_to_a_name_is_refused_before_and_at_the_edit() -> None:
    text = "GridItem(a(), row=r, column=0)"
    refusal = cell_refusal(text, _site(text, text))
    assert refusal is not None and refusal.reason == "row is bound to r"
    planned = plan_cell(text, _site(text, text), 1, 1)
    assert isinstance(planned, Refusal) and planned.reason == "row is bound to r"


def test_an_area_item_is_moved_by_name_and_has_no_cell_to_write() -> None:
    text = 'GridItem.named_area(a(), "header")'
    planned = plan_area(text, _site(text, text), "sidebar")
    assert not isinstance(planned, Refusal)
    assert apply_spans(text, planned)[0] == 'GridItem.named_area(a(), "sidebar")'
    refused = plan_cell(text, _site(text, text), 0, 0)
    assert isinstance(refused, Refusal) and refused.reason == "the item is placed by area; a cell has no name to write"
    assert cell_refusal(text, _site(text, text)) is None


def test_unwrapping_notes_the_keywords_the_item_carried() -> None:
    text = 'GridItem(a(), row=0, column=0, padding=4, alignment="center")'
    assert discarded_keywords(text, _site(text, text)) == ["padding", "alignment"]


@pytest.mark.parametrize(
    ("text", "grid", "expected"),
    [
        ("nv.Grid(children=[])", "nv.Grid(children=[])", "nv.GridItem"),
        ("nv.Grid.named_areas(children=[], areas=[])", "nv.Grid.named_areas(children=[], areas=[])", "nv.GridItem"),
        ("from nuiitivet.layout.grid import Grid, GridItem\nGrid(children=[])", "Grid(children=[])", "GridItem"),
        ("import nuiitivet.layout.grid as g\ng.Grid(children=[])", "g.Grid(children=[])", "g.GridItem"),
    ],
)
def test_the_wrapper_is_spelled_the_way_the_grid_is(text: str, grid: str, expected: str) -> None:
    assert grid_item_name(text, _site(text, grid)) == expected


def test_a_bare_grid_item_the_module_does_not_bind_is_refused() -> None:
    text = "from nuiitivet.layout.grid import Grid\nGrid(children=[])"
    name = grid_item_name(text, _site(text, "Grid(children=[])"))
    assert isinstance(name, Refusal) and name.reason == "GridItem is not imported in app.py"


def test_leaving_a_grid_moves_only_the_items_child() -> None:
    text = "Row(children=[Grid(children=[GridItem(a(), row=0, column=0)]), Column(children=[c()])])"
    planned = plan_move_across(
        text,
        _site(text, "Grid(children=[GridItem(a(), row=0, column=0)])"),
        0,
        1,
        text,
        _site(text, "Column(children=[c()])"),
        1,
        1,
        unwrap=True,
    )
    assert not isinstance(planned, Refusal), planned.reason
    removal, insertion = planned
    assert apply_spans(text, removal + insertion)[0] == "Row(children=[Grid(children=[]), Column(children=[c(), a()])])"


@pytest.mark.parametrize(
    ("host", "left"),
    [
        ("Container(child=a(), width=100)", "Container(width=100)"),
        ("Container(a(), width=100)", "Container(width=100)"),
        ("Container(width=100, child=a())", "Container(width=100)"),
        ("Container(child=a())", "Container()"),
        ("Box(a(), padding=4, alignment='center')", "Box(padding=4, alignment='center')"),
    ],
)
def test_a_single_child_container_gives_up_its_child_argument(host: str, left: str) -> None:
    text = f"Row(children=[{host}, Column(children=[c()])])"
    planned = plan_move_across(
        text, _site(text, host), 0, 1, text, _site(text, "Column(children=[c()])"), 1, 1, from_host=True
    )
    assert not isinstance(planned, Refusal), planned.reason
    removal, insertion = planned
    assert apply_spans(text, removal + insertion)[0] == f"Row(children=[{left}, Column(children=[c(), a()])])"


@pytest.mark.parametrize(
    ("host", "filled"),
    [
        ("Container(width=100)", "Container(width=100, child=c())"),
        ("Container()", "Container(child=c())"),
    ],
)
def test_an_empty_single_child_container_takes_the_expression_as_its_child(host: str, filled: str) -> None:
    text = f"Row(children=[Column(children=[c()]), {host}])"
    planned = plan_move_across(
        text, _site(text, "Column(children=[c()])"), 0, 1, text, _site(text, host), 0, 0, into_host=True
    )
    assert not isinstance(planned, Refusal), planned.reason
    removal, insertion = planned
    assert apply_spans(text, removal + insertion)[0] == f"Row(children=[Column(children=[]), {filled}])"


def test_a_container_with_a_child_written_cannot_take_another() -> None:
    text = "Row(children=[Column(children=[c()]), Container(child=a())])"
    source, dest = _site(text, "Column(children=[c()])"), _site(text, "Container(child=a())")
    planned = plan_move_across(text, source, 0, 1, text, dest, 0, 0, into_host=True)
    assert isinstance(planned, Refusal) and planned.reason == "Container already has a child written"


def test_entering_a_grid_wraps_the_expression_in_a_grid_item() -> None:
    text = "Row(children=[Column(children=[c()]), Grid(children=[])])"
    planned = plan_move_across(
        text,
        _site(text, "Column(children=[c()])"),
        0,
        1,
        text,
        _site(text, "Grid(children=[])"),
        0,
        0,
        wrap=("GridItem(", ", row=0, column=1)"),
    )
    assert not isinstance(planned, Refusal), planned.reason
    removal, insertion = planned
    assert apply_spans(text, removal + insertion)[0] == (
        "Row(children=[Column(children=[]), Grid(children=[GridItem(c(), row=0, column=1)])])"
    )


# --- alignment ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "keyword", "position", "value", "expected"),
    [
        ("Stack(children=[])", "alignment", None, "center", 'Stack(children=[], alignment="center")'),
        (
            "Stack(children=[], alignment='top-left')",
            "alignment",
            None,
            "center",
            "Stack(children=[], alignment='center')",
        ),
        (
            'Stack(children=[], alignment=("start", "end"))',
            "alignment",
            None,
            ("center", "end"),
            'Stack(children=[], alignment=("center", "end"))',
        ),
        ('CrossAligned(a(), "center")', "alignment", 1, "end", 'CrossAligned(a(), "end")'),
        (
            "Column(children=[], gap=0)",
            "cross_alignment",
            None,
            "end",
            'Column(children=[], gap=0, cross_alignment="end")',
        ),
    ],
)
def test_an_alignment_is_written_in_the_spelling_already_there(
    text: str, keyword: str, position: Any, value: Any, expected: str
) -> None:
    planned = plan_alignment(text, _site(text, text), keyword, position, value)
    assert not isinstance(planned, Refusal), planned.reason
    assert apply_spans(text, planned)[0] == expected


def test_the_written_alignment_is_read_back_in_its_own_shape() -> None:
    text = "Stack(children=[])"
    assert written_alignment(text, _site(text, text), "alignment", None) is None
    text = 'Stack(children=[], alignment=("start", "end"))'
    assert written_alignment(text, _site(text, text), "alignment", None) == ("start", "end")
    text = 'CrossAligned(a(), "center")'
    assert written_alignment(text, _site(text, text), "alignment", 1) == "center"
    text = "Stack(children=[], alignment=where)"
    found = written_alignment(text, _site(text, text), "alignment", None)
    assert isinstance(found, Refusal) and found.reason == "alignment is bound to where"
    planned = plan_alignment(text, _site(text, text), "alignment", None, "center")
    assert isinstance(planned, Refusal) and planned.reason == "alignment is bound to where"


def test_the_reload_check_reports_a_child_that_did_not_land_where_the_alignment_said() -> None:
    source.install(Path(__file__).parent)
    try:
        column = Column(children=[Text("a", width=100, height=40)])
    finally:
        source.uninstall()
    site = source.construction_frame(column)
    assert site is not None
    log = EditLog()
    place = {"x": 100, "y": 0, "index": 0}
    after: dict[str, Any] = {"cross_alignment": "center"}
    edit = Edit("align", site.file, site, "Column", place, after, place, 1, (), "Column", "TextBase")
    log._pending = (edit, False)

    with mount(column) as host:
        host.layout(300, 200)

        assert log.after_reload([host.root]) == "x landed at 0, expected 100"


def test_the_reload_check_reports_an_empty_cell() -> None:
    from nuiitivet.layout.grid import Grid, GridItem

    source.install(Path(__file__).parent)
    try:
        grid = Grid(children=[GridItem(Text("a", width=100, height=40), row=0, column=0)], rows=[40], columns=[100])
    finally:
        source.uninstall()
    site = source.construction_frame(grid)
    assert site is not None
    log = EditLog()
    edit = Edit("move", site.file, site, "Grid", {"row": 0, "column": 0}, {"row": 1, "column": 1}, {"row": 1, "column": 1}, 1, (), "Grid", "TextBase")  # noqa: E501
    log._pending = (edit, False)

    with mount(grid) as host:
        host.layout(300, 200)

        assert log.after_reload([host.root]) == "reloaded, but nothing starts at row 1, column 1"


# --- spacing -------------------------------------------------------------------


def _spaced(text: str, snippet: str, keyword: str, value: Any) -> str:
    planned = plan_spacing(text, _site(text, snippet), keyword, value)
    assert not isinstance(planned, Refusal), planned.reason
    return apply_spans(text, planned)[0]


def test_a_gap_is_read_and_replaced_bare() -> None:
    text = "root = Column(children=[], gap=8)\n"

    assert written_spacing(text, _site(text, "Column(children=[], gap=8)"), "gap") == 8
    assert _spaced(text, "Column(children=[], gap=8)", "gap", 12) == "root = Column(children=[], gap=12)\n"


def test_a_padding_pair_is_read_as_a_tuple_and_written_in_its_own_brackets() -> None:
    text = "root = Column(children=[], padding=[8, 4])\n"

    assert written_spacing(text, _site(text, "Column(children=[], padding=[8, 4])"), "padding") == (8, 4)
    assert (
        _spaced(text, "Column(children=[], padding=[8, 4])", "padding", (16, 4))
        == "root = Column(children=[], padding=[16, 4])\n"
    )


def test_a_padding_changes_shape_when_asked() -> None:
    text = "root = Column(children=[], padding=8)\n"

    assert (
        _spaced(text, "Column(children=[], padding=8)", "padding", (8, 8, 16, 8))
        == "root = Column(children=[], padding=(8, 8, 16, 8))\n"
    )


def test_an_absent_spacing_is_inserted_after_the_last_argument() -> None:
    text = "root = Column(children=[])\n"

    assert written_spacing(text, _site(text, "Column(children=[])"), "gap") is None
    assert _spaced(text, "Column(children=[])", "gap", 12) == "root = Column(children=[], gap=12)\n"


@pytest.mark.parametrize("value", ["gap_px", "self.gap", "State(8)", "(8, 4, 2)", "(a, 4)", "-4", "True"])
def test_a_spacing_that_is_not_an_int_literal_is_refused_by_name(value: str) -> None:
    text = f"root = Column(children=[], gap={value})\n"

    found = written_spacing(text, _site(text, text.strip()[7:]), "gap")
    planned = plan_spacing(text, _site(text, text.strip()[7:]), "gap", 12)

    assert isinstance(found, Refusal) and value in found.reason
    assert isinstance(planned, Refusal) and value in planned.reason


# --- presets -------------------------------------------------------------------


def _preset_written(text: str, snippet: str, keyword: str, preset: Preset) -> str:
    planned = plan_preset(text, _site(text, snippet), keyword, preset)
    assert not isinstance(planned, Refusal), planned.reason
    return apply_spans(text, planned)[0]


def test_a_style_preset_is_read_with_its_base_and_size() -> None:
    text = 'root = nv.Button("a", style=nv.ButtonStyle.filled("m"))\n'

    found = written_preset(text, _site(text, text.strip()[7:]), "style", "ButtonStyle")

    assert found == Preset("nv.ButtonStyle", "filled", (Argument("m"),))


def test_a_style_preset_is_rewritten_keeping_its_base_and_quotes() -> None:
    text = "root = nv.Button('a', style=nv.ButtonStyle.filled('m'))\n"

    written = _preset_written(text, text.strip()[7:], "style", Preset("nv.ButtonStyle", "outlined", (Argument("l"),)))

    assert written == "root = nv.Button('a', style=nv.ButtonStyle.outlined('l'))\n"


def test_a_preset_without_a_size_stays_without_one_and_a_size_keyword_stays_a_keyword() -> None:
    bare = 'root = Button("a", style=ButtonStyle.filled())\n'
    keyed = 'root = Button("a", style=ButtonStyle.filled(size="m"))\n'

    found = written_preset(bare, _site(bare, bare.strip()[7:]), "style", "ButtonStyle")
    assert found == Preset("ButtonStyle", "filled")
    assert written_preset(keyed, _site(keyed, keyed.strip()[7:]), "style", "ButtonStyle") == Preset(
        "ButtonStyle", "filled", (Argument("m", "size"),)
    )
    assert (
        _preset_written(bare, bare.strip()[7:], "style", Preset("ButtonStyle", "tonal"))
        == 'root = Button("a", style=ButtonStyle.tonal())\n'
    )
    assert (
        _preset_written(keyed, keyed.strip()[7:], "style", Preset("ButtonStyle", "tonal", (Argument("xl", "size"),)))
        == 'root = Button("a", style=ButtonStyle.tonal(size="xl"))\n'
    )


def test_a_type_scale_role_is_an_attribute_and_is_rewritten_as_one() -> None:
    text = 'root = nv.Text("a", type_scale=nv.TypeScale.BODY_MEDIUM)\n'

    found = written_preset(text, _site(text, text.strip()[7:]), "type_scale", "TypeScale")
    written = _preset_written(
        text, text.strip()[7:], "type_scale", Preset("nv.TypeScale", "TITLE_LARGE", called=False)
    )

    assert found == Preset("nv.TypeScale", "BODY_MEDIUM", (), False)
    assert written == 'root = nv.Text("a", type_scale=nv.TypeScale.TITLE_LARGE)\n'


def test_an_absent_preset_is_inserted_after_the_last_argument() -> None:
    text = 'root = nv.Button("a")\n'

    assert written_preset(text, _site(text, 'nv.Button("a")'), "style", "ButtonStyle") is None
    assert (
        _preset_written(text, 'nv.Button("a")', "style", Preset("nv.ButtonStyle", "outlined", (Argument("s"),)))
        == 'root = nv.Button("a", style=nv.ButtonStyle.outlined("s"))\n'
    )


@pytest.mark.parametrize(
    "value",
    [
        "primary",
        "self.style",
        'ButtonStyle.filled("m").copy_with(elevation=2)',
        "ButtonStyle(background=None)",
        "ButtonStyle.filled(size)",
        "make_style()",
        'CardStyle.filled("m")',
        "ButtonStyle.filled().copy_with(elevation=2)",
    ],
)
def test_a_style_that_is_not_a_preset_reads_as_a_refusal_and_is_overwritten_by_a_pick(value: str) -> None:
    text = f'root = Button("a", style={value})\n'

    found = written_preset(text, _site(text, text.strip()[7:]), "style", "ButtonStyle")
    written = _preset_written(text, text.strip()[7:], "style", Preset("ButtonStyle", "filled", (Argument("s"),)))

    assert isinstance(found, Refusal) and value in found.reason
    assert written == 'root = Button("a", style=ButtonStyle.filled("s"))\n', "the whole expression goes"


def test_the_companion_class_is_spelled_beside_the_widgets_own() -> None:
    aliased = 'root = nv.Button("a")\n'
    bare = 'from nuiitivet.material import Button, ButtonStyle\nroot = Button("a")\n'
    unbound = 'from nuiitivet.material import Button\nroot = Button("a")\n'
    built = 'from nuiitivet.layout.column import Column, GridItem\nroot = Column.builder([], lambda i, n: i)\n'

    assert companion_name(aliased, _site(aliased, 'nv.Button("a")'), "ButtonStyle") == "nv.ButtonStyle"
    assert companion_name(bare, _site(bare, 'Button("a")'), "ButtonStyle") == "ButtonStyle"
    refused = companion_name(unbound, _site(unbound, 'Button("a")'), "ButtonStyle")
    assert isinstance(refused, Refusal) and refused.reason == "ButtonStyle is not imported in app.py"
    assert companion_name(built, _site(built, "Column.builder([], lambda i, n: i)"), "GridItem") == "GridItem"


def test_the_reload_check_reads_the_gap_and_the_padding_back(recording: None) -> None:
    column = Column(children=[], gap=8, padding=(4, 2))
    site = source.site_of(column)[0]
    log = EditLog()

    with mount(column) as host:
        host.layout(300, 200)
        log._pending = (Edit("spacing", site.file, site, "", {}, {"gap": 8}, {"gap": 8}, 1, (), "Column"), False)
        assert log.after_reload([host.root]) is None
        log._pending = (Edit("spacing", site.file, site, "", {}, {"gap": 12}, {"gap": 12}, 1, (), "Column"), False)
        assert log.after_reload([host.root]) == "gap landed at 8, expected 12"
        sides = {"left": 4, "top": 2, "right": 4, "bottom": 2}
        log._pending = (Edit("spacing", site.file, site, "", {}, {"padding": "(4, 2)"}, sides, 1, (), "Column"), False)
        assert log.after_reload([host.root]) is None
        sides["left"] = 16
        log._pending = (Edit("spacing", site.file, site, "", {}, {"padding": "(16, 2)"}, sides, 1, (), "Column"), False)
        assert log.after_reload([host.root]) == "padding landed at (4, 2, 4, 2), expected (16, 2, 4, 2)"


def test_the_reload_check_rebuilds_the_preset_and_compares(recording: None) -> None:
    from nuiitivet.material.buttons import Button
    from nuiitivet.material.styles.button_style import ButtonStyle

    button = Button("a", style=ButtonStyle.outlined("m"))
    site = source.site_of(button)[0]
    log = EditLog()

    with mount(Column(children=[button])) as host:
        host.layout(300, 200)
        before: dict[str, Any] = {"style": "filled s"}
        edit = Edit("preset", site.file, site, "", before, {"style": "outlined m"}, {}, 1, (), "Button")
        log._pending = (edit, False)
        assert log.after_reload([host.root]) is None
        log._pending = (edit, True)
        assert log.after_reload([host.root]) == "style is not filled s after the reload"
        edit = Edit("preset", site.file, site, "", {"style": ""}, {"style": "outlined m"}, {}, 1, (), "Button")
        log._pending = (edit, True)
        assert log.after_reload([host.root]) is None, "an absent preset before the edit is nothing to check"


def test_the_reload_check_finds_the_preset_a_widget_was_given_not_the_style_it_shows(recording: None) -> None:
    """A toggle button's ``style`` is the state-resolved ``ButtonStyle``; the preset lives in another attribute."""
    from nuiitivet.material.buttons import ToggleButton
    from nuiitivet.material.styles.toggle_button_style import ToggleButtonStyle

    toggle = ToggleButton("a", style=ToggleButtonStyle.outlined("m"))
    site = source.site_of(toggle)[0]
    log = EditLog()

    with mount(Column(children=[toggle])) as host:
        host.layout(300, 200)
        edit = Edit("preset", site.file, site, "", {}, {"style": "outlined m"}, {}, 1, (), "ToggleButton")
        log._pending = (edit, False)
        assert log.after_reload([host.root]) is None
        edit = Edit("preset", site.file, site, "", {}, {"style": "tonal m"}, {}, 1, (), "ToggleButton")
        log._pending = (edit, False)
        assert log.after_reload([host.root]) == "style is not tonal m after the reload"
