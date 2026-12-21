"""Typed Material overlay surface for ViewModels."""

from __future__ import annotations

from typing import Any, Literal, Protocol

from nuiitivet.material.overlay import WhileLoading
from nuiitivet.material.snackbar import Snackbar
from nuiitivet.overlay.overlay_handle import OverlayHandle
from nuiitivet.overlay.overlay_position import OverlayPosition
from nuiitivet.overlay.protocols import OverlayProtocol
from nuiitivet.transition.spec import TransitionSpec
from nuiitivet.widgeting.widget import Widget


class MaterialOverlayProtocol(OverlayProtocol, Protocol):
    """The Material overlay surface a ViewModel depends on.

    Exported as ``nuiitivet.material.OverlayProtocol``, mirroring how
    ``nuiitivet.material.Overlay`` names
    :class:`~nuiitivet.material.overlay.MaterialOverlay`. Annotate an injected
    overlay with it so the ViewModel presents content without owning widgets::

        class ItemViewModel:
            def __init__(self, overlay: nv.OverlayProtocol) -> None:
                self._overlay = overlay

            async def delete(self) -> None:
                await self._overlay.dialog(BasicDialogIntent(title="Delete?"))

    Prefer passing intents rather than widgets: ``dialog``, ``loading`` and
    the sheet methods resolve them through the overlay's intent resolver,
    keeping widget construction in the View layer. Each method takes the
    parameters of the :class:`~nuiitivet.material.overlay.MaterialOverlay`
    method of the same name.
    """

    def dialog(
        self,
        dialog: Widget | Any,
        *,
        dismiss_on_outside_tap: bool = True,
        dismiss_on_back: bool = True,
        backdrop: bool = True,
        position: OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[Any]:
        """Display a modal dialog from a widget or an intent."""
        ...

    def snackbar(
        self,
        message: str | Snackbar,
        *,
        duration: float = 3.0,
        position: OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[None]:
        """Display a brief, non-blocking snackbar."""
        ...

    def loading(
        self,
        indicator: Widget | Any | None = None,
        *,
        passthrough: bool = True,
        dismiss_on_back: bool = False,
        backdrop: bool = False,
        position: OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[Any]:
        """Show a loading indicator and return a handle for manual dismissal."""
        ...

    def while_loading(
        self,
        indicator: Widget | Any | None = None,
        *,
        passthrough: bool = True,
        backdrop: bool = False,
        position: OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> WhileLoading:
        """Return a (sync or async) context manager that shows a loading indicator."""
        ...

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
        """Display a modal side sheet from a widget or an intent."""
        ...

    def bottom_sheet(
        self,
        sheet: Widget | Any,
        *,
        dismiss_on_outside_tap: bool = True,
        dismiss_on_back: bool = True,
        backdrop: bool = True,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[Any]:
        """Display a modal bottom sheet from a widget or an intent."""
        ...
