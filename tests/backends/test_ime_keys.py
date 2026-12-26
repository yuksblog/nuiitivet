"""The keys of an input method that shares one event with its key press, as on macOS.

The event's time is faked, so the rule is checked on every platform. The
sequences are the ones recorded from the macOS Japanese input method.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from pyglet.window import key as pyglet_key

from nuiitivet.backends.pyglet import runner
from nuiitivet.input.pointer import PointerEvent, PointerEventType
from nuiitivet.layout.column import Column
from nuiitivet.modifiers.focus import focusable
from nuiitivet.modifiers.key_shortcut import key_shortcut
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.widgets.input_filter import matching
from nuiitivet.widgets.interaction import FocusNode, FocusSource
from nuiitivet.widgets.text_editing import TextRange
from tests.helpers.fake_pyglet import fake_realize


class _Typing:
    """A window with a field, in a dialog when asked, driven by the runner's handlers."""

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, *, dialog: bool = False, platform: str = "darwin", **field: Any
    ) -> None:
        self.changes: list[str] = []
        self.edits: list[str] = []
        self.submits: list[str] = []
        self.shortcuts: list[str] = []
        self.releases: list[str] = []
        self.field = EditableText(
            "abc",
            on_change=self.changes.append,
            on_user_edit=self.edits.append,
            on_submit=None if dialog else self.submits.append,
            **field,
        )
        self.other = EditableText("")
        content = Column([self.field, self.other]).modifier(focusable(on_key_up=self._on_key_up))
        content = content.modifier(key_shortcut("enter", on_trigger=lambda: self.shortcuts.append("enter")))
        home = EditableText("")
        self.win = Window(content=home if dialog else content, width=300, height=200)
        App(self.win)
        self.win.app._build_windows()
        self.win.root.mount(self.win)
        self.handlers = fake_realize(monkeypatch)(self.win, platform).handlers
        if dialog:
            Overlay.of(home).show(content)
        self.time: float | None = 0.0
        monkeypatch.setattr(runner, "_appkit_event_time", lambda: self.time)
        self.focus()

    def focus(self) -> None:
        node = self.field.get_node(FocusNode)
        assert isinstance(node, FocusNode)
        node.request_focus()

    def point(self, monkeypatch: pytest.MonkeyPatch, index: int, *, drag_to: int | None = None) -> None:
        """Press the pointer at the caret place ``index`` of the field, and drag it to ``drag_to``."""
        monkeypatch.setattr(self.field, "_get_index_at", lambda x, y=0.0: int(x))
        self.field._handle_press(PointerEvent(1, PointerEventType.PRESS, float(index), 0.0))
        if drag_to is not None:
            event = PointerEvent(1, PointerEventType.MOVE, float(drag_to), 0.0)
            self.field._handle_drag_start(event)
            self.field._handle_drag_update(event, 0.0, 0.0)

    def _on_key_up(self, key: str, modifier_keys: int) -> bool:
        self.releases.append(key)
        return False

    def key(self, symbol: int, *before: tuple[Any, ...], modifiers: int = 0) -> None:
        """Press and release a key, after the events ``before`` that share its event."""
        if self.time is not None:
            self.time += 1.0
        for name, *args in before:
            self.handlers[name](*args)
        self.handlers["on_key_press"](symbol, modifiers)
        if self.time is not None:
            self.time += 1.0
        self.handlers["on_key_release"](symbol, 0)

    def state(self) -> tuple[str, TextRange, bool]:
        value = self.field._state_internal.value
        return value.text, value.selection, value.is_composing


_BACKSPACE = ("on_text_motion", pyglet_key.MOTION_BACKSPACE)
_KA = ("on_ime_composition", "か", 1, 0)
_END = ("on_ime_composition", "", 0, 0)


def test_the_enter_that_confirms_neither_submits_nor_fires_a_shortcut(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    typing.key(pyglet_key.K, _KA)
    typing.key(pyglet_key.RETURN, ("on_text", "蚊"))
    assert (typing.submits, typing.shortcuts, typing.releases) == ([], [], [])

    typing.key(pyglet_key.RETURN, ("on_text", "\r"))
    assert typing.submits == ["abc蚊"]


def test_the_enter_that_confirms_in_a_dialog_fires_no_shortcut(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch, dialog=True)
    typing.key(pyglet_key.K, _KA)
    typing.key(pyglet_key.RETURN, ("on_text", "蚊"))
    assert typing.shortcuts == []

    typing.key(pyglet_key.RETURN)
    assert typing.shortcuts == ["enter"]


def test_a_commit_over_selected_text_reports_nothing_half_way(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    typing.field._update_value(typing.field._state_internal.value.copy_with(selection=TextRange(0, 2)))
    typing.key(pyglet_key.K, _KA)
    typing.key(pyglet_key.RETURN, ("on_text", "蚊"))

    assert typing.state() == ("蚊c", TextRange(1, 1), False)
    assert typing.changes == ["蚊c"]
    assert typing.edits == ["かc", "蚊c"]


def _convert(typing: _Typing) -> None:
    """かんじ, then Space."""
    typing.key(pyglet_key.I, ("on_ime_composition", "かんじ", 3, 0))
    typing.key(pyglet_key.SPACE, ("on_ime_composition", "感じ", 0, 2))


def test_a_backspace_after_a_cancelled_conversion_erases_the_text_before_it(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    _convert(typing)
    typing.key(pyglet_key.ESCAPE, ("on_ime_composition", "かんじ", 3, 0))
    assert typing.state() == ("abcかんじ", TextRange(6, 6), True)
    typing.key(pyglet_key.ESCAPE, _END)
    assert typing.state() == ("abc", TextRange(3, 3), False)
    assert typing.changes == []

    typing.key(pyglet_key.BACKSPACE, _BACKSPACE)
    assert typing.state() == ("ab", TextRange(2, 2), False)


def test_a_backspace_after_a_committed_conversion_erases_its_last_letter(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    _convert(typing)
    typing.key(pyglet_key.RETURN, ("on_text", "感じ"))
    assert typing.state() == ("abc感じ", TextRange(5, 5), False)
    assert typing.submits == []

    typing.key(pyglet_key.BACKSPACE, _BACKSPACE)
    assert typing.state() == ("abc感", TextRange(4, 4), False)


def test_the_backspace_that_erases_the_last_letter_ends_the_composition(monkeypatch: pytest.MonkeyPatch) -> None:
    """The input method sends nothing for it."""
    typing = _Typing(monkeypatch)
    keys: list[str] = []
    monkeypatch.setattr(typing.win, "_dispatch_key_press", lambda key, _: keys.append(key))
    typing.key(pyglet_key.N, ("on_ime_composition", "かん", 2, 0))
    typing.key(pyglet_key.BACKSPACE, _KA)
    assert typing.state() == ("abcか", TextRange(4, 4), True)

    typing.key(pyglet_key.BACKSPACE)
    assert typing.state() == ("abc", TextRange(3, 3), False)
    assert keys == []

    typing.key(pyglet_key.BACKSPACE, _BACKSPACE)
    assert typing.state() == ("ab", TextRange(2, 2), False)


@pytest.mark.parametrize(
    ("update", "symbol", "modifiers"),
    [
        (("かん", 2, 0), pyglet_key.BACKSPACE, 0),
        (("か", 0, 0), pyglet_key.BACKSPACE, 0),
        (("蚊", 0, 1), pyglet_key.BACKSPACE, 0),
        (("か", 1, 0), pyglet_key.BACKSPACE, pyglet_key.MOD_COMMAND),
        (("か", 1, 0), pyglet_key.LSHIFT, 0),
    ],
    ids=["two-letters", "caret-before-it", "candidate", "with-command", "another-key"],
)
def test_a_key_that_sends_nothing_otherwise_keeps_the_composition(
    monkeypatch: pytest.MonkeyPatch, update: tuple[str, int, int], symbol: int, modifiers: int
) -> None:
    typing = _Typing(monkeypatch)
    typing.key(pyglet_key.K, ("on_ime_composition", *update))
    typing.time = 10.0
    typing.handlers["on_key_press"](symbol, modifiers)

    assert typing.state()[0] == "abc" + update[0]
    assert typing.state()[2] is True


def test_the_enter_that_confirms_a_space_taken_for_a_cancel_does_not_submit(monkeypatch: pytest.MonkeyPatch) -> None:
    """A half-width space chosen as a candidate arrives as the empty update."""
    typing = _Typing(monkeypatch)
    typing.key(pyglet_key.U, ("on_ime_composition", "すぺーす", 4, 0))
    typing.key(pyglet_key.SPACE, _END)
    typing.key(pyglet_key.RETURN, ("on_text", " "))

    assert typing.state() == ("abc ", TextRange(4, 4), False)
    assert (typing.submits, typing.shortcuts) == ([], [])


@pytest.mark.parametrize("update", [_END, _KA], ids=["cancel", "one-step-back"])
def test_the_escape_the_input_method_takes_leaves_the_dialog_open(
    monkeypatch: pytest.MonkeyPatch, update: tuple[Any, ...]
) -> None:
    typing = _Typing(monkeypatch, dialog=True)
    typing.key(pyglet_key.K, ("on_ime_composition", "蚊", 1, 0))
    typing.time = 10.0
    typing.handlers[update[0]](*update[1:])
    assert typing.handlers["on_key_press"](pyglet_key.ESCAPE, 0) is True
    assert typing.win._escape_takes_back is False
    typing.handlers["on_key_release"](pyglet_key.ESCAPE, 0)
    assert typing.releases == []

    typing.time = 11.0
    typing.handlers["on_key_press"](pyglet_key.ESCAPE, 0)
    assert typing.win._escape_takes_back is True


def test_an_empty_update_with_nothing_composed_leaves_the_key_to_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    typing.key(pyglet_key.RETURN, _END)

    assert typing.submits == ["abc"]


def test_a_filter_that_refuses_the_commit_leaves_no_composition(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch, input_filter=matching(r"[a-z]*"))
    typing.key(pyglet_key.K, _KA)
    typing.key(pyglet_key.RETURN, ("on_text", "蚊"))

    assert typing.state() == ("abc", TextRange(3, 3), False)
    assert typing.changes == []


def test_without_event_times_every_key_is_the_apps(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    typing.time = None
    typing.handlers["on_ime_composition"]("か", 1, 0)
    typing.handlers["on_ime_composition"]("", 0, 0)
    assert typing.state() == ("abc", TextRange(3, 3), False)

    typing.key(pyglet_key.RETURN)
    assert typing.submits == ["abc"]


def test_a_field_the_focus_leaves_commits_its_composition_and_tells_the_os(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    dropped: list[object] = []
    monkeypatch.setattr(runner, "_discard_ime_conversation", dropped.append)
    typing.win.request_focus(None)
    assert dropped == []

    typing.focus()
    typing.key(pyglet_key.K, _KA)
    typing.win.request_focus(None)

    assert typing.state() == ("abcか", TextRange(4, 4), False)
    assert typing.changes == ["abcか"]
    assert dropped == [typing.win._window]


def test_where_the_os_side_stays_the_composition_goes_with_the_focus(monkeypatch: pytest.MonkeyPatch) -> None:
    """Linux and the browser: the input method goes on, and commits into the next field."""
    typing = _Typing(monkeypatch, platform="linux")
    typing.time = None
    typing.handlers["on_ime_composition"]("か", 1, 0)
    node = typing.other.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    typing.win.request_focus(node)

    assert typing.state() == ("abc", TextRange(3, 3), False)
    assert typing.changes == []


def test_where_the_os_side_stays_a_field_left_for_no_text_input_goes_on_composing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    typing = _Typing(monkeypatch, platform="linux")
    typing.time = None
    typing.handlers["on_ime_composition"]("か", 1, 0)
    typing.win.request_focus(None)
    assert typing.state() == ("abcか", TextRange(4, 4), True)

    typing.focus()
    typing.handlers["on_ime_composition"]("", 0, 0)
    typing.handlers["on_text"]("か")

    assert typing.state() == ("abcか", TextRange(4, 4), False)
    assert typing.changes == ["abcか"]


@pytest.mark.parametrize("drag_to", [None, 2], ids=["click", "drag"])
def test_the_pointer_moves_the_caret_of_a_composing_field_after_a_commit(
    monkeypatch: pytest.MonkeyPatch, drag_to: int | None
) -> None:
    typing = _Typing(monkeypatch)
    dropped: list[object] = []
    monkeypatch.setattr(runner, "_discard_ime_conversation", dropped.append)
    typing.key(pyglet_key.K, _KA)
    typing.point(monkeypatch, 0, drag_to=drag_to)

    assert typing.state() == ("abcか", TextRange(0, drag_to or 0), False)
    assert typing.changes == ["abcか"]
    assert dropped == [typing.win._window]


def test_a_composition_opened_during_a_drag_is_committed_before_the_drag_goes_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    typing = _Typing(monkeypatch)
    dropped: list[object] = []
    monkeypatch.setattr(runner, "_discard_ime_conversation", dropped.append)
    typing.point(monkeypatch, 3)
    typing.key(pyglet_key.K, _KA)
    typing.field._handle_drag_update(PointerEvent(1, PointerEventType.MOVE, 1.0, 0.0), 0.0, 0.0)

    assert typing.state() == ("abcか", TextRange(3, 1), False)
    assert dropped == [typing.win._window]


@pytest.mark.parametrize("drag_to", [None, 2], ids=["click", "drag"])
def test_where_the_os_side_stays_the_caret_stays_with_the_composition(
    monkeypatch: pytest.MonkeyPatch, drag_to: int | None
) -> None:
    """The input method sends its whole text again: elsewhere it would be there twice."""
    typing = _Typing(monkeypatch, platform="linux")
    typing.time = None
    typing.handlers["on_ime_composition"]("か", 1, 0)
    typing.point(monkeypatch, 0, drag_to=drag_to)
    typing.handlers["on_ime_composition"]("かn", 2, 0)
    assert typing.state() == ("abcかn", TextRange(5, 5), True)

    typing.handlers["on_ime_composition"]("", 0, 0)
    typing.handlers["on_text"]("缶")
    assert typing.state() == ("abc缶", TextRange(4, 4), False)
    typing.point(monkeypatch, 0, drag_to=drag_to)
    assert typing.state() == ("abc缶", TextRange(0, drag_to or 0), False)


def test_a_click_on_a_field_the_commit_already_focused_is_still_a_click(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    node = typing.other.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    typing.field._on_change = lambda _text: typing.win.request_focus(node)
    typing.key(pyglet_key.K, _KA)
    typing.win.request_focus(node, FocusSource.POINTER)

    assert typing.win._focused_node is node
    assert node.focus_source is FocusSource.POINTER
    assert typing.win._focus_to_reveal is None


@pytest.mark.parametrize("leave", ["focus", "window"])
def test_a_field_that_left_the_tree_writes_no_composition(monkeypatch: pytest.MonkeyPatch, leave: str) -> None:
    typing = _Typing(monkeypatch)
    dropped: list[object] = []
    monkeypatch.setattr(runner, "_discard_ime_conversation", dropped.append)
    typing.key(pyglet_key.K, _KA)
    typing.field.unmount()
    if leave == "focus":
        typing.win.request_focus(None)
    else:
        typing.win._os_active = True
        typing.handlers["on_deactivate"]()

    assert typing.changes == []
    assert dropped == [typing.win._window]


@pytest.mark.parametrize(
    ("symbol", "modifiers", "command"),
    [
        (pyglet_key.RETURN, 0, ("on_text", "\r")),
        (pyglet_key.RETURN, pyglet_key.MOD_COMMAND, None),
        (pyglet_key.RETURN, pyglet_key.MOD_CTRL, None),
        (pyglet_key.DOWN, 0, ("on_text_motion", pyglet_key.MOTION_DOWN)),
        (pyglet_key.TAB, 0, None),
        (pyglet_key.S, pyglet_key.MOD_COMMAND, None),
    ],
    ids=["enter", "command-enter", "control-enter", "down", "tab", "command-s"],
)
def test_a_key_that_commits_and_goes_on_is_the_apps_too(
    monkeypatch: pytest.MonkeyPatch, symbol: int, modifiers: int, command: tuple[Any, ...] | None
) -> None:
    """The Korean input method does so. Its order is assumed, not recorded."""
    typing = _Typing(monkeypatch)
    keys: list[str] = []
    monkeypatch.setattr(typing.win, "_dispatch_key_press", lambda key, _: keys.append(key))
    typing.key(pyglet_key.K, ("on_ime_composition", "한", 1, 0))
    typing.key(symbol, ("on_text", "한"), *([command] if command else []), modifiers=modifiers)

    names = {pyglet_key.RETURN: "enter", pyglet_key.DOWN: "down", pyglet_key.TAB: "tab", pyglet_key.S: "s"}
    assert keys == [names[symbol]]
    assert typing.state()[0] == "abc한"


def test_a_tab_that_picks_a_candidate_is_the_input_methods(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    keys: list[str] = []
    monkeypatch.setattr(typing.win, "_dispatch_key_press", lambda key, _: keys.append(key))
    typing.key(pyglet_key.K, _KA)
    typing.key(pyglet_key.TAB, ("on_ime_composition", "会社", 2, 0))

    assert keys == []


def test_with_no_text_input_focused_every_key_is_the_apps(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    typing.win.request_focus(None)
    keys: list[str] = []
    monkeypatch.setattr(typing.win, "_dispatch_key_press", lambda key, _: keys.append(key))
    typing.key(pyglet_key.K, _KA)
    typing.key(pyglet_key.SPACE, ("on_text", "か"))

    assert keys == ["k", "space"]


def test_a_focus_move_during_an_update_leaves_no_composition_open(monkeypatch: pytest.MonkeyPatch) -> None:
    typing = _Typing(monkeypatch)
    typing.field._on_user_edit = lambda _text: typing.win.request_focus(None)
    typing.key(pyglet_key.K, _KA)
    keys: list[str] = []
    monkeypatch.setattr(typing.win, "_dispatch_key_press", lambda key, _: keys.append(key))
    typing.key(pyglet_key.SPACE, ("on_text", " "))

    assert keys == ["space"]


def test_a_dev_mode_sees_the_release_of_a_key_it_saw_pressed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Its help sheet stays up while H is held."""
    typing = _Typing(monkeypatch)
    seen: list[tuple[str, str]] = []

    def on_key_press(win: Window, key: str, modifier_keys: int) -> bool:
        seen.append(("press", key))
        return True

    def on_key_release(win: Window, key: str, modifier_keys: int) -> bool:
        seen.append(("release", key))
        return True

    mode = SimpleNamespace(on_key_press=on_key_press, on_key_release=on_key_release)
    monkeypatch.setattr(typing.win, runner._DEV_INPUT_LAYERS[0], mode)
    typing.key(pyglet_key.H, _KA)

    assert seen == [("press", "h"), ("release", "h")]
