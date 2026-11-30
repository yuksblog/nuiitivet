"""OS desktop integration, exposed as the ``Desktop`` namespace.

The ``Desktop`` class is a namespace, not something to instantiate — the same
convention as :class:`~nuiitivet.platform.file_dialog.FileDialog`. It scopes
APIs that talk to the operating system's desktop shell, keeping them visually
distinct from in-app concepts (an OS notification is not a ``Toast``, and
``Desktop.notify`` is not a ``State`` notification).
"""

from __future__ import annotations

import os

from .notification import notify as _notify
from .shell_open import open_path as _open_path


class Desktop:
    """Operating-system desktop integration: notifications, opening a path."""

    @staticmethod
    def notify(title: str, body: str = "") -> None:
        """Raise a desktop notification.

        Fire-and-forget: returns immediately, never raises, and is safe to
        call from an event handler or a worker thread alike. Failures are
        logged once per process instead of surfacing — a notification must
        never take the app down. Delivery is best-effort: the OS may still
        suppress it (permissions, focus modes) without an error.

        Args:
            title: Headline of the notification.
            body: Text shown under the title; none when empty.
        """
        _notify(title, body)

    @staticmethod
    def open(path: str | os.PathLike[str]) -> None:
        """Open a file in its default app, or a folder in the file manager.

        Returns at once; the app opens on its own a moment later. A launch
        that fails after the return is logged, not raised. Safe to call from
        any thread. Does nothing in a browser.

        Args:
            path: The file or folder to open. A relative path is resolved
                against the current working directory.

        Raises:
            FileNotFoundError: ``path`` does not exist. Nothing is launched.
            OSError: The OS launcher is not installed: ``xdg-open`` on
                Linux, ``open`` on macOS.
        """
        _open_path(path)
