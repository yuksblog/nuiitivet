"""Which ways of closing an overlay entry obey a ``pop_guard`` inside it.

Escape, a tap outside and ``OverlayHandle.request_close()`` (the sheets' Close
button) obey it; ``OverlayHandle.close()`` and the timeout do not.
"""

from __future__ import annotations

import types
from typing import Any

from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.sheet import BottomSheet, SideSheet
from nuiitivet.material.text import Text
from nuiitivet.modifiers import clickable, pop_guard
from nuiitivet.navigation import Navigator
from nuiitivet.observable import runtime
from nuiitivet.overlay.result import OverlayDismissReason
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import Widget


def _guarded(blocked: list[str], can_pop: bool = False) -> Widget:
    return Container(width=100, height=100).modifier(
        pop_guard(can_pop, on_pop_blocked=lambda: blocked.append("blocked"))
    )


async def test_escape_keeps_an_entry_whose_guard_refuses(nuiitivet_app) -> None:
    blocked: list[str] = []
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    overlay.show(_guarded(blocked), backdrop=True)

    assert app.key("escape")["handled"] is True
    await app.idle()

    assert overlay.has_entries() is True
    assert blocked == ["blocked"]


async def test_escape_closes_an_entry_whose_guard_allows(nuiitivet_app) -> None:
    blocked: list[str] = []
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    overlay.show(_guarded(blocked, can_pop=True))

    app.key("escape")
    await app.idle()

    assert overlay.has_entries() is False
    assert blocked == []


async def test_a_guard_deep_in_the_entry_under_a_wrapper_is_asked(nuiitivet_app) -> None:
    blocked: list[str] = []
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    overlay.show(Column([Text("title"), _guarded(blocked)]).modifier(clickable(lambda: None)))

    app.key("escape")
    await app.idle()

    assert overlay.has_entries() is True
    assert blocked == ["blocked"]


async def test_request_close_topmost_reports_whether_there_was_an_entry(nuiitivet_app) -> None:
    blocked: list[str] = []
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    assert overlay.request_close_topmost() is False

    overlay.show(_guarded(blocked))

    assert overlay.request_close_topmost() is True
    assert overlay.has_entries() is True
    assert blocked == ["blocked"]


async def test_an_outside_tap_obeys_the_guard(nuiitivet_app) -> None:
    blocked: list[str] = []
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    overlay.show(_guarded(blocked), dismiss_on_outside_tap=True)
    await app.idle()

    app.window._overlay._request_dismiss_entry(
        overlay.open_entries[0], reason=OverlayDismissReason.OUTSIDE_TAP
    )

    assert overlay.has_entries() is True
    assert blocked == ["blocked"]


async def test_request_close_obeys_the_guard_and_close_does_not(nuiitivet_app) -> None:
    blocked: list[str] = []
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    handle = overlay.show(_guarded(blocked))

    handle.request_close()
    assert overlay.has_entries() is True
    assert blocked == ["blocked"]

    handle.close()
    await app.idle()

    assert overlay.has_entries() is False
    assert blocked == ["blocked"]


def test_the_timeout_does_not_ask_the_guard(nuiitivet_app, monkeypatch) -> None:
    blocked: list[str] = []
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay

    def schedule_once(fn: Any, delay: float) -> None:
        fn(float(delay))

    clock = types.SimpleNamespace(schedule_once=schedule_once, unschedule=lambda _fn: None)
    monkeypatch.setattr(runtime, "clock", clock)
    handle = overlay.show(_guarded(blocked), passthrough=True, timeout=0.1)

    assert handle.done() is True
    assert handle.result().reason is OverlayDismissReason.TIMEOUT
    assert blocked == []


async def test_an_entry_guard_answers_before_the_screen_guard() -> None:
    blocked: list[str] = []
    nav = Navigator.routes(
        [Text("home"), Text("edit").modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("screen")))]
    )
    with AppHarness(nav, size=(400, 300)) as app:
        overlay = app.window.overlay
        overlay.show(Container(width=10, height=10).modifier(pop_guard(True)))

        app.key("escape")
        await app.idle()

        assert overlay.has_entries() is False
        assert len(nav.stack) == 2
        assert blocked == []


async def test_a_nested_navigator_in_an_entry_answers_for_it(nuiitivet_app) -> None:
    blocked: list[str] = []
    app = nuiitivet_app(Container(), size=(400, 300))
    overlay = app.window.overlay
    inner = Navigator(Text("a"))
    overlay.show(Container(inner, width=200, height=200))
    await app.idle()
    inner.push(Text("b").modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("b"))))
    await app.idle()

    app.key("escape")
    await app.idle()

    assert overlay.has_entries() is True
    assert blocked == ["b"]


async def test_side_sheet_close_button_obeys_the_guard(nuiitivet_app) -> None:
    blocked: list[str] = []
    content = Container()
    app = nuiitivet_app(content, size=(400, 300))
    overlay = MaterialOverlay.of(content)
    sheet = SideSheet(Container(width=10, height=10), headline="X")
    overlay.side_sheet(sheet.modifier(pop_guard(False, on_pop_blocked=lambda: blocked.append("sheet"))))

    sheet._on_close_click()
    assert overlay.has_entries() is True
    # Nothing later undoes it: the sheet animates in, so let that run out.
    await app.idle()
    assert overlay.has_entries() is True
    assert blocked == ["sheet"]


async def test_side_sheet_close_button_closes_without_a_guard(nuiitivet_app) -> None:
    content = Container()
    app = nuiitivet_app(content, size=(400, 300))
    overlay = MaterialOverlay.of(content)
    sheet = SideSheet(Container(width=10, height=10), headline="X")
    overlay.side_sheet(sheet)

    sheet._on_close_click()
    # The sheet animates out before it leaves the overlay.
    await app.wait_for(lambda: not overlay.has_entries())


async def test_bottom_sheet_close_button_obeys_the_guard(nuiitivet_app) -> None:
    content = Container()
    app = nuiitivet_app(content, size=(400, 300))
    overlay = MaterialOverlay.of(content)
    sheet = BottomSheet(Container(width=10, height=10), headline="Y")
    overlay.bottom_sheet(sheet.modifier(pop_guard(False)))

    sheet._on_close_click()
    assert overlay.has_entries() is True
    await app.idle()
    assert overlay.has_entries() is True


async def test_material_overlay_side_sheet_accepts_wrapped_widget(nuiitivet_app) -> None:
    """MaterialOverlay.side_sheet walks the tree to find SideSheet inside a wrapper."""
    content = Container()
    app = nuiitivet_app(content, size=(400, 300))
    overlay = MaterialOverlay.of(content)
    sheet = SideSheet(Container(width=10, height=10), headline="X")
    handle = overlay.side_sheet(sheet.modifier(clickable(lambda: None)), side="left")
    assert handle is not None
    assert overlay.has_entries() is True
    await app.idle()
