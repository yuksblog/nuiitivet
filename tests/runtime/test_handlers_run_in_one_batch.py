"""Every handler the user's input runs writes inside one batch.

A handler writes two States, and a derivation over both tells its subscriber
the final value once, never the value between the two writes.
"""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from typing import Any, Callable

import pytest

from nuiitivet.input.codes import TEXT_MOTION_LEFT
from nuiitivet.layout.column import Column
from nuiitivet.material.navigator import Navigator
from nuiitivet.material.text import Text
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menus.model import MenuEntry
from nuiitivet.modifiers.pointer_input import pointer_input
from nuiitivet.modifiers.pop_guard import pop_guard
from nuiitivet.observable import State
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.testing import AppHarness
from nuiitivet.widgets.box import Box
from nuiitivet.widgeting.callbacks import invoke_event_handler
from nuiitivet.widgeting.pop_guard import ask_pop_guards
from nuiitivet.widgets.interaction import FocusNode, InteractionRegion
from tests.helpers.two_writes import TwoWrites


def _window_with(node: FocusNode) -> Window:
    region = InteractionRegion(Box(width=10, height=10))
    region.add_node(node)
    return App(Window(content=Column([region])))._main_window


def _os_focus_lost(window: Window) -> None:
    window._set_os_active(True)
    window._set_os_active(False)


_FOCUSED_NODE_EVENTS: dict[str, tuple[Callable[[TwoWrites], FocusNode], Callable[[Window], Any]]] = {
    "key press": (lambda two: FocusNode(on_key=two.take), lambda window: window._dispatch_key_press("a", 0)),
    "key release": (lambda two: FocusNode(on_key_up=two.take), lambda window: window._dispatch_key_release("a", 0)),
    "text": (lambda two: FocusNode(on_text=two.take), lambda window: window._dispatch_text("x")),
    "text motion": (
        lambda two: FocusNode(on_text_motion=two.take),
        lambda window: window._dispatch_text_motion(TEXT_MOTION_LEFT),
    ),
    "IME composition": (
        lambda two: FocusNode(on_ime_composition=two.take),
        lambda window: window._dispatch_ime_composition("ka", 2, 0),
    ),
    "IME commit as the window loses the OS focus": (lambda two: FocusNode(on_ime_commit=two.take), _os_focus_lost),
}


def test_a_press_outside_the_focused_node_writes_in_one_batch() -> None:
    """The press handler writes one State, and the focus it clears writes the other."""
    two = TwoWrites()

    def on_press(_event: object) -> None:
        two.first.value += 1

    def on_focus_change(focused: bool, _source: object) -> None:
        if not focused:
            two.second.value += 10

    node = FocusNode(on_focus_change=on_focus_change)
    field = InteractionRegion(Box(width=40, height=20))
    field.add_node(node)
    outside = Box(width=40, height=20, key="outside").modifier(pointer_input(on_press=on_press))

    with AppHarness(Column([field, outside]), size=(200, 100)) as app:
        app.window.request_focus(node)
        app.click(key="outside")
        focused_after = app.window._focused_node

    assert focused_after is None
    assert two.received == [11]


def test_a_move_from_one_widget_to_the_next_writes_in_one_batch() -> None:
    """The leave handler of the widget left writes one State, the enter handler of the next the other."""
    two = TwoWrites()

    def on_leave(_event: object) -> None:
        two.first.value += 1

    def on_enter(_event: object) -> None:
        two.second.value += 10

    left = Box(width=40, height=20).modifier(pointer_input(on_leave=on_leave))
    entered = Box(width=40, height=20).modifier(pointer_input(on_enter=on_enter))

    with AppHarness(Column([left, entered]), size=(200, 100)) as app:
        app.window._dispatch_mouse_motion(5, 5)
        app.window._dispatch_mouse_motion(5, 25)

    assert two.received == [11]


@pytest.mark.parametrize("event", list(_FOCUSED_NODE_EVENTS))
def test_a_focused_node_handler_writes_in_one_batch(event: str) -> None:
    two = TwoWrites()
    make_node, dispatch = _FOCUSED_NODE_EVENTS[event]
    node = make_node(two)
    window = _window_with(node)
    window.request_focus(node)

    dispatch(window)

    assert two.received == [11]


def test_a_focus_change_handler_writes_in_one_batch() -> None:
    two = TwoWrites()
    node = FocusNode(on_focus_change=lambda focused, source: two.write() if focused else None)
    window = _window_with(node)

    window.request_focus(node)

    assert two.received == [11]


@pytest.mark.asyncio
async def test_the_back_action_escape_runs_on_the_focused_chain_writes_in_one_batch() -> None:
    two = TwoWrites()
    node = FocusNode(claims_back=lambda: True, on_back=two.write)
    window = _window_with(node)
    window.request_focus(node)

    window._dispatch_key_press("escape", 0)
    window._dispatch_key_release("escape", 0)
    for _ in range(5):
        await asyncio.sleep(0)

    assert two.received == [11]


@pytest.mark.asyncio
async def test_on_pop_blocked_writes_in_one_batch() -> None:
    two = TwoWrites()
    screen = Text("edit").modifier(pop_guard(False, on_pop_blocked=two.write))

    with AppHarness(Navigator.routes([screen]), size=(300, 200)) as app:
        app.key("escape")
        await app.idle()

    assert two.received == [11]


def test_a_menu_bar_entry_writes_in_one_batch() -> None:
    two = TwoWrites()
    entry = MenuEntry("Clear", on_select=two.write)
    app = App(Window(content=Text("x"), menu=MenuBar([MenuEntry("Edit", submenu=[entry])])))
    app._build_windows()

    app._main_window._menubar_controller.activate(entry)

    assert two.received == [11]


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_feedback_loop_in_on_pop_blocked_is_logged_not_raised_into_the_pop(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Navigator.pop asks the guards from a task of its own, outside any batch; the flush failure stays inside."""
    source = State(0)
    echo = source.map(lambda value: value)
    keep = echo.subscribe(lambda value: setattr(source, "value", value + 1))  # writes what it reads

    def on_pop_blocked() -> None:
        source.value = 1

    guard = SimpleNamespace(run_blocked=lambda: invoke_event_handler(on_pop_blocked, error_key="t", error_msg="t"))
    host = SimpleNamespace(_refusing_pop_guard=lambda _child: guard)

    with caplog.at_level(logging.ERROR):
        may_pop = ask_pop_guards(host, None)  # type: ignore[arg-type]
    keep.dispose()

    assert may_pop is False
    assert any("A batch flush raised (owner=PopGuard)" in message for message in caplog.messages)
