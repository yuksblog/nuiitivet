"""What ``Overlay.proxy(widget)`` returns."""

from __future__ import annotations

from typing import Any, Callable, Generic, TypeVar

from nuiitivet.transition.spec import TransitionSpec
from nuiitivet.widgeting.context_lookup import ContextProxy
from nuiitivet.widgeting.widget import Widget

from .overlay_handle import OverlayHandle, disposed_handle
from .overlay_position import OverlayPosition
from .protocols import OverlayProtocol

OverlayT = TypeVar("OverlayT", bound=OverlayProtocol)


class OverlayProxy(ContextProxy[OverlayT], Generic[OverlayT]):
    """Forwards :class:`~nuiitivet.overlay.protocols.OverlayProtocol` to the overlay of one widget.

    A call after the widget is unmounted shows nothing and closes nothing.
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
        After the widget is unmounted, the handle returned is already
        completed with ``OverlayDismissReason.DISPOSED``.
        """
        overlay = self._provider()
        if overlay is None:
            return disposed_handle()
        return overlay.show(
            content,
            passthrough=passthrough,
            dismiss_on_outside_tap=dismiss_on_outside_tap,
            dismiss_on_back=dismiss_on_back,
            passthrough_rect=passthrough_rect,
            backdrop=backdrop,
            timeout=timeout,
            position=position,
            transition=transition,
        )

    def close(self, value: Any = None, target: Widget | None = None) -> None:
        """Close an overlay entry, optionally with a result value.

        A close that meets an entry in its exit motion does nothing.

        Args:
            value: Result delivered to the awaiting caller.
            target: A widget inside the entry to close. Without it, the
                topmost entry closes, whatever its kind: a tooltip or a
                snackbar over a dialog closes instead of the dialog.
        """
        overlay = self._provider()
        if overlay is not None:
            overlay.close(value, target)
