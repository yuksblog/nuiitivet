"""Tests for the source jump -- the modeless chorded click that opens the code."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nuiitivet.dev import source
from nuiitivet.dev.comment_mode import CommentMode
from nuiitivet.dev.comments import Comments
from nuiitivet.dev.source_jump import SourceJump
from nuiitivet.input.codes import MOD_CTRL, MOD_META, MOD_SHIFT, TEXT_MOTION_DOWN, TEXT_MOTION_LEFT
from nuiitivet.layout.column import Column
from nuiitivet.testing import mount
from nuiitivet.widgets.text import TextBase as Text

_CHORD = MOD_CTRL | MOD_SHIFT


class _App:
    """Stand-in window: the jump reads ``root`` and ``modifier_keys`` and repaints."""

    def __init__(self, root: Any = None) -> None:
        self.root = root
        self.modifier_keys = 0
        self.invalidated = 0
        self.tree_repaints = 0

    def invalidate(self, immediate: bool = False, content: bool = True) -> None:
        self.invalidated += 1
        self.tree_repaints += int(content)


def _records_into(sink: list[tuple[str, int]]) -> Any:
    """A stand-in for ``open_at`` that records the jump instead of launching."""

    def _open(path: str, line: int) -> None:
        sink.append((path, line))
        return None

    return _open


def _chord_click(jump: SourceJump, app: _App, x: float, y: float, mods: int = _CHORD) -> tuple[bool, bool]:
    return (jump.on_mouse_press(app, x, y, mods), jump.on_mouse_release(app, x, y, mods))


# --- the chord --------------------------------------------------------------


def test_a_chorded_click_opens_the_source_outside_any_mode(monkeypatch: Any) -> None:
    opened: list[tuple[str, int]] = []
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", _records_into(opened))

    source.install(Path(__file__).parent)
    try:
        with mount(Column(children=[Text("AAA")])) as host:
            host.layout(300, 200)
            host.settle()
            jump = SourceJump()

            consumed = _chord_click(jump, _App(host.root), 2, 2)
    finally:
        source.uninstall()

    assert consumed == (True, True)
    assert len(opened) == 1
    assert opened[0][0].endswith("test_source_jump.py")


def test_the_meta_accelerator_also_jumps(monkeypatch: Any) -> None:
    """macOS spells the prefix Cmd+Shift."""
    opened: list[tuple[str, int]] = []
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", _records_into(opened))

    source.install(Path(__file__).parent)
    try:
        with mount(Column(children=[Text("AAA")])) as host:
            host.layout(300, 200)
            host.settle()

            _chord_click(SourceJump(), _App(host.root), 2, 2, MOD_META | MOD_SHIFT)
    finally:
        source.uninstall()

    assert len(opened) == 1


def test_a_plain_click_passes_through(monkeypatch: Any) -> None:
    opened: list[tuple[str, int]] = []
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", _records_into(opened))

    with mount(Column(children=[Text("AAA")])) as host:
        host.layout(300, 200)
        jump = SourceJump()

        assert _chord_click(jump, _App(host.root), 2, 2, 0) == (False, False)

    assert opened == []


def test_half_the_chord_is_not_the_chord(monkeypatch: Any) -> None:
    """``Ctrl+Click`` and ``Shift+Click`` are the app's; only the prefix jumps."""
    opened: list[tuple[str, int]] = []
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", _records_into(opened))

    with mount(Column(children=[Text("AAA")])) as host:
        host.layout(300, 200)
        app = _App(host.root)

        assert _chord_click(SourceJump(), app, 2, 2, MOD_CTRL) == (False, False)
        assert _chord_click(SourceJump(), app, 2, 2, MOD_SHIFT) == (False, False)

    assert opened == []


def test_a_chorded_drag_opens_nothing_but_is_still_consumed(monkeypatch: Any) -> None:
    """The app never saw the press, so it must not see the release either."""
    opened: list[tuple[str, int]] = []
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", _records_into(opened))

    source.install(Path(__file__).parent)
    try:
        with mount(Column(children=[Text("AAA")])) as host:
            host.layout(300, 200)
            host.settle()
            jump = SourceJump()
            app = _App(host.root)

            assert jump.on_mouse_press(app, 2, 2, _CHORD) is True
            assert jump.on_mouse_motion(app, 40, 30, _CHORD) is True
            assert jump.on_mouse_release(app, 80, 60, _CHORD) is True
    finally:
        source.uninstall()

    assert opened == []


def test_the_release_of_an_unseen_press_passes_through() -> None:
    jump = SourceJump()

    assert jump.on_mouse_release(_App(), 2, 2, _CHORD) is False


def test_keys_are_never_consumed() -> None:
    jump = SourceJump()
    app = _App()

    assert jump.on_key_press(app, "lctrl", MOD_CTRL) is False
    assert jump.on_key_press(app, "c", _CHORD) is False
    assert jump.on_key_release(app, "c", _CHORD) is False


# --- inside comment mode ------------------------------------------------------


def test_inside_comment_mode_the_chord_jumps_instead_of_designating(monkeypatch: Any) -> None:
    """The runner offers the press to the jump first; a consumed press never
    reaches the mode, so browsing code leaves no marks behind."""
    opened: list[tuple[str, int]] = []
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", _records_into(opened))

    source.install(Path(__file__).parent)
    try:
        with mount(Column(children=[Text("AAA")])) as host:
            host.layout(300, 200)
            host.settle()
            comments = Comments()
            mode = CommentMode(comments)
            jump = SourceJump()
            app = _App(host.root)
            mode.on_key_press(app, "c", _CHORD)

            if not jump.on_mouse_press(app, 2, 2, _CHORD):
                mode.on_mouse_press(app, 2, 2, _CHORD)
            if not jump.on_mouse_release(app, 2, 2, _CHORD):
                mode.on_mouse_release(app, 2, 2, _CHORD)
    finally:
        source.uninstall()

    assert len(opened) == 1
    assert comments.members() == []
    assert mode.active is True


def test_comment_mode_no_longer_jumps_on_ctrl_click(monkeypatch: Any) -> None:
    """One chord for the jump everywhere; ``Ctrl+Click`` in the mode marks."""
    opened: list[tuple[str, int]] = []
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", _records_into(opened))

    source.install(Path(__file__).parent)
    try:
        leaf = Text("AAA")
        with mount(Column(children=[leaf])) as host:
            host.layout(300, 200)
            host.settle()
            comments = Comments()
            mode = CommentMode(comments)
            app = _App(host.root)
            mode.on_key_press(app, "c", _CHORD)

            mode.on_mouse_press(app, 2, 2, MOD_CTRL)
            mode.on_mouse_release(app, 2, 2, MOD_CTRL)

            assert comments.members() == [leaf]
    finally:
        source.uninstall()

    assert opened == []


# --- the notice ---------------------------------------------------------------


def test_a_widget_with_no_recorded_source_says_so(monkeypatch: Any) -> None:
    """Silence would be indistinguishable from a broken feature."""
    opened: list[tuple[str, int]] = []
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", _records_into(opened))

    # Capture never installed, so nothing carries a site.
    with mount(Column(children=[Text("AAA")])) as host:
        host.layout(300, 200)
        host.settle()
        jump = SourceJump()

        _chord_click(jump, _App(host.root), 2, 2)

    assert opened == []
    assert jump.notice is not None
    assert "no source" in jump.notice


def test_a_failed_launch_reaches_the_human(monkeypatch: Any) -> None:
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", lambda path, line: "code is not on PATH")

    source.install(Path(__file__).parent)
    try:
        with mount(Column(children=[Text("AAA")])) as host:
            host.layout(300, 200)
            host.settle()
            jump = SourceJump()

            _chord_click(jump, _App(host.root), 2, 2)
    finally:
        source.uninstall()

    assert jump.notice == "code is not on PATH"


def test_a_successful_jump_names_the_file(monkeypatch: Any) -> None:
    """The URL is fire-and-forget, so naming the file is the only evidence the
    click was received."""
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", lambda path, line: None)

    source.install(Path(__file__).parent)
    try:
        with mount(Column(children=[Text("AAA")])) as host:
            host.layout(300, 200)
            host.settle()
            jump = SourceJump()

            _chord_click(jump, _App(host.root), 2, 2)
    finally:
        source.uninstall()

    assert jump.notice is not None
    assert jump.notice.startswith("opening test_source_jump.py:")


def test_the_notice_clears_on_the_next_move(monkeypatch: Any) -> None:
    """It replaces the hover caption, so it must not outlive the moment."""
    monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", lambda path, line: None)

    source.install(Path(__file__).parent)
    try:
        with mount(Column(children=[Text("AAA")])) as host:
            host.layout(300, 200)
            host.settle()
            jump = SourceJump()
            app = _App(host.root)
            _chord_click(jump, app, 2, 2)
            assert jump.notice is not None

            assert jump.on_mouse_motion(app, 40, 40) is False

            assert jump.notice is None
    finally:
        source.uninstall()


# --- the affordance ---------------------------------------------------------


def test_the_chord_lights_up_the_widget_under_the_pointer() -> None:
    """Pressed while the pointer is stationary, so the last known position
    stands in for a move."""
    leaf = Text("AAA")
    with mount(Column(children=[leaf])) as host:
        host.layout(300, 200)
        jump = SourceJump()
        app = _App(host.root)

        jump.on_mouse_motion(app, 2, 2)
        assert jump.hovered is None

        jump.on_key_press(app, "lshift", _CHORD)
        assert jump.hovered is leaf

        jump.on_key_release(app, "lshift", MOD_CTRL)
        assert jump.hovered is None


def test_a_move_with_the_chord_held_follows_the_pointer() -> None:
    """A plain move carries no modifiers, so the window's mask stands in."""
    leaf = Text("AAA")
    with mount(Column(children=[leaf])) as host:
        host.layout(300, 200)
        jump = SourceJump()
        app = _App(host.root)
        app.modifier_keys = _CHORD

        assert jump.on_mouse_motion(app, 2, 2) is False

        assert jump.hovered is leaf
        assert app.invalidated == 1


def test_hovering_the_same_candidate_does_not_repaint() -> None:
    with mount(Column(children=[Text("AAA")])) as host:
        host.layout(300, 200)
        jump = SourceJump()
        app = _App(host.root)
        app.modifier_keys = _CHORD
        jump.on_mouse_motion(app, 2, 2)
        painted = app.invalidated

        jump.on_mouse_motion(app, 3, 3)

        assert app.invalidated == painted


# --- several places -----------------------------------------------------------


def _helper_text() -> Any:
    return Text("AAA")


def _line_above() -> int:
    import sys

    return sys._getframe(1).f_lineno - 1


class _Listing:
    """A mounted tree whose one leaf was built in a helper, with the capture on and the editor recorded.

    The leaf has three places: the helper, ``__enter__`` here, and the test's ``with`` line.
    """

    def __init__(self, monkeypatch: Any) -> None:
        self.opened: list[tuple[str, int]] = []
        monkeypatch.setattr("nuiitivet.dev.source_jump.open_at", _records_into(self.opened))
        self.jump = SourceJump()

    def __enter__(self) -> "_Listing":
        source.install(Path(__file__).parent)
        self.leaf = _helper_text()
        self.called = _line_above()
        self.column = Column(children=[self.leaf])
        self._mount = mount(self.column)
        host = self._mount.__enter__()
        host.layout(300, 200)
        host.settle()
        self.app = _App(host.root)
        return self

    def __exit__(self, *exc: Any) -> None:
        self._mount.__exit__(*exc)
        source.uninstall()


# With no window size the list is not moved: its first row is centred on the
# click at (2, 2), and each row below starts a row height further down.
_SECOND_ROW = (2.0, 2.0 + 24.0)
_OFF_THE_LIST = (2.0, 150.0)


def test_a_click_on_a_widget_with_several_places_lists_them_and_opens_nothing(monkeypatch: Any) -> None:
    with _Listing(monkeypatch) as case:
        consumed = _chord_click(case.jump, case.app, 2, 2)

        menu = case.jump.menu
        assert consumed == (True, True)
        assert case.opened == []
        assert menu is not None
        assert [place.code for place in menu.places] == [
            'return Text("AAA")',
            "self.leaf = _helper_text()",
            "with _Listing(monkeypatch) as case:",
        ]
        assert menu.places[1].line == case.called
        assert menu.places[1].where == f"test_source_jump.py:{case.called}"


def test_the_first_row_is_under_the_click(monkeypatch: Any) -> None:
    """A second click in place opens the innermost place, the one a jump always opened."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)
        menu = case.jump.menu
        assert menu is not None and menu.highlighted == 0

        _chord_click(case.jump, case.app, 2, 2)

        assert [line for _path, line in case.opened] == [menu.places[0].line]


def test_the_list_stays_after_a_row_is_opened(monkeypatch: Any) -> None:
    """The first place opened is often not the one wanted; the next is one click away."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)
        menu = case.jump.menu
        assert menu is not None

        _chord_click(case.jump, case.app, 2, 2, mods=0)
        _chord_click(case.jump, case.app, *_SECOND_ROW, mods=0)

        assert [line for _path, line in case.opened] == [menu.places[0].line, case.called]
        assert case.jump.menu is not None and case.jump.menu.places == menu.places


def test_a_chorded_click_off_the_list_is_a_click_on_the_widget_under_it(monkeypatch: Any) -> None:
    """One click to move on to the next widget, not one to close and one to pick."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)
        first = case.jump.menu
        assert first is not None

        consumed = _chord_click(case.jump, case.app, *_OFF_THE_LIST)

        second = case.jump.menu
        assert consumed == (True, True)
        assert case.opened == []
        assert second is not None and second.anchor == _OFF_THE_LIST
        assert second.places != first.places
        assert second.places[0].widget is not None and second.places[0].widget() is case.column


def test_the_chord_brackets_the_widget_under_the_pointer_off_an_open_list(monkeypatch: Any) -> None:
    """The brackets say what a chorded click there would act on."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)
        case.app.modifier_keys = _CHORD

        case.jump.on_mouse_motion(case.app, *_OFF_THE_LIST)
        assert case.jump.hovered is case.column

        case.jump.on_mouse_motion(case.app, *_SECOND_ROW)
        assert case.jump.hovered is case.leaf


def test_a_click_on_a_row_opens_it_without_the_chord(monkeypatch: Any) -> None:
    """The human lets go of the keys to aim at a row."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        consumed = _chord_click(case.jump, case.app, *_SECOND_ROW, mods=0)

        assert consumed == (True, True)
        assert [line for _path, line in case.opened] == [case.called]
        assert case.jump.notice == f"opening test_source_jump.py:{case.called}"


def test_a_click_off_the_list_closes_it_and_opens_nothing(monkeypatch: Any) -> None:
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        consumed = _chord_click(case.jump, case.app, *_OFF_THE_LIST, mods=0)

        assert consumed == (True, True)
        assert case.opened == []
        assert case.jump.menu is None


def test_a_plain_click_passes_through_again_once_the_list_is_closed(monkeypatch: Any) -> None:
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)
        _chord_click(case.jump, case.app, *_OFF_THE_LIST, mods=0)

        assert _chord_click(case.jump, case.app, 2, 2, mods=0) == (False, False)


def test_the_list_outlives_the_chord(monkeypatch: Any) -> None:
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        case.jump.on_key_release(case.app, "lshift", MOD_CTRL)
        case.jump.on_key_release(case.app, "lctrl", 0)

        assert case.jump.menu is not None


def test_the_pointer_highlights_the_row_it_is_on_and_brackets_what_the_row_built(monkeypatch: Any) -> None:
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        assert case.jump.on_mouse_motion(case.app, *_SECOND_ROW) is True
        assert case.jump.menu is not None and case.jump.menu.highlighted == 1
        assert case.jump.hovered is case.leaf

        assert case.jump.on_mouse_motion(case.app, *_OFF_THE_LIST) is True
        assert case.jump.menu.highlighted is None
        assert case.jump.hovered is None


def test_a_file_drop_is_taken_only_while_the_list_is_open(monkeypatch: Any) -> None:
    with _Listing(monkeypatch) as case:
        assert case.jump.on_file_drop(case.app, 2, 2, ["/tmp/a.txt"]) is False
        _chord_click(case.jump, case.app, 2, 2)

        assert case.jump.on_file_drop(case.app, 2, 2, ["/tmp/a.txt"]) is True

        case.jump.on_key_press(case.app, "escape", 0)
        assert case.jump.on_file_drop(case.app, 2, 2, ["/tmp/a.txt"]) is False


def test_escape_closes_the_list_and_is_consumed(monkeypatch: Any) -> None:
    """Consumed, so the key does not also close a dialog behind the list."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        assert case.jump.on_key_press(case.app, "escape", 0) is True

        assert case.jump.menu is None
        assert case.opened == []


def test_the_arrows_and_enter_drive_the_list(monkeypatch: Any) -> None:
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        assert case.jump.on_key_press(case.app, "up", 0) is True
        assert case.jump.menu is not None and case.jump.menu.highlighted == 0, "the first row is the end"
        assert case.jump.on_key_press(case.app, "down", 0) is True
        assert case.jump.on_text_motion(case.app, TEXT_MOTION_DOWN, False) is True
        assert case.jump.menu.highlighted == 1
        assert case.jump.on_key_press(case.app, "enter", 0) is True

        assert [line for _path, line in case.opened] == [case.called]


def test_the_opened_row_stays_highlighted_until_the_pointer_moves_to_another(monkeypatch: Any) -> None:
    """The editor takes the screen, and the row that was opened is what is left to see in the app."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        _chord_click(case.jump, case.app, *_SECOND_ROW, mods=0)
        assert case.jump.menu is not None and case.jump.menu.highlighted == 1

        case.jump.on_mouse_motion(case.app, 2, 2)
        assert case.jump.menu.highlighted == 0


def test_other_keys_pass_through_an_open_list(monkeypatch: Any) -> None:
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        assert case.jump.on_key_press(case.app, "a", 0) is False
        assert case.jump.menu is not None


def test_no_list_means_no_text_motion_is_taken() -> None:
    assert SourceJump().on_text_motion(_App(), TEXT_MOTION_DOWN, False) is False


def test_an_open_list_leaves_the_editing_keys_to_the_field_behind_it(monkeypatch: Any) -> None:
    """Letters pass through an open list, so Backspace and Left must too."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        assert case.jump.on_text_motion(case.app, TEXT_MOTION_LEFT, False) is False
        assert case.jump.on_text(case.app, "a") is False


def test_the_release_and_the_text_of_a_key_the_list_took_are_taken_too(monkeypatch: Any) -> None:
    """The Enter that opened a row must not also press the button focused behind the list."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        assert case.jump.on_key_press(case.app, "enter", 0) is True
        assert case.jump.on_text(case.app, "\r") is True
        assert case.jump.on_key_release(case.app, "enter", 0) is True

        assert case.jump.on_text(case.app, "\r") is False
        assert case.jump.on_key_release(case.app, "enter", 0) is False


def test_a_release_that_never_came_does_not_take_the_next_key(monkeypatch: Any) -> None:
    """Opening a row hands the keyboard to the editor, and the key-up goes there."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)
        case.jump.on_key_press(case.app, "enter", 0)

        assert case.jump.on_key_press(case.app, "a", 0) is False

        assert case.jump.on_text(case.app, "\r") is False
        assert case.jump.on_key_release(case.app, "enter", 0) is False


def test_a_plain_click_never_jumps_even_when_the_list_closes_under_it(monkeypatch: Any) -> None:
    """Esc between the press and the release closes the list; the release is still a plain click's."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)

        assert case.jump.on_mouse_press(case.app, *_OFF_THE_LIST, 0) is True
        case.jump.on_key_press(case.app, "escape", 0)
        assert case.jump.on_mouse_release(case.app, *_OFF_THE_LIST, 0) is True

        assert case.jump.menu is None
        assert case.opened == []


def test_the_wheel_is_taken_only_while_the_list_is_open(monkeypatch: Any) -> None:
    """A scroll would move the app away from under the list that names its lines."""
    with _Listing(monkeypatch) as case:
        assert case.jump.on_mouse_scroll(case.app, 2, 2, 0.0, 1.0) is False

        _chord_click(case.jump, case.app, 2, 2)

        assert case.jump.on_mouse_scroll(case.app, 2, 2, 0.0, 1.0) is True


def test_a_reload_closes_the_list(monkeypatch: Any) -> None:
    """Its rows name the lines and the widgets of the tree the reload replaced."""
    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)
        assert case.jump.menu is not None

        case.jump.on_reload(case.app)

        assert case.jump.menu is None
        assert _chord_click(case.jump, case.app, 2, 2, mods=0) == (False, False)


def test_the_list_stays_inside_the_window(monkeypatch: Any) -> None:
    from nuiitivet.dev.inline_field import measure
    from nuiitivet.dev.source_jump import row_rects

    with _Listing(monkeypatch) as case:
        _chord_click(case.jump, case.app, 2, 2)
        menu = case.jump.menu
        assert menu is not None

        rects = row_rects(menu, measure, (300.0, 200.0))

        assert all(x >= 0 and y >= 0 for x, y, _w, _h in rects)
