"""While a screen transition runs, only the screen it shows takes clicks and Tab."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from nuiitivet.animation.motion import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern
from nuiitivet.layout.container import Container
from nuiitivet.material.buttons import Button
from nuiitivet.navigation import Navigator
from nuiitivet.widgeting.widget import Widget

_MINUTE_LONG_FADE = TransitionDefinition(
    motion=LinearMotion(60.0), pattern=FadePattern(start_alpha=0.0, end_alpha=1.0)
)


@dataclass(frozen=True)
class _Slow:
    """A transition no test outlives."""

    enter: TransitionDefinition = _MINUTE_LONG_FADE
    exit_: TransitionDefinition = _MINUTE_LONG_FADE


def _screen(child: Widget) -> Widget:
    return Container(child, width="wt", height="wt", alignment="center")


def _tab_owners(app) -> list[object]:
    return [node.owner for node in app.window._collect_focus_nodes()]


def test_a_double_click_on_a_button_that_pushes_a_screen_pushes_once(nuiitivet_app) -> None:
    navigator: Navigator
    pushed = _screen(Container(width=10, height=10))
    button = Button("open", on_click=lambda: navigator.push(pushed, transition=_Slow()))
    navigator = Navigator(_screen(button))
    app = nuiitivet_app(navigator, size=(200, 100))

    app.click(x=100, y=50)
    assert navigator._transition is not None
    app.click(x=100, y=50)

    assert len(navigator._stack.elements) == 2


async def test_during_a_pop_only_the_screen_below_takes_clicks_and_tab(nuiitivet_app) -> None:
    clicks: list[str] = []
    below = Button("below", on_click=lambda: clicks.append("below"))
    above = Button("above", on_click=lambda: clicks.append("above"))
    navigator = Navigator(_screen(below))
    app = nuiitivet_app(navigator, size=(200, 100))
    navigator.push(_screen(above), transition=_Slow())
    app.settle()
    app.click(x=100, y=50)
    assert clicks == ["above"]
    assert _tab_owners(app) == [above]

    await navigator.request_back()
    app.settle()
    assert navigator._transition is not None and navigator._transition.kind == "pop"
    app.click(x=100, y=50)

    assert clicks == ["above", "below"]
    assert _tab_owners(app) == [below]


async def test_a_push_during_a_pop_does_not_bring_the_popped_screen_back(nuiitivet_app) -> None:
    pushed = _screen(Container(width=10, height=10))
    navigator: Navigator
    below = _screen(Button("open", on_click=lambda: navigator.push(pushed)))
    navigator = Navigator(below)
    app = nuiitivet_app(navigator, size=(200, 100))
    navigator.push(_screen(Container(width=10, height=10)), transition=_Slow())
    app.settle()

    await navigator.request_back()
    app.settle()
    assert navigator._transition is not None and navigator._transition.kind == "pop"
    app.click(x=100, y=50)
    await asyncio.sleep(0)

    assert navigator.stack == (below, pushed)
    assert navigator.snapshot_stack() == [None]
