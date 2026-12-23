"""The ViewModel-facing Navigator / Overlay / App / Window protocols.

Two invariants:

1. The shipped concrete classes satisfy the protocols with no changes. The
   ``_conforms_*`` functions below are annotated, so mypy checks their bodies
   and fails the build if a signature ever drifts.
2. A ViewModel typed against the protocols can be constructed and exercised
   with hand-written fakes -- no widget tree, no ``App``.
"""
from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable, Literal

import pytest

import nuiitivet as core
import nuiitivet.material as nv
from nuiitivet.material.overlay import MaterialOverlay, WhileLoading
from nuiitivet.navigation.navigator import Navigator as CoreNavigator
from nuiitivet.overlay.overlay import Overlay as CoreOverlay
from nuiitivet.overlay.overlay_handle import OverlayHandle
from nuiitivet.overlay.result import OverlayDismissReason, OverlayResult
from nuiitivet.observable.protocols import StateBase
from nuiitivet.runtime.app import App as CoreApp
from nuiitivet.runtime.window import Window as CoreWindow
from nuiitivet.transition.spec import TransitionSpec
from nuiitivet.widgeting.widget import Widget


# --- 1. Static conformance --------------------------------------------------
# Return-type mismatches here are mypy errors, not runtime ones.


def _conforms_core_navigator(navigator: CoreNavigator) -> core.NavigatorProtocol:
    return navigator


def _conforms_material_navigator(navigator: nv.Navigator) -> nv.NavigatorProtocol:
    return navigator


def _conforms_core_overlay(overlay: CoreOverlay) -> core.OverlayProtocol:
    return overlay


def _conforms_material_overlay(overlay: nv.Overlay) -> nv.OverlayProtocol:
    return overlay


def _material_protocol_widens_to_core(overlay: nv.OverlayProtocol) -> core.OverlayProtocol:
    return overlay


def _conforms_core_app(app: CoreApp) -> core.AppProtocol:
    return app


def _conforms_material_app(app: nv.App) -> nv.AppProtocol:
    return app


def _conforms_core_window(window: CoreWindow) -> core.WindowProtocol:
    return window


def _conforms_material_window(window: nv.Window) -> nv.WindowProtocol:
    return window


def test_material_root_aliases_the_material_protocol() -> None:
    """``nv.OverlayProtocol`` names the Material protocol, as ``nv.Overlay`` names MaterialOverlay."""
    from nuiitivet.material.protocols import MaterialOverlayProtocol
    from nuiitivet.overlay.protocols import OverlayProtocol as CoreOverlayProtocol

    assert nv.OverlayProtocol is MaterialOverlayProtocol
    assert core.OverlayProtocol is CoreOverlayProtocol
    assert nv.OverlayProtocol is not core.OverlayProtocol
    # Navigator needs no Material-specific half: one protocol serves both layers.
    assert nv.NavigatorProtocol is core.NavigatorProtocol
    # Neither do App and Window.
    assert nv.AppProtocol is core.AppProtocol
    assert nv.WindowProtocol is core.WindowProtocol


def test_concrete_classes_expose_every_protocol_member() -> None:
    """Structural conformance, asserted at runtime as a backstop to mypy."""
    for name in ("push", "pop", "can_pop"):
        assert callable(getattr(CoreNavigator, name))
    assert callable(getattr(CoreOverlay, "close"))
    for name in ("dialog", "snackbar", "loading", "while_loading", "side_sheet", "bottom_sheet"):
        assert callable(getattr(MaterialOverlay, name))
    for name in ("exit", "set_theme", "register_themes"):
        assert callable(getattr(CoreApp, name))
    assert isinstance(getattr(CoreApp, "badge"), property)
    assert isinstance(getattr(CoreApp, "ui_scale"), property)
    for name in (
        "close",
        "hide",
        "show",
        "minimize",
        "maximize",
        "restore",
        "full_screen",
        "center",
        "move_to",
        "resize",
    ):
        assert callable(getattr(CoreWindow, name))
    for name in ("is_open", "is_visible", "closed"):
        assert isinstance(getattr(CoreWindow, name), property)


# --- 2. A ViewModel against hand-written fakes ------------------------------


class DetailsIntent:
    """A navigation intent -- plain data, resolved to a screen by the View layer."""

    def __init__(self, item_id: int) -> None:
        self.item_id = item_id


class ConfirmDeleteIntent:
    """A dialog intent."""


class FakeNavigator:
    """Implements ``NavigatorProtocol`` with a recorded stack."""

    def __init__(self) -> None:
        self.pushed: list[Any] = []
        self.pop_count = 0

    def push(self, screen: Widget | Any, *, transition: TransitionSpec | None = None) -> None:
        self.pushed.append(screen)

    def pop(self, *, force: bool = False) -> None:
        self.pop_count += 1
        if self.pushed:
            self.pushed.pop()

    def can_pop(self) -> bool:
        return bool(self.pushed)


class _FakeHandleHost:
    """Minimal ``OverlayHandle`` host so fakes can hand back awaitable handles."""

    def __init__(self) -> None:
        # A list: two loading() calls show the same entry, None.
        self._handles: dict[int, list[OverlayHandle[Any]]] = {}

    def handle(self, entry: Any) -> OverlayHandle[Any]:
        handle: OverlayHandle[Any] = OverlayHandle(overlay=self, entry=entry)
        self._handles.setdefault(id(entry), []).append(handle)
        return handle

    def _close_entry(self, entry: Any, value: Any = None) -> None:
        for handle in self._handles.pop(id(entry), []):
            handle._outcome.settle(OverlayResult(value=value, reason=OverlayDismissReason.CLOSED))

    def _request_dismiss_entry(self, entry: Any, *, value: Any = None, reason: Any) -> None:
        self._close_entry(entry, value)


class FakeOverlay:
    """Implements ``nv.OverlayProtocol`` by recording what was presented."""

    def __init__(self) -> None:
        self.shown: list[Widget] = []
        self.dialogs: list[Any] = []
        self.snackbars: list[str] = []
        self.sheets: list[Any] = []
        self.loading_depth = 0
        self.closed: list[Any] = []
        self._host = _FakeHandleHost()

    def show(
        self,
        content: Widget,
        *,
        passthrough: bool = False,
        dismiss_on_outside_tap: bool = False,
        dismiss_on_back: bool = True,
        passthrough_rect: Callable[[], tuple[float, float, float, float] | None] | None = None,
        backdrop: bool = False,
        timeout: float | None = None,
        position: nv.OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[Any]:
        self.shown.append(content)
        return self._host.handle(content)

    def dialog(
        self,
        dialog: Widget | Any,
        *,
        dismiss_on_outside_tap: bool = True,
        dismiss_on_back: bool = True,
        backdrop: bool = True,
        position: nv.OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[Any]:
        self.dialogs.append(dialog)
        return self._host.handle(dialog)

    def snackbar(
        self,
        message: str | nv.Snackbar,
        *,
        duration: float = 3.0,
        position: nv.OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[None]:
        self.snackbars.append(str(message))
        return self._host.handle(message)

    def loading(
        self,
        indicator: Widget | Any | None = None,
        *,
        passthrough: bool = True,
        dismiss_on_back: bool = False,
        backdrop: bool = False,
        position: nv.OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[Any]:
        self.loading_depth += 1
        return self._host.handle(indicator)

    def while_loading(
        self,
        indicator: Widget | Any | None = None,
        *,
        passthrough: bool = True,
        backdrop: bool = False,
        position: nv.OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> WhileLoading:
        return WhileLoading(self, indicator)

    def side_sheet(
        self,
        sheet: Widget | Any,
        *,
        side: Literal["right", "left"] = "right",
        dismiss_on_outside_tap: bool = True,
        dismiss_on_back: bool = True,
        backdrop: bool = True,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[Any]:
        self.sheets.append(sheet)
        return self._host.handle(sheet)

    def bottom_sheet(
        self,
        sheet: Widget | Any,
        *,
        dismiss_on_outside_tap: bool = True,
        dismiss_on_back: bool = True,
        backdrop: bool = True,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[Any]:
        self.sheets.append(sheet)
        return self._host.handle(sheet)

    def close(self, value: Any = None, target: Widget | None = None) -> None:
        self.closed.append(value)


def _conforms_fake_navigator(navigator: FakeNavigator) -> nv.NavigatorProtocol:
    return navigator


def _conforms_fake_overlay(overlay: FakeOverlay) -> nv.OverlayProtocol:
    return overlay


class ItemViewModel:
    """A ViewModel that knows the protocols and nothing about widgets."""

    def __init__(self, navigator: nv.NavigatorProtocol, overlay: nv.OverlayProtocol) -> None:
        self._navigator = navigator
        self._overlay = overlay

    def open(self, item_id: int) -> None:
        self._navigator.push(DetailsIntent(item_id=item_id))

    def back(self) -> None:
        if self._navigator.can_pop():
            self._navigator.pop()

    async def delete(self, item_id: int) -> bool:
        result = await self._overlay.dialog(ConfirmDeleteIntent())
        if not result.value:
            return False
        self._overlay.snackbar(f"Deleted {item_id}")
        return True

    def sync_work(self) -> None:
        with self._overlay.while_loading():
            pass


def test_view_model_navigates_without_a_widget_tree() -> None:
    navigator = FakeNavigator()
    vm = ItemViewModel(navigator, FakeOverlay())

    vm.open(7)

    assert len(navigator.pushed) == 1
    intent = navigator.pushed[0]
    assert isinstance(intent, DetailsIntent)
    assert intent.item_id == 7

    vm.back()
    assert navigator.pop_count == 1
    assert navigator.can_pop() is False

    vm.back()  # nothing left to pop
    assert navigator.pop_count == 1


def test_view_model_while_loading_uses_the_fake_overlay() -> None:
    overlay = FakeOverlay()
    vm = ItemViewModel(FakeNavigator(), overlay)

    vm.sync_work()

    assert overlay.loading_depth == 1


@pytest.mark.asyncio
async def test_view_model_awaits_a_dialog_result() -> None:
    overlay = FakeOverlay()
    vm = ItemViewModel(FakeNavigator(), overlay)

    task = asyncio.ensure_future(vm.delete(7))
    # Not a harness wait: there is no widget tree here, only a ViewModel and a
    # fake overlay, so there is nothing for idle() to settle. One turn is enough
    # to reach `await overlay.dialog(...)`, and the fake resolves in-process.
    await asyncio.sleep(0)

    assert len(overlay.dialogs) == 1
    assert isinstance(overlay.dialogs[0], ConfirmDeleteIntent)

    overlay._host._close_entry(overlay.dialogs[0], True)
    assert await task is True
    assert overlay.snackbars == ["Deleted 7"]


@pytest.mark.asyncio
async def test_view_model_honours_a_declined_dialog() -> None:
    overlay = FakeOverlay()
    vm = ItemViewModel(FakeNavigator(), overlay)

    task = asyncio.ensure_future(vm.delete(7))
    await asyncio.sleep(0)  # see above: no tree to settle, one turn to the await
    overlay._host._close_entry(overlay.dialogs[0], False)

    assert await task is False
    assert overlay.snackbars == []


# --- 3. App / Window fakes ---------------------------------------------------


class FakeApp:
    """Implements ``AppProtocol`` by recording what was requested."""

    def __init__(self) -> None:
        self.exit_codes: list[int] = []
        self.themes: list[Any] = []
        self.registry: dict[str, Any] = {}
        self._badge: core.State[int | str | None] = core.State(None)
        self._ui_scale: core.State[float | None] = core.State(None)

    @property
    def badge(self) -> core.State[int | str | None]:
        return self._badge

    @property
    def ui_scale(self) -> core.State[float | None]:
        return self._ui_scale

    def exit(self, exit_code: int = 0) -> None:
        self.exit_codes.append(exit_code)

    def set_theme(self, theme: str | core.Theme) -> None:
        self.themes.append(theme)

    def register_themes(self, themes: dict[str, core.Theme]) -> None:
        self.registry.update(themes)


class FakeWindow:
    """Implements ``WindowProtocol`` with recorded calls and live States."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self._is_open: core.State[bool] = core.State(True)
        self._is_visible: core.State[bool] = core.State(True)
        self._closed_event = asyncio.Event()

    def close(self) -> None:
        self.calls.append("close")
        self._is_open.value = False
        self._is_visible.value = False
        self._closed_event.set()

    def hide(self) -> None:
        self.calls.append("hide")
        self._is_visible.value = False

    def show(self) -> None:
        self.calls.append("show")
        self._is_visible.value = True

    def minimize(self) -> None:
        self.calls.append("minimize")

    def maximize(self) -> None:
        self.calls.append("maximize")

    def restore(self) -> None:
        self.calls.append("restore")

    def full_screen(self) -> None:
        self.calls.append("full_screen")

    def center(self) -> None:
        self.calls.append("center")

    def move_to(self, x: int, y: int) -> None:
        self.calls.append(f"move_to({x},{y})")

    def resize(self, width: int, height: int) -> None:
        self.calls.append(f"resize({width},{height})")

    @property
    def is_open(self) -> StateBase[bool]:
        return self._is_open

    @property
    def is_visible(self) -> StateBase[bool]:
        return self._is_visible

    @property
    def closed(self) -> Awaitable[None]:
        return self._wait_closed()

    async def _wait_closed(self) -> None:
        await self._closed_event.wait()


def _conforms_fake_app(app: FakeApp) -> nv.AppProtocol:
    return app


def _conforms_fake_window(window: FakeWindow) -> nv.WindowProtocol:
    return window


class ShellViewModel:
    """Commands window and app through the protocols it was built with."""

    def __init__(self, window: nv.WindowProtocol, app: nv.AppProtocol) -> None:
        self._window = window
        self._app = app

    def send_to_background(self) -> None:
        self._window.hide()

    def quit(self) -> None:
        self._app.exit()

    def apply_dark_mode(self) -> None:
        self._app.set_theme("dark")

    def show_unread(self, count: int) -> None:
        self._app.badge.value = count


def test_view_model_commands_the_window_without_a_tree() -> None:
    window = FakeWindow()

    ShellViewModel(window, FakeApp()).send_to_background()

    assert window.calls == ["hide"]
    assert window.is_visible.value is False


def test_view_model_commands_the_app_without_a_tree() -> None:
    app = FakeApp()
    vm = ShellViewModel(FakeWindow(), app)

    vm.apply_dark_mode()
    vm.show_unread(3)
    vm.quit()

    assert app.themes == ["dark"]
    assert app.badge.value == 3
    assert app.exit_codes == [0]


@pytest.mark.asyncio
async def test_view_model_awaits_window_closed() -> None:
    window = FakeWindow()

    task = asyncio.ensure_future(window.closed)
    await asyncio.sleep(0)
    assert not task.done()

    window.close()
    await task
    assert window.is_open.value is False
