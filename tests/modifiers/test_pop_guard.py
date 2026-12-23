from __future__ import annotations

from typing import Callable

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.material.text import Text
from nuiitivet.modifiers.clickable import clickable
from nuiitivet.modifiers.corner_radius import corner_radius
from nuiitivet.modifiers.pop_guard import pop_guard
from nuiitivet.modifiers.popup import popup
from nuiitivet.modifiers.stick import stick
from nuiitivet.modifiers.tooltip import tooltip
from nuiitivet.modifiers.transform import opacity
from nuiitivet.modifiers.visible import visible
from nuiitivet.navigation import Navigator
from nuiitivet.observable import State
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import ComposableWidget, Widget


class _Built(ComposableWidget):
    def __init__(self, inner: Widget) -> None:
        super().__init__()
        self._inner = inner

    def build(self) -> Widget:
        return self._inner


_WRAPS: dict[str, Callable[[Widget], Widget]] = {
    "none": lambda w: w,
    "corner_radius": lambda w: w.modifier(corner_radius(4)),
    "clickable": lambda w: w.modifier(clickable(lambda: None)),
    "opacity": lambda w: w.modifier(opacity(0.5)),
    "visible": lambda w: w.modifier(visible(True)),
    "tooltip": lambda w: w.modifier(tooltip(Text("tip"))),
    "stick": lambda w: w.modifier(stick(Text("!"))),
    "popup": lambda w: w.modifier(popup(Text("menu"))),
    "inside_column": lambda w: Column([Text("title"), w]),
    "inside_build": lambda w: _Built(w),
}


@pytest.mark.parametrize("wrap", list(_WRAPS))
async def test_escape_meets_the_guard_under_any_wrapper(wrap: str) -> None:
    blocked: list[str] = []
    screen = _WRAPS[wrap](Text("edit").modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("edit"))))
    nav = Navigator.routes([Text("home"), screen])
    with AppHarness(nav, size=(300, 200)) as app:
        app.key("escape")
        await app.idle()

        assert len(nav.stack) == 2
        assert blocked == ["edit"]


def test_the_guard_changes_the_widget_in_place() -> None:
    widget = Text("edit")
    assert widget.modifier(pop_guard(False)) is widget


async def test_an_allowing_guard_lets_escape_pop() -> None:
    blocked: list[str] = []
    edit = Text("edit").modifier(pop_guard(True, on_pop_blocked=lambda: blocked.append("x")))
    nav = Navigator.routes([Text("home"), edit])
    with AppHarness(nav, size=(300, 200)) as app:
        app.key("escape")
        await app.idle()

        assert len(nav.stack) == 1
        assert blocked == []


async def test_a_state_is_read_at_the_back_action() -> None:
    saved = State(False)
    blocked: list[str] = []
    edit = Text("edit").modifier(pop_guard(saved, on_pop_blocked=lambda: blocked.append("x")))
    nav = Navigator.routes([Text("home"), edit])
    with AppHarness(nav, size=(300, 200)) as app:
        app.key("escape")
        await app.idle()
        assert len(nav.stack) == 2

        saved.value = True
        app.key("escape")
        await app.idle()

        assert len(nav.stack) == 1
        assert blocked == ["x"]


async def test_pop_obeys_the_guard_and_force_leaves() -> None:
    blocked: list[str] = []
    edit = Text("edit").modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("x")))
    nav = Navigator.routes([Text("home"), edit])
    with AppHarness(nav, size=(300, 200)) as app:
        nav.pop()
        await app.idle()
        assert len(nav.stack) == 2
        assert blocked == ["x"]

        nav.pop(force=True)
        await app.idle()

        assert len(nav.stack) == 1
        assert blocked == ["x"]


async def test_the_proxy_passes_force_on() -> None:
    edit = Text("edit").modifier(pop_guard(False))
    nav = Navigator.routes([Text("home"), edit])
    with AppHarness(nav, size=(300, 200)) as app:
        proxy = Navigator.proxy(edit)
        proxy.pop()
        await app.idle()
        assert len(nav.stack) == 2

        proxy.pop(force=True)
        await app.idle()

        assert len(nav.stack) == 1


async def test_only_the_innermost_refusing_guard_runs() -> None:
    blocked: list[str] = []
    inner = Text("field").modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("inner")))
    allowing = Text("other").modifier(pop_guard(True, on_pop_blocked=lambda: blocked.append("allowing")))
    screen = Column([Column([inner]), allowing]).modifier(
        pop_guard(False, on_pop_blocked=lambda: blocked.append("outer"))
    )
    nav = Navigator.routes([Text("home"), screen])
    with AppHarness(nav, size=(300, 200)) as app:
        app.key("escape")
        await app.idle()

        assert len(nav.stack) == 2
        assert blocked == ["inner"]


async def test_of_two_guards_on_one_widget_the_first_applied_runs() -> None:
    blocked: list[str] = []
    screen = Text("edit").modifier(
        pop_guard(False, on_pop_blocked=lambda: blocked.append("first"))
        | pop_guard(False, on_pop_blocked=lambda: blocked.append("second"))
    )
    nav = Navigator.routes([Text("home"), screen])
    with AppHarness(nav, size=(300, 200)) as app:
        app.key("escape")
        await app.idle()

        assert blocked == ["first"]


async def test_one_refusing_guard_is_enough() -> None:
    screen = Column([Text("a").modifier(pop_guard(True)), Text("b").modifier(pop_guard(False))])
    nav = Navigator.routes([Text("home"), screen])
    with AppHarness(nav, size=(300, 200)) as app:
        app.key("escape")
        await app.idle()

        assert len(nav.stack) == 2


async def test_a_hidden_guard_still_counts() -> None:
    screen = Column([Text("edit").modifier(pop_guard(False) | visible(False))])
    nav = Navigator.routes([Text("home"), screen])
    with AppHarness(nav, size=(300, 200)) as app:
        app.key("escape")
        await app.idle()

        assert len(nav.stack) == 2


async def test_a_guard_on_a_covered_screen_is_not_asked() -> None:
    blocked: list[str] = []
    nav = Navigator.routes(
        [Text("home"), Text("covered").modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("covered")))]
    )
    with AppHarness(nav, size=(300, 200)) as app:
        nav.push(Text("top"))
        await app.idle()

        app.key("escape")
        await app.idle()

        assert len(nav.stack) == 2
        assert blocked == []


async def test_a_guard_leaves_its_navigator_when_its_screen_goes() -> None:
    nav = Navigator.routes([Text("home"), Text("edit").modifier(pop_guard(False))])
    with AppHarness(nav, size=(300, 200)) as app:
        assert len(nav._pop_guards()) == 1

        nav.pop(force=True)
        await app.idle()

        assert nav._pop_guards() == []


async def test_a_guard_on_the_first_screen_takes_escape() -> None:
    blocked: list[str] = []
    nav = Navigator.routes([Text("only").modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("x")))])
    with AppHarness(nav, size=(300, 200)) as app:
        assert app.window.can_handle_back_event() is True

        app.key("escape")
        await app.idle()

        assert blocked == ["x"]
        assert len(nav.stack) == 1


async def test_an_allowing_guard_on_the_first_screen_leaves_escape_alone() -> None:
    nav = Navigator.routes([Text("only").modifier(pop_guard(True))])
    with AppHarness(nav, size=(300, 200)) as app:
        assert app.window.can_handle_back_event() is False
        assert await nav.request_back() is False


async def test_pop_on_the_first_screen_runs_no_handler() -> None:
    blocked: list[str] = []
    nav = Navigator.routes([Text("only").modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("x")))])
    with AppHarness(nav, size=(300, 200)) as app:
        nav.pop()
        await app.idle()

        assert blocked == []


async def test_an_outer_pop_asks_the_inner_navigators_top_screen() -> None:
    blocked: list[str] = []
    inner = Navigator(Text("a"))
    root = Navigator.routes([Text("home"), Column([Text("shell"), inner])])
    with AppHarness(root, size=(300, 200)) as app:
        inner.push(Text("b").modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("b"))))
        await app.idle()
        app.key("escape")
        await app.idle()

        assert len(root.stack) == 2
        assert len(inner.stack) == 2
        assert blocked == ["b"]

        inner.pop(force=True)
        await app.idle()
        app.key("escape")
        await app.idle()

        assert len(root.stack) == 1


async def test_an_inner_navigator_guard_does_not_block_its_own_covered_screen() -> None:
    inner = Navigator.routes([Text("a").modifier(pop_guard(False)), Text("b")])
    root = Navigator.routes([Text("home"), inner])
    with AppHarness(root, size=(300, 200)) as app:
        app.key("escape")
        await app.idle()

        assert len(root.stack) == 1


async def test_an_async_handler_runs_as_a_task() -> None:
    blocked: list[str] = []

    async def ask() -> None:
        blocked.append("asked")

    nav = Navigator.routes([Text("home"), Text("edit").modifier(pop_guard(False, on_pop_blocked=ask))])
    with AppHarness(nav, size=(300, 200)) as app:
        app.key("escape")
        await app.idle()

        assert blocked == ["asked"]
        assert len(nav.stack) == 2


async def test_a_queued_forced_pop_leaves_a_guarded_screen() -> None:
    from nuiitivet.material.navigator import MaterialNavigator

    nav = MaterialNavigator.routes([Text("home"), Text("edit").modifier(pop_guard(False)), Text("top")])
    with AppHarness(nav, size=(300, 200)) as app:
        nav.pop()
        await app.wait_for(lambda: nav._transition is not None)
        nav.pop(force=True)

        await app.wait_for(lambda: len(nav.stack) == 1)
