"""Typed overlay surface for ViewModels."""

from __future__ import annotations

from typing import Any, Protocol

from nuiitivet.widgeting.widget import Widget


class OverlayProtocol(Protocol):
    """The core overlay surface a ViewModel depends on.

    Core :class:`~nuiitivet.overlay.overlay.Overlay` offers no scenario-specific
    presentation APIs -- ``dialog``, ``snackbar``, and the sheets live on
    :class:`~nuiitivet.material.overlay.MaterialOverlay`. A ViewModel that only
    dismisses overlays can depend on this protocol; one that presents them
    should use ``nuiitivet.material.OverlayProtocol``
    (:class:`~nuiitivet.material.protocols.MaterialOverlayProtocol`), which
    extends this one.
    """

    def close(self, value: Any = None, target: Widget | None = None) -> None:
        """Close an overlay entry, optionally with a result value.

        Args:
            value: Result delivered to the awaiting caller.
            target: A widget inside the entry to close. Without it, the
                topmost entry closes, whatever its kind: a tooltip or a
                snackbar over a dialog closes instead of the dialog.
        """
        ...
