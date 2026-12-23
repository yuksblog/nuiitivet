"""The pyglet runner keeps what a focused field types out of the interaction journal."""

from __future__ import annotations

import pytest
from pyglet.window import key as pyglet_key

from nuiitivet.dev.interaction import InteractionJournal, InteractionRecorder
from nuiitivet.layout.column import Column
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.widgets.interaction import FocusNode
from tests.helpers.fake_pyglet import Realize, fake_realize


@pytest.fixture
def realize(monkeypatch: pytest.MonkeyPatch) -> Realize:
    return fake_realize(monkeypatch)


_PRESSES = [
    (pyglet_key.SPACE, 0),
    (pyglet_key.E, pyglet_key.MOD_ALT),
    (pyglet_key.Q, pyglet_key.MOD_CTRL | pyglet_key.MOD_ALT),
    (pyglet_key.LEFT, pyglet_key.MOD_ALT),
    (pyglet_key.S, pyglet_key.MOD_CTRL),
]


def _recorded_keys(realize: Realize, *, focus_field: bool) -> list[tuple[str | None, tuple[str, ...]]]:
    field = EditableText()
    win = App(Window(content=Column([field])))._main_window
    journal = InteractionJournal()
    win._interaction_recorder = InteractionRecorder(journal)
    os_window = realize(win, "win32")
    if focus_field:
        node = field.get_node(FocusNode)
        assert isinstance(node, FocusNode)
        win.request_focus(node)

    for symbol, modifiers in _PRESSES:
        os_window.handlers["on_key_press"](symbol, modifiers)

    return [(event.key, event.modifiers) for event in journal.recent() if event.kind == "key"]


def test_keys_a_focused_field_types_are_not_recorded(realize: Realize) -> None:
    assert _recorded_keys(realize, focus_field=True) == [("left", ("alt",)), ("s", ("ctrl",))]


def test_the_same_keys_are_recorded_with_no_field_focused(realize: Realize) -> None:
    assert _recorded_keys(realize, focus_field=False) == [
        ("space", ()),
        ("e", ("alt",)),
        ("q", ("ctrl", "alt")),
        ("left", ("alt",)),
        ("s", ("ctrl",)),
    ]
