"""Tests for widget construction-site capture.

The boundaries that matter are the ones the feature is built on: capture must be
*off* until the dev runner turns it on (a production launch pays nothing), the
walk must leave the framework rather than stopping at the first frame above
``Widget.__init__``, and a widget with no user frame anywhere must say so instead
of inventing one.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

from nuiitivet.dev import source
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.modifiers.background import background
from nuiitivet.widgeting.widget import ComposableWidget
from nuiitivet.widgets.text import TextBase as Text


@pytest.fixture
def recording() -> Iterator[None]:
    """Capture installed for one test, always removed again.

    Leaking the wrap would silently attach sites to every widget built by the
    rest of the suite, so it is torn down even when the test fails.
    """
    source.install(Path(__file__).parent)
    try:
        yield
    finally:
        source.uninstall()


def test_nothing_is_recorded_until_the_dev_runner_installs_it() -> None:
    """The production guarantee: not a flag check on the construction path."""
    assert source.is_installed() is False

    node = Text("AAA")

    assert source.site_of(node) == ()
    assert source.payload(node) is None


def test_a_widget_records_the_line_that_built_it(recording: None) -> None:
    node = Text("AAA")
    expected = _line_above()

    (innermost, *_rest) = source.site_of(node)

    assert os.path.abspath(innermost.file) == os.path.abspath(__file__)
    assert innermost.line == expected
    assert innermost.function == "test_a_widget_records_the_line_that_built_it"


def test_a_widget_records_the_span_of_the_call_that_built_it(recording: None) -> None:
    """The column is what turns "this line" into "this call": a line can hold
    several constructions, and an editor of the file needs the one that ran."""
    nodes = [Text("AAA"), Text("BBB")]
    line = _line_above()

    first, second = (source.site_of(node)[0] for node in nodes)

    assert first.line == second.line == line
    assert first.column is not None and second.column is not None
    assert first.column < second.column
    assert first.end_line == line
    assert first.end_column is not None and first.column < first.end_column <= second.column


class _Square(Container):
    def __init__(self, size: int = 24) -> None:
        super().__init__(width=size, height=size)


def test_the_construction_frame_skips_the_widgets_own_init(recording: None) -> None:
    """Inside ``__init__`` the executing call is ``super().__init__``; the call a
    human recognises as building the widget is the one that named its type."""
    node = _Square(size=24)
    line = _line_above()

    frame = source.construction_frame(node)

    assert source.site_of(node)[0].function == "__init__"
    assert frame is not None
    assert frame.line == line
    assert frame.function == "test_the_construction_frame_skips_the_widgets_own_init"


def test_widgets_built_at_gathers_every_instance_of_one_site(recording: None) -> None:
    tiles = [Text(f"Item {index}") for index in range(3)]
    other = Text("other")
    root = Column(children=[*tiles, other])
    frame = source.construction_frame(tiles[0])
    assert frame is not None

    assert source.widgets_built_at(root, frame) == tiles
    # An edit to the call's arguments moves its end; the rebuilt widgets must
    # still be found by the same site.
    assert source.widgets_built_at(root, frame._replace(end_column=999)) == tiles


class _Labeled(Column):
    """Builds its own child, the way a button builds its label."""

    def __init__(self) -> None:
        super().__init__(children=[Text("inner")])


def test_the_children_a_widget_builds_for_itself_have_no_call_of_their_own(recording: None) -> None:
    """The user call built the widget; the child was built by the widget's
    constructor, and its frames say so."""
    labeled = _Labeled()
    child = labeled.children[0]
    frame = source.construction_frame(labeled)
    assert frame is not None

    assert source.site_of(child)[0].function == "__init__"
    assert source.construction_frame(child) is None
    assert source.widgets_built_at(labeled, frame) == [labeled]
    assert source.site_owner(child) is labeled
    assert source.site_owner(labeled) is labeled


def test_a_widget_with_a_call_of_its_own_owns_its_site(recording: None) -> None:
    leaf = Text("AAA")
    Column(children=[leaf])

    assert source.site_owner(leaf) is leaf


def test_without_any_site_a_widget_owns_itself() -> None:
    """Capture off: nothing up the tree has a call, so nothing is adopted."""
    leaf = Text("AAA")
    Column(children=[leaf])

    assert source.site_owner(leaf) is leaf


def test_a_child_built_during_layout_has_no_call_and_belongs_to_its_parent(recording: None) -> None:
    """A group button's label is built when it lays out, against whatever user
    frame triggered the layout. That frame built nothing, and the label is the
    button's to resize."""
    from nuiitivet.material.button_group import GroupButton
    from nuiitivet.testing import mount

    button = GroupButton("Day")
    with mount(Column(children=[button])) as host:
        host.layout(300, 200)
        host.settle()
        [label] = [n for n in _walk(button) if isinstance(n, Text)]

        assert source.site_of(label)[0].direct is False
        assert source.construction_frame(label) is None
        assert source.site_owner(label) is button
        assert source.construction_frame(button) is not None


def test_an_icon_a_rail_item_builds_is_not_its_own_to_resize(recording: None) -> None:
    """The icon is made in the item's constructor and placed in the rail's own
    tree, where the item is not an ancestor. It has no call of its own, so the
    nearest widget with one -- the rail -- is what a pointer on it means, and
    ``size`` is never written into the item's call."""
    from nuiitivet.material.navigation_rail import NavigationRail, RailItem
    from nuiitivet.testing import mount
    from nuiitivet.widgets.icon import IconBase

    rail = NavigationRail(children=[RailItem(icon="home", label="Home")])
    with mount(rail) as host:
        host.layout(300, 400)
        host.settle()
        icons = [n for n in _walk(rail) if isinstance(n, IconBase)]

        assert icons, "the item draws its icon as a widget"
        assert all(source.construction_frame(icon) is None for icon in icons)
        assert all(source.site_owner(icon) is rail for icon in icons)


def _walk(node: Any) -> Any:
    from nuiitivet._interaction.tree import iter_child_widgets

    yield node
    for child in iter_child_widgets(node):
        yield from _walk(child)


def test_a_multi_line_call_records_where_it_starts_and_ends(recording: None) -> None:
    node = Text(
        "AAA",
    )
    end = _line_above()

    frame = source.site_of(node)[0]

    assert frame.line == end - 2
    assert frame.end_line == end


def _line_above() -> int:
    """The line of the caller's previous statement, for asserting on a site."""
    import sys

    frame = sys._getframe(1)
    return frame.f_lineno - 1


def test_the_walk_leaves_the_framework_rather_than_stopping_above_init(
    recording: None,
) -> None:
    """A ``Column`` builds through several framework frames before reaching here.

    Stopping at the first frame above ``Widget.__init__`` would report
    ``layout/column.py``, which tells the reader nothing they can act on.
    """
    column = Column(children=[Text("AAA")])

    (innermost, *_rest) = source.site_of(column)

    assert os.path.abspath(innermost.file) == os.path.abspath(__file__)


def test_a_modifier_wrapper_resolves_to_the_users_modifier_call(
    recording: None,
) -> None:
    """``.modifier()`` builds a ``ModifierBox`` deep inside the framework.

    That wrapper is a real node a human can point at, so it must not report the
    modifier's own implementation file.
    """
    wrapped = Text("AAA").modifier(background("#FF0000"))

    site = source.site_of(wrapped)

    assert site, "the wrapper widget recorded no site at all"
    assert os.path.abspath(site[0].file) == os.path.abspath(__file__)


def test_the_chain_reaches_past_a_helper_to_its_caller(recording: None) -> None:
    """Why a stack and not a location.

    "Change every tile" wants the helper; "change this one" wants the call site.
    Geometry cannot choose, so both are reported and the caller decides.
    """
    node = _build_in_a_helper()

    site = source.site_of(node)

    assert len(site) >= 2
    assert site[0].function == "_build_in_a_helper"
    assert site[1].function == "test_the_chain_reaches_past_a_helper_to_its_caller"


def _build_in_a_helper() -> Any:
    return Text("AAA")


def test_the_chain_is_capped(recording: None) -> None:
    """A per-construction path must not carry an unbounded stack."""

    def one() -> Any:
        return Text("AAA")

    def two() -> Any:
        return one()

    def three() -> Any:
        return two()

    def four() -> Any:
        return three()

    assert len(source.site_of(four())) <= source._MAX_FRAMES


def test_a_dependency_frame_is_skipped_like_the_frameworks(recording: None) -> None:
    """After a hot reload the tree is rebuilt from pyglet's clock callback, so a
    dependency's frame sits between the user's frames on every site. It is not
    a line the human can edit, and it must not spend one of the few slots."""
    import sysconfig

    dependency = _function_compiled_as(os.path.join(sysconfig.get_paths()["purelib"], "dep", "clock.py"))

    node = dependency(_build_in_a_helper)

    functions = [frame.function for frame in source.site_of(node)]
    assert "call" not in functions
    assert functions[:2] == ["_build_in_a_helper", "test_a_dependency_frame_is_skipped_like_the_frameworks"]


def test_a_launcher_frame_outside_the_project_root_is_skipped(recording: None, tmp_path: Path) -> None:
    """A debugger's launcher runs the app from outside every install directory."""
    launcher = _function_compiled_as(str(tmp_path / "debugpy" / "server" / "cli.py"))

    node = launcher(_build_in_a_helper)

    functions = [frame.function for frame in source.site_of(node)]
    assert "call" not in functions
    assert functions[:2] == ["_build_in_a_helper", "test_a_launcher_frame_outside_the_project_root_is_skipped"]


def test_a_dependency_in_a_venv_inside_the_project_root_is_skipped(
    recording: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nuiitivet.dev import reloader

    venv = Path(__file__).parent / ".venv" / "lib" / "site-packages"
    monkeypatch.setattr(reloader, "site_directories", lambda: (venv.resolve(),))
    dependency = _function_compiled_as(str(venv / "dep" / "clock.py"))

    node = dependency(_build_in_a_helper)

    functions = [frame.function for frame in source.site_of(node)]
    assert "call" not in functions
    assert functions[:2] == ["_build_in_a_helper", "test_a_dependency_in_a_venv_inside_the_project_root_is_skipped"]


def test_a_frame_without_a_file_is_skipped(recording: None) -> None:
    """``exec`` of a string runs in ``<string>``; nothing there can be edited."""
    pseudo = _function_compiled_as("<string>")

    node = pseudo(_build_in_a_helper)

    functions = [frame.function for frame in source.site_of(node)]
    assert "call" not in functions
    assert functions[:2] == ["_build_in_a_helper", "test_a_frame_without_a_file_is_skipped"]


def _function_compiled_as(filename: str) -> Any:
    """A ``call(build)`` whose code object claims to live in ``filename``."""
    namespace: dict[str, Any] = {}
    exec(compile("def call(build):\n    return build()\n", filename, "exec"), namespace)
    return namespace["call"]


def test_widgets_from_one_line_share_one_interned_site(recording: None) -> None:
    """What keeps this a small table rather than a per-widget field.

    In the spike that shaped this design, 441 resolved widgets held 145
    distinct sites because one helper builds fourteen cards.
    """
    nodes = [Text(f"Item {index}") for index in range(20)]

    sites = {id(source.site_of(node)) for node in nodes}

    assert len(sites) == 1


def test_a_widget_with_no_user_frame_reports_nothing(recording: None) -> None:
    """Honest absence, not a guess.

    Reached when a widget is built with no user frame inside the depth cap. The
    first spike read 9 such nodes as "framework scaffolding"; they were the cap
    cutting the walk two frames short, which is why the cap now carries headroom
    and why this case is expected to be rare rather than routine.
    """
    node = Text("AAA")
    setattr(node, "_source_site", ())

    assert source.site_of(node) == ()
    assert source.payload(node) is None


def test_uninstall_restores_the_original_constructor() -> None:
    """A leaked wrap would attach sites to every widget in the rest of a suite."""
    from nuiitivet.widgeting.widget import Widget

    before = Widget.__init__
    source.install(Path(__file__).parent)
    assert Widget.__init__ is not before

    source.uninstall()

    assert Widget.__init__ is before
    assert source.is_installed() is False


def test_install_is_idempotent() -> None:
    """Two installs must not nest, or the walk starts one frame too deep."""
    from nuiitivet.widgeting.widget import Widget

    source.install(Path(__file__).parent)
    once = Widget.__init__
    try:
        source.install(Path(__file__).parent)

        assert Widget.__init__ is once
    finally:
        source.uninstall()


_RUNNER_APP = """
import json

from nuiitivet.dev import source
from nuiitivet.widgets.text import TextBase as Text


def main():
    node = Text("AAA")
    with open(RECORD, "w", encoding="utf-8") as handle:
        json.dump([frame.file for frame in source.site_of(node)], handle)
"""


def test_the_dev_runner_keeps_only_frames_under_the_apps_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The runner's caller -- this test, a debugger's launcher in real use -- is outside the app's directory."""
    from nuiitivet.dev.__main__ import _parse_args, _run
    from nuiitivet.dev.session import set_dev_session

    project = tmp_path / "project"
    project.mkdir()
    record = tmp_path / "site.json"
    app = project / "runner_site_app.py"
    app.write_text(f"RECORD = {str(record)!r}\n{_RUNNER_APP}", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", list(sys.argv))
    monkeypatch.setattr(sys, "path", list(sys.path))
    try:
        assert _run(_parse_args(["run", str(app)])) == 1  # the entry never calls App.run()
    finally:
        set_dev_session(None)
        source.uninstall()
        sys.modules.pop("runner_site_app", None)

    assert [Path(file).resolve() for file in json.loads(record.read_text(encoding="utf-8"))] == [app.resolve()]


def test_a_refused_editor_leaves_capture_off(tmp_path: Path) -> None:
    from nuiitivet.dev.__main__ import _parse_args, _run
    from nuiitivet.dev.session import current_dev_session, set_dev_session

    app = tmp_path / "refused_editor_app.py"
    app.write_text("def main():\n    pass\n", encoding="utf-8")
    try:
        assert _run(_parse_args(["run", str(app), "--editor", "not an editor"])) == 1

        assert source.is_installed() is False
        assert current_dev_session() is None
    finally:
        set_dev_session(None)
        source.uninstall()


# --- payload ----------------------------------------------------------------


def test_the_payload_flags_the_innermost_frame_as_the_jump_target(
    recording: None,
) -> None:
    """An editor can open one place; the rest are for a reader who can choose."""
    node = _build_in_a_helper()

    entries = source.payload(node)

    assert entries is not None
    assert entries[0]["target"] is True
    assert all("target" not in entry for entry in entries[1:])
    assert entries[0]["function"] == "_build_in_a_helper"


def test_payload_paths_are_relative_to_the_working_directory(
    recording: None,
) -> None:
    """How the guide and the agent both refer to files."""
    node = Text("AAA")

    entries = source.payload(node)

    assert entries is not None
    assert not os.path.isabs(entries[0]["file"])


# --- jump targets -----------------------------------------------------------


def _primary_button(label: str) -> Any:
    return Text(label)


def _toolbar() -> Any:
    return _primary_button("Save")


class _Card(ComposableWidget):
    """A custom widget: its title is built in ``build``, which the framework calls."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = title

    def build(self) -> Any:
        return Column(children=[Text(self.title)])


def _page() -> tuple[Any, int]:
    card = _Card("Settings")
    line = _line_above()
    return (Column(children=[card]), line)


def test_a_widget_built_in_a_factory_function_reaches_the_call_of_the_factory(recording: None) -> None:
    node = _primary_button("Save")
    called = _line_above()

    targets = source.jump_targets(node)

    assert [target.function for target in targets] == [
        "_primary_button",
        "test_a_widget_built_in_a_factory_function_reaches_the_call_of_the_factory",
    ]
    assert targets[1].line == called
    assert all(target.widget is node for target in targets)


def test_a_helper_that_calls_a_helper_lists_both_and_then_their_caller(recording: None) -> None:
    node = _toolbar()

    targets = source.jump_targets(node)

    assert [target.function for target in targets] == [
        "_primary_button",
        "_toolbar",
        "test_a_helper_that_calls_a_helper_lists_both_and_then_their_caller",
    ]


def test_a_widget_built_in_a_custom_widgets_build_reaches_the_call_that_built_the_custom_widget(
    recording: None,
) -> None:
    """The page's call is the site of an ancestor: ``build`` is run by the framework, later."""
    from nuiitivet.testing import mount

    root, called = _page()
    called_page = _line_above()
    with mount(root) as host:
        host.layout(300, 200)
        host.settle()
        [card] = [n for n in _walk(root) if isinstance(n, _Card)]
        [title] = [n for n in _walk(root) if isinstance(n, Text)]

        targets = source.jump_targets(title)

    # The card's own constructor is not a place. Nor is the line of this
    # test the mount ran from: the test is listed as the caller of ``_page``.
    assert [target.function for target in targets] == [
        "build",
        "_page",
        "test_a_widget_built_in_a_custom_widgets_build_reaches_the_call_that_built_the_custom_widget",
    ]
    assert targets[0].widget is title
    assert (targets[1].line, targets[1].widget) == (called, card)
    assert targets[2].line == called_page


def test_the_function_the_event_loop_runs_inside_is_not_a_place(recording: None) -> None:
    """An app's ``main`` is on the stack of every widget built after ``run()``, and built none of them."""
    from nuiitivet.testing import mount

    root, _called = _page()
    with mount(root) as host:
        host.layout(300, 200)
        host.settle()
        [title] = [n for n in _walk(root) if isinstance(n, Text)]

    functions = [frame.function for frame in source.site_of(title)]
    assert functions[0] == "build" and len(functions) > 1, "the site still records the far frame"
    assert [frame.chained for frame in source.site_of(title)][:2] == [True, False]


class _ListPage(ComposableWidget):
    """A page with a list: a list item builds its texts when it mounts, in the framework's code."""

    def build(self) -> Any:
        from nuiitivet.material.lists import ListGroup, ListItem

        return ListGroup([ListItem("Wi-Fi")])


def test_a_child_built_at_mount_does_not_list_the_function_the_mount_ran_from(recording: None) -> None:
    """The mount's caller is the only user frame on the text's stack, and built none of the tree."""
    from nuiitivet.material.lists import ListItem
    from nuiitivet.testing import mount

    page = _ListPage()
    called = _line_above()
    with mount(page) as host:
        host.layout(300, 200)
        host.settle()
        [item] = [n for n in _walk(page) if isinstance(n, ListItem)]
        [label] = [n for n in _walk(item) if isinstance(n, Text)]

        targets = source.jump_targets(label)

    this_test = "test_a_child_built_at_mount_does_not_list_the_function_the_mount_ran_from"
    assert [frame.function for frame in source.site_of(label)] == [this_test]
    # The item's call first, then the call that built the page: not the line the mount ran on.
    assert [(target.function, target.widget) for target in targets] == [("build", item), (this_test, page)]
    assert targets[1].line == called


def test_a_function_is_listed_once_at_the_innermost_line(recording: None) -> None:
    leaf = Text("AAA")
    built = _line_above()
    Column(
        children=[leaf],
    )

    targets = source.jump_targets(leaf)

    assert [(target.function, target.line) for target in targets] == [
        ("test_a_function_is_listed_once_at_the_innermost_line", built)
    ]


def test_two_functions_of_one_name_are_two_places(recording: None) -> None:
    inner = lambda: Text("AAA")  # noqa: E731
    outer = lambda: inner()  # noqa: E731

    node = outer()

    assert [target.function for target in source.jump_targets(node)] == [
        "<lambda>",
        "<lambda>",
        "test_two_functions_of_one_name_are_two_places",
    ]


def test_a_widget_without_a_site_takes_its_ancestors() -> None:
    """A label built during layout, with no user frame on the stack, still opens the call that built its owner."""
    leaf = Text("AAA")
    source.install(Path(__file__).parent)
    try:
        column = Column(children=[leaf])
    finally:
        source.uninstall()

    targets = source.jump_targets(leaf)

    assert [target.widget for target in targets] == [column]


def test_a_jump_target_is_absolute(recording: None) -> None:
    """An editor is launched from the dev process and must not depend on its cwd."""
    node = Text("AAA")

    [target] = source.jump_targets(node)

    assert os.path.isabs(target.file)
    assert target.line > 0


def test_no_jump_target_without_a_site() -> None:
    assert source.jump_targets(Container()) == []


def test_a_classmethod_factory_on_the_widgets_own_class_is_part_of_its_construction() -> None:
    """``Column.builder(...)`` builds the column through a classmethod; the user
    call naming the factory is the one that built it."""
    from nuiitivet.layout.column import Column
    from nuiitivet.widgets.text import TextBase as Text

    source.install(Path(__file__).parent)
    try:
        column = Column.builder(["a"], lambda item, index: Text(item))
        frame = source.construction_frame(column)
    finally:
        source.uninstall()

    assert frame is not None
    assert frame.function == "test_a_classmethod_factory_on_the_widgets_own_class_is_part_of_its_construction"


# --- edits since the capture ---------------------------------------------------


def _this_file() -> str:
    with open(__file__, encoding="utf-8") as handle:
        return handle.read()


def test_a_site_is_read_through_an_edit_that_shifts_its_line(recording: None) -> None:
    node = Text("AAA")
    line = _line_above()
    text = _this_file()

    source.record_edit(source.site_of(node)[0].file, text, "# one\n# two\n" + text)

    assert source.site_of(node)[0].line == line + 2


def test_an_edit_of_another_file_leaves_a_site_alone(recording: None) -> None:
    node = Text("AAA")
    line = _line_above()

    source.record_edit(str(Path(__file__).with_name("elsewhere.py")), "a = 1\n", "b = 0\na = 1\n")

    assert source.site_of(node)[0].line == line


def test_a_frame_on_a_line_the_edit_replaced_is_dropped(recording: None) -> None:
    node = Text("AAA")
    line = _line_above()
    lines = _this_file().splitlines(keepends=True)
    edited = "".join(lines[: line - 1] + ["    node = Text('BBB')\n"] + lines[line:])

    source.record_edit(source.site_of(node)[0].file, "".join(lines), edited)

    assert line not in [frame.line for frame in source.site_of(node)]


def test_a_form_feed_inside_a_line_is_no_line_end(recording: None) -> None:
    # page break
    node = Text("AAA")
    line = _line_above()
    text = _this_file()
    marker = "# page" + " break"
    old = text.replace(marker, "# page\x0cbreak", 1)

    source.record_edit(source.site_of(node)[0].file, old, "# one\n" + text)

    assert source.site_of(node)[0].line == line + 1


def test_unknown_old_text_loses_every_line_of_the_file(recording: None) -> None:
    node = Text("AAA")

    source.record_edit(source.site_of(node)[0].file, None, _this_file())

    assert source.site_of(node) == ()


def test_a_site_older_than_the_edits_kept_loses_its_frames_in_their_file(
    recording: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(source, "_MAX_EDITS", 2)
    node = Text("AAA")
    file = source.site_of(node)[0].file
    text = _this_file()

    for _ in range(3):
        source.record_edit(file, text, text)

    assert source.site_of(node) == ()
    assert len(source._edits) == 2


def test_uninstall_forgets_the_edits() -> None:
    source.install(Path(__file__).parent)
    try:
        source.record_edit(os.path.abspath(__file__), "a = 1\n", "b = 0\na = 1\n")
    finally:
        source.uninstall()

    assert source._edits == []
