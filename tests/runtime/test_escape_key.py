"""Escape: a back action takes it first; otherwise it is a key like any other.

An Escape no back action takes reaches the focused widget and the
``key_shortcut`` bindings, and when nothing takes it the window stays open:
the pyglet runner keeps pyglet's default (which closes the window) from
running, and the browser runner leaves the key unhandled.
"""

from __future__ import annotations

import sys
import types
from types import SimpleNamespace
from typing import Any, Iterator
from unittest.mock import MagicMock

import pytest
from pyglet.window import key as pyglet_key

from nuiitivet.layout.column import Column
from nuiitivet.material.text import Text
from nuiitivet.modifiers.focus import focusable
from nuiitivet.modifiers.key_shortcut import key_shortcut
from nuiitivet.modifiers.pop_guard import pop_guard
from nuiitivet.navigation import Navigator
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.testing import AppHarness
from nuiitivet.widgets.interaction import FocusNode, InteractionHostMixin
from nuiitivet.widgeting.widget import Widget
from tests.helpers.fake_pyglet import Realize, fake_realize


def _escape_counter(fired: list[str], spec: str = "Escape") -> Any:
    return key_shortcut(spec, on_trigger=lambda: fired.append(spec))


# ---------------------------------------------------------------------------
# The window's key path
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("spec", ["Escape", "Esc"])
async def test_a_shortcut_gets_an_escape_no_back_action_takes(spec: str) -> None:
    fired: list[str] = []
    root = Text("home").modifier(_escape_counter(fired, spec))
    with AppHarness(root, size=(300, 200)) as app:
        result = app.key("escape")
        await app.idle()

        assert fired == [spec]
        assert result["handled"] is True


async def test_a_screen_pops_and_the_shortcut_does_not_fire() -> None:
    fired: list[str] = []
    nav = Navigator.routes([Text("home"), Text("detail").modifier(_escape_counter(fired))])
    with AppHarness(nav, size=(300, 200)) as app:
        app.key("escape")
        await app.wait_for(lambda: len(nav.stack) == 1)

        assert fired == []


async def test_a_dialog_closes_and_the_shortcut_does_not_fire() -> None:
    fired: list[str] = []
    root = Text("home").modifier(_escape_counter(fired))
    with AppHarness(root, size=(300, 200)) as app:
        handle = Overlay.of(root).show(Text("dialog"))
        await app.idle()

        app.key("escape")
        await app.wait_for(lambda: handle.done())

        assert fired == []


async def test_a_refusing_guard_on_the_first_screen_takes_escape_before_the_shortcut() -> None:
    fired: list[str] = []
    blocked: list[str] = []
    screen = Column([Text("edit")]).modifier(_escape_counter(fired))
    screen = screen.modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("edit")))
    with AppHarness(Navigator.routes([screen]), size=(300, 200)) as app:
        app.key("escape")
        await app.idle()

        assert blocked == ["edit"]
        assert fired == []


def _focus(widget: Widget) -> None:
    assert isinstance(widget, InteractionHostMixin)
    node = widget.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    node.request_focus()


async def test_the_focused_widget_gets_escape_before_the_shortcut() -> None:
    keys: list[str] = []
    fired: list[str] = []

    def on_key(key: str, modifier_keys: int) -> bool:
        keys.append(key)
        return True

    field = Text("field").modifier(focusable(on_key=on_key))
    root = Column([field]).modifier(_escape_counter(fired))
    with AppHarness(root, size=(300, 200)) as app:
        _focus(field)
        app.key("escape")
        await app.idle()

        assert keys == ["escape"]
        assert fired == []


async def test_an_escape_nothing_takes_is_not_handled() -> None:
    with AppHarness(Text("home"), size=(300, 200)) as app:
        result = app.key("escape", require_handled=False)
        await app.idle()

        assert result["handled"] is False


async def test_a_release_without_its_press_runs_no_back_action() -> None:
    nav = Navigator.routes([Text("home"), Text("detail")])
    with AppHarness(nav, size=(300, 200)) as app:
        assert app.window._dispatch_key_release("escape") is False
        await app.idle()

        assert len(nav.stack) == 2


async def test_losing_focus_between_press_and_release_runs_no_back_action() -> None:
    nav = Navigator.routes([Text("home"), Text("detail")])
    with AppHarness(nav, size=(300, 200)) as app:
        assert app.window._dispatch_key_press("escape") is True
        app.window._clear_modifier_keys()
        app.window._dispatch_key_release("escape")
        await app.idle()

        assert len(nav.stack) == 2


# ---------------------------------------------------------------------------
# The pyglet runner
# ---------------------------------------------------------------------------


def _mounted(content: Widget) -> Window:
    win = Window(content=content, width=200, height=200)
    App(win)
    win.app._build_windows()
    win.root.mount(win)
    return win


@pytest.fixture
def realize(monkeypatch: pytest.MonkeyPatch) -> Realize:
    return fake_realize(monkeypatch)


def test_pyglet_keeps_its_default_off_an_escape_nothing_takes(realize: Realize) -> None:
    win = Window(content=Text("home"), width=200, height=200)
    os_window = realize(win, "linux")

    # A falsy return lets pyglet run its next handler, whose default closes the window.
    assert os_window.handlers["on_key_press"](pyglet_key.ESCAPE, 0) is True
    os_window.handlers["on_key_release"](pyglet_key.ESCAPE, 0)


def test_pyglet_hands_an_escape_no_back_action_takes_to_a_shortcut(realize: Realize) -> None:
    fired: list[str] = []
    win = _mounted(Text("home").modifier(_escape_counter(fired)))
    os_window = realize(win, "linux")

    assert os_window.handlers["on_key_press"](pyglet_key.ESCAPE, 0) is True
    os_window.handlers["on_key_release"](pyglet_key.ESCAPE, 0)

    assert fired == ["Escape"]


def test_pyglet_runs_the_back_action_on_the_release(realize: Realize, monkeypatch: pytest.MonkeyPatch) -> None:
    fired: list[str] = []
    backs: list[str] = []
    win = _mounted(Text("home").modifier(_escape_counter(fired)))
    os_window = realize(win, "linux")
    monkeypatch.setattr(win, "can_handle_back_event", lambda: True)

    def spawn_task(coro: Any, **_: Any) -> None:
        coro.close()
        backs.append("back")

    monkeypatch.setattr("nuiitivet.runtime.window.spawn_task", spawn_task)

    assert os_window.handlers["on_key_press"](pyglet_key.ESCAPE, 0) is True
    assert backs == []
    os_window.handlers["on_key_release"](pyglet_key.ESCAPE, 0)

    assert backs == ["back"]
    assert fired == []


def test_pyglet_drops_an_escape_in_a_window_a_modal_child_blocks(
    realize: Realize, monkeypatch: pytest.MonkeyPatch
) -> None:
    backs: list[str] = []
    fired: list[str] = []
    nav = Navigator.routes([Text("home"), Text("detail").modifier(_escape_counter(fired))])
    parent = _mounted(nav)
    os_window = realize(parent, "linux")
    modal = Window(content=Text("modal"), parent=parent, modal=True).open()

    def spawn_task(coro: Any, **_: Any) -> None:
        coro.close()
        backs.append("back")

    monkeypatch.setattr("nuiitivet.runtime.window.spawn_task", spawn_task)

    assert parent.can_handle_back_event() is True
    # A falsy return would let pyglet's default close the parent.
    assert os_window.handlers["on_key_press"](pyglet_key.ESCAPE, 0) is True
    os_window.handlers["on_key_release"](pyglet_key.ESCAPE, 0)

    assert backs == []
    assert fired == []
    assert parent.is_open.value is True
    assert modal.is_open.value is True


# ---------------------------------------------------------------------------
# The browser runner
# ---------------------------------------------------------------------------


@pytest.fixture
def web_runner(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """The browser runner module, imported against stand-ins for the page's ``js`` and ``pyodide``."""
    js = types.ModuleType("js")
    js.NV_HOST = MagicMock()  # type: ignore[attr-defined]
    ffi = types.ModuleType("pyodide.ffi")
    ffi.create_proxy = lambda fn: fn  # type: ignore[attr-defined]
    ffi.to_js = lambda value, **_: value  # type: ignore[attr-defined]
    pyodide = types.ModuleType("pyodide")
    pyodide.ffi = ffi  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "js", js)
    monkeypatch.setitem(sys.modules, "pyodide", pyodide)
    monkeypatch.setitem(sys.modules, "pyodide.ffi", ffi)
    for name in ("nuiitivet.backends.web.runner", "nuiitivet.backends.web.skia"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    import nuiitivet.backends.web.runner as runner

    yield runner
    for name in ("nuiitivet.backends.web.runner", "nuiitivet.backends.web.skia"):
        sys.modules.pop(name, None)


def _web_key(runner: Any, win: Window, down: bool) -> bool:
    loop = SimpleNamespace(_open_window=lambda: win)
    return bool(runner._Loop._key(loop, down, "Escape", "Escape", 0, False))


async def test_the_browser_leaves_an_escape_nothing_takes_unhandled(web_runner: Any) -> None:
    with AppHarness(Text("home"), size=(300, 200)) as app:
        assert _web_key(web_runner, app.window, True) is False
        assert _web_key(web_runner, app.window, False) is False


async def test_the_browser_hands_an_escape_no_back_action_takes_to_a_shortcut(web_runner: Any) -> None:
    fired: list[str] = []
    with AppHarness(Text("home").modifier(_escape_counter(fired)), size=(300, 200)) as app:
        assert _web_key(web_runner, app.window, True) is True
        _web_key(web_runner, app.window, False)

        assert fired == ["Escape"]


async def test_the_browser_pops_on_the_release_and_the_shortcut_does_not_fire(web_runner: Any) -> None:
    fired: list[str] = []
    nav = Navigator.routes([Text("home"), Text("detail").modifier(_escape_counter(fired))])
    with AppHarness(nav, size=(300, 200)) as app:
        assert _web_key(web_runner, app.window, True) is True
        assert len(nav.stack) == 2
        assert _web_key(web_runner, app.window, False) is True
        await app.wait_for(lambda: len(nav.stack) == 1)

        assert fired == []
