"""Content placed with ``avoid_obstacles`` stays off the overlay obstacles."""

from __future__ import annotations

from typing import Callable, Optional, Tuple

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.deck import Deck
from nuiitivet.layout.stack import Stack
from nuiitivet.material.buttons import Fab, IconButton
from nuiitivet.material.dialogs import BasicDialog
from nuiitivet.material.fab_menu import FabMenu, FabMenuItem
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.snackbar import Snackbar
from nuiitivet.material.toolbar import DockedToolbar, HorizontalFloatingToolbar
from nuiitivet.modifiers.overlay_obstacle import overlay_obstacle
from nuiitivet.modifiers.visible import visible
from nuiitivet.observable import State
from nuiitivet.overlay import obstacles
from nuiitivet.overlay.obstacles import is_overlay_obstacle
from nuiitivet.overlay.overlay_position import OverlayPosition
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box

Rect = Tuple[float, float, float, float]

_SIZE = (800, 600)
# The snackbar's default bottom edge: 24 px above the window's.
_DEFAULT_BOTTOM = 600 - 24
_GAP = 24


class _Screen(ComposableWidget):
    """A screen whose ViewModel-like ``save`` shows a snackbar through the proxy."""

    def __init__(self, body: Callable[["_Screen"], Widget]) -> None:
        super().__init__(width="wt", height="wt")
        self.overlay = MaterialOverlay.proxy(self)
        self.clicks = 0
        self._body = body

    def save(self) -> None:
        self.clicks += 1
        self.overlay.snackbar(Snackbar(f"Saved {self.clicks}", key="snack"))

    def build(self) -> Widget:
        return self._body(self)


def _bottom(body: Widget) -> Widget:
    return Container(body, width="wt", height="wt", alignment="bottom-center")


def _floating_toolbar(screen: _Screen) -> Widget:
    return _bottom(
        HorizontalFloatingToolbar([IconButton("save", on_click=screen.save, key="save")], padding=16, key="bar")
    )


def _snack_rect(app: AppHarness) -> Rect:
    rect = app.get(key="snack").rect
    assert rect is not None
    return rect


async def _show_snackbar(app: AppHarness, screen: _Screen) -> Rect:
    screen.save()
    await app.wait_for(key="snack")
    await app.idle()
    return _snack_rect(app)


async def test_snackbar_leaves_a_floating_toolbar_clickable() -> None:
    screen = _Screen(_floating_toolbar)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        app.click(key="save")
        await app.wait_for(text="Saved 1")
        app.click(key="save")
        await app.idle()
        assert screen.clicks == 2


async def test_snackbar_sits_above_the_toolbar_bar_not_its_padding() -> None:
    screen = _Screen(_floating_toolbar)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        bar = app.get(key="bar").rect
        assert bar is not None
        _x, y, _w, h = await _show_snackbar(app, screen)
        # The bar's padding of 16 is an empty margin, not part of the obstacle.
        assert y + h == bar[1] + 16 - _GAP


async def test_snackbar_ignores_an_obstacle_it_would_not_overlap() -> None:
    def body(screen: _Screen) -> Widget:
        return Container(Fab("add", key="fab"), width="wt", height="wt", alignment="bottom-right")

    screen = _Screen(body)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        _x, y, _w, h = await _show_snackbar(app, screen)
        assert y + h == _DEFAULT_BOTTOM


async def test_opted_out_toolbar_is_covered() -> None:
    def body(screen: _Screen) -> Widget:
        return _bottom(
            HorizontalFloatingToolbar([IconButton("save", on_click=screen.save)], padding=16).modifier(
                overlay_obstacle(False)
            )
        )

    screen = _Screen(body)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        _x, y, _w, h = await _show_snackbar(app, screen)
        assert y + h == _DEFAULT_BOTTOM


async def test_opted_in_custom_bar_lifts_the_snackbar() -> None:
    def body(screen: _Screen) -> Widget:
        return _bottom(Box(width="wt", height=80, key="custom").modifier(overlay_obstacle()))

    screen = _Screen(body)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        _x, y, _w, h = await _show_snackbar(app, screen)
        assert y + h == 600 - 80 - _GAP


@pytest.mark.parametrize("hidden_first", [True, False])
async def test_a_bar_hidden_by_visible_does_not_count(hidden_first: bool) -> None:
    shown = State(True)
    chain = visible(shown) | overlay_obstacle() if hidden_first else overlay_obstacle() | visible(shown)

    def body(screen: _Screen) -> Widget:
        return _bottom(Box(width="wt", height=80).modifier(chain))

    screen = _Screen(body)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        _x, y, _w, h = await _show_snackbar(app, screen)
        assert y + h == 600 - 80 - _GAP
        shown.value = False
        await app.idle()
        _x, y, _w, h = _snack_rect(app)
        assert y + h == _DEFAULT_BOTTOM


async def test_snackbar_climbs_past_stacked_obstacles() -> None:
    def body(screen: _Screen) -> Widget:
        docked = _bottom(DockedToolbar([IconButton("save", on_click=screen.save)]))
        # A FAB resting on the docked toolbar is met only once the snackbar clears the toolbar.
        fab = Container(
            Fab("add", key="fab"), width="wt", height="wt", alignment="bottom-center", padding=(0, 0, 0, 72)
        )
        return Stack([docked, fab], width="wt", height="wt")

    screen = _Screen(body)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        fab = app.get(key="fab").rect
        assert fab is not None
        _x, y, _w, h = await _show_snackbar(app, screen)
        assert y + h == fab[1] - _GAP


async def test_toolbar_on_a_hidden_deck_page_does_not_count() -> None:
    page = State(0)

    def body(screen: _Screen) -> Widget:
        return Deck([_floating_toolbar(screen), Box(width="wt", height="wt")], index=page, width="wt", height="wt")

    screen = _Screen(body)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        page.value = 1
        await app.idle()
        _x, y, _w, h = await _show_snackbar(app, screen)
        assert y + h == _DEFAULT_BOTTOM


async def test_snackbar_moves_back_when_the_toolbar_leaves_the_screen() -> None:
    page = State(0)

    def body(screen: _Screen) -> Widget:
        return Deck([_floating_toolbar(screen), Box(width="wt", height="wt")], index=page, width="wt", height="wt")

    screen = _Screen(body)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        _x, y, _w, h = await _show_snackbar(app, screen)
        assert y + h < _DEFAULT_BOTTOM
        page.value = 1
        await app.idle()
        _x, y, _w, h = _snack_rect(app)
        assert y + h == _DEFAULT_BOTTOM


async def test_obstacle_inside_an_overlay_entry_does_not_count() -> None:
    screen = _Screen(lambda s: Box(width="wt", height="wt"))
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        overlay = MaterialOverlay.of(screen)
        overlay.show(
            Fab("add"),
            passthrough=True,
            position=OverlayPosition.aligned("bottom-center", offset=(0.0, -24.0)),
        )
        await app.idle()
        _x, y, _w, h = await _show_snackbar(app, screen)
        assert y + h == _DEFAULT_BOTTOM


async def test_obstacle_under_a_dialog_still_counts() -> None:
    screen = _Screen(_floating_toolbar)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        MaterialOverlay.of(screen).dialog(BasicDialog(title="Hi", message="Body"))
        await app.idle()
        _x, y, _w, h = await _show_snackbar(app, screen)
        assert y + h < _DEFAULT_BOTTOM


async def test_snackbar_stays_put_with_no_room_above_the_obstacle() -> None:
    def body(screen: _Screen) -> Widget:
        return _bottom(Box(width="wt", height=560).modifier(overlay_obstacle()))

    screen = _Screen(body)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        _x, y, _w, h = await _show_snackbar(app, screen)
        assert y + h == _DEFAULT_BOTTOM


async def test_top_alignment_moves_down() -> None:
    def body(screen: _Screen) -> Widget:
        bar = Box(width="wt", height=64).modifier(overlay_obstacle())
        return Container(bar, width="wt", height="wt", alignment="top-center")

    screen = _Screen(body)
    with AppHarness(lambda: screen, size=_SIZE) as app:
        await app.idle()
        MaterialOverlay.of(screen).show(
            Snackbar("Top", key="snack"),
            passthrough=True,
            position=OverlayPosition.aligned("top-center", offset=(0.0, 16.0), avoid_obstacles=True),
        )
        await app.wait_for(key="snack")
        await app.idle()
        assert _snack_rect(app)[1] == 64 + 16


def test_obstacles_are_read_from_the_overlay_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    # An overlay below a 40 px header, as under a CustomChrome header or an in-app menu bar.
    overlay = Stack([], width="wt", height="wt")
    monkeypatch.setattr(obstacles, "_resolve_overlay", lambda widget: overlay)
    bar = Box(width="wt", height=80).modifier(overlay_obstacle())
    screen = Column([Box(width="wt", height=40), overlay], width=800, height=600)
    root = Stack([screen, Container(bar, width="wt", height="wt", alignment="bottom-center")], width=800, height=600)
    root.mount(None)
    root.layout(800, 600)
    root.set_layout_rect(0, 0, 800, 600)

    snack = Box(width=200, height=48)
    position = OverlayPosition.aligned("bottom-center", offset=(0.0, -24.0), avoid_obstacles=True)
    overlay.add_child(position.make_position_content(snack))
    root.layout(800, 600)

    rect = snack.layout_rect
    assert rect is not None
    # The bar's top is at 520 in the window, 480 in the overlay.
    assert rect[1] + rect[3] == 480 - _GAP


@pytest.mark.parametrize("alignment", ["center", "center-left", "center-right"])
def test_avoid_obstacles_refuses_a_center_row(alignment: str) -> None:
    with pytest.raises(ValueError, match="top-\\* or bottom-\\*"):
        OverlayPosition.aligned(alignment, avoid_obstacles=True)


def test_stock_components_are_obstacles() -> None:
    bar = HorizontalFloatingToolbar([IconButton("save")])
    assert is_overlay_obstacle(Fab("add"))
    assert is_overlay_obstacle(bar)
    assert is_overlay_obstacle(DockedToolbar([IconButton("save")]))


def test_fab_menu_is_one_obstacle() -> None:
    menu = FabMenu("add", [FabMenuItem("edit", "Edit")])
    assert is_overlay_obstacle(menu)
    inner: Optional[Fab] = menu._fab  # type: ignore[attr-defined]
    assert inner is not None and not is_overlay_obstacle(inner)


def test_a_mount_to_another_window_leaves_the_first_overlay(monkeypatch: pytest.MonkeyPatch) -> None:
    first = Stack([], width="wt", height="wt")
    second = Stack([], width="wt", height="wt")
    overlays = iter([first, second])
    monkeypatch.setattr(obstacles, "_resolve_overlay", lambda widget: next(overlays))
    bar = Box().modifier(overlay_obstacle())
    bar.mount(object())
    # Mounted to another window with no unmount between.
    bar.mount(object())
    assert bar not in obstacles._REGISTRY.get(first, ())
    assert bar in obstacles._REGISTRY.get(second, ())
