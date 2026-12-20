"""Input routing helpers for widgets."""

from __future__ import annotations

import logging

from nuiitivet.common.logging_once import exception_once
from nuiitivet.observable import batch
from nuiitivet.input.events import FileDropEvent
from nuiitivet.input.pointer import PointerEvent, PointerEventType


_logger = logging.getLogger(__name__)


class InputHubMixin:
    """Delivers pointer, scroll and file-drop events to a widget's handlers.

    Keys, text and focus reach a widget through its ``FocusNode``, not here.
    """

    # --- Pointer delivery --------------------------------------------------
    def dispatch_pointer_event(self, event: PointerEvent) -> bool:
        """Offer ``event`` to this widget's handlers; return whether it was taken.

        A scroll goes to ``on_scroll_event`` first, then to ``on_pointer_event``.
        The derivations the event's State writes reach recompute once it is handled.
        """
        with batch():
            if event.type == PointerEventType.SCROLL and self.on_scroll_event(event):
                return True
            return bool(self.on_pointer_event(event))

    def on_pointer_event(self, event: PointerEvent) -> bool:  # pragma: no cover - default no-op
        return False

    def keeps_focus_on_press(self) -> bool:
        """Whether a press on this widget or inside it leaves the focus where it is.

        The window's press dispatch asks the pressed widget and each of its
        ancestors. A press that focuses nothing clears the focus elsewhere; in
        here it does not. A node the press focuses still takes the focus.
        """
        return False

    def _hit_is_interactive(self) -> bool:
        """Whether this widget handles pointer/scroll input, so hit-testing catches it.

        Drives the ``auto`` hit-test default: a widget is interactive
        when it overrides ``on_pointer_event`` / ``on_scroll_event``. This keeps
        low-level input widgets (e.g. scrollables) and modifier-attached handlers
        catching even when they paint nothing themselves.
        """
        cls = type(self)
        if cls.on_pointer_event is not InputHubMixin.on_pointer_event:
            return True
        return cls.on_scroll_event is not InputHubMixin.on_scroll_event

    def on_scroll_event(self, event: PointerEvent) -> bool:  # pragma: no cover - default no-op
        return False

    # --- File-drop delivery -------------------------------------------------
    def dispatch_file_drop_event(self, event: FileDropEvent) -> bool:
        with batch():
            return bool(self.on_file_drop_event(event))

    def on_file_drop_event(self, event: FileDropEvent) -> bool:  # pragma: no cover - default no-op
        return False

    def capture_pointer(self, event: PointerEvent) -> bool:
        """Send the later events of ``event``'s pointer to this widget; return whether it captured.

        A widget unmounted, or in its unmount, captures nothing.

        Args:
            event: The event whose pointer is captured.
        """
        # The unmount cancels the captures before its last hooks run.
        if getattr(self, "_unmounting", False) or getattr(self, "_unmounted", False):
            return False
        manager = self._pointer_manager()
        if manager is None:
            return False
        try:
            manager.capture(self, event)
            return True
        except Exception:
            exception_once(
                _logger,
                "widget_input_capture_pointer_exc",
                "Failed to capture pointer",
            )
            return False

    def release_pointer(self, pointer_id: int) -> bool:
        manager = self._pointer_manager()
        if manager is None:
            return False
        try:
            return bool(manager.release(pointer_id, self))
        except Exception:
            exception_once(
                _logger,
                "widget_input_release_pointer_exc",
                "Failed to release pointer: pointer_id=%s",
                pointer_id,
            )
            return False

    def cancel_pointer(self, pointer_id: int) -> None:
        manager = self._pointer_manager()
        if manager is None:
            return
        try:
            manager.cancel(pointer_id)
        except Exception:
            exception_once(
                _logger,
                "widget_input_cancel_pointer_exc",
                "Failed to cancel pointer: pointer_id=%s",
                pointer_id,
            )

    # --- Helpers -----------------------------------------------------------
    def _pointer_manager(self):  # pragma: no cover - helper
        app = getattr(self, "_app", None)
        if app is None:
            return None
        return getattr(app, "_pointer_capture_manager", None)
