"""The application runtime: theme, event loop, exit policy, and windows.

``App`` owns no pixels of its own. Every per-window concern — the widget
tree, overlay, navigator, focus, rendering, the menu bar — lives on
:class:`~nuiitivet.runtime.window.Window`; the App is the process-wide
runtime that runs the loop, supplies the theme, and decides when the
application exits.
The window is constructed separately and passed in:
``App(Window(content=...))``.
"""

from __future__ import annotations

import functools
import inspect
import logging
import sys
import weakref
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Optional, Union

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc, warning_once
from nuiitivet.common.target import is_web
from nuiitivet.observable import State, runtime
from nuiitivet.platform.badge import BadgeBinding, BadgeValue, WindowHandle
from nuiitivet.platform.tray import TrayIcon
from nuiitivet.theme.manager import ThemeManager
from nuiitivet.theme.plain_theme import PlainTheme
from ..widgeting.callbacks import handler_batch, invoke_event_handler
from ..widgeting.context_lookup import find_app_scope, raise_if_premature_lookup
from ..widgeting.widget import Widget
from .proxy import AppProxy
from .renderer import RendererMode, parse_renderer_mode
from .threading import is_ui_thread
from .ui_scale import validate_ui_scale
from .window import Window

if TYPE_CHECKING:
    from nuiitivet.menubar.focus import MenuBarFocusCoordinator
    from nuiitivet.platform.single_instance import SingleInstance
    from nuiitivet.theme.theme import Theme

    from .protocols import AppProtocol


logger = logging.getLogger(__name__)


class ExitPolicy(Enum):
    """When ``App.run()`` returns.

    Attributes:
        LAST_WINDOW_CLOSED: The default — the app exits once no window
            remains open.
        MAIN_WINDOW_CLOSED: Closing the main window, the one passed to
            ``App(...)``, closes every other window and exits, regardless of
            what else is open.
        EXPLICIT: Only ``app.exit()`` exits; the app
            keeps running with zero open windows, so some window must be
            reopenable from app-held state.
    """

    LAST_WINDOW_CLOSED = "last_window_closed"
    MAIN_WINDOW_CLOSED = "main_window_closed"
    EXPLICIT = "explicit"


class AppScope(Widget):
    """Inherited widget that provides access to the App instance.

    Also the theme provider: ``Theme.of`` resolves against the nearest one of
    these. Theme changes are fanned out by the App itself (which owns the
    :class:`ThemeManager`) to every open window; this scope only serves reads.
    """

    def __init__(self, app: "App", child: Widget, *, key: Optional[str] = None) -> None:
        super().__init__(key=key)
        self.theme_manager = app._theme_manager
        self._app_ref = weakref.ref(app)
        self.add_child(child)

    @property
    def app(self) -> Optional["App"]:
        """The App this scope belongs to, or ``None`` once it has been collected.

        The App-scoped half of ``X.of(context)`` resolves through here — see
        :func:`nuiitivet.widgeting.context_lookup.find_app`.
        """
        return self._app_ref()

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        for child in self.children:
            child.layout(width, height)
            child.set_layout_rect(0, 0, width, height)


class App:
    """The application runtime.

    Takes its main :class:`Window` as the first argument —
    ``App(Window(content=...))`` — plus the app-level options ``theme`` and
    ``exit_policy``. Window-flavored options (``title``, ``width``, ``menu``,
    ...) belong to the :class:`Window`. Secondary windows are constructed
    with ``Window(...)`` and shown with ``window.open()`` while the app runs.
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
    ):
        """Initialize the App and open its main window.

        The window's tree is not built yet: :meth:`run` builds and mounts it
        inside the event loop, so ``on_mount`` code can start async work.

        Args:
            window: The main :class:`Window`.
            theme: Theme to install, app-wide.
            exit_policy: When :meth:`run` returns; see :class:`ExitPolicy`.
            on_exit: Called with no arguments, once, when the app's loop
                ends: the place to release what the app holds (disconnect
                a device, save settings). See :meth:`run` for when it runs.
            icon: Path to the app's icon image (PNG recommended). Shown in the
                Dock (macOS), on the window and its taskbar button (Windows),
                as the X11 window icon (Linux) and as the page's favicon (web),
                on every window the app opens. A file that cannot be read is
                logged once; the app runs with the platform's default icon.
            tray: A :class:`~nuiitivet.platform.tray.TrayIcon` to show while
                the app runs. Installed when :meth:`run` starts, removed when
                it returns; see :attr:`TrayIcon.installed` for whether the
                platform actually showed it.
            ui_scale: The initial value of :attr:`ui_scale`.

        Raises:
            TypeError: If ``ui_scale`` is not a number or ``None``, or if
                ``on_exit`` is not callable or is an ``async`` function.
            ValueError: If ``ui_scale`` is not positive and finite.
        """
        if not isinstance(window, Window):
            raise TypeError(
                "App() takes a Window as its first argument; wrap the content "
                "in one: App(Window(content=...))."
            )

        if theme is None:
            theme = PlainTheme.light()
        self._theme_manager = ThemeManager(initial=theme)
        self._theme_manager.on_change = self._on_theme_changed
        self._theme_registry: dict[str, Any] = {}

        self.exit_policy = exit_policy
        if on_exit is not None and not callable(on_exit):
            raise TypeError("App(on_exit=...) takes a function with no arguments.")
        if inspect.iscoroutinefunction(on_exit):
            # The asyncio loop has ended by the time it is called.
            raise TypeError("App(on_exit=...) cannot be async: it runs after the event loop has ended.")
        self._on_exit = on_exit
        if icon is not None and not isinstance(icon, (str, Path)):
            raise TypeError("App(icon=...) takes a path to an image file.")
        self._icon_path: Optional[Path] = Path(icon) if icon is not None else None
        if tray is not None and not isinstance(tray, TrayIcon):
            raise TypeError("App(tray=...) takes a TrayIcon.")
        self._tray = tray
        self._badge: State[BadgeValue] = State(None)
        self._badge_binding: Optional[BadgeBinding] = None
        self._single_instance: Optional["SingleInstance"] = None
        self._on_second_instance: Optional[Callable[[list[str], str], None]] = None
        self._ui_scale: State[Optional[float]] = State(validate_ui_scale(ui_scale))
        self._ui_scale.subscribe(self._on_ui_scale_changed)
        self._windows: list[Window] = []
        self._main_window: Window = window
        # False until the first build of the windows: before it, Window.open()
        # only registers the window, and the build mounts its tree.
        self._windows_built = False
        # Set by the running backend so a Window opened mid-run gets its OS
        # window immediately; ``None`` before run() (open() then does not
        # create the OS window, and run() realizes every open window).
        self._realize_window_hook: Optional[Callable[[Window], None]] = None
        # Dev-only seam: the dev runner installs per-window instrumentation
        # (comment mode, source jump, interaction recorder) through this; it runs once for
        # every window as it registers. ``None`` in production.
        self._instrument_window_hook: Optional[Callable[[Window], None]] = None
        # Dev-only seam, the counterpart of ``_instrument_window_hook``: runs
        # once for every tracked window as it unregisters, whatever the close
        # path (OS close, ``close()``, parent cascade). ``None`` in production.
        self._unregister_window_hook: Optional[Callable[[Window], None]] = None
        # macOS only: the global menu bar's focus coordinator
        # (``nuiitivet.menubar.focus``), created lazily by the first window
        # whose backend window comes up. ``None`` on other platforms.
        self._menubar_focus_coordinator: Optional["MenuBarFocusCoordinator"] = None
        self._event_loop: Any = None
        self._preferred_draw_fps: Optional[float] = None
        self._exiting = False
        self._exit_code = 0

        global _current_app_ref
        _current_app_ref = weakref.ref(self)

        window._attach_app(self)
        window.open()

    # --- Windows -------------------------------------------------------

    @property
    def windows(self) -> tuple[Window, ...]:
        """A snapshot of the currently open windows, in open order."""
        return tuple(self._windows)

    def _build_windows(self) -> None:
        """Build and mount the tree of every open window that has none, in open order.

        From then on :meth:`Window.open` builds at once. The backend calls it
        inside its event loop as :meth:`run` starts, before it creates the OS
        windows; a test harness calls it to mount the tree now.
        """
        self._windows_built = True
        for window in list(self._windows):
            if window._lifecycle_state == "open" and window._root is None:
                window._build_content()

    def _register_window(self, window: Window) -> None:
        """Track an opened window and report the change of visible windows.

        Call once the window is open, and when its tree is built, once that is
        mounted and its size resolved: a running loop realizes it at once,
        after the report.
        """
        if window not in self._windows:
            self._windows.append(window)
            instrument = self._instrument_window_hook
            if instrument is not None:
                try:
                    instrument(window)
                except Exception:
                    exception_once(logger, "app_instrument_window_exc", "Window instrumentation raised")
        # Before the OS window appears, so a dock_visibility="auto" tray restores the Dock icon first.
        try:
            self._window_visibility_changed()
        except Exception:
            exception_once(logger, "app_register_visibility_exc", "visibility change notify raised")
        hook = self._realize_window_hook
        if hook is not None:
            try:
                hook(window)
            except Exception:
                exception_once(logger, "app_realize_window_exc", "Realizing an opened window raised")

    def _unregister_window(self, window: Window) -> None:
        """Untrack a closed window and apply the exit policy."""
        try:
            self._windows.remove(window)
        except ValueError:
            pass
        else:
            hook = self._unregister_window_hook
            if hook is not None:
                try:
                    hook(window)
                except Exception:
                    exception_once(logger, "app_unregister_window_exc", "Window unregistration hook raised")
        if self._exiting:
            return
        if self.exit_policy is ExitPolicy.MAIN_WINDOW_CLOSED and window is self._main_window:
            self.exit()
        elif self.exit_policy is not ExitPolicy.EXPLICIT and not self._windows:
            self._stop_loop()

    # --- Context lookup ------------------------------------------------

    @staticmethod
    def of(context: Widget) -> "AppProtocol":
        """Return the running App, typed as its ViewModel-facing protocol.

        The declared type is :class:`~nuiitivet.runtime.protocols.AppProtocol`
        so callers in the widget tree depend only on the narrow surface
        (``exit``, ``set_theme``, ``register_themes``, ``badge``,
        ``ui_scale``). For a ViewModel, or in ``__init__``, use :meth:`proxy`.

        Args:
            context: The widget context.

        Returns:
            The App, as :class:`AppProtocol`.

        Raises:
            RuntimeError: If called before ``context`` is mounted (typically from
                ``__init__``), or if the widget is not attached to an App.
        """
        scope = find_app_scope(context)
        app = scope.app if scope is not None else None
        if app is None:
            raise_if_premature_lookup("App.of", context)
            raise RuntimeError("AppScope not found. Is the widget attached to an App?")
        return app

    @staticmethod
    def proxy(context: Widget) -> "AppProtocol":
        """Return a stand-in for the App that :meth:`of` resolves.

        Unlike :meth:`of` it can be called in ``__init__``, to hand the app to
        a ViewModel. Before ``context`` is mounted a call raises
        ``RuntimeError``. After it is unmounted, calls go to the app it was
        mounted in. It holds ``context`` and that app weakly. Once the app is
        gone, a call does nothing.

        Args:
            context: The widget to resolve from.

        Raises:
            RuntimeError: If called before ``super().__init__()``.
        """
        return AppProxy("App.proxy", context, App.of, keep=True)

    # --- Theme ---------------------------------------------------------

    def _on_theme_changed(self, _theme: "Theme") -> None:
        """Fan a theme change out to every open window.

        Widgets do not subscribe to the theme; they read it, and the read
        registers a dependency that is invalidated here, per window. See
        ``nuiitivet/theme/dependency.py``.
        """
        from nuiitivet.theme.dependency import invalidate_theme_readers

        for window in list(self._windows):
            root = window._root
            if root is not None:
                try:
                    invalidate_theme_readers(root)
                except Exception:
                    exception_once(logger, "app_theme_invalidate_readers_exc", "invalidate_theme_readers raised")
            # The window's clear colour is the Window's own, not a widget's, so
            # nothing marked it as a reader; refresh it when it is token-based.
            try:
                if window._background_uses_theme():
                    window._update_background_color()
            except Exception:
                exception_once(logger, "app_theme_background_exc", "Background update raised on theme change")
            try:
                window.invalidate()
            except Exception:
                exception_once(logger, "app_theme_invalidate_exc", "Window.invalidate raised on theme change")

    def set_theme(self, theme: "str | Theme") -> None:
        """Switch the app-wide theme.

        Called off the UI thread, the switch happens on the UI thread at the
        clock's next tick.

        Args:
            theme: A name registered via :meth:`register_themes`, or
                ``"light"`` / ``"dark"`` as built-in aliases, or a
                :class:`~nuiitivet.theme.theme.Theme` instance to apply
                directly without touching the registry.
        """
        from nuiitivet.theme.theme import Theme

        if isinstance(theme, Theme):
            theme_obj: Theme = theme
        else:
            # Look up by name; fall back to light/dark built-ins
            found = self._theme_registry.get(str(theme))
            if found is not None:
                theme_obj = found
            elif str(theme) == "dark":
                theme_obj = PlainTheme.dark()
            else:
                theme_obj = PlainTheme.light()
        if is_ui_thread():
            self._theme_manager.set_theme(theme_obj)
        else:
            runtime.clock.schedule_once(functools.partial(self._switch_theme_on_clock, theme_obj), 0)

    def _switch_theme_on_clock(self, theme: "Theme", _dt: float) -> None:
        self._theme_manager.set_theme(theme)

    def register_themes(self, themes: "dict[str, Theme]") -> None:
        """Register named themes so :meth:`set_theme` can refer to them by name.

        Args:
            themes: Mapping of name → :class:`~nuiitivet.theme.theme.Theme`
                to add to the registry.
        """
        self._theme_registry.update(themes)

    # --- Lifecycle -----------------------------------------------------

    def exit(self, exit_code: int = 0) -> None:
        """Exit the application: close every window, then stop the loop.

        ``on_exit`` runs once the loop has ended; see :meth:`run`.

        Args:
            exit_code: The process exit status. When it is not ``0``,
                :meth:`run` raises ``SystemExit`` with it once the loop has
                ended, and ``python -m nuiitivet.dev run`` exits with it.
                Only the first call counts.
        """
        if self._exiting:
            return
        self._exiting = True
        self._exit_code = int(exit_code)
        try:
            for window in list(reversed(self._windows)):
                try:
                    window.close()
                except Exception:
                    exception_once(logger, "app_exit_close_window_exc", "Closing a window on exit raised")
        finally:
            self._stop_loop()

    @property
    def exit_code(self) -> int:
        """The code the first :meth:`exit` call passed; ``0`` until then."""
        return self._exit_code

    @property
    def icon_path(self) -> Optional[Path]:
        """Path to the app's icon image, or ``None``."""
        return self._icon_path

    @property
    def tray(self) -> Optional[TrayIcon]:
        """The registered tray icon, or ``None``."""
        return self._tray

    def _install_tray(self) -> None:
        """Backend hook: install the tray icon once the loop is up."""
        if self._tray is not None:
            self._tray._install(self)

    def _uninstall_tray(self) -> None:
        """Backend hook: remove the tray icon when the loop stops."""
        if self._tray is not None:
            self._tray._uninstall()

    def request_single_instance_lock(
        self,
        name: str,
        *,
        on_second_instance: Optional[Callable[[list[str], str], None]] = None,
    ) -> bool:
        """Make this process the one running instance of the app ``name`` for the user.

        Call it before :meth:`run`, and exit when it returns ``False``::

            if not app.request_single_instance_lock("my-app"):
                sys.exit(0)
            app.run()

        A later launch that calls it with the same ``name`` gets ``False``.
        Its ``sys.argv`` and working directory are sent to this process
        first. Here, ``on_second_instance(argv, cwd)`` runs with them on the
        UI thread. Passing it hands the whole reaction to the app, raising a
        window included. Omitted, the main window is shown, or the first
        open window once the main window is closed: see :meth:`Window.show`.

        On macOS, opening the packaged ``.app`` again starts no second
        process: it, and a click on the Dock icon, run the same reaction,
        with ``[]`` and this process's working directory.

        The lock covers one user's session: another user, or on Windows
        another session of the same user, runs an instance of their own.
        It is held until :meth:`run` returns, so through ``on_exit``, or
        until the process exits when :meth:`run` never starts. A process
        that dies releases it. A launch that arrives before :meth:`run`
        starts its loop is handed on once the loop runs. When the running
        instance does not answer, because it is exiting, this launch takes
        the lock once it is free and the call returns ``True``. A second
        call with the same ``name`` returns ``True`` and replaces
        ``on_second_instance``.

        In a browser each tab is an app of its own: the call returns
        ``True`` and does nothing.

        Args:
            name: The app's name; launches with the same name share the lock.
            on_second_instance: Receives a later launch's ``argv`` and
                working directory.

        Returns:
            ``True`` when this process holds the lock; ``False`` when
            another process of the user holds it.

        Raises:
            TypeError: If ``name`` is not a string.
            ValueError: If ``name`` is empty.
            RuntimeError: If this App already holds the lock of another name.
            OSError: If the lock or the channel cannot be created.
        """
        if not isinstance(name, str):
            raise TypeError("request_single_instance_lock() takes the app's name as a string.")
        if not name:
            raise ValueError("request_single_instance_lock() needs a non-empty name.")
        if is_web():
            return True
        held = self._single_instance
        if held is not None and held.name != name:
            raise RuntimeError(f"This App already holds the single-instance lock {held.name!r}.")

        from nuiitivet.platform import single_instance

        instance = single_instance.acquire(name)
        if instance is None:
            if single_instance.send(name, list(sys.argv), single_instance.current_cwd()):
                return False
            # No answer: the holder may be exiting. Run as the one instance if its lock is free now.
            instance = single_instance.acquire(name)
            if instance is None:
                return False
        self._single_instance = instance
        self._on_second_instance = on_second_instance
        if self._event_loop is not None:
            self._install_single_instance()
        return True

    def _install_single_instance(self) -> None:
        """Backend hook: hand later launches to the app once the loop's clock is installed."""
        if self._single_instance is not None:
            self._single_instance.start(self._handle_second_instance)

    def _run_on_exit(self) -> None:
        """Backend hook: call ``on_exit`` once the loop has ended; what it raises is logged.

        Only the desktop runner calls it: under the dev runner too, and never in a browser.
        """
        handler = self._on_exit
        if handler is None:
            return
        # Called directly, not through invoke_event_handler: no frame waits on it, so the
        # dev session's slow-call timing would report a save at exit as a frozen UI.
        try:
            handler()
        except Exception as exc:
            exception_once_per_exc(logger, "app_on_exit_exc", "on_exit raised")
            report_contained(exc, owner="App", site="app_on_exit")

    def _uninstall_single_instance(self) -> None:
        """Backend hook: release the lock once the loop has stopped and ``on_exit`` has run, for the next launch."""
        instance, self._single_instance = self._single_instance, None
        if instance is not None:
            instance.close()

    def _handle_second_instance(self, argv: list[str], cwd: str) -> None:
        """Run ``on_second_instance`` in one batch, else show the main window."""
        handler = self._on_second_instance
        if handler is not None:
            with handler_batch(error_key="app_on_second_instance", owner_name="App"):
                invoke_event_handler(
                    handler,
                    argv,
                    cwd,
                    error_key="app_on_second_instance",
                    error_msg="on_second_instance raised",
                    owner_name="App",
                )
            return
        main = self._main_window
        window = main if main in self._windows else next(iter(self._windows), None)
        if window is None:
            warning_once(logger, "app_second_instance_no_window", "A later launch found no open window to show")
            return
        window.show()

    @property
    def badge(self) -> State[BadgeValue]:
        """The badge on the app's Dock or taskbar icon.

        Write a count or a short text to show it; ``None``, ``0`` or ``""``
        removes it. The badge shows while :meth:`run` runs: the Dock's red
        bubble on macOS, an overlay on the main window's taskbar button on
        Windows, the launcher count on Linux. Windows shows a count above 99
        as ``99+`` and the first three characters of a text; Linux shows a
        count only. A platform that cannot show the badge logs once.
        """
        return self._badge

    @property
    def ui_scale(self) -> State[Optional[float]]:
        """Device pixels per logical pixel in every window; ``None`` follows the OS.

        ``1.0`` draws one logical pixel on one device pixel. A write applies
        to the open windows at once: each keeps its device-pixel size, and
        its logical size changes. The web backend follows the browser's
        device pixel ratio.
        """
        return self._ui_scale

    def _on_ui_scale_changed(self, _value: Optional[float]) -> None:
        for window in tuple(self._windows):
            window._apply_ui_scale()

    def _install_badge(self, window_handle: WindowHandle) -> None:
        """Backend hook: show the badge once the loop is up.

        Args:
            window_handle: Returns the main window's native handle, or ``None``
                while it has none.
        """
        if self._badge_binding is None:
            self._badge_binding = BadgeBinding(self._badge, window_handle)
            self._badge_binding.install()

    def _uninstall_badge(self) -> None:
        """Backend hook: remove the badge when the loop stops."""
        binding, self._badge_binding = self._badge_binding, None
        if binding is not None:
            binding.uninstall()

    def _visible_window_count(self) -> int:
        """How many open windows are currently visible (hidden ones excluded)."""
        return sum(
            1
            for w in self._windows
            if w._lifecycle_state == "open" and bool(w.is_visible.value)
        )

    def _window_visibility_changed(self) -> None:
        """A window was shown, hidden, opened, or closed.

        Feeds the tray's ``dock_visibility="auto"`` policy (macOS: Dock icon
        only while some window is visible), and shows the badge again: a
        window shown again has a new taskbar button on Windows. Call it for a
        window shown or opened before its OS window appears, so the Dock icon
        is restored first.
        """
        if self._tray is not None:
            self._tray._refresh_dock(self._visible_window_count())
        if self._badge_binding is not None:
            self._badge_binding.refresh()

    def _stop_loop(self) -> None:
        # Never *imports* the backend: if pyglet was never loaded there is no
        # loop to stop (offscreen rendering, tests).
        if "pyglet" not in sys.modules:
            return
        try:
            import pyglet

            pyglet.app.exit()
        except ImportError:
            pass
        except Exception:
            exception_once(logger, "app_exit_exc", "Failed to exit application")

    def set_draw_fps(self, fps: Optional[float]) -> None:
        """Update the preferred draw FPS for the interactive loop."""
        if fps is not None:
            try:
                fps = float(fps)
            except Exception:
                raise ValueError("fps must be convertible to float or None") from None
            if fps <= 0:
                fps = None
        self._preferred_draw_fps = fps
        loop = self._event_loop
        if loop is not None:
            try:
                loop.set_draw_fps(fps)
            except Exception:
                exception_once(logger, "app_set_draw_fps_exc", "Event loop set_draw_fps raised")

    def render_to_png(self, path: str) -> None:
        """Render the main window to a PNG file.

        The headless counterpart of :meth:`run`. Other windows render through
        their own :meth:`Window.render_to_png`, which says what a render
        before :meth:`run` does to the tree.
        """
        self._main_window.render_to_png(path)

    def run(self, draw_fps: Optional[float] = None, *, renderer: RendererMode = "auto"):
        """Run the application on the platform's backend.

        Starts the event loop. Inside it, builds and mounts the tree of every
        open :class:`Window`, so ``on_mount`` code can start async work, then
        creates each OS window. Returns when the exit policy says so (see
        :class:`ExitPolicy`).

        Args:
            draw_fps: Upper-bound frame-rate throttle. ``None`` (the default)
                draws purely on demand — a clean widget tree produces zero
                frames. A positive value caps the frame rate but still only
                draws when something has invalidated; it is a throttle, not a
                mandate to draw every frame.
            renderer: Renderer selection.

                - ``"auto"`` (default): try the GPU and silently fall back to
                  software (raster) rendering when it is unavailable.
                - ``"gpu"``: require the GPU; raise :class:`RendererError` if
                  the GPU backend cannot be initialized or a GPU frame fails to
                  render.
                - ``"cpu"``: always render in software; the GPU is never
                  touched. A raster frame that cannot be presented raises
                  :class:`RendererError`.

                For GPU-less, software-GL, or remote environments (with a
                display) prefer ``"cpu"``. Truly headless environments cannot
                use ``run()`` at all — render offscreen via
                :meth:`render_to_png`.

        When launched under ``python -m nuiitivet.dev`` (hot reload), this
        method does **not** block. It hands the App and the main window's root
        factory to the active dev session and returns; the dev runner then
        drives the real event loop, file watching, and reloads. In production
        (no dev session) it blocks on the pyglet loop as usual.

        In a browser the method starts the frame loop and returns as well: the
        browser's event loop drives the app, and ``draw_fps`` and ``renderer``
        have no effect.

        Release what the app holds in ``App(on_exit=...)``, not in code after
        ``run()``: under the dev runner that code runs at startup. ``on_exit``
        runs once, on the UI thread, when the loop ends, there and in
        production alike: on the exit policy, :meth:`exit`, Cmd+Q, the Dock's
        Quit or a logout on macOS, a dev runner ``restart``, and the loop
        ending with an exception. It runs after the windows have closed and
        before the single-instance lock is released and ``run()`` returns.
        A hot reload does not run it, nor a process that is killed, nor a
        browser. What it raises is logged, and the exit goes on.

        Raises:
            SystemExit: Once the loop has ended, when :meth:`exit` was called
                with an ``exit_code`` other than ``0``; the process exits
                with that status unless the caller catches it.
            RuntimeError: In a child process of a function marked
                ``@worker(process=True)``: the script calls ``run()`` outside
                ``if __name__ == "__main__":``, or a frozen app does not call
                ``multiprocessing.freeze_support()`` first.
        """
        if not is_web():
            from nuiitivet.remote.process import refuse_app_in_child

            refuse_app_in_child()

        resolved_renderer = parse_renderer_mode(renderer)

        from nuiitivet.remote.worker import warm_pool

        warm_pool()

        if is_web():
            from ..backends.web.runner import run_app as run_web_app

            run_web_app(self)
            return

        # Hot-reload handoff: if the dev runner installed a session, give it the
        # App + factory and return without blocking. See nuiitivet.dev.
        try:
            from nuiitivet.dev import current_dev_session
        except Exception:
            current_dev_session = None  # type: ignore[assignment]
        if current_dev_session is not None:
            session = current_dev_session()
            if session is not None:
                session.attach(
                    app=self,
                    root_factory=self._main_window._root_factory,
                    draw_fps=draw_fps,
                    renderer=resolved_renderer,
                )
                return

        from ..backends.pyglet.runner import run_app

        run_app(self, draw_fps=draw_fps, renderer=resolved_renderer)
        if self._exit_code != 0:
            sys.exit(self._exit_code)


# Process-global current App, resolved by ``Window.open()`` for windows that
# were constructed standalone. One App per process is the operating
# assumption; a newer App simply supersedes an older one (tests construct
# many Apps sequentially).
_current_app_ref: "weakref.ref[App] | None" = None


def current_app() -> Optional[App]:
    """Return the most recently constructed App, or ``None``."""
    ref = _current_app_ref
    return ref() if ref is not None else None
