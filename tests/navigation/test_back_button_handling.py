from __future__ import annotations

import pytest

from nuiitivet.layout.container import Container
from nuiitivet.modifiers import pop_guard
from nuiitivet.navigation import Navigator
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window


def _force_finish_all_pop_transitions(navigator: Navigator) -> None:
    while True:
        transition = getattr(navigator, "_transition", None)
        handle = getattr(navigator, "_transition_handle", None)
        if transition is None or handle is None or getattr(transition, "kind", None) != "pop":
            return
        navigator._force_finish_pop_transition()


async def test_escape_closes_overlay_before_navigator_pop(nuiitivet_app) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    navigator = app.window.navigator
    navigator.push(Container())
    overlay.show(Container(width=100, height=100), backdrop=True)

    assert overlay.has_entries() is True
    assert navigator.can_pop() is True

    assert app.key("escape")["handled"] is True
    await app.idle()  # the back event runs as a task
    assert overlay.has_entries() is False
    assert navigator.can_pop() is True


async def test_escape_pops_navigator_when_no_overlay_entries(nuiitivet_app) -> None:
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    navigator = app.window.navigator
    navigator.push(Container())

    assert overlay.has_entries() is False
    assert navigator.can_pop() is True

    assert app.key("escape")["handled"] is True
    await app.idle()  # the back event runs as a task
    # The depth drops when the exit transition finalizes, not when the key was
    # handled: the harness runs the app's Material navigator, which animates.
    await app.wait_for(lambda: navigator.can_pop() is False)


@pytest.mark.asyncio
async def test_back_event_is_unhandled_when_nothing_to_pop_or_close() -> None:
    app = App(Window(content=Container()))._main_window
    app.app._build_windows()
    overlay = app.overlay
    navigator = app.navigator

    assert overlay.has_entries() is False
    assert navigator.can_pop() is False

    assert app.can_handle_back_event() is False
    assert await app.handle_back_event() is False


async def test_escape_verb_pops_exactly_one_route(nuiitivet_app) -> None:
    """One synthetic Escape pops once, like one real Escape.

    ``key()`` dispatches both halves of the tap, so this is the shape that
    caught the press path spawning back navigation on top of the release path:
    every synthetic Escape popped two routes while a human's popped one.
    """
    app = nuiitivet_app(Container(), size=(400, 300))
    navigator = app.window.navigator
    for _ in range(3):
        navigator.push(Container())
    await app.idle()
    assert len(navigator._stack.elements) == 4

    assert app.key("escape")["handled"] is True
    await app.idle()
    await app.wait_for(lambda: not app.in_transition)

    assert len(navigator._stack.elements) == 3


async def test_escape_verb_closes_the_overlay_without_popping_behind_it(nuiitivet_app) -> None:
    """The dev-bridge symptom: closing a dialog must leave the screen behind."""
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    navigator = app.window.navigator
    navigator.push(Container())
    await app.idle()
    overlay.show(Container(width=100, height=100), backdrop=True)
    await app.idle()

    assert app.key("escape")["handled"] is True
    await app.idle()
    await app.wait_for(lambda: not overlay.has_entries())

    assert len(navigator._stack.elements) == 2


async def test_escape_respects_a_refusing_pop_guard(nuiitivet_app) -> None:
    cancel_pop = pop_guard(False)
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    navigator = app.window.navigator
    navigator.push(Container().modifier(cancel_pop))

    assert overlay.has_entries() is False
    assert navigator.can_pop() is True

    assert app.key("escape")["handled"] is True
    await app.idle()  # the back event runs as a task
    assert navigator.can_pop() is True


@pytest.mark.asyncio
async def test_back_queue_pops_multiple_routes_even_during_transition() -> None:
    app = App(Window(content=Container()))._main_window
    app.app._build_windows()
    navigator = app.navigator
    navigator.push(Container())
    navigator.push(Container())
    navigator.push(Container())

    assert navigator.can_pop() is True

    assert await app.handle_back_event() is True
    assert await app.handle_back_event() is True
    assert await app.handle_back_event() is True

    _force_finish_all_pop_transitions(navigator)
    assert navigator.can_pop() is False


@pytest.mark.asyncio
async def test_back_queue_is_cleared_when_a_pop_guard_refuses_midway() -> None:
    app = App(Window(content=Container()))._main_window
    app.app._build_windows()
    navigator = app.navigator
    navigator.push(Container())
    navigator.push(Container().modifier(pop_guard(False)))
    navigator.push(Container())

    # The first back pops the top screen; the second is refused by the guard on the middle one.
    assert await app.handle_back_event() is True
    assert await app.handle_back_event() is True

    _force_finish_all_pop_transitions(navigator)
    assert len(navigator.stack) == 3

    # Further backs stay refused.
    assert await app.handle_back_event() is True
    _force_finish_all_pop_transitions(navigator)
    assert len(navigator.stack) == 3
