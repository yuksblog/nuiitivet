"""Typed overlay surface for ViewModels."""

from __future__ import annotations

from typing import Any, Callable, Protocol

from nuiitivet.transition.spec import TransitionSpec
from nuiitivet.widgeting.widget import Widget

from .overlay_handle import OverlayHandle
from .overlay_position import OverlayPosition


class OverlayProtocol(Protocol):
    """The core overlay surface a ViewModel depends on.

    Core :class:`~nuiitivet.overlay.overlay.Overlay` offers no scenario-specific
    presentation APIs -- ``dialog``, ``snackbar``, and the sheets live on
    :class:`~nuiitivet.material.overlay.MaterialOverlay`. A ViewModel that only
    shows widgets with ``show`` and dismisses overlays can depend on this
    protocol; one that presents dialogs, sheets or snackbars should use
    ``nuiitivet.material.OverlayProtocol``
    (:class:`~nuiitivet.material.protocols.MaterialOverlayProtocol`), which
    extends this one.
    """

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
        position: OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[Any]:
        """Show content as an overlay entry.

        See :meth:`~nuiitivet.overlay.overlay.Overlay.show` for each parameter.
        """
        ...

    def close(self, value: Any = None, target: Widget | None = None) -> None:
        """Close an overlay entry, optionally with a result value.

        A close that meets an entry in its exit motion does nothing.

        Args:
            value: Result delivered to the awaiting caller.
            target: A widget inside the entry to close. Without it, the
                topmost entry closes, whatever its kind: a tooltip or a
                snackbar over a dialog closes instead of the dialog.
        """
        ...
