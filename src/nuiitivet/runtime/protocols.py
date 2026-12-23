"""Typed App and Window surfaces for ViewModels."""

from __future__ import annotations

from typing import TYPE_CHECKING, Awaitable, Protocol

if TYPE_CHECKING:
    from nuiitivet.observable.protocols import MutableStateBase, StateBase
    from nuiitivet.theme.theme import Theme


class AppProtocol(Protocol):
    """The application surface a ViewModel depends on.

    Annotate the app a ViewModel receives with this protocol so the ViewModel
    stays independent of the runtime. The widget that builds the ViewModel
    passes ``App.proxy(self)`` to its constructor::

        class SettingsViewModel:
            def __init__(self, app: AppProtocol) -> None:
                self._app = app

            def apply_dark_mode(self) -> None:
                self._app.set_theme("dark")

    ``App.of(context)`` returns the running app typed as this protocol, and a
    hand-written fake needs only these members -- no widget tree and no
    event loop.
    """

    def exit(self, exit_code: int = 0) -> None:
        """Exit the application: close every window and stop the loop.

        An ``exit_code`` other than ``0`` becomes the process exit status.
        """
        ...

    def set_theme(self, theme: "str | Theme") -> None:
        """Switch the app-wide theme: a registered name, ``"light"`` /
        ``"dark"``, or a :class:`~nuiitivet.theme.theme.Theme` instance.

        Called off the UI thread, the switch happens on the UI thread at the
        clock's next tick."""
        ...

    def register_themes(self, themes: "dict[str, Theme]") -> None:
        """Register named themes for later :meth:`set_theme` calls by name."""
        ...

    @property
    def badge(self) -> "MutableStateBase[int | str | None]":
        """The badge on the app's Dock or taskbar icon: a count, a short
        text, or ``None`` for no badge."""
        ...

    @property
    def ui_scale(self) -> "MutableStateBase[float | None]":
        """Device pixels per logical pixel in every window, or ``None`` to
        follow the OS."""
        ...


class WindowProtocol(Protocol):
    """The window surface a ViewModel depends on.

    Annotate the window a ViewModel receives with this protocol so it can
    command its window -- close it, hide it, resize it -- without holding the
    full :class:`~nuiitivet.runtime.window.Window`. The widget that builds the
    ViewModel passes ``Window.proxy(self)`` to its constructor::

        class LauncherViewModel:
            def __init__(self, window: WindowProtocol) -> None:
                self._window = window

            def send_to_background(self) -> None:
                self._window.hide()

    ``Window.of(context)`` returns an object satisfying it, and a fake needs
    only these members. The window operations, :meth:`minimize` to
    :meth:`resize`, do nothing while the OS window does not exist: before the
    loop realizes it, after it is closed, and in the browser.
    """

    def close(self) -> None:
        """Close the window permanently."""
        ...

    def hide(self) -> None:
        """Hide the window without closing it; :meth:`show` brings it back."""
        ...

    def show(self) -> None:
        """Show the window and bring it to the front, focused."""
        ...

    def minimize(self) -> None:
        """Minimize the window."""
        ...

    def maximize(self) -> None:
        """Maximize the window."""
        ...

    def restore(self) -> None:
        """Restore the window from maximized/minimized state."""
        ...

    def full_screen(self) -> None:
        """Request full screen mode."""
        ...

    def center(self) -> None:
        """Center the window on its screen."""
        ...

    def move_to(self, x: int, y: int) -> None:
        """Move the window to a specific position."""
        ...

    def resize(self, width: int, height: int) -> None:
        """Resize the window."""
        ...

    @property
    def is_open(self) -> "StateBase[bool]":
        """State open state: ``True`` between open and close."""
        ...

    @property
    def is_visible(self) -> "StateBase[bool]":
        """State visibility: ``False`` from :meth:`hide` to :meth:`show`."""
        ...

    @property
    def closed(self) -> Awaitable[None]:
        """An awaitable that resolves once the window has closed."""
        ...
