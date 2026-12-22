"""Material App entry point."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Optional, Union

from nuiitivet.material.theme.material_theme import MaterialThemeFactory
from nuiitivet.platform.tray import TrayIcon
from nuiitivet.runtime.app import App, ExitPolicy
from nuiitivet.runtime.window import Window


class MaterialApp(App):
    """Material Design application runner.

    Takes its main window as the first argument and supplies the Material
    default theme. Through the public surface the window is a
    :class:`~nuiitivet.material.window.MaterialWindow`:
    ``nv.App(nv.Window(content=...))``. Secondary windows are constructed
    with ``nv.Window(...)`` and shown with ``window.open()``.
    """

    def __init__(
        self,
        window: Window,
        *,
        theme: Optional[Any] = None,
        exit_policy: ExitPolicy = ExitPolicy.LAST_WINDOW_CLOSED,
        on_exit: Optional[Callable[[], None]] = None,
        icon: Optional[Union[str, Path]] = None,
        tray: Optional[TrayIcon] = None,
        ui_scale: Optional[float] = None,
    ) -> None:
        """Initialize a MaterialApp.

        Args:
            window: The main window, typically a
                :class:`~nuiitivet.material.window.MaterialWindow`.
            theme: The theme to install. Defaults to the light Material
                theme of the seed color ``#6750A4``.
            exit_policy: When :meth:`run` returns; see
                :class:`~nuiitivet.runtime.app.ExitPolicy`.
            on_exit: Called with no arguments, once, when the app's loop
                ends; see :meth:`~nuiitivet.runtime.app.App.run`.
            icon: Path to the app's icon image, shown in the Dock, on the
                taskbar and as the page's favicon; see
                :class:`~nuiitivet.runtime.app.App`.
            tray: A :class:`~nuiitivet.platform.tray.TrayIcon` to show while
                the app runs; see :attr:`TrayIcon.installed`.
            ui_scale: The initial value of
                :attr:`~nuiitivet.runtime.app.App.ui_scale`, ``None`` for the
                OS scale.
        """
        if theme is None:
            theme = MaterialThemeFactory.light("#6750A4")

        super().__init__(
            window,
            theme=theme,
            exit_policy=exit_policy,
            on_exit=on_exit,
            icon=icon,
            tray=tray,
            ui_scale=ui_scale,
        )
