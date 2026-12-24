"""Tests for layout mode -- the drags that rewrite a size or an order in the source.

The widgets under test are built from a real file so their construction sites
point at it, and the assertions read the file back: the mode's whole job is what
ends up written there.
"""

from __future__ import annotations

import sys
import types
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import pytest

from nuiitivet.dev import landing, layout_edit_mode
from nuiitivet.dev.gesture import app_windows
from nuiitivet.dev.layout_edit_mode import LayoutEditMode
from nuiitivet.dev.comment_mode import CommentMode
from nuiitivet.dev.comments import Comments
from nuiitivet.dev.source_edit import EditLog
from nuiitivet.input.codes import (
    MOD_ALT,
    MOD_CTRL,
    MOD_META,
    MOD_SHIFT,
    TEXT_MOTION_BACKSPACE,
    accel_mask,
    text_motion_for_key,
)
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.platform.ime import IMEManager
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.testing import mount
from nuiitivet.widgets.text import TextBase as Text
from nuiitivet.widgets.text_editing import TextEditingValue, TextRange

_CHORD = MOD_CTRL | MOD_SHIFT

_APP = '''
import nuiitivet.layout.grid as grid_mod
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.cross_aligned import CrossAligned
from nuiitivet.layout.flow import Flow
from nuiitivet.layout.grid import Grid, GridItem
from nuiitivet.layout.row import Row
from nuiitivet.layout.stack import Stack
from nuiitivet.layout.uniform_flow import UniformFlow
from nuiitivet.material.buttons import Button, Fab, ToggleButton
from nuiitivet.material.chip import AssistChip
from nuiitivet.material.styles.button_style import ButtonStyle
from nuiitivet.material.styles.chip_style import ChipStyle
from nuiitivet.material.styles.fab_style import FabStyle
from nuiitivet.material.styles.toggle_button_style import ToggleButtonStyle
from nuiitivet.modifiers.border import border
from nuiitivet.theme.type_scale import TypeScale
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.text import TextBase as Text

from layout_side import bare_grid, side

w = 100


class Square(Widget):
    def __init__(self, size=24):
        super().__init__(width=size, height=size)


def tile(label):
    return Text(label, width=100, height=40)


def build():
    return Column(children=[Text("AAA", width=100, height=40)], gap=0)


def build_bound():
    return Column(children=[Text("AAA", width=w, height=40)], gap=0)


def build_bound_text():
    title = "AAA"
    return Column(children=[Text(title, width=100, height=40)], gap=0)


def build_square():
    return Column(children=[Square(size=24)], gap=0)


def build_shared():
    return Column(children=[tile("a"), tile("b")], gap=0)


class Labeled(Column):
    def __init__(self, width=100, height=40):
        super().__init__(children=[Text("inner", width=50, height=20)], width=width, height=height, gap=0)


def build_labeled():
    return Column(children=[Labeled(width=100, height=40)], gap=0)


def build_list():
    return Column(children=[Text("AAA", width=100, height=40), Text("BBB", width=100, height=40), Text("CCC", width=100, height=40)], gap=0)  # noqa: E501


def build_row():
    return Row(children=[Text("AAA", width=100, height=40), Text("BBB", width=100, height=40), Text("CCC", width=100, height=40)], gap=0)  # noqa: E501


def build_flow():
    return Flow(children=[Text("AAA", width=100, height=40), Text("BBB", width=100, height=40), Text("CCC", width=100, height=40), Text("DDD", width=100, height=40)])  # noqa: E501


def build_for_each():
    return Column.builder(["a", "b", "c"], lambda item, index: Text(item, width=100, height=40), gap=0)


def build_comprehension():
    return Column(children=[Text(item, width=100, height=40) for item in ("a", "b")], gap=0)


def build_local_literal():
    tags = ["a", "b", "c"]
    return Column(children=[Text(tag, width=100, height=40) for tag in tags], gap=0)


def load():
    return ["a", "b", "c"]


def build_data_driven():
    return Column.builder(load(), lambda item, index: Text(item, width=100, height=40), gap=0)


def card(label):
    return Column(children=[Text(label, width=100, height=40), Text("x", width=100, height=40)], gap=0)


def build_cards():
    return Column(children=[card("a"), card("b")], gap=0)


def t(label):
    return Text(label, width=100, height=40)


def build_rows():
    return Column(children=[Row(children=[t("AAA"), t("BBB")], gap=0), Row(children=[t("CCC")], gap=0)], gap=0)


def build_empty_row():
    return Column(children=[Row(children=[t("AAA")], gap=0), Row(children=[], gap=0, width=100, height=40)], gap=0)


def build_from_stack():
    return Row(children=[Stack(children=[t("AAA"), t("BBB")], width=100, height=40), Column(children=[t("CCC")], gap=0)], gap=0)  # noqa: E501


def build_from_builder():
    return Column(children=[Row.builder(["a", "b"], lambda item, index: t(item), gap=0), Row(children=[t("CCC")], gap=0)], gap=0)  # noqa: E501


def build_into_comprehension():
    tags = ["a"]
    return Column(children=[Row(children=[t("AAA")], gap=0), Row(children=[t(tag) for tag in tags], gap=0)], gap=0)


def build_two_files():
    return Column(children=[Row(children=[t("AAA")], gap=0), side()], gap=0)


def build_wrapped():
    return Row(children=[Column(children=[t("AAA")], padding=10).modifier(border("#000", width=1)), Column(children=[t("BBB")], padding=10)], gap=0)  # noqa: E501


def build_grid():
    return Grid(children=[GridItem(t("AAA"), row=0, column=0), GridItem(t("BBB"), row=1, column=[0, 1])], rows=[40, 40], columns=[100, 100])  # noqa: E501


def build_grid_and_column():
    return Row(children=[Grid(children=[GridItem(t("AAA"), row=0, column=0, padding=0)], rows=[40], columns=[100]), Column(children=[t("CCC")], gap=0)], gap=0)  # noqa: E501


def build_column_and_grid():
    return Row(children=[Column(children=[t("AAA")], gap=0), Grid(children=[GridItem(t("BBB"), row=0, column=0)], rows=[40], columns=[100, 100])], gap=0)  # noqa: E501


def build_two_grids():
    return Row(children=[Grid(children=[GridItem(t("AAA"), row=0, column=0)], rows=[40], columns=[100]), grid_mod.Grid(children=[], rows=[40], columns=[100], width=100, height=40)], gap=0)  # noqa: E501


def build_areas():
    return Grid.named_areas(children=[GridItem.named_area(t("AAA"), "a")], areas=[["a", "b"]], rows=[40], columns=[100, 100])  # noqa: E501


def build_bound_cell():
    r = 0
    return Grid(children=[GridItem(t("AAA"), row=r, column=0), GridItem(t("BBB"), row=1, column=0)], rows=[40, 40], columns=[100])  # noqa: E501


def build_into_bare_grid():
    return Row(children=[Column(children=[t("AAA")], gap=0), bare_grid()], gap=0)


def build_padded_grid():
    return Row(children=[Column(children=[t("AAA")], gap=0), Grid(children=[GridItem(t("BBB"), row=0, column=0)], rows=[40], columns=[100], padding=20)], gap=0)  # noqa: E501


def small(label):
    return Text(label, width=50, height=20)


def build_stack_align():
    return Stack(children=[t("AAA"), small("BBB")], width=300, height=200)


def build_stack_over_box():
    return Stack(children=[Container(width=300, height=200), small("BBB")], width=300, height=200)


def build_column_and_stack():
    return Row(children=[Column(children=[t("CCC")], gap=0), Stack(children=[Container(width=100, height=40), small("AAA")], width=100, height=40)], gap=0)  # noqa: E501


def build_column_and_stack_topped_by_row():
    return Row(children=[Column(children=[t("CCC")], gap=0), Stack(children=[Container(width=100, height=40), Row(children=[small("AAA")], gap=0)], width=100, height=40)], gap=0)  # noqa: E501


def build_covered_layer():
    return Stack(children=[Column(children=[t("AAA"), t("BBB")], gap=0), Container(width=100, height=40, child=small("FAB"))], width=300, height=200)  # noqa: E501


def build_column_and_covered_stack():
    return Row(children=[Column(children=[t("CCC")], gap=0), Stack(children=[Column(children=[t("AAA")], gap=0), Container(width=100, height=40, child=small("FAB"))], width=100, height=40)], gap=0)  # noqa: E501


def build_three_layers():
    return Stack(children=[t("AAA"), t("CCC"), small("BBB")], width=300, height=200)


def build_nested_stacks():
    return Row(children=[Column(children=[t("AAA")], gap=0), Stack(children=[t("DDD"), Stack(children=[Column(children=[t("BBB")], gap=0), small("CCC")], width=100, height=40)], width=200, height=200)], gap=0)  # noqa: E501


def build_container():
    return Container(child=t("AAA"), width=300, height=200)


def build_container_and_column():
    return Row(children=[Container(child=t("AAA"), width=100, height=40), Column(children=[t("CCC")], gap=0)], gap=0)


def build_column_and_empty_container():
    return Row(children=[Column(children=[t("AAA")], gap=0), Container(width=200, height=80, alignment="center")], gap=0)  # noqa: E501


def build_cross_aligned():
    return Column(children=[CrossAligned(t("AAA"), "center"), t("BBB")], gap=0)


def build_beside_cross_aligned():
    return Column(children=[t("AAA"), CrossAligned(t("BBB"), "center")], gap=0)


def build_bound_alignment():
    ca = "start"
    return Column(children=[t("AAA")], gap=0, cross_alignment=ca)


def build_grid_align():
    return Grid(children=[GridItem(t("AAA"), row=0, column=0)], rows=[80], columns=[200])


def build_flow_align():
    return Flow(children=[t("AAA"), small("BBB")], main_gap=0, cross_gap=0, width=300)


def build_uniform_align():
    return UniformFlow(children=[t("AAA"), small("BBB")], columns=2, width=300, item_alignment="start")


def build_spaced():
    return Column(children=[t("AAA"), t("BBB")], padding=8, gap=8)


def build_pair_padding():
    return Column(children=[t("AAA"), t("BBB")], padding=(8, 4), gap=8)


def build_nested_spaced():
    return Column(children=[Column(children=[t("AAA")], padding=8, gap=0)], gap=0)


def build_bound_gap():
    g = 8
    return Column(children=[t("AAA"), t("BBB")], padding=8, gap=g)


def build_unspaced():
    return Column(children=[t("AAA"), t("BBB")])


def build_button():
    return Column(children=[Button("Go", style=ButtonStyle.filled("s"))], gap=0)


def build_bare_button():
    return Column(children=[Button("Go")], gap=0)


def build_custom_button():
    return Column(children=[Button("Go", style=ButtonStyle.filled("s").copy_with(elevation=2))], gap=0)


def build_text_role():
    return Column(children=[Text("AAA", width=100, height=40, type_scale=TypeScale.BODY_MEDIUM)], gap=0)


def build_chip():
    return Column(children=[AssistChip(label="Go")], gap=0)


def build_fab():
    return Column(children=[Fab("add")], gap=0)


def build_toggle():
    return Column(children=[ToggleButton("Go", style=ToggleButtonStyle.outlined("m"))], gap=0)
'''

_SIDE = '''
from nuiitivet.layout.grid import Grid
from nuiitivet.layout.row import Row
from nuiitivet.widgets.text import TextBase as Text


def side():
    return Row(children=[Text("SSS", width=100, height=40)], gap=0)


def bare_grid():
    return Grid(children=[], rows=[40], columns=[100], width=100, height=40)
'''


class _App:
    def __init__(self, root: Any = None) -> None:
        self.root = root
        self.width = 0
        self.height = 0
        self.invalidated = 0
        self.tree_repaints = 0
        self.ime = IMEManager()
        self._comment_mode: Any = None
        self._layout_edit_mode: Any = None
        # The App the window belongs to, or ``None`` for a window on its own.
        self.app: Any = None

    def invalidate(self, immediate: bool = False, content: bool = True) -> None:
        self.invalidated += 1
        self.tree_repaints += int(content)


def _load(path: Path) -> Any:
    """Import ``path`` as ``layout_app`` from its text, so an edit that kept the
    file's size and mtime second is not served from a stale bytecode cache."""
    module = types.ModuleType("layout_app")
    module.__file__ = str(path)
    sys.modules["layout_app"] = module
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), module.__dict__)
    return module


class _Session:
    """A mode latched over a tree built from ``app_file``."""

    def __init__(self, path: Path, factory: str = "build", width: int = 300) -> None:
        self.path = path
        self.reloads: list[str] = []
        self.edits = EditLog()
        self.mode = LayoutEditMode(self.edits, request_reload=self.reloads.append)
        self.column = getattr(_load(path), factory)()
        self.host = mount(self.column)
        self.root = self.host.__enter__().root
        self.host.layout(width, 200)
        self.app = _App(self.root)
        self.app.width, self.app.height = width, 200
        self.app._layout_edit_mode = self.mode
        self.mode.on_key_press(self.app, "e", _CHORD)

    def close(self) -> None:
        self.host.__exit__(None, None, None)

    def text(self) -> str:
        return self.path.read_text(encoding="utf-8")

    def leaf(self) -> Any:
        return self.column.children[0]

    def hover(self, x: float, y: float) -> None:
        self.mode.on_mouse_motion(self.app, x, y)

    def drag_corner(self, start: tuple[float, float], end: tuple[float, float], mods: int = 0) -> None:
        self.mode.on_mouse_press(self.app, *start, mods)
        self.mode.on_mouse_motion(self.app, *end, mods)
        self.mode.on_mouse_release(self.app, *end, mods)

    drag_body = drag_corner


@pytest.fixture
def session(app_file: Path) -> Iterator[_Session]:
    s = _Session(app_file)
    try:
        yield s
    finally:
        s.close()


# --- latching -----------------------------------------------------------------


def test_the_chord_latches_the_mode_on() -> None:
    mode, app = LayoutEditMode(EditLog()), _App()

    assert mode.on_key_press(app, "e", _CHORD) is True
    assert mode.active is True


def test_the_meta_accelerator_also_enters() -> None:
    mode, app = LayoutEditMode(EditLog()), _App()

    mode.on_key_press(app, "e", MOD_META | MOD_SHIFT)

    assert mode.active is True


def test_a_bare_e_does_not_enter() -> None:
    mode, app = LayoutEditMode(EditLog()), _App()

    assert mode.on_key_press(app, "e", 0) is False
    assert mode.active is False


def test_escape_leaves() -> None:
    mode, app = LayoutEditMode(EditLog()), _App()
    mode.on_key_press(app, "e", _CHORD)

    assert mode.on_key_press(app, "escape", 0) is True
    assert mode.active is False


def test_every_key_is_consumed_while_latched_and_none_before() -> None:
    mode, app = LayoutEditMode(EditLog()), _App()
    assert mode.on_key_press(app, "a", 0) is False
    assert mode.on_key_release(app, "a", 0) is False
    mode.on_key_press(app, "e", _CHORD)

    assert mode.on_key_press(app, "a", 0) is True
    assert mode.on_key_release(app, "a", 0) is True


# --- switching with comment mode -----------------------------------------------


def _through_layers(app: _App, key: str) -> None:
    """Offer a key the way the runner does: to each layer until one takes it."""
    for layer in (app._comment_mode, app._layout_edit_mode):
        if layer.on_key_press(app, key, _CHORD):
            return


def test_the_layout_chord_switches_out_of_comment_mode_keeping_its_marks() -> None:
    with mount(Column(children=[Text("AAA")])) as host:
        host.layout(300, 200)
        app = _App(host.root)
        comments = Comments()
        app._comment_mode = CommentMode(comments)
        app._layout_edit_mode = LayoutEditMode(EditLog())
        app._comment_mode.on_key_press(app, "c", _CHORD)
        app._comment_mode.on_mouse_press(app, 2, 2)
        app._comment_mode.on_mouse_release(app, 2, 2)
        assert comments.members()

        _through_layers(app, "e")

        assert app._comment_mode.active is False
        assert app._layout_edit_mode.active is True
        assert comments.members(), "switching keeps the marks, as Enter does"


def test_the_select_chord_switches_out_of_layout_edit_mode() -> None:
    app = _App()
    app._comment_mode = CommentMode(Comments())
    app._layout_edit_mode = LayoutEditMode(EditLog())
    app._layout_edit_mode.on_key_press(app, "e", _CHORD)

    _through_layers(app, "c")

    assert app._layout_edit_mode.active is False
    assert app._comment_mode.active is True


class _Owner:
    """The App two stand-in windows belong to: what ``window.app.windows`` reads."""

    def __init__(self) -> None:
        self.windows: list[_App] = []


@contextmanager
def _two_windows() -> Iterator[tuple[_App, _App, Comments]]:
    """Two windows of one app, each carrying both modes, as the dev runner attaches them."""
    comments, edits, owner = Comments(), EditLog(), _Owner()
    with mount(Column(children=[Text("AAA")])) as host_a, mount(Column(children=[Text("BBB")])) as host_b:
        for host in (host_a, host_b):
            host.layout(300, 200)
            window = _App(host.root)
            window.width, window.height = 300, 200
            window.app = owner
            window._comment_mode = CommentMode(comments)
            window._layout_edit_mode = LayoutEditMode(edits)
            owner.windows.append(window)
        yield owner.windows[0], owner.windows[1], comments


def _latched(window: _App) -> list[str]:
    return [name for name in ("_comment_mode", "_layout_edit_mode") if getattr(window, name).active]


def test_the_comment_chord_in_one_window_leaves_layout_edit_mode_in_the_other() -> None:
    with _two_windows() as (a, b, _comments):
        _through_layers(a, "e")
        _through_layers(b, "c")

        assert _latched(a) == ["_comment_mode"]
        assert _latched(b) == ["_comment_mode"]


def test_the_layout_chord_in_one_window_leaves_comment_mode_latched_from_the_other() -> None:
    with _two_windows() as (a, b, _comments):
        _through_layers(b, "c")
        _through_layers(a, "e")

        assert _latched(a) == ["_layout_edit_mode"]
        assert _latched(b) == []


def test_leaving_comment_mode_from_one_window_writes_and_closes_the_field_open_in_the_other() -> None:
    with _two_windows() as (a, b, comments):
        _through_layers(a, "c")
        b._comment_mode.on_mouse_press(b, 2, 2)
        b._comment_mode.on_mouse_release(b, 2, 2)
        b._comment_mode.on_text(b, "wider")

        a._comment_mode.on_key_press(a, "escape", 0)
        assert [line.text for line in comments.thread(1)] == ["wider"], "the draft is kept, as a press keeps it"
        _through_layers(a, "c")

        assert b._comment_mode.writing is None, "a field from the last session must not come back"


def test_the_layout_chord_from_an_open_field_keeps_its_text() -> None:
    with _two_windows() as (a, _b, comments):
        _through_layers(a, "c")
        a._comment_mode.on_mouse_press(a, 2, 2)
        a._comment_mode.on_mouse_release(a, 2, 2)
        a._comment_mode.on_text(a, "wider")

        _through_layers(a, "e")

        assert a._layout_edit_mode.active is True
        assert [line.text for line in comments.thread(1)] == ["wider"]


def test_the_comment_chord_reaches_every_open_window_of_a_real_app() -> None:
    app = App(Window(content=Container()))
    second = Window(content=Container()).open()
    comments, edits = Comments(), EditLog()
    main = app._main_window
    main_comment, main_layout = CommentMode(comments), LayoutEditMode(edits)
    second_comment = CommentMode(comments)
    main._comment_mode, main._layout_edit_mode = main_comment, main_layout
    second._comment_mode, second._layout_edit_mode = second_comment, LayoutEditMode(edits)
    main_layout.on_key_press(main, "e", _CHORD)

    second_comment.on_key_press(second, "c", _CHORD)

    assert main_layout.active is False
    assert main_comment.active is True
    assert app_windows(second) == (second, main), "the window the chord came from goes first"


def test_the_comment_chord_in_one_window_repaints_the_other() -> None:
    with _two_windows() as (a, b, _comments):
        before = b.invalidated
        _through_layers(a, "c")
        assert b.invalidated > before, "the other window's glass shows the marks"

        before = b.invalidated
        a._comment_mode.on_key_press(a, "escape", 0)
        assert b.invalidated > before, "the other window's glass drops the marks"


def test_without_a_layout_mode_comment_mode_keeps_consuming_the_chord() -> None:
    app = _App()
    app._comment_mode = CommentMode(Comments())
    app._comment_mode.on_key_press(app, "c", _CHORD)

    assert app._comment_mode.on_key_press(app, "e", _CHORD) is True
    assert app._comment_mode.active is True


# --- candidate and selection ----------------------------------------------------


def test_hovering_names_the_widget_under_the_cursor(session: _Session) -> None:
    session.hover(50, 20)

    assert session.mode.hovered is session.leaf()
    assert session.mode.candidate is session.leaf()


def test_a_click_selects_and_the_arrows_walk_the_tree(session: _Session) -> None:
    session.hover(50, 20)
    session.mode.on_mouse_press(session.app, 50, 20)
    session.mode.on_mouse_release(session.app, 50, 20)
    assert session.mode.selected is session.leaf()

    session.mode.on_key_press(session.app, "w", 0)
    assert session.mode.selected is session.column
    assert session.mode.candidate is session.column, "the selection outranks the hover"

    session.mode.on_key_press(session.app, "s", 0)
    assert session.mode.selected is session.leaf()


def test_moving_off_the_selection_keeps_it_and_hover_drives_the_candidate(session: _Session) -> None:
    """The selection is the toolbar's and Enter's until another click; off it,
    the pointer means what it is over, so hover never gets stuck behind a click."""
    session.hover(50, 20)
    session.mode.on_mouse_press(session.app, 50, 20)
    session.mode.on_mouse_release(session.app, 50, 20)
    assert session.mode.candidate is session.leaf()

    session.hover(200, 150)

    assert session.mode.selected is session.leaf()
    assert session.mode.candidate is session.column, "hover drives the candidate"

    session.mode.on_mouse_press(session.app, 400, 300)
    session.mode.on_mouse_release(session.app, 400, 300)
    assert session.mode.selected is None, "a click on nothing clears it"


def test_the_selection_survives_the_pointer_crossing_its_children(session: _Session) -> None:
    """Walking up to the column and heading for its corner passes over the leaf."""
    session.hover(50, 20)
    session.mode.on_mouse_press(session.app, 50, 20)
    session.mode.on_mouse_release(session.app, 50, 20)
    session.mode.on_key_press(session.app, "w", 0)
    assert session.mode.selected is session.column

    session.hover(80, 30)
    assert session.mode.candidate is session.column
    session.hover(305, 205)
    assert session.mode.candidate is session.column, "the corner grab zone counts as on it"

    session.hover(50, 260)
    assert session.mode.selected is session.column and session.mode.candidate is None


# --- the corner drag ------------------------------------------------------------


def test_a_corner_drag_writes_the_new_width_and_asks_for_a_reload(session: _Session) -> None:
    session.hover(50, 20)

    session.drag_corner((100, 40), (160, 40))

    assert 'Text("AAA", width=160, height=40)' in session.text()
    assert session.reloads == [str(session.path)]
    assert session.edits.pending is not None
    assert session.mode.ghosts, "the ghost stays until the reload lands"


def test_an_axis_left_where_it_was_is_not_rewritten(session: _Session) -> None:
    session.hover(50, 20)

    session.drag_corner((100, 40), (100, 90))

    assert 'Text("AAA", width=100, height=90)' in session.text()


def test_dragging_to_the_intrinsic_width_lands_on_auto(session: _Session) -> None:
    natural = landing.intrinsic_size(session.leaf())[0]
    session.hover(50, 20)

    session.drag_corner((100, 40), (natural + 2, 40))

    assert 'width="auto"' in session.text()


def test_dragging_to_the_weight_width_lands_on_wt(session: _Session) -> None:
    session.hover(50, 20)

    session.drag_corner((100, 40), (298, 40))

    assert 'width="wt"' in session.text()


def test_alt_lands_on_the_integer_under_the_pointer(session: _Session) -> None:
    natural = landing.intrinsic_size(session.leaf())[0]
    session.hover(50, 20)

    session.drag_corner((100, 40), (natural + 2, 40), MOD_ALT)

    assert f"width={natural + 2}," in session.text()


def test_the_top_left_corner_resizes_too(session: _Session) -> None:
    session.hover(50, 20)

    session.drag_corner((0, 0), (20, 0))

    assert "width=80," in session.text()


def test_a_press_on_a_corner_that_does_not_travel_selects(session: _Session) -> None:
    session.hover(50, 20)
    before = session.text()

    session.drag_corner((100, 40), (101, 41))

    assert session.text() == before
    assert session.mode.selected is session.leaf()


def test_escape_cancels_the_drag_in_flight(session: _Session) -> None:
    session.hover(50, 20)
    before = session.text()
    session.mode.on_mouse_press(session.app, 100, 40)
    session.mode.on_mouse_motion(session.app, 160, 40)
    assert session.mode.dragging

    session.mode.on_key_press(session.app, "escape", 0)

    assert session.mode.dragging is False
    assert session.mode.active is True
    session.mode.on_mouse_release(session.app, 160, 40)
    assert session.text() == before


def test_the_ghost_follows_the_drag(session: _Session) -> None:
    session.hover(50, 20)
    session.mode.on_mouse_press(session.app, 100, 40)
    session.mode.on_mouse_motion(session.app, 160, 40)

    [ghost] = session.mode.ghosts

    assert ghost.rect == (0.0, 0.0, 160.0, 40.0)
    assert ghost.caption.startswith("w 160")
    session.mode.on_key_press(session.app, "escape", 0)


# --- the size keyword -----------------------------------------------------------


def test_a_size_widget_takes_the_larger_delta_and_stays_square(app_file: Path) -> None:
    s = _Session(app_file, "build_square")
    try:
        s.hover(12, 12)

        s.drag_corner((24, 24), (44, 29))

        assert "Square(size=44)" in s.text()
        [ghost] = s.mode.ghosts
        assert ghost.rect[2:] == (44.0, 44.0)
    finally:
        s.close()


# --- refusals -------------------------------------------------------------------


def test_a_bound_value_is_refused_with_its_name(app_file: Path) -> None:
    s = _Session(app_file, "build_bound")
    try:
        before = s.text()
        s.hover(50, 20)

        s.drag_corner((100, 40), (160, 40))

        assert s.text() == before
        assert s.mode.notice == "width is bound to w"
        assert s.reloads == []
    finally:
        s.close()


def test_a_notice_clears_on_the_next_press(app_file: Path) -> None:
    s = _Session(app_file, "build_bound")
    try:
        s.hover(50, 20)
        s.drag_corner((100, 40), (160, 40))
        assert s.mode.notice

        s.mode.on_mouse_press(s.app, 50, 20)

        assert s.mode.notice is None
    finally:
        s.close()


def test_a_widget_without_a_site_is_refused() -> None:
    leaf = Text("AAA", width=100, height=40)
    with mount(Column(children=[leaf], gap=0)) as host:
        host.layout(300, 200)
        app = _App(host.root)
        mode = LayoutEditMode(EditLog())
        mode.on_key_press(app, "e", _CHORD)
        mode.on_mouse_motion(app, 50, 20)

        mode.on_mouse_press(app, 100, 40)
        mode.on_mouse_motion(app, 160, 40)
        mode.on_mouse_release(app, 160, 40)

        assert mode.notice == "no source recorded for this widget"


# --- shared sites ---------------------------------------------------------------


def test_a_shared_site_ghosts_every_instance_and_counts_them(app_file: Path) -> None:
    s = _Session(app_file, "build_shared")
    try:
        s.hover(50, 20)
        s.mode.on_mouse_press(s.app, 100, 40)
        s.mode.on_mouse_motion(s.app, 160, 40)

        ghosts = s.mode.ghosts

        assert len(ghosts) == 2
        assert "2 widgets" in ghosts[0].caption
        assert ghosts[1].rect == (0.0, 40.0, 160.0, 40.0)

        s.mode.on_mouse_release(s.app, 160, 40)
        assert "Text(label, width=160, height=40)" in s.text()
        assert s.edits.pending is not None and s.edits.pending.instances == 2
    finally:
        s.close()


def test_a_pointer_on_a_child_the_widget_built_for_itself_means_the_widget(app_file: Path) -> None:
    """A button's label carries the button's site. Dragging the label's corner
    must resize the button by the button's size, not write the label's few
    pixels into the button's ``width``."""
    s = _Session(app_file, "build_labeled")
    try:
        s.hover(25, 10)
        assert type(s.mode.hovered).__name__ == "Labeled", "the owner, not the inner Text"

        s.drag_corner((100, 40), (160, 40))

        assert "Labeled(width=160, height=40)" in s.text()
        assert "inner" in s.text() and 'width=50, height=20' in s.text(), "the label call is untouched"

        s.mode.on_mouse_press(s.app, 25, 10)
        s.mode.on_mouse_release(s.app, 25, 10)
        assert type(s.mode.selected).__name__ == "Labeled", "a click on the label selects the owner"
        s.mode.on_key_press(s.app, "s", 0)
        assert type(s.mode.selected).__name__ == "Labeled", "there is nothing below it with a call of its own"
    finally:
        s.close()


def test_the_children_a_widget_builds_for_itself_get_no_ghost(app_file: Path) -> None:
    """A button's label carries the button's site; resizing the button must
    not ghost the label at the button's size."""
    s = _Session(app_file, "build_labeled")
    try:
        s.hover(80, 35)
        assert type(s.mode.hovered).__name__ == "Labeled"
        s.mode.on_mouse_press(s.app, 100, 40)
        s.mode.on_mouse_motion(s.app, 160, 40)

        ghosts = s.mode.ghosts

        assert len(ghosts) == 1
        assert "widgets" not in ghosts[0].caption
        s.mode.on_mouse_release(s.app, 160, 40)
        assert "Labeled(width=160, height=40)" in s.text()
        assert s.edits.pending is not None and s.edits.pending.instances == 1
    finally:
        s.close()


# --- the body drag ---------------------------------------------------------------


def _list(path: Path, factory: str, width: int = 300) -> _Session:
    s = _Session(path, factory, width)
    s.hover(50, 20)
    return s


def _written(s: _Session, factory: str) -> str:
    """The children list of ``factory`` as written, whitespace collapsed."""
    text = s.text()
    start = text.index("[", text.index(f"def {factory}"))
    return " ".join(text[start : text.index("]", start) + 1].split())


def _lines(ghosts: list[Any]) -> list[Any]:
    """The insertion lines among the ghosts, the wash over the landing list left out."""
    return [g for g in ghosts if g.shape == "line"]


def test_a_body_drag_down_a_column_moves_the_child_past_the_siblings_it_crossed(app_file: Path) -> None:
    s = _list(app_file, "build_list")
    try:
        s.drag_body((50, 20), (50, 100))

        assert _written(s, "build_list").startswith('[Text("BBB", width=100, height=40), Text("AAA"')
        assert s.reloads == [str(s.path)]
        assert s.edits.pending is not None and s.edits.pending.kind == "move"
        assert s.mode.selected is None, "the moved widget's path changes with the reload"
        assert _lines(s.mode.ghosts), "the ghost stays until the reload lands"
    finally:
        s.close()


def test_the_ghost_is_an_insertion_line_before_the_next_sibling(app_file: Path) -> None:
    s = _list(app_file, "build_list")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 50, 100)

        assert [g.shape for g in s.mode.ghosts] == ["wash", "line"], "the column washed, one line in it"
        ghosts = _lines(s.mode.ghosts)
        x, y, w, h = ghosts[0].rect
        assert (x, w, h) == (0.0, 300.0, 0.0), "across the column, no thickness"
        assert 77.0 <= y <= 80.0, "in the gap above CCC"
        assert ghosts[0].caption == "before TextBase CCC"
        s.mode.on_key_press(s.app, "escape", 0)
    finally:
        s.close()


def test_the_last_slot_is_captioned_to_the_end(app_file: Path) -> None:
    s = _list(app_file, "build_list")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 50, 119)

        assert _lines(s.mode.ghosts)[0].caption == "to the end"
        s.mode.on_mouse_release(s.app, 50, 119)
        assert _written(s, "build_list").endswith('Text("AAA", width=100, height=40)]')
    finally:
        s.close()


def test_cross_axis_travel_in_a_column_aligns_the_whole_column(app_file: Path) -> None:
    """Sideways in a Column is not a reorder: the child snaps to start / center / end of the
    column's width, and what is written is the Column's own cross_alignment, so every child
    moves and the ghost shows each of them."""
    s = _list(app_file, "build_list")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 200, 30)

        assert [g.shape for g in s.mode.ghosts] == ["wash", "rect", "rect", "rect"], "the column and every child"
        rects = [g for g in s.mode.ghosts if g.shape == "rect"]
        assert [g.rect[0] for g in rects] == [100.0, 100.0, 100.0], "each child centred in the 300 wide column"
        assert rects[0].caption == "center  |  all 3 children"

        s.mode.on_mouse_release(s.app, 200, 30)

        assert 'cross_alignment="center"' in s.text() and s.text() != before
        assert s.edits.pending is not None and s.edits.pending.kind == "align"
        assert s.edits.pending.expected == {"x": 100, "y": 0, "index": 0}

        s.mode.on_key_press(s.app, "z", MOD_CTRL)
        assert s.text() == before
        assert s.mode.notice == "undoing cross_alignment → center"
    finally:
        s.close()


def test_releasing_on_the_alignment_already_there_writes_nothing(app_file: Path) -> None:
    s = _list(app_file, "build_list")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 60, 22)
        assert s.mode.dragging and [g.shape for g in s.mode.ghosts] == ["wash"], "start is where it is"

        s.mode.on_mouse_release(s.app, 60, 22)

        assert s.text() == before
        assert s.mode.notice is None
        assert s.reloads == []
    finally:
        s.close()


def test_the_childs_own_slot_shows_no_line_and_release_there_is_silent(app_file: Path) -> None:
    s = _list(app_file, "build_list")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 50, 30)
        assert s.mode.dragging and [g.shape for g in s.mode.ghosts] == ["wash"], "the column washed, no line"

        s.mode.on_mouse_release(s.app, 50, 30)

        assert s.text() == before
        assert s.mode.notice is None
    finally:
        s.close()


def test_a_body_drag_along_a_row_reorders_too(app_file: Path) -> None:
    s = _list(app_file, "build_row")
    try:
        s.drag_body((50, 20), (250, 20))

        assert _written(s, "build_row").startswith('[Text("BBB", width=100, height=40), Text("AAA"')
    finally:
        s.close()


def test_a_container_wrapped_by_a_modifier_moves_as_its_wrapped_element(app_file: Path) -> None:
    """Pressing a Column's own padding grabs the Column; the ``.modifier()`` box around it is
    the list element, so the whole expression moves. The press keeps clear of
    the edge's midpoint, where the padding handle is. The pointer lands past
    the other Column, over the Row, since inside it the drag would read as a
    move into it."""
    s = _Session(app_file, "build_wrapped")
    try:
        s.hover(20, 5)
        s.drag_body((20, 5), (250, 5))

        text = s.text()
        line = text[text.index("return Row", text.index("def build_wrapped")) :].splitlines()[0]
        assert line.startswith(
            'return Row(children=[Column(children=[t("BBB")], padding=10), '
            'Column(children=[t("AAA")], padding=10).modifier(border("#000", width=1))], gap=0)'
        )
    finally:
        s.close()


def test_a_body_drag_in_a_flow_reads_by_row_then_by_column(app_file: Path) -> None:
    """At 250 wide the flow wraps CCC and DDD onto a second row; dragging CCC up
    and to the left of AAA puts it first."""
    s = _list(app_file, "build_flow", width=250)
    try:
        s.hover(50, 60)
        s.drag_body((50, 60), (40, 10))

        assert _written(s, "build_flow").startswith('[Text("CCC", width=100, height=40), Text("AAA"')
    finally:
        s.close()


def test_the_line_at_a_flows_line_break_follows_the_pointers_row(app_file: Path) -> None:
    """The slot after BBB and before CCC is one slot; the line sits at the end
    of the first row or the start of the second, whichever row the pointer is on."""
    s = _list(app_file, "build_flow", width=250)
    try:
        s.hover(150, 60)
        s.mode.on_mouse_press(s.app, 150, 60)

        s.mode.on_mouse_motion(s.app, 230, 20)
        end_of_row = _lines(s.mode.ghosts)[0].rect
        s.mode.on_mouse_motion(s.app, 5, 45)
        start_of_row = _lines(s.mode.ghosts)[0].rect

        assert end_of_row == (203.0, 0.0, 0.0, 40.0), "after BBB, on the first row"
        assert start_of_row == (-3.0, 40.0, 0.0, 40.0), "before CCC, on the second"
        assert _lines(s.mode.ghosts)[0].caption == "before TextBase CCC"
        s.mode.on_key_press(s.app, "escape", 0)
    finally:
        s.close()


def test_children_built_by_a_builder_over_a_literal_are_reordered_in_the_literal(app_file: Path) -> None:
    s = _list(app_file, "build_for_each")
    try:
        s.drag_body((50, 20), (50, 100))

        assert 'Column.builder(["b", "a", "c"], lambda' in s.text()
        assert s.edits.pending is not None and s.edits.pending.child == "TextBase"
    finally:
        s.close()


def test_a_comprehension_over_a_literal_bound_in_the_function_is_reordered_there(app_file: Path) -> None:
    s = _list(app_file, "build_local_literal")
    try:
        s.drag_body((50, 20), (50, 100))

        assert 'tags = ["b", "a", "c"]' in s.text()
    finally:
        s.close()


def test_a_comprehension_over_an_inline_tuple_is_reordered_in_the_tuple(app_file: Path) -> None:
    s = _list(app_file, "build_comprehension")
    try:
        s.drag_body((50, 20), (50, 70))

        assert 'for item in ("b", "a")]' in s.text()
    finally:
        s.close()


def test_children_whose_order_is_not_in_a_literal_are_refused_on_release(app_file: Path) -> None:
    s = _list(app_file, "build_data_driven")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 50, 100)
        assert s.mode.ghosts, "the source decides, so the ghost shows until release"

        s.mode.on_mouse_release(s.app, 50, 100)

        assert s.text() == before
        assert s.mode.notice == "items are the result of load(...), not one list"
    finally:
        s.close()


def test_a_shared_container_site_ghosts_every_instance_and_moves_them_all(app_file: Path) -> None:
    s = _list(app_file, "build_cards")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 50, 70)

        assert [g.shape for g in s.mode.ghosts] == ["wash", "wash", "line", "line"], "both cards washed and lined"
        ghosts = _lines(s.mode.ghosts)
        assert ghosts[0].caption == "to the end  |  2 widgets"
        assert ghosts[1].rect[1] > 80.0, "the second card's line"

        s.mode.on_mouse_release(s.app, 50, 70)
        assert _written(s, "card") == '[Text("x", width=100, height=40), Text(label, width=100, height=40)]'
        assert s.edits.pending is not None and s.edits.pending.instances == 2
    finally:
        s.close()


def test_ctrl_z_reverts_a_move(app_file: Path) -> None:
    s = _list(app_file, "build_list")
    before = s.text()
    try:
        s.drag_body((50, 20), (50, 100))
        assert s.text() != before

        s.mode.on_key_press(s.app, "z", MOD_CTRL)

        assert s.text() == before
        assert s.mode.notice == "undoing TextBase → position 2"
    finally:
        s.close()


# --- the move into another container ----------------------------------------------


def _rows(s: _Session) -> str:
    """The two rows of ``build_rows`` as written, whitespace collapsed."""
    text = s.text()
    start = text.index("Column(children=[Row(", text.index("def build_rows"))
    return " ".join(text[start : text.index("\n", start)].split())


def test_a_body_drag_over_another_row_moves_the_child_into_it(app_file: Path) -> None:
    """AAA leaves the first row for the second, after CCC; the second row is
    the deepest container under the pointer, so the drag is a move."""
    s = _list(app_file, "build_rows")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 90, 60)
        shapes = [g.shape for g in s.mode.ghosts]
        assert shapes == ["wash", "line"], "the destination is washed and the slot marked"
        assert s.mode.ghosts[1].caption == "into Row, to the end"

        s.mode.on_mouse_release(s.app, 90, 60)

        assert _rows(s) == (
            'Column(children=[Row(children=[t("BBB")], gap=0), Row(children=[t("CCC"), t("AAA")], gap=0)], gap=0)'
        )
        assert s.edits.pending is not None and s.edits.pending.destination is not None
        assert s.mode.selected is None
    finally:
        s.close()


def test_returning_to_the_own_row_restores_the_reorder_reading(app_file: Path) -> None:
    s = _list(app_file, "build_rows")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 50, 60)
        washes = [g.rect for g in s.mode.ghosts if g.shape == "wash"]
        assert washes and washes[0][1] == 40.0, "the wash is over the other row"

        s.mode.on_mouse_motion(s.app, 190, 20)

        assert [g.shape for g in s.mode.ghosts] == ["wash", "line"]
        assert s.mode.ghosts[0].rect[1] == 0.0, "the wash is back over the own row"
        assert s.mode.ghosts[1].caption == "to the end"
        s.mode.on_key_press(s.app, "escape", 0)
    finally:
        s.close()


def test_an_empty_container_takes_the_child_at_its_one_slot(app_file: Path) -> None:
    s = _list(app_file, "build_empty_row")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 50, 60)
        line = next(g for g in s.mode.ghosts if g.shape == "line")
        assert line.rect == (3.0, 40.0, 0.0, 40.0), "at the start of the empty row's content box"

        s.mode.on_mouse_release(s.app, 50, 60)

        assert 'Row(children=[], gap=0), Row(children=[t("AAA")], gap=0, width=100, height=40)' in s.text()
    finally:
        s.close()


def test_a_stack_child_that_fills_the_stack_has_nothing_to_align_but_can_leave(app_file: Path) -> None:
    s = _Session(app_file, "build_from_stack")
    try:
        s.hover(50, 20)
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 50, 30)
        assert s.mode.ghosts == [], "no reading inside the Stack: the child is as big as it"
        assert s.mode.notice == "TextBase BBB fills Stack; nothing to align", "BBB is on top"

        s.mode.on_mouse_motion(s.app, 150, 30)
        assert s.mode.notice is None and any(g.shape == "wash" for g in s.mode.ghosts), "over the Column, a move"
        s.mode.on_mouse_release(s.app, 150, 30)

        text = s.text()
        assert "Stack(children=[t(" in text and text.count('t("CCC"), t("') == 1
        assert 'Column(children=[t("CCC"), t("' in text
    finally:
        s.close()


def test_a_child_built_from_data_is_blocked_from_leaving_while_the_pointer_is_elsewhere(app_file: Path) -> None:
    s = _list(app_file, "build_from_builder")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 50, 60)

        assert s.mode.ghosts == []
        assert s.mode.notice == "the children come from Row.builder(); the child has no expression of its own to move"

        s.mode.on_mouse_release(s.app, 50, 60)
        assert s.text() == before
    finally:
        s.close()


def test_a_destination_built_from_data_is_blocked_while_the_pointer_is_over_it(app_file: Path) -> None:
    """The reverse: dragging CCC into the builder-built row."""
    s = _Session(app_file, "build_from_builder")
    try:
        s.hover(50, 60)
        s.mode.on_mouse_press(s.app, 50, 60)
        s.mode.on_mouse_motion(s.app, 150, 20)

        assert s.mode.ghosts == []
        assert s.mode.notice == "the destination's children come from Row.builder(); it cannot take a widget"
        s.mode.on_key_press(s.app, "escape", 0)
    finally:
        s.close()


def test_a_comprehension_destination_is_blocked_while_the_pointer_is_over_it(app_file: Path) -> None:
    """The tree sees a plain row; the source, read as the pointer enters, says otherwise."""
    s = _list(app_file, "build_into_comprehension")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 90, 60)

        assert s.mode.ghosts == []
        assert s.mode.notice == "the destination's children come from a comprehension; it cannot take a widget"

        s.mode.on_mouse_release(s.app, 90, 60)
        assert s.text() == before
    finally:
        s.close()


def test_a_move_into_a_container_built_in_another_file_writes_both_and_undoes_both(app_file: Path) -> None:
    s = _list(app_file, "build_two_files")
    side_path = app_file.parent / "layout_side.py"
    before_app, before_side = s.text(), side_path.read_text(encoding="utf-8")
    try:
        s.drag_body((50, 20), (90, 60))

        assert 'Row(children=[], gap=0), side()' in s.text()
        side_after = side_path.read_text(encoding="utf-8")
        assert 'Row(children=[Text("SSS", width=100, height=40), t("AAA")], gap=0)' in side_after
        assert s.reloads == [str(s.path)]

        s.mode.on_key_press(s.app, "z", MOD_CTRL)

        assert s.text() == before_app
        assert side_path.read_text(encoding="utf-8") == before_side
        assert s.mode.notice == "undoing TextBase → Row"
    finally:
        s.close()


def test_an_undo_across_two_files_is_refused_when_either_moved(app_file: Path) -> None:
    s = _list(app_file, "build_two_files")
    side_path = app_file.parent / "layout_side.py"
    try:
        s.drag_body((50, 20), (90, 60))
        side_path.write_text("# a hand edit\n" + side_path.read_text(encoding="utf-8"), encoding="utf-8")
        app_after = s.text()

        s.mode.on_key_press(s.app, "z", MOD_CTRL)

        assert s.text() == app_after, "neither file is touched"
        assert s.mode.notice == "cannot undo: layout_side.py changed under the edit"
    finally:
        s.close()


# --- the help and the notice box ----------------------------------------------


def test_h_shows_the_help_while_it_is_held(session: _Session) -> None:
    assert session.mode.on_key_press(session.app, "h", 0) is True
    assert session.mode.help

    assert session.mode.on_key_release(session.app, "h", 0) is True

    assert not session.mode.help and session.mode.active


def test_h_types_into_an_open_field_instead(session: _Session) -> None:
    _editing(session)

    session.mode.on_key_press(session.app, "h", 0)

    assert not session.mode.help


def test_the_pointer_nearing_the_badge_asks_for_a_frame_even_over_the_same_candidate(session: _Session) -> None:
    """The badge dodges at paint time, so the frame has to be requested here."""
    session.hover(150, 20)
    session.mode.placement.place((200.0, 44.0), (300.0, 200.0), session.mode.pointer)
    before = session.app.invalidated

    session.hover(150, 150)
    assert session.app.invalidated == before + 1, "one frame for the dodge"

    session.mode.placement.place((200.0, 44.0), (300.0, 200.0), session.mode.pointer)
    session.hover(151, 150)
    assert session.app.invalidated == before + 1, "not one per motion"


# --- the nudge ------------------------------------------------------------------


def test_d_moves_the_grabbed_corner_a_pixel_right_without_the_mouse_moving(session: _Session) -> None:
    session.hover(50, 20)
    session.mode.on_mouse_press(session.app, 100, 40)
    for _ in range(3):
        session.mode.on_key_press(session.app, "d", 0)

    session.mode.on_mouse_release(session.app, 100, 40)

    assert 'Text("AAA", width=103, height=40)' in session.text()
    assert session.reloads == [str(session.path)]


def test_the_keys_move_the_corner_that_is_held(session: _Session) -> None:
    """``D`` on the top-left corner narrows: the key moves the corner, not the size."""
    session.hover(50, 20)
    session.mode.on_mouse_press(session.app, 0, 0)
    session.mode.on_key_press(session.app, "d", 0)
    session.mode.on_key_press(session.app, "s", 0)
    session.mode.on_key_press(session.app, "s", 0)

    session.mode.on_mouse_release(session.app, 0, 0)

    assert 'Text("AAA", width=99, height=38)' in session.text()


def test_the_first_nudge_locks_the_mouse_out_release_point_included(session: _Session) -> None:
    session.hover(50, 20)
    session.mode.on_mouse_press(session.app, 100, 40)
    session.mode.on_mouse_motion(session.app, 160, 40)
    session.mode.on_key_press(session.app, "d", 0)
    assert session.mode.ghosts[0].rect[2] == 161.0

    session.mode.on_mouse_motion(session.app, 200, 40)
    assert session.mode.ghosts[0].rect[2] == 161.0, "the hand no longer moves it"

    session.mode.on_mouse_release(session.app, 200, 40)

    assert 'Text("AAA", width=161, height=40)' in session.text()


def test_a_nudge_reaches_auto_only_on_the_exact_size(session: _Session) -> None:
    """The band would swallow the keys' steps, so once nudged it is the size itself or nothing."""
    natural = landing.intrinsic_size(session.leaf())[0]
    session.hover(50, 20)
    session.mode.on_mouse_press(session.app, 100, 40)
    session.mode.on_mouse_motion(session.app, natural + 3, 40)
    assert session.mode.ghosts[0].caption.startswith("w auto"), "the mouse lands in the band"

    session.mode.on_key_press(session.app, "a", 0)
    assert session.mode.ghosts[0].caption.startswith(f"w {natural + 2}"), "a key does not"

    session.mode.on_key_press(session.app, "a", 0)
    session.mode.on_key_press(session.app, "a", 0)
    assert session.mode.ghosts[0].caption.startswith("w auto"), "until it sits on the size itself"

    session.mode.on_key_press(session.app, "a", MOD_ALT)
    assert session.mode.ghosts[0].caption.startswith(f"w {natural - 1}")
    session.mode.on_key_press(session.app, "escape", 0)


def test_escape_cancels_a_nudged_drag(session: _Session) -> None:
    session.hover(50, 20)
    before = session.text()
    session.mode.on_mouse_press(session.app, 100, 40)
    session.mode.on_key_press(session.app, "d", 0)

    session.mode.on_key_press(session.app, "escape", 0)

    assert session.mode.dragging is False and session.text() == before
    session.mode.on_mouse_release(session.app, 100, 40)
    assert session.text() == before, "the release after a cancel writes nothing"


def test_the_nudge_keys_do_nothing_outside_a_corner_drag(session: _Session) -> None:
    session.hover(50, 20)
    before = session.text()

    session.mode.on_key_press(session.app, "d", 0)

    assert session.text() == before and session.mode.dragging is False


# --- delete ---------------------------------------------------------------------


def _select(s: _Session, x: float, y: float) -> None:
    s.hover(x, y)
    s.mode.on_mouse_press(s.app, x, y)
    s.mode.on_mouse_release(s.app, x, y)


def test_delete_removes_the_selected_widgets_element(app_file: Path) -> None:
    s = _Session(app_file, "build_list")
    try:
        _select(s, 50, 60)

        assert s.mode.on_key_press(s.app, "delete", 0) is True

        assert _written(s, "build_list") == '[Text("AAA", width=100, height=40), Text("CCC", width=100, height=40)]'
        assert s.reloads == [str(s.path)]
        assert s.edits.pending is not None and s.edits.pending.kind == "delete"
        assert s.mode.selected is None, "the selection's path is gone with the reload"
        assert [(g.shape, g.caption) for g in s.mode.ghosts] == [("rect", "delete")]
        assert s.mode.ghosts[0].rect == (0.0, 40.0, 100.0, 40.0)
    finally:
        s.close()


def test_backspace_deletes_too(app_file: Path) -> None:
    s = _Session(app_file, "build_list")
    try:
        _select(s, 50, 20)

        s.mode.on_key_press(s.app, "backspace", 0)

        assert _written(s, "build_list").startswith('[Text("BBB"')
    finally:
        s.close()


def test_delete_without_a_selection_does_nothing(session: _Session) -> None:
    session.hover(50, 20)
    before = session.text()

    session.mode.on_key_press(session.app, "delete", 0)

    assert session.text() == before and session.reloads == []


def test_delete_takes_a_grid_item_with_its_child(app_file: Path) -> None:
    s = _Session(app_file, "build_grid")
    try:
        _select(s, 50, 20)

        s.mode.on_key_press(s.app, "delete", 0)

        assert 'children=[GridItem(t("BBB"), row=1, column=[0, 1])]' in s.text()
        assert s.edits.pending is not None and s.edits.pending.before == {"count": 2, "row": 0, "column": 0}
    finally:
        s.close()


def test_delete_takes_a_hosts_child_and_leaves_the_host(app_file: Path) -> None:
    s = _Session(app_file, "build_container")
    try:
        _select(s, 50, 20)

        s.mode.on_key_press(s.app, "delete", 0)

        assert "Container(width=300, height=200)" in s.text()
    finally:
        s.close()


def test_delete_from_a_builder_is_refused(app_file: Path) -> None:
    s = _Session(app_file, "build_for_each")
    before = s.text()
    try:
        _select(s, 50, 20)

        s.mode.on_key_press(s.app, "delete", 0)

        assert s.text() == before
        assert s.mode.notice is not None and s.mode.notice.startswith("the children come from Column.builder()")
    finally:
        s.close()


def test_the_root_cannot_be_deleted(app_file: Path) -> None:
    s = _Session(app_file, "build_list")
    try:
        _select(s, 50, 20)
        s.mode.on_key_press(s.app, "w", 0)
        assert s.mode.selected is s.column

        before = s.text()
        s.mode.on_key_press(s.app, "delete", 0)

        assert s.text() == before and s.reloads == []
        assert s.mode.notice, "refused, and the badge says why"
    finally:
        s.close()


def test_a_delete_undoes_and_redoes(app_file: Path) -> None:
    s = _Session(app_file, "build_list")
    try:
        _select(s, 50, 60)
        s.mode.on_key_press(s.app, "delete", 0)

        s.mode.on_key_press(s.app, "z", MOD_CTRL)
        assert 'Text("BBB"' in _written(s, "build_list")
        assert s.mode.notice == "undoing TextBase removed"

        s.mode.on_key_press(s.app, "z", _CHORD)
        assert 'Text("BBB"' not in _written(s, "build_list")
        assert s.mode.notice == "redoing TextBase removed"
        assert len(s.reloads) == 3
    finally:
        s.close()


def test_a_deleted_child_still_there_after_the_reload_is_the_notice(app_file: Path) -> None:
    s = _Session(app_file, "build_list")
    try:
        _select(s, 50, 60)
        s.mode.on_key_press(s.app, "delete", 0)

        assert s.edits.after_reload([s.root]) == "Column still has 3 children, expected 2"
    finally:
        s.close()


def test_an_undone_delete_is_checked_at_its_slot(app_file: Path) -> None:
    s = _Session(app_file, "build_list")
    try:
        _select(s, 50, 60)
        s.mode.on_key_press(s.app, "delete", 0)
        s.mode.on_key_press(s.app, "z", MOD_CTRL)

        assert s.edits.after_reload([s.root]) is None, "the old tree still holds BBB at its slot"
    finally:
        s.close()


# --- the text field ------------------------------------------------------------


def _editing(session: _Session) -> None:
    _select(session, 50, 20)
    session.mode.on_key_press(session.app, "enter", 0)


def _stroke(session: _Session, key: str, modifier_keys: int = 0) -> None:
    """One stroke of an editing key: its key press, then its motion, the order Windows sends them in."""
    motion = text_motion_for_key(key)
    assert motion is not None
    session.mode.on_key_press(session.app, key, modifier_keys)
    session.mode.on_text_motion(session.app, motion, bool(modifier_keys & MOD_SHIFT))


def test_enter_opens_a_field_with_the_widgets_text(session: _Session) -> None:
    _editing(session)

    editor = session.mode.editor
    assert editor is not None and editor.value == TextEditingValue("AAA", TextRange(3, 3))
    assert editor.slot.anchor == (0.0, 0.0) and editor.slot.least == (100.0, 40.0)


def test_the_field_over_a_widget_has_the_room_to_the_windows_edge(session: _Session) -> None:
    session.app.width, session.app.height = 300, 200
    _editing(session)

    editor = session.mode.editor
    assert editor is not None and editor.slot.side == "right"
    assert editor.slot.room == 300.0 - 12.0, "from the widget's left edge to the window's margin"
    assert editor.slot.wrap is not None and editor.slot.wrap < editor.slot.room


def test_typing_and_enter_rewrite_the_literal(session: _Session) -> None:
    _editing(session)
    assert session.mode.on_text(session.app, "!") is True

    session.mode.on_key_press(session.app, "enter", 0)

    assert 'Text("AAA!", width=100, height=40)' in session.text()
    assert session.reloads == [str(session.path)]
    assert session.edits.pending is not None and session.edits.pending.kind == "text"
    assert session.mode.editor is None
    assert [(g.shape, g.caption) for g in session.mode.ghosts] == [("rect", 'text "AAA!"')]
    assert session.mode.selected is not None, "the widget keeps its path through the reload"


def test_the_caret_and_the_editing_keys_edit_the_field_not_the_tree(session: _Session) -> None:
    _editing(session)
    before = session.text()
    mode, app = session.mode, session.app

    _stroke(session, "backspace")
    _stroke(session, "home")
    mode.on_text(app, "x")
    _stroke(session, "right")
    _stroke(session, "delete")
    _stroke(session, "end")
    mode.on_text(app, "w")
    _stroke(session, "left")

    editor = mode.editor
    assert editor is not None and editor.value == TextEditingValue("xAw", TextRange(2, 2))
    assert session.text() == before and mode.selected is session.leaf(), "no delete, no walk"


def test_shift_extends_the_selection_and_typing_replaces_it(session: _Session) -> None:
    _editing(session)
    mode, app = session.mode, session.app

    _stroke(session, "left", MOD_SHIFT)
    _stroke(session, "left", MOD_SHIFT)
    editor = mode.editor
    assert editor is not None and editor.value.selection == TextRange(3, 1)

    mode.on_text(app, "b")

    editor = mode.editor
    assert editor is not None and editor.value == TextEditingValue("Ab", TextRange(2, 2))


def test_the_accelerator_shortcuts_select_all_and_reach_the_clipboard(
    session: _Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Clipboard:
        text = ""

        def get_text(self) -> str:
            return self.text

        def set_text(self, text: str) -> None:
            self.text = text

    clipboard = _Clipboard()
    monkeypatch.setattr("nuiitivet.dev.inline_field.get_system_clipboard", lambda: clipboard)
    _editing(session)
    mode, app = session.mode, session.app

    mode.on_key_press(app, "a", accel_mask())
    mode.on_key_press(app, "x", accel_mask())
    editor = mode.editor
    assert editor is not None and editor.value.text == "" and clipboard.text == "AAA"

    mode.on_key_press(app, "v", accel_mask())
    mode.on_key_press(app, "v", accel_mask())
    editor = mode.editor
    assert editor is not None and editor.value == TextEditingValue("AAAAAA", TextRange(6, 6))

    mode.on_key_press(app, "a", accel_mask())
    mode.on_key_press(app, "c", accel_mask())
    assert clipboard.text == "AAAAAA" and mode.selected is session.leaf(), "the field took the keys, not the tree"


def test_the_enter_that_confirms_a_composition_does_not_write(session: _Session) -> None:
    _editing(session)
    before = session.text()
    mode, app = session.mode, session.app

    mode.on_ime_composition(app, "か", 0, 1)
    mode.on_key_press(app, "enter", 0)
    assert mode.editor is not None, "the text is the input method's until it commits"

    mode.on_text(app, "火")
    mode.on_key_press(app, "enter", 0)
    assert mode.editor is not None and session.text() == before, "the commit's own Enter"

    mode.on_key_press(app, "enter", 0)
    assert mode.editor is None and 'Text("AAA火"' in session.text()


def test_a_held_editing_key_repeats_as_motions_alone(session: _Session) -> None:
    """The backend sends the key press once, then a motion for each repeat."""
    _editing(session)
    mode, app = session.mode, session.app

    _stroke(session, "backspace")
    assert mode.on_text_motion(app, TEXT_MOTION_BACKSPACE, False) is True
    assert mode.on_text_motion(app, TEXT_MOTION_BACKSPACE, False) is True

    editor = mode.editor
    assert editor is not None and editor.value.text == ""


def test_text_motions_are_swallowed_while_latched(session: _Session) -> None:
    assert session.mode.on_text_motion(session.app, TEXT_MOTION_BACKSPACE, False) is True

    session.mode.on_key_press(session.app, "escape", 0)

    assert session.mode.on_text_motion(session.app, TEXT_MOTION_BACKSPACE, False) is False


def test_control_characters_are_not_typed(session: _Session) -> None:
    _editing(session)

    session.mode.on_text(session.app, "\r")

    editor = session.mode.editor
    assert editor is not None and editor.value.text == "AAA"


def test_a_composition_shows_at_the_caret_until_its_commit_arrives_as_text(session: _Session) -> None:
    _editing(session)

    assert session.mode.on_ime_composition(session.app, "か", 0, 1) is True
    editor = session.mode.editor
    assert editor is not None and editor.value == TextEditingValue("AAAか", TextRange(3, 4), TextRange(3, 4))

    session.mode.on_text(session.app, "火")
    editor = session.mode.editor
    assert editor is not None and editor.value == TextEditingValue("AAA火", TextRange(4, 4))


def test_a_composition_without_a_field_open_is_not_consumed(session: _Session) -> None:
    assert session.mode.on_ime_composition(session.app, "か", 0, 1) is False


def test_escape_and_a_click_close_the_field_without_writing(session: _Session) -> None:
    _editing(session)
    before = session.text()
    session.mode.on_text(session.app, "!")

    session.mode.on_key_press(session.app, "escape", 0)
    assert session.mode.editor is None and session.text() == before

    _editing(session)
    session.mode.on_mouse_press(session.app, 50, 20)
    assert session.mode.editor is None and session.text() == before


def test_the_open_field_is_where_the_input_method_composes(session: _Session) -> None:
    assert not session.app.ime.has_cursor_source

    _editing(session)

    editor = session.mode.editor
    assert editor is not None and session.app.ime.has_cursor_source
    editor.field.caret_rect = (40.0, 60.0, 2.0, 16.0)
    assert (session.app.ime.cursor_rect.x, session.app.ime.cursor_rect.y) == (40.0, 60.0)


@pytest.mark.parametrize("close", ["enter", "escape", "click", "leave", "reload"])
def test_a_closed_field_hands_the_input_method_back(session: _Session, close: str) -> None:
    _editing(session)

    if close == "click":
        session.mode.on_mouse_press(session.app, 50, 20)
    elif close == "leave":
        session.mode.leave(session.app)
    elif close == "reload":
        session.edits.after_reload([session.root])
    else:
        session.mode.on_key_press(session.app, close, 0)

    assert session.mode.editor is None and not session.app.ime.has_cursor_source


@pytest.fixture
def click_clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The seconds the double click reads, which only the test moves."""
    now = [100.0]
    monkeypatch.setattr(layout_edit_mode, "time", types.SimpleNamespace(monotonic=lambda: now[0]))
    return now


def test_a_second_click_on_the_selection_opens_the_field(session: _Session, click_clock: list[float]) -> None:
    _select(session, 50, 20)
    assert session.mode.editor is None

    click_clock[0] += layout_edit_mode._DOUBLE_CLICK - 0.01
    _select(session, 50, 20)

    assert session.mode.editor is not None


def test_a_second_click_after_the_double_click_time_keeps_the_field_closed(
    session: _Session, click_clock: list[float]
) -> None:
    _select(session, 50, 20)

    click_clock[0] += layout_edit_mode._DOUBLE_CLICK + 0.01
    _select(session, 50, 20)

    assert session.mode.editor is None


def test_text_without_a_field_open_is_not_consumed(session: _Session) -> None:
    assert session.mode.on_text(session.app, "a") is False


def test_bound_text_is_refused_when_the_field_would_open(app_file: Path) -> None:
    s = _Session(app_file, "build_bound_text")
    try:
        _select(s, 50, 20)

        s.mode.on_key_press(s.app, "enter", 0)

        assert s.mode.editor is None and s.mode.notice == "the text is bound to title"
    finally:
        s.close()


def test_a_text_edit_undoes(session: _Session) -> None:
    _editing(session)
    session.mode.on_text(session.app, "!")
    session.mode.on_key_press(session.app, "enter", 0)

    session.mode.on_key_press(session.app, "z", MOD_CTRL)

    assert 'Text("AAA", width=100, height=40)' in session.text()
    assert session.mode.notice == "undoing text → AAA!"


def test_the_reload_check_reads_the_text_the_widget_shows(session: _Session) -> None:
    _editing(session)
    session.mode.on_text(session.app, "!")
    session.mode.on_key_press(session.app, "enter", 0)

    assert session.edits.after_reload([session.root]) == "text landed as 'AAA', expected 'AAA!'"

    session.mode.on_key_press(session.app, "z", MOD_CTRL)
    assert session.edits.after_reload([session.root]) is None, "the old tree shows the old text"


def test_a_reload_closes_the_field(session: _Session) -> None:
    _editing(session)

    session.edits.after_reload([session.root])

    assert session.mode.editor is None


# --- undo -----------------------------------------------------------------------


def test_ctrl_z_reverts_the_last_edit(session: _Session) -> None:
    session.hover(50, 20)
    session.drag_corner((100, 40), (160, 40))
    assert "width=160" in session.text()

    session.mode.on_key_press(session.app, "z", MOD_CTRL)

    assert 'Text("AAA", width=100, height=40)' in session.text()
    assert len(session.reloads) == 2
    assert session.mode.notice is not None and "undoing" in session.mode.notice


def test_ghosts_clear_once_the_reload_lands(session: _Session) -> None:
    session.hover(50, 20)
    session.drag_corner((100, 40), (160, 40))
    assert session.mode.ghosts

    session.edits.after_reload([session.root])

    assert session.mode.ghosts == []


def test_hover_and_selection_move_to_the_rebuilt_tree_when_the_reload_lands(session: _Session) -> None:
    """The old widgets outlive the reload for a while and still report their old
    rects; left as they were, the brackets would show the size from before."""
    session.hover(50, 20)
    session.drag_corner((100, 40), (160, 40))
    old_leaf = session.leaf()
    assert session.mode.candidate is old_leaf, "the resized widget stays the candidate"
    new_column = _load(session.path).build()
    with mount(new_column) as host:
        host.layout(300, 200)
        session.app.root = host.root

        session.edits.after_reload([host.root])

        assert session.mode.candidate is new_column.children[0]
        assert session.mode.hovered is not old_leaf
        assert session.mode.hovered in (new_column, new_column.children[0])


def test_a_reload_outcome_shows_as_the_notice(session: _Session) -> None:
    session.hover(50, 20)
    session.drag_corner((100, 40), (160, 40))

    session.edits.after_reload([session.root])

    assert session.mode.notice == "width landed at 100, expected 160"


def _held_corner(session: _Session) -> str:
    """Grab the leaf's corner and pull it, the button kept down; return the text before."""
    before = session.text()
    session.hover(50, 20)
    session.mode.on_mouse_press(session.app, 100, 40)
    session.mode.on_mouse_motion(session.app, 160, 40)
    assert session.mode.dragging and session.mode.ghosts
    return before


def test_a_reload_ends_the_drag_in_flight(session: _Session) -> None:
    before = _held_corner(session)

    session.edits.after_reload([session.root])

    assert not session.mode.dragging
    assert session.mode.ghosts == []
    session.mode.on_mouse_motion(session.app, 180, 40)
    assert not session.mode.dragging and session.mode.ghosts == [], "the pointer moves nothing"
    session.mode.on_mouse_release(session.app, 180, 40)
    assert session.text() == before
    assert session.reloads == []


def test_a_failed_reload_ends_the_drag_in_flight(session: _Session) -> None:
    before = _held_corner(session)

    session.edits.reload_failed("Traceback...\nSyntaxError: invalid syntax")

    assert not session.mode.dragging
    session.mode.on_mouse_release(session.app, 180, 40)
    assert session.text() == before
    assert session.reloads == []


def test_a_failed_reload_keeps_the_field_open(session: _Session) -> None:
    """Nothing replaced the tree the field edits, so what was typed stays."""
    _editing(session)
    session.mode.on_text(session.app, "!")

    session.edits.reload_failed("Traceback...\nSyntaxError: invalid syntax")

    editor = session.mode.editor
    assert editor is not None and editor.field.text == "AAA!"


def test_a_reload_failing_after_the_new_root_went_in_moves_to_the_new_tree(session: _Session) -> None:
    _editing(session)
    new_column = _load(session.path).build()
    with mount(new_column) as host:
        host.layout(300, 200)
        session.app.root = host.root

        session.edits.reload_failed("Traceback...\nRuntimeError: restore failed")

        assert session.mode.editor is None
        assert session.mode.selected is new_column.children[0]


def test_a_hover_that_cannot_be_re_resolved_leaves_none_and_still_repaints(
    session: _Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    session.hover(50, 20)
    assert session.mode.hovered is not None
    painted = session.app.invalidated

    def failing(app: Any, x: float, y: float) -> None:
        raise RuntimeError("half-built tree")

    monkeypatch.setattr(layout_edit_mode, "_target", failing)
    session.edits.after_reload([session.root])

    assert session.mode.hovered is None
    assert session.app.invalidated > painted


def test_a_press_yet_to_travel_starts_no_drag_after_a_reload(app_file: Path) -> None:
    s = _Session(app_file, "build_list")
    try:
        before = s.text()
        s.hover(50, 20)
        s.mode.on_mouse_press(s.app, 50, 20)

        s.edits.after_reload([s.root])
        s.mode.on_mouse_motion(s.app, 50, 110)

        assert not s.mode.dragging
        s.mode.on_mouse_release(s.app, 50, 110)
        assert s.text() == before
        assert s.reloads == []
    finally:
        s.close()


# --- grids --------------------------------------------------------------------


def _cells(ghosts: list[Any]) -> list[Any]:
    return [g for g in ghosts if g.shape == "cell"]


def test_a_body_drag_to_another_cell_rewrites_row_and_column(app_file: Path) -> None:
    s = _list(app_file, "build_grid")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 20)

        assert [g.shape for g in s.mode.ghosts] == ["wash", "cell"], "the grid washed, the cell marked"
        cell = _cells(s.mode.ghosts)[0]
        assert cell.rect == (100.0, 0.0, 100.0, 40.0) and cell.caption == "row 0, column 1"

        s.mode.on_mouse_release(s.app, 150, 20)

        assert 'GridItem(t("AAA"), row=0, column=1)' in s.text()
        assert s.edits.pending is not None and s.edits.pending.expected == {"row": 0, "column": 1}

        s.mode.on_key_press(s.app, "z", MOD_CTRL)
        assert s.text() == before
        assert s.mode.notice == "undoing TextBase → row 0, column 1"
    finally:
        s.close()


def test_releasing_in_the_items_own_cell_writes_nothing(app_file: Path) -> None:
    s = _list(app_file, "build_grid")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 60, 25)
        assert s.mode.ghosts == [], "in its own cell the reading is alignment, and AAA fills the cell"
        assert s.mode.notice == "TextBase AAA fills its cell; nothing to align"

        s.mode.on_mouse_release(s.app, 60, 25)

        assert s.text() == before
    finally:
        s.close()


def test_a_spanning_item_keeps_its_span_and_the_caption_names_who_is_under_it(app_file: Path) -> None:
    s = _Session(app_file, "build_grid")
    try:
        s.hover(50, 60)
        s.mode.on_mouse_press(s.app, 50, 60)
        s.mode.on_mouse_motion(s.app, 50, 20)

        cell = _cells(s.mode.ghosts)[0]
        assert cell.rect == (0.0, 0.0, 200.0, 40.0), "two columns wide, as the item is"
        assert cell.caption == "row 0, column 0  |  over TextBase AAA"

        s.mode.on_mouse_release(s.app, 50, 20)

        assert 'GridItem(t("BBB"), row=0, column=[0, 1])' in s.text()
    finally:
        s.close()


def test_an_item_placed_by_area_moves_to_the_area_under_the_pointer(app_file: Path) -> None:
    s = _list(app_file, "build_areas")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 20)
        assert _cells(s.mode.ghosts)[0].caption == "area b"

        s.mode.on_mouse_release(s.app, 150, 20)

        assert 'GridItem.named_area(t("AAA"), "b")' in s.text()
    finally:
        s.close()


def test_a_placement_bound_to_a_name_is_a_badge_inside_and_outside_the_grid(app_file: Path) -> None:
    s = _list(app_file, "build_bound_cell")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 50, 60)
        assert s.mode.ghosts == [] and s.mode.notice == "row is bound to r"

        s.mode.on_mouse_release(s.app, 50, 60)
        assert s.text() == before
    finally:
        s.close()


def test_an_item_leaves_its_grid_as_its_child_and_the_badge_notes_what_stayed(app_file: Path) -> None:
    s = _list(app_file, "build_grid_and_column")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 30)
        assert [g.shape for g in s.mode.ghosts] == ["wash", "line"], "the column washed and lined"

        s.mode.on_mouse_release(s.app, 150, 30)

        text = s.text()
        assert "Grid(children=[], rows=[40]" in text
        assert 'Column(children=[t("CCC"), t("AAA")], gap=0)' in text
        assert s.mode.notice == "the GridItem's padding did not move with it"
        assert s.edits.pending is not None and s.edits.pending.before == {"count": 1, "row": 0, "column": 0}
    finally:
        s.close()


def test_a_widget_entering_a_grid_is_wrapped_in_a_grid_item_at_the_cell(app_file: Path) -> None:
    s = _list(app_file, "build_column_and_grid")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 250, 20)

        assert [g.shape for g in s.mode.ghosts] == ["wash", "cell"]
        assert _cells(s.mode.ghosts)[0].caption == "into Grid, row 0, column 1"

        s.mode.on_mouse_release(s.app, 250, 20)

        text = s.text()
        assert 'Column(children=[], gap=0)' in text
        assert 'GridItem(t("BBB"), row=0, column=0), GridItem(t("AAA"), row=0, column=1)]' in text
        assert s.edits.pending is not None and s.edits.pending.expected == {"row": 0, "column": 1}
    finally:
        s.close()


def test_a_grid_padding_takes_nothing(app_file: Path) -> None:
    """Over the grid but on no track, the drag has no cell: a wash, no cell, and a silent release."""
    s = _list(app_file, "build_padded_grid")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 110, 70)
        assert [g.shape for g in s.mode.ghosts] == ["wash"]

        s.mode.on_mouse_release(s.app, 110, 70)
        assert s.text() == before and s.mode.notice is None
    finally:
        s.close()


def test_an_item_crossing_to_another_grid_is_unwrapped_and_rewrapped_in_that_grids_spelling(app_file: Path) -> None:
    s = _list(app_file, "build_two_grids")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 20)
        s.mode.on_mouse_release(s.app, 150, 20)

        text = s.text()
        assert 'Grid(children=[], rows=[40], columns=[100]), grid_mod.Grid(children=[grid_mod.GridItem(t("AAA"), row=0, column=0)]' in text  # noqa: E501
    finally:
        s.close()


def test_a_grid_whose_module_does_not_bind_grid_item_cannot_take_a_widget(app_file: Path) -> None:
    s = _list(app_file, "build_into_bare_grid")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 20)
        assert s.mode.ghosts == [] and s.mode.notice == "GridItem is not imported in layout_side.py"

        s.mode.on_mouse_release(s.app, 150, 20)
        assert s.text() == before
    finally:
        s.close()


def test_the_reload_check_finds_the_child_at_its_cell(app_file: Path) -> None:
    s = _list(app_file, "build_grid")
    try:
        s.drag_body((50, 20), (150, 20))
        rebuilt = _load(s.path).build_grid()
        with mount(rebuilt) as host:
            host.layout(300, 200)
            assert s.edits.after_reload([host.root]) is None
    finally:
        s.close()


# --- alignment ----------------------------------------------------------------


def _rects(ghosts: list[Any]) -> list[Any]:
    return [g for g in ghosts if g.shape == "rect"]


def test_a_stack_child_aligns_every_child_of_the_stack(app_file: Path) -> None:
    s = _list(app_file, "build_stack_align")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 100)

        assert [g.shape for g in s.mode.ghosts] == ["wash", "rect", "rect"], "the stack and both children"
        rects = _rects(s.mode.ghosts)
        assert rects[0].rect == (100.0, 80.0, 100.0, 40.0) and rects[0].caption == "center  |  all 2 children"
        assert rects[1].rect == (125.0, 90.0, 50.0, 20.0) and rects[1].caption == ""

        s.mode.on_mouse_release(s.app, 150, 100)

        assert 'Stack(children=[t("AAA"), small("BBB")], width=300, height=200, alignment="center")' in s.text()
    finally:
        s.close()


def test_inside_a_stack_the_alignment_wins_over_an_empty_sibling_box(app_file: Path) -> None:
    """A stack's background is an empty Container under everything; a drag over it still aligns."""
    s = _Session(app_file, "build_stack_over_box")
    try:
        s.hover(25, 10)
        s.mode.on_mouse_press(s.app, 25, 10)
        s.mode.on_mouse_motion(s.app, 150, 100)

        assert s.mode.notice is None
        rects = _rects(s.mode.ghosts)
        assert len(rects) == 1 and rects[0].caption == "center", "the Stack's alignment, not a drop into the box"

        s.mode.on_mouse_release(s.app, 150, 100)

        assert 'Stack(children=[Container(width=300, height=200), small("BBB")], width=300, height=200, alignment="center")' in s.text()  # noqa: E501
    finally:
        s.close()


def test_a_widget_dropped_on_a_stack_goes_on_top_not_into_its_background_box(app_file: Path) -> None:
    """The stack's top layer is a small Text over an empty box; the drop lands on the stack, not in the box."""
    s = _Session(app_file, "build_column_and_stack")
    try:
        s.hover(50, 20)
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 30)

        assert s.mode.notice is None
        assert [g.shape for g in s.mode.ghosts] == ["wash", "rect"], "the stack washed, the child placed in it"
        placed = _rects(s.mode.ghosts)[0]
        assert placed.rect == (100.0, 0.0, 100.0, 40.0) and placed.caption == "into Stack, on top"

        s.mode.on_mouse_release(s.app, 150, 30)

        text = s.text()
        assert 'Stack(children=[Container(width=100, height=40), small("AAA"), t("CCC")], width=100, height=40)' in text
        assert "Column(children=[], gap=0)" in text
    finally:
        s.close()


def test_a_stacks_top_layer_takes_the_drop_when_it_can_even_past_its_own_rect(app_file: Path) -> None:
    """The top layer is a small Row; the pointer over the background box beside it still reads as the Row."""
    s = _Session(app_file, "build_column_and_stack_topped_by_row")
    try:
        s.hover(50, 20)
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 30)

        assert s.mode.notice is None
        lines = _lines(s.mode.ghosts)
        assert len(lines) == 1 and lines[0].caption == "into Row, to the end  |  layer 1"

        s.mode.on_mouse_release(s.app, 150, 30)

        assert 'Row(children=[small("AAA"), t("CCC")], gap=0)' in s.text()
    finally:
        s.close()


def test_inside_a_stack_a_drag_reads_its_own_layer_under_the_ones_above(app_file: Path) -> None:
    """BBB is grabbed below a box covering AAA; dragged up under the box, it still reorders in its Column."""
    s = _Session(app_file, "build_covered_layer")
    try:
        s.hover(50, 60)
        s.mode.on_mouse_press(s.app, 50, 60)
        s.mode.on_mouse_motion(s.app, 50, 15)

        assert s.mode.notice is None
        lines = _lines(s.mode.ghosts)
        assert len(lines) == 1 and lines[0].caption == "before TextBase AAA"

        s.mode.on_mouse_release(s.app, 50, 15)

        assert 'Column(children=[t("BBB"), t("AAA")], gap=0)' in s.text()
    finally:
        s.close()


def test_over_a_stack_the_layers_are_listed_and_a_key_picks_the_one_under_the_cover(app_file: Path) -> None:
    """A full box on top takes nothing, so the default is on top; ``S`` reaches the Column under it."""
    s = _Session(app_file, "build_column_and_covered_stack")
    try:
        s.hover(50, 20)
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 30)

        layers = s.mode.layers
        assert layers is not None and layers.names == ["Column", "Container"] and layers.own is None
        assert layers.landing == 2, "nothing in the top layer takes a child, so a new layer on top"
        assert _rects(s.mode.ghosts)[0].caption == "into Stack, on top"

        s.mode.on_key_press(s.app, "s", 0)
        assert s.mode.layers is not None and s.mode.layers.landing == 1
        assert _rects(s.mode.ghosts)[0].caption == "into Stack, below Container", "a leaf layer gives its place"

        s.mode.on_key_press(s.app, "s", 0)
        assert s.mode.layers is not None and s.mode.layers.landing == 0
        lines = _lines(s.mode.ghosts)
        assert len(lines) == 1 and lines[0].caption == "into Column, to the end  |  layer 0"

        s.mode.on_mouse_release(s.app, 150, 30)

        assert 'Column(children=[t("AAA"), t("CCC")], gap=0)' in s.text()
    finally:
        s.close()


def test_a_digit_picks_a_layer_and_the_choice_resets_when_the_pointer_leaves_the_stack(app_file: Path) -> None:
    s = _Session(app_file, "build_column_and_covered_stack")
    try:
        s.hover(50, 20)
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 30)
        s.mode.on_key_press(s.app, "_0", 0)
        assert s.mode.layers is not None and s.mode.layers.landing == 0, "pyglet names the digit key _0"

        s.mode.on_mouse_motion(s.app, 50, 30)
        assert s.mode.layers is None, "outside the stack there is no list"
        s.mode.on_mouse_motion(s.app, 150, 30)
        assert s.mode.layers is not None and s.mode.layers.landing == 2, "back to the default"

        s.mode.on_key_press(s.app, "escape", 0)
    finally:
        s.close()


def test_a_stack_child_chooses_another_layer_to_take_its_place(app_file: Path) -> None:
    """BBB is the top layer; choosing AAA moves BBB to its index, the z-order edit a stack has no gesture for."""
    s = _Session(app_file, "build_three_layers")
    try:
        s.hover(25, 10)
        s.mode.on_mouse_press(s.app, 25, 10)
        s.mode.on_mouse_motion(s.app, 150, 100)

        layers = s.mode.layers
        assert layers is not None and layers.names == ["TextBase AAA", "TextBase CCC", "TextBase BBB"]
        assert layers.landing == 2 and layers.own == 2
        captions = [g.caption for g in _rects(s.mode.ghosts)]
        assert "center  |  all 3 children" in captions, "the own layer is the stack's alignment"

        s.mode.on_key_press(s.app, "w", 0)
        assert s.mode.layers is not None and s.mode.layers.landing == 3
        assert _rects(s.mode.ghosts) == [], "on top is where the top layer already is"

        s.mode.on_key_press(s.app, "s", 0)
        s.mode.on_key_press(s.app, "s", 0)
        assert s.mode.layers is not None and s.mode.layers.landing == 1
        assert _rects(s.mode.ghosts)[0].caption == "below TextBase CCC"

        s.mode.on_key_press(s.app, "s", 0)
        assert _rects(s.mode.ghosts)[0].caption == "below TextBase AAA"

        s.mode.on_mouse_release(s.app, 150, 100)

        assert 'Stack(children=[small("BBB"), t("AAA"), t("CCC")], width=300, height=200)' in s.text()
    finally:
        s.close()


def test_choosing_the_own_layer_again_is_the_in_place_reading(app_file: Path) -> None:
    s = _Session(app_file, "build_three_layers")
    try:
        s.hover(25, 10)
        s.mode.on_mouse_press(s.app, 25, 10)
        s.mode.on_mouse_motion(s.app, 150, 100)
        s.mode.on_key_press(s.app, "s", 0)
        s.mode.on_key_press(s.app, "_2", 0)

        assert s.mode.layers is not None and s.mode.layers.landing == 2
        assert "center  |  all 3 children" in [g.caption for g in _rects(s.mode.ghosts)]

        s.mode.on_mouse_release(s.app, 150, 100)

        assert 'Stack(children=[t("AAA"), t("CCC"), small("BBB")], width=300, height=200, alignment="center")' in s.text()  # noqa: E501
    finally:
        s.close()


def test_the_list_is_the_innermost_stacks_and_its_keys_stay_there(app_file: Path) -> None:
    """The inner stack is the outer one's top layer; over it, the list and the keys are the inner one's."""
    s = _Session(app_file, "build_nested_stacks")
    try:
        s.hover(50, 20)
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 20)

        layers = s.mode.layers
        assert layers is not None and layers.names == ["Column", "TextBase CCC"] and layers.own is None
        assert layers.landing == 2

        s.mode.on_key_press(s.app, "_0", 0)
        lines = _lines(s.mode.ghosts)
        assert len(lines) == 1 and lines[0].caption == "into Column, before TextBase BBB  |  layer 0"

        s.mode.on_mouse_release(s.app, 150, 20)

        assert 'Column(children=[t("AAA"), t("BBB")], gap=0)' in s.text()
    finally:
        s.close()


def test_a_containers_only_child_leaves_as_its_child_argument(app_file: Path) -> None:
    """The argument goes with its separator; the box keeps its other arguments and stays, empty."""
    s = _list(app_file, "build_container_and_column")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 30)
        assert [g.shape for g in s.mode.ghosts] == ["wash", "line"], "over the Column, a move"

        s.mode.on_mouse_release(s.app, 150, 30)

        text = s.text()
        assert 'Container(width=100, height=40), Column(children=[t("CCC"), t("AAA")], gap=0)' in text
        assert s.edits.pending is not None and s.edits.pending.before == {"count": 1, "slot": 0}

        s.mode.on_key_press(s.app, "z", MOD_CTRL)
        assert s.text() == before
    finally:
        s.close()


def test_an_empty_container_takes_a_widget_as_its_child_argument(app_file: Path) -> None:
    """The box is washed and a dashed rect shows where its alignment will put the child."""
    s = _list(app_file, "build_column_and_empty_container")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 200, 40)

        assert [g.shape for g in s.mode.ghosts] == ["wash", "rect"]
        assert _rects(s.mode.ghosts)[0].rect == (150.0, 20.0, 100.0, 40.0), "centred in the 200 × 80 box"
        assert _rects(s.mode.ghosts)[0].caption == "into Container"

        s.mode.on_mouse_release(s.app, 200, 40)

        text = s.text()
        assert 'Column(children=[], gap=0), Container(width=200, height=80, alignment="center", child=t("AAA"))' in text
        assert s.edits.pending is not None and s.edits.pending.expected == {"slot": 0}

        s.mode.on_key_press(s.app, "z", MOD_CTRL)
        assert s.text() == before
    finally:
        s.close()


def test_a_box_that_already_has_a_child_is_passed_over(app_file: Path) -> None:
    """Dropping on a full Container lands in the list around it, not in the box."""
    s = _Session(app_file, "build_container_and_column")
    try:
        s.hover(150, 20)
        s.mode.on_mouse_press(s.app, 150, 20)
        s.mode.on_mouse_motion(s.app, 40, 20)

        assert s.mode.notice is None
        line = next(g for g in s.mode.ghosts if g.shape == "line")
        assert line.caption == "into Row, before Container", "the Row around the box, not the box"
        s.mode.on_key_press(s.app, "escape", 0)
    finally:
        s.close()


def test_a_containers_sole_child_aligns_within_it(app_file: Path) -> None:
    s = _list(app_file, "build_container")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 250, 20)
        assert [g.shape for g in s.mode.ghosts] == ["wash", "rect"]
        assert _rects(s.mode.ghosts)[0].rect == (200.0, 0.0, 100.0, 40.0)
        assert _rects(s.mode.ghosts)[0].caption == "top-right"

        s.mode.on_mouse_release(s.app, 250, 20)

        assert 'Container(child=t("AAA"), width=300, height=200, alignment="top-right")' in s.text()
        assert s.edits.pending is not None and s.edits.pending.expected == {"x": 200, "y": 0, "index": 0}
    finally:
        s.close()


def test_a_child_with_its_own_cross_aligned_has_that_value_rewritten(app_file: Path) -> None:
    s = _Session(app_file, "build_cross_aligned")
    try:
        s.hover(150, 20)
        s.mode.on_mouse_press(s.app, 150, 20)
        s.mode.on_mouse_motion(s.app, 250, 25)

        assert [g.shape for g in s.mode.ghosts] == ["wash", "rect"], "only the wrapped child moves"
        assert _rects(s.mode.ghosts)[0].rect == (200.0, 0.0, 100.0, 40.0)
        assert _rects(s.mode.ghosts)[0].caption == "end"

        s.mode.on_mouse_release(s.app, 250, 25)

        assert 'CrossAligned(t("AAA"), "end"), t("BBB")], gap=0)' in s.text()
        assert s.edits.pending is not None and s.edits.pending.expected["index"] == -1
    finally:
        s.close()


def test_a_sibling_with_its_own_cross_aligned_stays_where_it_is(app_file: Path) -> None:
    s = _list(app_file, "build_beside_cross_aligned")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 250, 25)

        rects = _rects(s.mode.ghosts)
        assert len(rects) == 1 and rects[0].rect[1] == 0.0, "AAA moves; BBB keeps its own center"
        assert rects[0].caption == "end", "one child moving gets no count"

        s.mode.on_mouse_release(s.app, 250, 25)

        assert 'CrossAligned(t("BBB"), "center")], gap=0, cross_alignment="end")' in s.text()
    finally:
        s.close()


def test_an_alignment_bound_to_a_name_is_a_badge_while_the_reading_is_live(app_file: Path) -> None:
    s = _list(app_file, "build_bound_alignment")
    before = s.text()
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 200, 30)
        assert s.mode.ghosts == [] and s.mode.notice == "cross_alignment is bound to ca"

        s.mode.on_mouse_release(s.app, 200, 30)
        assert s.text() == before
    finally:
        s.close()


def test_a_grid_items_child_aligns_within_its_cell(app_file: Path) -> None:
    s = _list(app_file, "build_grid_align")
    try:
        s.mode.on_mouse_press(s.app, 50, 20)
        s.mode.on_mouse_motion(s.app, 150, 60)

        assert [g.shape for g in s.mode.ghosts] == ["wash", "rect"]
        assert _rects(s.mode.ghosts)[0].rect == (100.0, 40.0, 100.0, 40.0)
        assert _rects(s.mode.ghosts)[0].caption == "bottom-right"

        s.mode.on_mouse_release(s.app, 150, 60)

        assert 'GridItem(t("AAA"), row=0, column=0, alignment="bottom-right")' in s.text()
    finally:
        s.close()


def test_a_flow_child_that_keeps_its_slot_aligns_the_row(app_file: Path) -> None:
    """BBB is shorter than its row; pulled down without leaving its slot, it snaps within the
    row and the Flow's cross_alignment is written. AAA fills the row and stays."""
    s = _Session(app_file, "build_flow_align")
    try:
        s.hover(125, 10)
        s.mode.on_mouse_press(s.app, 125, 10)
        s.mode.on_mouse_motion(s.app, 125, 40)

        rects = _rects(s.mode.ghosts)
        assert len(rects) == 1 and rects[0].rect == (100.0, 20.0, 50.0, 20.0), "only BBB moves"
        assert rects[0].caption == "end"

        s.mode.on_mouse_release(s.app, 125, 40)

        assert 'main_gap=0, cross_gap=0, width=300, cross_alignment="end")' in s.text()
    finally:
        s.close()


def test_a_uniform_flow_child_aligns_within_its_cell(app_file: Path) -> None:
    s = _Session(app_file, "build_uniform_align")
    try:
        s.hover(175, 10)
        s.mode.on_mouse_press(s.app, 175, 10)
        s.mode.on_mouse_motion(s.app, 290, 30)

        rects = _rects(s.mode.ghosts)
        assert [g.rect for g in rects] == [(50.0, 0.0, 100.0, 40.0), (250.0, 20.0, 50.0, 20.0)], "each in its cell"
        assert [g.caption for g in rects] == ["", "end  |  all 2 children"]

        s.mode.on_mouse_release(s.app, 290, 30)

        assert 'item_alignment="end"' in s.text()
    finally:
        s.close()


def test_a_uniform_flow_takes_the_nine_point_name_a_drag_writes(app_file: Path) -> None:
    s = _Session(app_file, "build_uniform_align")
    try:
        s.hover(175, 10)
        s.mode.on_mouse_press(s.app, 175, 10)
        s.mode.on_mouse_motion(s.app, 175, 20)
        s.mode.on_mouse_release(s.app, 175, 20)

        assert 'item_alignment="center-left"' in s.text()
        rebuilt = _load(s.path).build_uniform_align()
        assert rebuilt.item_alignment == ("start", "center")
        with mount(rebuilt) as host:
            host.layout(300, 200)
            assert s.edits.after_reload([host.root]) is None
    finally:
        s.close()


def test_the_reload_check_finds_the_child_where_the_alignment_put_it(app_file: Path) -> None:
    s = _list(app_file, "build_list")
    try:
        s.drag_body((50, 20), (200, 30))
        rebuilt = _load(s.path).build_list()
        with mount(rebuilt) as host:
            host.layout(300, 200)
            assert s.edits.after_reload([host.root]) is None
    finally:
        s.close()


# --- the spacing handles ---------------------------------------------------------


@pytest.fixture
def spaced(app_file: Path) -> Iterator[_Session]:
    """``build_spaced``: a column of two tiles with ``padding=8, gap=8``, filling 300 by 200, its column selected."""
    s = _Session(app_file, "build_spaced")
    try:
        _select(s, 50, 20)
        s.mode.on_key_press(s.app, "w", 0)
        assert s.mode.selected is s.column
        yield s
    finally:
        s.close()


def _selected_column(app_file: Path, factory: str) -> _Session:
    s = _Session(app_file, factory)
    _select(s, 50, 20)
    s.mode.on_key_press(s.app, "w", 0)
    assert s.mode.selected is s.column
    return s


def test_handles_show_on_the_hover_and_stay_on_the_selection(app_file: Path) -> None:
    s = _Session(app_file, "build_spaced")
    try:
        assert s.mode.handles == [], "nothing under the pointer yet"
        s.hover(50, 20)
        assert [h.keyword for h in s.mode.handles] == ["padding"] * 4, "a Text takes a padding, never a gap"
        _select(s, 50, 20)
        assert [h.keyword for h in s.mode.handles] == ["padding"] * 4

        s.mode.on_key_press(s.app, "w", 0)

        kinds = [(h.keyword, h.side, h.index, h.filled) for h in s.mode.handles]
        assert kinds == [
            ("padding", "left", 0, False),
            ("padding", "top", 0, False),
            ("padding", "right", 0, False),
            ("padding", "bottom", 0, False),
            ("gap", "height", 0, False),
        ], "all outlined until the pointer reaches one"
        assert s.mode.handles[0].rect == (-3.0, 88.0, 6.0, 24.0), "on the column's left edge, mid-height"
        assert s.mode.handles[2].rect == (297.0, 88.0, 6.0, 24.0), "on its right edge"
        assert s.mode.handles[4].rect == (138.0, 49.0, 24.0, 6.0), "centred in the gap between the tiles"
    finally:
        s.close()


def _filled(s: _Session) -> list[str]:
    """The sides whose handles are filled: the ones that move with the handle under the pointer."""
    return [h.side for h in s.mode.handles if h.keyword == "padding" and h.filled]


def test_hovering_a_handle_fills_every_handle_that_moves_with_it_and_a_click_turns_how_many(spaced: _Session) -> None:
    assert _filled(spaced) == []
    spaced.hover(300, 100)
    assert _filled(spaced) == ["left", "top", "right", "bottom"], "an int padding: every side moves"

    spaced.mode.on_mouse_press(spaced.app, 300, 100)
    spaced.mode.on_mouse_release(spaced.app, 300, 100)
    assert _filled(spaced) == ["left", "right"], "a pair: the horizontal sides move"
    hovered = spaced.mode.handle
    assert hovered is not None and hovered[0].side == "right", "the right handle is still under the pointer"

    spaced.mode.on_mouse_press(spaced.app, 300, 100)
    spaced.mode.on_mouse_release(spaced.app, 300, 100)
    assert _filled(spaced) == ["right"], "four: the side alone"

    spaced.mode.on_mouse_press(spaced.app, 300, 100)
    spaced.mode.on_mouse_release(spaced.app, 300, 100)
    assert _filled(spaced) == ["left", "top", "right", "bottom"], "and round again"
    assert spaced.mode.selected is spaced.column and spaced.reloads == []

    spaced.hover(150, 100)
    assert _filled(spaced) == [], "outlined again once the pointer leaves"


def test_any_handle_turns_the_shape_and_drags_its_fellows_along(spaced: _Session) -> None:
    spaced.hover(0, 100)
    hovered = spaced.mode.handle
    assert hovered is not None and hovered[0].side == "left"
    assert len(hovered[1]) == 4, "it moves with every side"

    spaced.mode.on_mouse_press(spaced.app, 0, 100)
    spaced.mode.on_mouse_release(spaced.app, 0, 100)
    assert _filled(spaced) == ["left", "right"]

    spaced.mode.on_mouse_press(spaced.app, 0, 100)
    spaced.mode.on_mouse_motion(spaced.app, -12, 100)
    assert _filled(spaced) == ["left", "right"], "filled through the drag"
    spaced.mode.on_mouse_release(spaced.app, -12, 100)

    assert "padding=(20, 8), gap=8" in spaced.text(), "the left side is the pair's horizontal value"


def test_every_gap_handle_fills_and_rides_along_since_a_gap_is_one_value(app_file: Path) -> None:
    s = _selected_column(app_file, "build_list")
    try:
        s.hover(150, 40)
        gaps = [h for h in s.mode.handles if h.keyword == "gap"]
        assert [(h.index, h.filled) for h in gaps] == [(0, True), (1, True)]
        hovered = s.mode.handle
        assert hovered is not None and hovered[1] == [(0.0, 40.0, 300.0, 0.0)], "the hovered gap alone is the region"

        s.mode.on_mouse_press(s.app, 150, 40)
        s.mode.on_mouse_motion(s.app, 150, 52)
        gaps = [h for h in s.mode.handles if h.keyword == "gap"]
        assert [(h.rect, h.filled) for h in gaps] == [
            ((138.0, 43.0, 24.0, 6.0), True),
            ((138.0, 95.0, 24.0, 6.0), True),
        ], "each gap handle sits in its gap at the new width, the later one moved on"
        assert [(g.rect, g.shape) for g in s.mode.ghosts] == [
            ((0.0, 40.0, 300.0, 12.0), "band"),
            ((0.0, 92.0, 300.0, 12.0), "band"),
            ((0.0, 52.0, 100.0, 40.0), "rect"),
            ((0.0, 104.0, 100.0, 40.0), "rect"),
        ]
        s.mode.on_mouse_release(s.app, 150, 52)

        assert "], gap=12)" in s.text()[s.text().index("def build_list") :].splitlines()[1]
    finally:
        s.close()


def test_a_hovered_widgets_handle_can_be_dragged_without_a_click(app_file: Path) -> None:
    s = _Session(app_file, "build_nested_spaced")
    try:
        s.hover(112, 28)
        assert s.mode.selected is None and s.mode.hovered is s.column.children[0]
        hovered = s.mode.handle
        assert hovered is not None and hovered[0].side == "right"

        s.drag_corner((112, 28), (124, 28))

        assert 'Column(children=[t("AAA")], padding=20, gap=0)' in s.text()
    finally:
        s.close()


def test_the_shape_starts_as_the_source_spells_the_padding(app_file: Path) -> None:
    s = _selected_column(app_file, "build_pair_padding")
    try:
        s.hover(300, 100)
        assert _filled(s) == ["left", "right"]
        s.hover(150, 200)
        assert _filled(s) == ["top", "bottom"]
    finally:
        s.close()


def test_hovering_a_handle_names_the_band_it_changes(spaced: _Session) -> None:
    spaced.hover(150, 52)
    hovered = spaced.mode.handle
    assert hovered is not None and hovered[0].keyword == "gap"
    assert hovered[1] == [(0.0, 48.0, 300.0, 8.0)], "the gap, across the column"

    spaced.hover(300, 100)
    hovered = spaced.mode.handle
    assert hovered is not None and hovered[0].side == "right"
    assert hovered[1] == [
        (0.0, 0.0, 8.0, 200.0),
        (0.0, 0.0, 300.0, 8.0),
        (292.0, 0.0, 8.0, 200.0),
        (0.0, 192.0, 300.0, 8.0),
    ], "one handle moves every side, so every band lights"

    spaced.hover(150, 100)
    assert spaced.mode.handle is None


def test_dragging_the_gap_handle_writes_the_gap_on_the_grid(spaced: _Session) -> None:
    spaced.hover(150, 52)

    spaced.mode.on_mouse_press(spaced.app, 150, 52)
    spaced.mode.on_mouse_motion(spaced.app, 150, 61)
    assert spaced.mode.dragging
    assert [(g.rect, g.caption, g.shape) for g in spaced.mode.ghosts] == [
        ((0.0, 48.0, 300.0, 16.0), "gap 16", "band"),
        ((8.0, 64.0, 100.0, 40.0), "", "rect"),
    ], "the gap at its new thickness, and the second tile where it lands"
    assert len(spaced.mode.handles) == 5, "the handles stay through the drag"
    held = spaced.mode.held
    assert held is not None and held.rect == (138.0, 53.0, 24.0, 6.0), "the held one rides on the band's far edge"
    assert spaced.mode.handles[4].rect == held.rect and spaced.mode.handles[4].filled, "filled while in hand"
    assert spaced.mode.handle is None
    spaced.mode.on_mouse_release(spaced.app, 150, 61)

    assert 'Column(children=[t("AAA"), t("BBB")], padding=8, gap=16)' in spaced.text()
    assert spaced.reloads == [str(spaced.path)]
    pending = spaced.edits.pending
    assert pending is not None and pending.kind == "spacing" and pending.expected == {"gap": 16}
    assert spaced.mode.selected is spaced.column, "the column stays selected for the next handle"


def test_pulling_a_padding_side_outward_grows_it_and_keeps_an_int_padding_as_one_int(spaced: _Session) -> None:
    """The column fills its window, so the band grows in from the edge, and the handle stays on it."""
    spaced.hover(300, 100)

    spaced.mode.on_mouse_press(spaced.app, 300, 100)
    spaced.mode.on_mouse_motion(spaced.app, 312, 100)
    ghosts = [(g.rect, g.caption, g.shape) for g in spaced.mode.ghosts]
    assert ghosts == [
        ((280.0, 0.0, 20.0, 200.0), "padding 20", "band"),
        ((0.0, 0.0, 20.0, 200.0), "", "band"),
        ((0.0, 0.0, 300.0, 20.0), "", "band"),
        ((0.0, 180.0, 300.0, 20.0), "", "band"),
    ], "the held side first, then every side that moves with it"
    held = spaced.mode.held
    assert held is not None and held.rect == (297.0, 88.0, 6.0, 24.0), "the edge does not move, so neither does it"
    spaced.mode.on_mouse_release(spaced.app, 312, 100)

    assert "padding=20, gap=8" in spaced.text()
    pending = spaced.edits.pending
    assert pending is not None and pending.expected == {"left": 20, "top": 20, "right": 20, "bottom": 20}


def test_on_an_axis_that_sizes_to_its_content_the_band_grows_out_and_the_handle_rides_on_it(app_file: Path) -> None:
    s = _Session(app_file, "build_nested_spaced")
    try:
        _select(s, 50, 20)
        s.mode.on_key_press(s.app, "w", 0)
        inner = s.column.children[0]
        assert s.mode.selected is inner
        assert s.mode.handles[2].rect == (113.0, 16.0, 6.0, 24.0), "on the inner column's right edge"
        s.hover(116, 28)

        s.mode.on_mouse_press(s.app, 116, 28)
        s.mode.on_mouse_motion(s.app, 128, 28)
        ghosts = [(g.rect, g.caption, g.shape) for g in s.mode.ghosts]
        assert ghosts == [
            ((108.0, 0.0, 20.0, 56.0), "padding 20", "band"),
            ((-12.0, 0.0, 20.0, 56.0), "", "band"),
            ((0.0, -12.0, 116.0, 20.0), "", "band"),
            ((0.0, 48.0, 116.0, 20.0), "", "band"),
        ], "out of the content's edge on every side"
        held = s.mode.held
        assert held is not None and held.rect == (125.0, 16.0, 6.0, 24.0), "the handle rides out with the band"
        riding = [h.rect for h in s.mode.handles if h.keyword == "padding"]
        assert riding == [
            (-15.0, 16.0, 6.0, 24.0),
            (46.0, -15.0, 24.0, 6.0),
            (125.0, 16.0, 6.0, 24.0),
            (46.0, 65.0, 24.0, 6.0),
        ], "the outlined handles ride out on their bands too"
        s.mode.on_mouse_release(s.app, 128, 28)

        assert "Column(children=[t(\"AAA\")], padding=20, gap=0)" in s.text()
    finally:
        s.close()


def test_pushing_a_padding_side_inward_shrinks_it_to_nothing_at_the_content(spaced: _Session) -> None:
    spaced.hover(300, 100)

    spaced.drag_corner((300, 100), (280, 100))

    assert "padding=0, gap=8" in spaced.text(), "the content's edge is the zero; past it stays zero"


def test_two_handles_write_the_pair(spaced: _Session) -> None:
    spaced.hover(300, 100)
    spaced.mode.on_mouse_press(spaced.app, 300, 100)
    spaced.mode.on_mouse_release(spaced.app, 300, 100)

    spaced.drag_corner((300, 100), (312, 100))

    assert "padding=(20, 8), gap=8" in spaced.text()


def test_four_handles_write_the_held_side_alone(app_file: Path) -> None:
    s = _selected_column(app_file, "build_pair_padding")
    try:
        s.hover(300, 100)
        s.mode.on_mouse_press(s.app, 300, 100)
        s.mode.on_mouse_release(s.app, 300, 100)
        assert _filled(s) == ["right"]

        s.drag_corner((300, 100), (312, 100))

        assert "padding=(8, 4, 20, 4), gap=8" in s.text()
    finally:
        s.close()


def test_one_handle_folds_a_four_tuple_into_one_int(app_file: Path) -> None:
    s = _selected_column(app_file, "build_pair_padding")
    try:
        s.hover(300, 100)
        s.mode.on_mouse_press(s.app, 300, 100)
        s.mode.on_mouse_release(s.app, 300, 100)
        s.mode.on_mouse_press(s.app, 300, 100)
        s.mode.on_mouse_release(s.app, 300, 100)
        assert _filled(s) == ["left", "top", "right", "bottom"]

        s.drag_corner((300, 100), (312, 100))

        assert "padding=20, gap=8" in s.text(), "every side at the held value; the pair's 4 is let go"
    finally:
        s.close()


def test_alt_lands_on_the_pixel_and_the_bottom_handle_grows_downward(spaced: _Session) -> None:
    spaced.hover(300, 100)
    spaced.mode.on_mouse_press(spaced.app, 300, 100)
    spaced.mode.on_mouse_release(spaced.app, 300, 100)
    spaced.hover(150, 200)

    spaced.mode.on_mouse_press(spaced.app, 150, 200, MOD_ALT)
    spaced.mode.on_mouse_motion(spaced.app, 150, 211, MOD_ALT)
    assert spaced.mode.ghosts[0].caption == "padding (8, 19)  |  no snap"
    spaced.mode.on_mouse_release(spaced.app, 150, 211, MOD_ALT)

    assert "padding=(8, 19), gap=8" in spaced.text()


def test_a_nudge_key_moves_the_side_a_pixel_off_the_grid(spaced: _Session) -> None:
    spaced.hover(300, 100)
    spaced.mode.on_mouse_press(spaced.app, 300, 100)
    spaced.mode.on_mouse_motion(spaced.app, 312, 100)

    spaced.mode.on_key_press(spaced.app, "d", 0)
    spaced.mode.on_key_press(spaced.app, "d", 0)
    spaced.mode.on_mouse_motion(spaced.app, 100, 100)
    assert spaced.mode.ghosts[0].caption == "padding 22  |  no snap", "the keys are the pointer now, off the grid"
    spaced.mode.on_mouse_release(spaced.app, 100, 100)

    assert "padding=22, gap=8" in spaced.text()


def test_a_pair_padding_keeps_its_pair(app_file: Path) -> None:
    s = _selected_column(app_file, "build_pair_padding")
    try:
        s.hover(300, 100)

        s.drag_corner((300, 100), (312, 100))

        assert "padding=(20, 4), gap=8" in s.text()
    finally:
        s.close()


def test_an_absent_spacing_is_inserted_and_a_zero_gap_still_has_a_handle(app_file: Path) -> None:
    s = _selected_column(app_file, "build_unspaced")
    try:
        gap = [h for h in s.mode.handles if h.keyword == "gap"]
        assert gap and gap[0].rect == (138.0, 37.0, 24.0, 6.0), "on the seam between the tiles"
        s.hover(150, 40)

        s.drag_corner((150, 40), (150, 52))

        assert 'Column(children=[t("AAA"), t("BBB")], gap=12)' in s.text()
    finally:
        s.close()


def test_a_bound_gap_is_a_badge_and_no_drag(app_file: Path) -> None:
    s = _selected_column(app_file, "build_bound_gap")
    try:
        before = s.text()
        s.hover(150, 52)

        s.mode.on_mouse_press(s.app, 150, 52)

        assert not s.mode.dragging
        assert s.mode.notice == "gap is bound to g"
        s.mode.on_mouse_release(s.app, 150, 52)
        assert s.text() == before and s.reloads == []
    finally:
        s.close()


def test_releasing_where_the_drag_started_writes_nothing(spaced: _Session) -> None:
    before = spaced.text()
    spaced.hover(150, 52)

    spaced.drag_corner((150, 52), (150, 53))

    assert spaced.text() == before and spaced.reloads == []


def test_a_click_on_a_gap_handle_changes_nothing_and_keeps_the_selection(spaced: _Session) -> None:
    before = spaced.text()
    spaced.hover(150, 52)

    spaced.mode.on_mouse_press(spaced.app, 150, 52)
    spaced.mode.on_mouse_release(spaced.app, 150, 52)

    assert spaced.text() == before and spaced.reloads == []
    assert spaced.mode.editor is None and spaced.mode.selected is spaced.column
    assert _filled(spaced) == [] and spaced.mode.handles[4].filled, "the gap handle alone fills; nothing to turn"
    spaced.hover(300, 100)
    assert _filled(spaced) == ["left", "top", "right", "bottom"], "the padding shape was left as it was"


def test_ctrl_z_reverts_a_spacing_edit(spaced: _Session) -> None:
    spaced.hover(150, 52)
    spaced.drag_corner((150, 52), (150, 61))
    assert "gap=16" in spaced.text()

    spaced.mode.on_key_press(spaced.app, "z", MOD_CTRL)

    assert "padding=8, gap=8)" in spaced.text()
    assert spaced.mode.notice == "undoing gap → 16"


def test_the_reload_check_reads_the_spacing_back(spaced: _Session) -> None:
    spaced.hover(150, 52)
    spaced.drag_corner((150, 52), (150, 61))
    rebuilt = _load(spaced.path).build_spaced()
    with mount(rebuilt) as host:
        host.layout(300, 200)
        assert spaced.edits.after_reload([host.root]) is None
