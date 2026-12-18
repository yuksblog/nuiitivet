"""OverlayEntry manages a single overlay widget."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Callable, Optional

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from nuiitivet.widgeting.widget import Widget


class OverlayEntry:
    """Represents a single overlay entry (dialog, toast, etc.).

    An overlay entry manages the lifecycle of a widget that should be
    displayed on top of other content. It uses a builder pattern to
    create the widget on demand.

    Example:
        def build_dialog():
            return BasicDialog(title="Confirm", message="Are you sure?")

        entry = OverlayEntry(builder=build_dialog)
    """

    def __init__(self, builder: Callable[[], Widget], *, on_dispose: Callable[[], None] | None = None):
        """Create an overlay entry.

        Args:
            builder: A function that returns a Widget to display.
            on_dispose: Optional callback invoked when the entry is disposed.
        """
        self.builder = builder
        self._on_dispose = on_dispose
        self._widget: Optional[Widget] = None
        self._content: Optional[Widget] = None
        self._is_disposed = False

    def build_widget(self) -> Widget:
        """Build and cache the widget.

        Returns:
            The widget to display in the overlay.
        """
        if self._widget is not None and getattr(self._widget, "_unmounted", False):
            self._widget = None
        if self._widget is None:
            self._widget = self.builder()
        return self._widget

    @property
    def content(self) -> Optional[Widget]:
        """The widget this entry is showing, **without building it**.

        This is the caller's content, not the composed layer that
        :meth:`build_widget` returns -- that one wraps the content in a backdrop
        and an input blocker, so ``isinstance(entry.content, ConfirmDialog)`` is
        the question an observer can actually answer.

        :meth:`Overlay.show` sets it before the entry is ever built, so a dialog,
        sheet or toast has it from the start. The low-level
        :meth:`Overlay.insert_entry` path has no content distinct from the
        entry's own build, so this is the already-built widget there, or ``None``
        before the first build.

        Reading it never builds. Asking what is open must not change what is on
        screen.
        """
        if self._content is not None:
            return self._content
        return self._widget

    def dispose(self) -> None:
        """Call ``on_dispose``, then unmount the widget this entry built.

        The second call does nothing. An ``on_dispose`` that raises is logged
        and reported to a test harness, and the widget still unmounts.
        """
        if self._is_disposed:
            return
        self._is_disposed = True

        if self._on_dispose is not None:
            try:
                self._on_dispose()
            except Exception as exc:
                exception_once_per_exc(
                    logger, "overlay_entry_on_dispose_exc", "OverlayEntry on_dispose callback raised"
                )
                report_contained(exc, owner=type(self).__name__, site="on_dispose")
        if self._widget is not None:
            if hasattr(self._widget, "unmount"):
                try:
                    self._widget.unmount()
                except Exception:
                    exception_once(
                        logger,
                        f"overlay_entry_widget_unmount_exc:{type(self._widget).__name__}",
                        "OverlayEntry widget.unmount raised (widget=%s)",
                        type(self._widget).__name__,
                    )
        self._widget = None
        self._content = None
