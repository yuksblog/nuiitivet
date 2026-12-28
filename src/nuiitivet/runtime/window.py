"""The ``Window`` type: one OS window, its widget tree, and its services.

A ``Window`` is constructed as a model (no OS window, no mounted tree),
realized by :meth:`Window.open`, and destroyed by :meth:`Window.close` — one
object is one window lifetime. It is also the host object widget trees mount
against: focus, pointer dispatch, rendering, overlay/navigator ownership, and
the menu bar all live here, per window. The application-wide runtime (theme,
event loop, exit policy, app-scoped intents) is
:class:`nuiitivet.runtime.app.App`.
"""

import ctypes
import functools
import itertools
import logging
import os
import sys
import time
import traceback
import weakref
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Callable, Iterator, Optional, Sequence, Tuple, TypeVar, cast

from ..widgeting.callbacks import spawn_task
from ..widgeting.view_model import flush_view_model_stops
from ..widgeting.context_lookup import find_provider, raise_if_premature_lookup
from ..widgeting.widget import Widget
from .pointer import PointerCaptureManager
from .proxy import WindowProxy
from .renderer import RendererError
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.input.pointer import PointerEvent, PointerEventType, PointerType
from ..widgeting.frame_start import run_frame_queues
from ..widgeting.shown import flush_shown_changes, shown_changes_waiting, takes_input

from ..rendering.skia import make_raster_surface, require_skia, rgba_to_skia_color, save_png
from nuiitivet.observable import State, batch
from nuiitivet.theme.plain_theme import PlainColorRole
from nuiitivet.theme.resolver import resolve_color_to_rgba
from nuiitivet.theme.types import ColorSpec
from ..widgets.interaction import (
    FocusNode,
    FocusScope,
    FocusSource,
    FocusTraversalBlocker,
    InteractionHostMixin,
    InteractionNode,
    ShortcutNode,
    one_stop_per_group,
)
from nuiitivet.input.shortcut import ShortcutBinding, ShortcutScope, produces_text
from nuiitivet.platform.ime import IMEManager
from .semantics_tree import SemanticsTree, build_semantics_tree, perform_semantics_action
from ..widgets.semantics import SemanticsAction
from .intent_dispatch import IntentTargets
from .shortcut_dispatch import is_foreground, is_self_or_descendant
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import debug_once, exception_once, exception_once_per_exc, warning_once
from .app_events import (
    dispatch_file_drop as _dispatch_file_drop_fn,
    dispatch_mouse_motion as _dispatch_mouse_motion_fn,
    dispatch_mouse_press as _dispatch_mouse_press_fn,
    dispatch_mouse_release as _dispatch_mouse_release_fn,
    dispatch_mouse_scroll as _dispatch_mouse_scroll_fn,
    sync_mouse_cursor as _sync_mouse_cursor_fn,
)
from .chrome import OSChrome, CustomChrome
from .title_bar import WindowDragArea
from nuiitivet.observable.protocols import Disposable, StateBase
from .window_sizing import (
    WindowPositionLike,
    WindowSizingLike,
    parse_window_position,
    parse_window_sizing,
)
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.layout_utils import has_pending_layout, layout_frame
from nuiitivet.layout.scroll_viewport import reveal_widget

if TYPE_CHECKING:
    from nuiitivet.menubar.model import MenuBar
    from nuiitivet.navigation.navigator import Navigator
    from nuiitivet.overlay.overlay import Overlay
    from nuiitivet.runtime.app import App
    from nuiitivet.runtime.protocols import WindowProtocol
    from nuiitivet.theme.manager import ThemeManager


logger = logging.getLogger(__name__)

_UNSET = object()

# How many of the nodes the focus left between two trap syncs the window keeps.
_FOCUS_LEFT_KEPT = 8

# Source of :attr:`Window.id` values; process-wide so ids stay unique across
# every App an interpreter creates.
_window_ids = itertools.count(1)

# A root factory is any zero-argument callable returning the root Widget. Passing
# a factory (rather than a Widget instance) is what enables hot reload: the dev
# runner re-invokes it to rebuild the tree after a module reload. A bare Widget
# subclass qualifies (``Window(content=CounterApp)``), as does a function or lambda.
RootFactory = Callable[[], Widget]

_Method = TypeVar("_Method", bound=Callable[..., Any])
_NodeT = TypeVar("_NodeT", bound=InteractionNode)


def _batched(method: _Method) -> _Method:
    """Run ``method``, a whole input event, in one batch.

    The derivations the event's State writes reach recompute once, after
    every handler the event runs, the focus change it causes included. They
    also recompute when it raises.
    """

    @functools.wraps(method)
    def run(*args: Any, **kwargs: Any) -> Any:
        with batch():
            return method(*args, **kwargs)

    return cast(_Method, run)


def _under_dev_session() -> bool:
    """True when the process runs under ``python -m nuiitivet.dev``."""
    try:
        from nuiitivet.dev import current_dev_session
    except ImportError:
        return False
    return current_dev_session() is not None


# NOTE: compatibility wrapper removed. Use `resolve_color_to_rgba` from
# `nuiitivet.theme.resolver` to resolve theme ColorRole/ColorLike values to
# an (r,g,b,a) tuple. The app stores a primitive (RGBA tuple) or a
# backend-specific color object (converted below) in `_background_color`.


class WindowScope(Widget):
    """Inherited widget that provides access to the owning :class:`Window`.

    Every window's root is wrapped in one of these (inside the app-wide
    ``AppScope``), so ``Window.of(context)`` — and the window-scoped fallback
    of ``Overlay.of`` / ``Navigator.of`` — resolves to the window the context
    belongs to, never to a process-wide default.
    """

    def __init__(self, window: "Window", child: Widget, *, key: "str | None" = None) -> None:
        super().__init__(key=key)
        self._window_ref = weakref.ref(window)
        self.add_child(child)

    @property
    def window(self) -> Optional["Window"]:
        """The Window this scope belongs to, or ``None`` once collected."""
        return self._window_ref()

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        for child in self.children:
            child.layout(width, height)
            child.set_layout_rect(0, 0, width, height)


class _TreeNotBuiltError(RuntimeError, AttributeError):
    """``Window.root`` read before the tree is built.

    An ``AttributeError`` too, so ``getattr(window, "root", None)`` still
    answers ``None`` for a window with no tree.
    """


@dataclass(frozen=True)
class _ContentRoot:
    """A built-but-not-installed content root and the pieces it is made of.

    Built by :meth:`Window._build_root_navigation_stack` and installed by
    :meth:`Window._commit_content_root`. The navigator and overlay travel with
    the widget so the Window can adopt them *at commit time*: a hot reload that
    builds successfully but fails to commit must leave the Window pointing at
    the tree that is still on screen, not at an orphan that was never mounted.
    """

    widget: Widget
    navigator: "Navigator"
    overlay: "Overlay"
    initial_route_widget: Widget | None


class Window:
    """One OS window: its widget tree, services, and lifecycle.

    Construction builds a model only — no OS window, no mounted tree.
    :meth:`open` opens it (and registers it with the
    :class:`~nuiitivet.runtime.app.App`); :meth:`close` destroys it. One
    object is one window lifetime: a closed Window is finished, and showing
    the same content again means constructing a new one. State that must
    survive a window lives in app-layer States passed into the content.
    """

    # The wrapped, mounted root tree. Assigned by :meth:`_build_content` (and
    # swapped by the hot-reload commit); ``None`` until the tree is built.
    _root: Optional[Widget] = None

    @property
    def root(self) -> Widget:
        """The window's mounted tree: the content inside the chrome and the scopes.

        Raises:
            RuntimeError: If the tree is not built yet. ``app.run()`` builds
                it inside the event loop; reading it between ``App()`` and
                ``run()`` is too early.
        """
        root = self._root
        if root is None:
            raise _TreeNotBuiltError(
                "Window has no widget tree yet: app.run() builds it inside the event loop. "
                "Read it from on_mount, an event handler, or a test harness."
            )
        return root

    @root.setter
    def root(self, widget: Widget) -> None:
        self._root = widget

    # Set when a CustomChrome is in use (see :meth:`_wrap_with_chrome_and_scope`).
    _window_drag_area: Optional[WindowDragArea] = None

    # Whether this OS window currently holds the OS focus; maintained by the
    # backend through :meth:`_set_os_active`.
    _os_active: bool

    # The Window's own navigation layers, adopted in :meth:`_commit_content_root`.
    # These are what ``Navigator.of`` / ``Overlay.of`` fall back to, so they are
    # per-Window state and never a process-wide global.
    _navigator: Optional["Navigator"] = None
    _overlay: Optional["Overlay"] = None

    @property
    def navigator(self) -> "Navigator":
        """This window's root :class:`~nuiitivet.navigation.Navigator`.

        Raises:
            RuntimeError: If the window's tree is not built yet; see :attr:`root`.
        """
        if self._navigator is None:
            raise RuntimeError("Window has no navigator yet: app.run() builds its tree inside the event loop.")
        return self._navigator

    @property
    def overlay(self) -> "Overlay":
        """This window's root :class:`~nuiitivet.overlay.Overlay`.

        Raises:
            RuntimeError: If the window's tree is not built yet; see :attr:`root`.
        """
        if self._overlay is None:
            raise RuntimeError("Window has no overlay yet: app.run() builds its tree inside the event loop.")
        return self._overlay

    @property
    def menu(self) -> "MenuBar | None":
        """The menu bar model the window was made with, or ``None``.

        It stays the same for the window's life. Its entries change through the
        States given to :class:`~nuiitivet.menubar.MenuBar` and
        :class:`~nuiitivet.menus.MenuEntry`.
        """
        return self._menubar_controller.model

    def _on_window_created(self) -> None:
        """Backend hook: the OS window exists now.

        Attaches platform integrations that need a live window — today the
        menu bar's platform bridge (the macOS global menu bar, which follows
        the focused window; see ``nuiitivet.menubar.focus``).
        """
        self._menubar_controller.install_platform_bridge()

    @property
    def ime(self) -> IMEManager:
        """This window's IME geometry (cursor rect and window location).

        One instance per window, so two windows never race each other's
        candidate-window positioning.
        """
        return self._ime

    @_batched
    def _set_os_active(self, active: bool) -> None:
        """Backend hook: this OS window gained or lost the OS focus.

        Maintains :attr:`_os_active` and lets the macOS menu bar coordinator
        follow the focus. On focus loss a pending IME composition is committed
        (the backend separately discards the OS-side conversation), so the
        window's text field is settled while another window types. Called from
        the backend's activate/deactivate events, on the UI thread. It runs in
        one batch, as an input event does: the field's ``on_change`` sees the
        committed text once.
        """
        active = bool(active)
        if self._os_active == active:
            return
        self._os_active = active
        if not active:
            self._commit_ime_composition()
        self._menubar_controller.os_focus_changed(active)

    def _commit_ime_composition(self) -> bool:
        """Commit a pending IME composition on the focused node. Returns whether there was one.

        The provisional text of a half-converted composition is kept as
        committed text — matching what native fields do when their window
        loses focus — rather than dropped. A widget that has left the tree
        writes nothing: the app may have cleared its State since.
        """
        node = self._focused_node
        if node is None or self._has_left_the_tree(node):
            return False
        handler = getattr(node, "handle_ime_commit_event", None)
        if handler is None:
            return False
        try:
            return bool(handler())
        except Exception:
            exception_once(
                logger,
                "app_focused_node_ime_commit_exc",
                "Focused node IME commit raised",
            )
            return False

    def _end_ime_composition(self, successor: Optional[FocusNode]) -> None:
        """End the focused node's composition, here and at the OS, before the focus moves to ``successor``.

        A text input also calls it, with ``None``, before the pointer moves its caret.

        Where the OS side cannot be dropped, the input method goes on: in a
        ``successor`` that takes its text, which the text then goes to, else in
        this node once it is focused again.
        """
        node = self._focused_node
        if node is None:
            return
        gone = self._has_left_the_tree(node)
        sink = self._ime_discard_sink
        if sink is None:
            if not gone and successor is not None and successor.takes_ime_composition:
                self._dispatch_ime_composition("", 0, 0)
        elif self._commit_ime_composition() or gone:
            sink()

    @staticmethod
    def _has_left_the_tree(node: FocusNode) -> bool:
        owner = node.owner
        return isinstance(owner, Widget) and owner._unmounted

    @staticmethod
    def _resolve_window_sizing(spec: WindowSizingLike, *, preferred: int, fallback: int) -> int:
        sizing = parse_window_sizing(spec)
        if sizing.kind == "fixed":
            value = int(sizing.value)
            if value <= 0:
                raise ValueError("window sizing must be positive")
            return value

        if sizing.kind == "auto":
            resolved = int(preferred) if int(preferred) > 0 else int(fallback)
            return max(1, resolved)

        raise ValueError(f"Unsupported window sizing kind: {sizing.kind!r}")

    @staticmethod
    def of(context: Widget) -> "Window":
        """Return the Window whose tree contains ``context``.

        The returned object is the same ``Window`` the opener holds. For a
        ViewModel, or in ``__init__``, use :meth:`proxy`.

        Args:
            context: The widget context.

        Returns:
            The owning Window.

        Raises:
            RuntimeError: If called before ``context`` is mounted (typically
                from ``__init__``), or if the widget is not attached to a
                Window.
        """
        scope = find_provider(context, WindowScope)
        window = scope.window if scope is not None else None
        if window is None:
            raise_if_premature_lookup("Window.of", context)
            raise RuntimeError("WindowScope not found. Is the widget attached to a Window?")
        return window

    @staticmethod
    def proxy(context: Widget) -> "WindowProtocol":
        """Return a stand-in for the Window that :meth:`of` resolves.

        Unlike :meth:`of` it can be called in ``__init__``, to hand the window
        to a ViewModel. Before ``context`` is mounted a call raises
        ``RuntimeError``. After it is unmounted, calls go to the window it was
        mounted in. It holds ``context`` and that window weakly. Once the
        window is gone, a call does nothing.

        Args:
            context: The widget to resolve from.

        Raises:
            RuntimeError: If called before ``super().__init__()``.
        """
        return WindowProxy("Window.proxy", context, Window.of, keep=True)

    @staticmethod
    def _build_root_navigation_stack(
        *,
        navigator: "Navigator",
        overlay_factory: Callable[[], "Overlay"],
    ) -> _ContentRoot:
        """Assemble the Navigator/Overlay layer stack for a content root.

        Building is deliberately free of side effects on the App: the caller
        adopts the result, so a build that is thrown away (a hot reload that
        fails to commit) leaves no trace.
        """
        from nuiitivet.layout.stack import Stack
        from nuiitivet.navigation import Navigator as _Navigator
        from nuiitivet.overlay import Overlay
        from nuiitivet.rendering.sizing import Sizing

        overlay = overlay_factory()
        if not isinstance(overlay, Overlay):
            raise TypeError("'overlay' factory must return an Overlay instance.")

        if not isinstance(navigator, _Navigator):
            raise TypeError("navigator must be a Navigator instance")

        initial_route_widget: Widget | None = None
        try:
            initial_route_widget = navigator.add_top_screen()
        except Exception:
            exception_once(logger, "navigator_route_widget_prime_exc", "Failed to prime initial route widget")

        navigator.width_sizing = Sizing.weight(100)
        navigator.height_sizing = Sizing.weight(100)
        overlay.width_sizing = Sizing.weight(100)
        overlay.height_sizing = Sizing.weight(100)

        root_widget = Stack(children=[navigator, overlay], width="wt", height="wt")
        return _ContentRoot(
            widget=root_widget,
            navigator=navigator,
            overlay=overlay,
            initial_route_widget=initial_route_widget,
        )

    def _wrap_with_chrome_and_scope(self, root: Widget) -> Widget:
        """Wrap a content root with the window chrome and the scopes.

        Applies the :class:`CustomChrome` header + drag area (when a custom
        chrome is in use) and the default menu bar slot, then puts the root
        ``Geometry``, the :class:`WindowScope` and, outermost, the
        :class:`AppScope` above it. Reused by both initial construction and
        hot reload so a rebuilt content subtree is wrapped identically.
        ``self.chrome`` must be set before calling.

        Args:
            root: The content root (the Navigator/Overlay stack).

        Returns:
            The wrapped root widget.
        """
        # Default menu bar placement: a slot at the top of the content area,
        # below the chrome. Inserted only when the window holds a menu as its
        # tree is built; the slot itself stays empty whenever a user-placed
        # MenuBarArea is mounted (see nuiitivet/menubar/slots.py).
        menubar_slot: Widget | None = None
        if getattr(self, "_menubar_controller", None) is not None and self._menubar_controller.model is not None:
            from nuiitivet.menubar.slots import DefaultMenuBarSlot

            menubar_slot = DefaultMenuBarSlot()

        if isinstance(self.chrome, CustomChrome):

            def on_drag(dx: float, dy: float) -> None:
                win = getattr(self, "_window", None)
                if win is not None:
                    try:
                        wx, wy = win.get_location()
                        win.set_location(
                            int(round(wx + self._to_window_units(dx))), int(round(wy + self._to_window_units(dy)))
                        )

                        # Notify the drag area to adjust internal state to prevent jitter
                        if self._window_drag_area:
                            self._window_drag_area.notify_window_moved(dx, dy)
                    except Exception:
                        exception_once(logger, "app_custom_chrome_drag_exc", "Failed to move window")

            self._window_drag_area = WindowDragArea(
                child=self.chrome.header,
                on_drag=on_drag,
                width="wt",
                height="auto",
            )

            chrome_children: list[Widget] = [self._window_drag_area]
            if menubar_slot is not None:
                chrome_children.append(menubar_slot)
            chrome_children.append(Container(child=root, width="wt", height="wt"))
            root = Column(children=chrome_children, width="wt", height="wt")
        elif menubar_slot is not None:
            root = Column(
                children=[
                    menubar_slot,
                    Container(child=root, width="wt", height="wt"),
                ],
                width="wt",
                height="wt",
            )

        # Install the root Geometry provider so ``Geometry.of(context)`` resolves
        # even without an explicit wrapper: with no nearer Geometry, a top-level
        # read tracks the window size. The root Geometry needs no special resize
        # plumbing -- it measures the window through the normal layout pass, which
        # the resize path already triggers via ``invalidate`` -> relayout.
        from nuiitivet.layout.geometry import Geometry
        from nuiitivet.runtime.app import AppScope

        # Two scope layers: the app-wide AppScope (theme provider, App access)
        # outside, this window's WindowScope inside, so both App.of and
        # Window.of resolve from anywhere in the tree.
        return AppScope(app=self.app, child=WindowScope(window=self, child=Geometry(root)))

    def __init__(
        self,
        content: "Widget | RootFactory",
        width: WindowSizingLike = "auto",
        height: WindowSizingLike = "auto",
        *,
        title: "str | None | StateBase[str | None]" = None,
        chrome: "OSChrome | CustomChrome | None" = _UNSET,  # type: ignore[assignment]
        background: ColorSpec = PlainColorRole.SURFACE,
        overlay: "Overlay | Callable[[], Overlay] | None" = None,
        window_position: WindowPositionLike | None = None,
        maximized: bool = False,
        resizable: bool = True,
        accepts_first_mouse: bool = True,
        menu: "MenuBar | None" = None,
        parent: "Window | None" = None,
        modal: bool = False,
        close_action: "str | StateBase[str]" = "close",
    ):
        """Initialize the Window model. :meth:`open` realizes it.

        Args:
            content: The root content. Accepts either a ready ``Widget``
                instance or a **root factory** — a zero-argument callable
                returning the root ``Widget``. Passing a factory is what
                enables hot reload under ``python -m nuiitivet.dev``: the
                runner re-invokes it to rebuild the tree after a module
                reload. The resulting root may be a ``Navigator`` (used
                directly as the root Navigator) or any other ``Widget``, in
                which case a default root ``Navigator`` is created implicitly.
            width: Window width specification.
            height: Window height specification.
            title: OS window title. Accepts a plain string or a
                :class:`~nuiitivet.observable.protocols.StateBase` for
                dynamic updates. Pass ``None`` for no title.
            chrome: Window decoration. Pass an :class:`OSChrome` instance to
                use OS-managed decorations with an optional style variant,
                :class:`CustomChrome` for an app-drawn header, or ``None``
                for a bare borderless window. Omitting this parameter (the
                default) is equivalent to ``OSChrome()``.
            background: Window background color.
            overlay: The window's overlay: an ``Overlay`` instance or a
                zero-argument factory returning one, under the same hot-reload
                rule as ``content``. ``None`` gives the class default.
            window_position: Initial window position. Accepts a 9-point
                alignment string (e.g. ``"center"``, ``"top-right"``) or a
                :class:`WindowPosition` for offsets and screen selection.
            maximized: Open maximized. Applied before the window is first
                shown, so it never appears at its normal size. ``width``,
                ``height`` and ``window_position`` stay the geometry
                :meth:`restore` returns to. Ignored in the browser.
            resizable: Whether the window can be resized.
            accepts_first_mouse: macOS only. When ``True`` (default), the
                click that activates this window while it is inactive is
                also delivered to the app, matching Windows/Linux and
                today's platform norm (Finder, Preview). Pass ``False`` to
                restore activate-only behavior for windows where an
                accidental first click could commit something. No effect
                on other platforms — they always deliver the click.
            menu: The menu bar model (:class:`~nuiitivet.menubar.MenuBar`),
                or ``None`` for no menu bar. A State given to it or to an
                entry's ``submenu`` adds and removes entries.
            parent: The parent window, or ``None`` for a top-level window.
                A child stacks with its parent and closes when it closes.
            modal: Whether this window blocks input to its parent chain
                while open (framework modal). Requires ``parent``.
            close_action: What the OS close button does: ``"close"`` (default)
                destroys the window; ``"hide"`` parks it — :meth:`hide` —
                so a tray-resident app can be summoned back. Accepts a
                State so the choice can follow live state; the resident
                recipe binds it to ``TrayIcon.installed`` (hide only while
                the tray is actually showing). Programmatic :meth:`close`
                is unaffected.
        """
        # Normalize ``content`` to a root factory. A Widget instance is wrapped
        # in a factory that always returns that same instance (so hot reload is
        # a no-op for it); a callable is stored as-is. ``self._root_factory`` is
        # the single source of truth the reload path re-invokes.
        if callable(content) and not isinstance(content, Widget):
            self._root_factory: RootFactory = content
            content_inert = False
        elif isinstance(content, Widget):
            instance = content
            self._root_factory = lambda: instance
            # The wrapping lambda can never be re-fetched from a reloaded
            # module, so every rebuild returns this same object: hot reload
            # can never change this window's tree.
            content_inert = True
        else:
            raise TypeError(
                "'content' must be a Widget instance or a callable returning a Widget."
            )

        from nuiitivet.overlay import Overlay

        # ``overlay`` follows the ``content`` rule; the reload path re-invokes the factory.
        overlay_inert = False
        if overlay is None:
            self._overlay_factory: Callable[[], "Overlay"] = self._build_default_overlay
        elif isinstance(overlay, Overlay):
            overlay_instance = overlay
            self._overlay_factory = lambda: overlay_instance
            overlay_inert = True
        elif callable(overlay):
            self._overlay_factory = overlay
        else:
            raise TypeError("'overlay' must be an Overlay instance or a callable returning an Overlay.")
        self._hot_reload_inert = content_inert or overlay_inert

        if parent is not None and not isinstance(parent, Window):
            raise TypeError("'parent' must be a Window instance or None.")
        if modal and parent is None:
            raise ValueError("modal=True requires a parent window.")
        self._parent: "Window | None" = parent
        self._modal = bool(modal)

        # Stable per-process identity, used by tooling (the dev bridge's
        # window selector) and useful in logs. Never reused within a process.
        self.id: int = next(_window_ids)

        # Warn once, at the moment the app shape can still be fixed. Only under
        # the dev runner: in production there is no hot reload to be inert for.
        if content_inert and _under_dev_session():
            root_name = type(content).__name__
            logger.warning(
                "Window id=%d content is a widget instance (%s); hot reload "
                "cannot apply edits to this window. Pass a factory instead: "
                "Window(content=%s) or Window(content=lambda: %s(...)).",
                self.id,
                root_name,
                root_name,
                root_name,
            )
        if overlay_inert and _under_dev_session():
            overlay_name = type(overlay).__name__
            logger.warning(
                "Window id=%d overlay is an instance (%s); hot reload keeps it "
                "and its intents table. Pass a factory instead: "
                "Window(overlay=lambda: %s(...)).",
                self.id,
                overlay_name,
                overlay_name,
            )

        if not isinstance(close_action, StateBase) and close_action not in ("close", "hide"):
            raise ValueError('close_action must be "close", "hide", or a State of one.')
        self._close_action: "str | StateBase[str]" = close_action

        # Lifecycle: created -> open -> closed, one way. Visibility is
        # orthogonal: a hidden window is still open (and still counts for the
        # App's exit policy).
        self._app_ref: Any = None
        self._lifecycle_state: str = "created"
        self._is_open_obs: State[bool] = State(False)
        self._visible_obs: State[bool] = State(True)
        self._closed_event: Any = None
        self._os_active = False
        # Per-window IME geometry (cursor rect, window location). Written by
        # this window's focused text field and its backend window, read by the
        # platform IME hook installed on this OS window.
        self._ime = IMEManager()

        self._width_spec: WindowSizingLike = width
        self._height_spec: WindowSizingLike = height

        self.chrome: OSChrome | CustomChrome | None = OSChrome() if chrome is _UNSET else chrome
        # Reset the drag-area reference (class default is None); a CustomChrome
        # rebuilds it in :meth:`_wrap_with_chrome_and_scope`.
        self._window_drag_area = None

        # Menu bar: the controller owns the registered model and the slots
        # rendering it. The default slot is inserted below the chrome (see
        # :meth:`_wrap_with_chrome_and_scope`) only in a window with a menu; a
        # MenuBarArea in the tree takes over regardless.
        from nuiitivet.menubar.controller import MenuBarController

        self._menubar_controller: MenuBarController = MenuBarController(self, menu)

        # Provisional window size. An ``auto`` dimension is resolved at the end
        # of :meth:`open`, once the tree is mounted and can be measured against
        # the real theme; until then ``on_mount`` code that reads window.width /
        # window.height must still see a number rather than an AttributeError.
        self.width = self._resolve_window_sizing(width, preferred=0, fallback=640)
        self.height = self._resolve_window_sizing(height, preferred=0, fallback=480)
        self.window_position = None if window_position is None else parse_window_position(window_position)
        # Consumed by the first :meth:`_show_os_window`.
        self._maximize_on_first_show = bool(maximized)
        self.resizable = resizable
        self.accepts_first_mouse = bool(accepts_first_mouse)

        self._title_value: str | None | StateBase[str | None] = title
        self._title_disposable: Optional[Disposable] = None
        # Installed by a backend that shows the title somewhere other than an
        # OS window's caption, such as a browser tab; it is handed each new title.
        self._title_sink: Optional[Callable[[str], None]] = None

        self._scale = 1.0
        # Widgets whose layout reads the scale; see :meth:`relayout_on_scale_change`.
        self._scale_readers: "weakref.WeakSet[Widget]" = weakref.WeakSet()
        # Device pixels per unit of the platform's window API: the backing
        # scale on macOS, where that API counts points; 1.0 elsewhere.
        self._window_unit_ratio = 1.0
        self._dirty = False
        # Content dirtiness is distinct from ``_dirty``: ``_dirty`` means "a frame
        # was requested", while ``_paint_dirty`` means "the widget tree changed and
        # must be re-painted". A surface-loss redraw (window show/activate) or a
        # dev overlay change requests a frame without changing content, letting
        # the renderer reuse the tree it last painted instead of walking it again.
        self._paint_dirty = True
        # The raster path's last painted tree, without overlays; the GPU path
        # keeps its own in ``draw_gpu_frame``.
        self._content_image: Any = None
        self._window = None
        self._event_loop: Any = None
        self._last_hover_target = None
        # The ids of the hosts the last hover passed over, their widget being hidden.
        self._last_hover_refusing: frozenset[int] = frozenset()
        # Where the last hover left the pointer. A drag does not move it.
        self._last_hover_pos: Optional[tuple[int, int]] = None
        self._mouse_cursor: MouseCursor = MouseCursor.DEFAULT
        # Installed by the backend once the OS window exists; it shows the
        # shape it is handed. ``None`` while there is no OS window.
        self._mouse_cursor_sink: Optional[Callable[[MouseCursor], None]] = None
        # Drops the OS side of an IME composition. ``None`` where that cannot be done.
        self._ime_discard_sink: Optional[Callable[[], None]] = None
        # Installed by the backend once the OS window exists; it re-reads the
        # UI scale. ``None`` while there is no OS window.
        self._ui_scale_sink: Optional[Callable[[], None]] = None
        self._focused_target: Optional[InteractionHostMixin] = None
        self._focused_node: Optional[FocusNode] = None
        # A keyboard-focused node waiting to be scrolled on screen after the next layout.
        self._focus_to_reveal: Optional[FocusNode] = None
        # A node disabled while it held the focus, and its focus source, until the
        # next layout hands that focus to another member of its scope.
        self._focus_handoff: Optional[Tuple[FocusNode, FocusSource]] = None
        # Open blocking overlay entries, innermost last, each paired with the node
        # that held focus when it opened. A modal takes focus with it and hands it
        # back on close; the invoker cannot be looked up from the tree afterwards,
        # because by then the dialog is detached. See :meth:`_sync_overlay_focus_trap`.
        self._overlay_focus_trap: list[Tuple[Widget, Optional[FocusNode]]] = []
        # The nodes the focus left since the last trap sync, oldest first: the
        # invoker of an entry whose content focused itself as it mounted.
        self._focus_left: list[Optional[FocusNode]] = []
        # The node focused last outside the menu bar. See :meth:`_intent_origin`.
        self._intent_focus: Optional[weakref.ref[FocusNode]] = None
        # How the user is driving the app right now. A widget that takes focus on
        # its own (a menu focusing its first item when it opens) inherits it, so a
        # mouse-opened menu does not come up wearing a keyboard focus ring.
        self._last_input_source: FocusSource = FocusSource.KEYBOARD
        self._modifier_keys: int = 0
        # Set by an Escape press a back action takes; its release then runs
        # the back action. See :meth:`_dispatch_key_press`.
        self._escape_takes_back: bool = False
        # Dev-only observer for the interaction journal. The dev runner
        # attaches an ``InteractionRecorder`` here so the human's coarse UI
        # actions can be recorded for an agent to pull; ``None`` -- and zero
        # overhead -- in production.
        self._interaction_recorder: Optional[Any] = None
        # Dev-only mark mode. The dev runner attaches a
        # ``CommentMode`` here so the human can point at a widget for an agent
        # to read; ``None`` -- and zero overhead -- in production.
        self._comment_mode: Optional[Any] = None
        # Dev-only source jump. The dev runner attaches a ``SourceJump`` here so
        # a chorded click opens the code that built a widget; ``None`` in
        # production.
        self._source_jump: Optional[Any] = None
        # Dev-only layout edit mode. The dev runner attaches a ``LayoutEditMode`` here so
        # a corner drag rewrites the size in the source; ``None`` in production.
        self._layout_edit_mode: Optional[Any] = None
        # Last known pointer position / held buttons (screen coords), used to
        # synthesize the pointer event delivered on a modifier-key mask change.
        self._last_pointer_pos: Optional[Tuple[float, float]] = None
        self._last_pointer_buttons: int = 0
        self._pointer_capture_manager = PointerCaptureManager()
        self._pointer_capture_manager.set_cancel_callback(self._handle_pointer_cancel)
        self._primary_pointer_id = 1
        self._background_value: ColorSpec = background
        # Resolved lazily (and re-resolved on theme change): resolution needs
        # the App's theme, which this Window meets at :meth:`open`.
        self._background_color: Any = None
        self._last_layout_size: Optional[tuple[int, int]] = None
        self._saved_window_rect: Optional[tuple[int, int, int, int]] = None

        def _env_flag(name: str, default: bool = False) -> bool:
            raw = os.environ.get(name)
            if raw is None:
                return default
            value = str(raw).strip().lower()
            if value in ("", "0", "false", "no", "off", "disable", "disabled"):
                return False
            if value in ("1", "true", "yes", "on", "enable", "enabled"):
                return True
            return True

        self._debug_invalidate = _env_flag("NUIITIVET_DEBUG_INVALIDATE", default=False)
        self._invalidate_report_every_s = float(os.environ.get("NUIITIVET_DEBUG_INVALIDATE_EVERY", "1.0"))
        self._invalidate_report_every_s = max(0.1, self._invalidate_report_every_s)
        self._invalidate_interval_counts: dict[str, int] = {}
        self._invalidate_total_counts: dict[str, int] = {}
        self._invalidate_last_report = time.perf_counter()

    def _apply_auto_window_size(
        self,
        *,
        width: WindowSizingLike,
        height: WindowSizingLike,
        target: Widget | None,
        chrome: "OSChrome | CustomChrome | None",
    ) -> None:
        """Size the window from the content's preferred size.

        Only called when at least one dimension is ``auto``. The content is
        measured within the fixed dimension, if any, so text that wraps at a
        fixed width reports its wrapped height. The tree must already be
        mounted: a widget reaches its theme by walking up to the
        :class:`AppScope`, and a tree measured before it is attached is sized
        against the default light theme.

        Args:
            width: The window width specification, as passed to the Window.
            height: The window height specification, as passed to the Window.
            target: The content widget to measure, or ``None`` to skip.
            chrome: The window chrome; a :class:`CustomChrome` header adds its
                own preferred height to the total.
        """
        width_sizing = parse_window_sizing(width)
        height_sizing = parse_window_sizing(height)
        max_w = int(width_sizing.value) if width_sizing.kind == "fixed" else None
        max_h = int(height_sizing.value) if height_sizing.kind == "fixed" else None

        header_w = header_h = 0
        if isinstance(chrome, CustomChrome):
            try:
                header_w, header_h = chrome.header.preferred_size(max_width=max_w)
            except Exception as exc:
                self._contain_auto_size_failure(exc, chrome.header)
            if max_h is not None:
                max_h = max(0, max_h - int(header_h))

        pref_w = pref_h = 0
        if target is not None:
            try:
                pref_w, pref_h = target.preferred_size(max_width=max_w, max_height=max_h)
            except Exception as exc:
                self._contain_auto_size_failure(exc, target)

        pref_w = max(int(pref_w), int(header_w))
        pref_h = int(pref_h) + int(header_h)

        self.width = self._resolve_window_sizing(width, preferred=int(pref_w), fallback=640)
        self.height = self._resolve_window_sizing(height, preferred=int(pref_h), fallback=480)

    @staticmethod
    def _contain_auto_size_failure(exc: Exception, measured: Widget) -> None:
        owner = type(measured).__name__
        exception_once_per_exc(
            logger, f"app_auto_size_measure_exc:{owner}", "Auto-size measurement raised (widget=%s)", owner
        )
        report_contained(exc, owner=owner, site="preferred_size()")

    def can_handle_back_event(self) -> bool:
        """Return True if a back action would be handled.

        This is a non-mutating check. An Escape press it answers False for goes
        down the normal key path instead (see :meth:`_dispatch_key_press`).
        """

        if self._back_claimant() is not None:
            return True

        overlay = self._overlay
        if overlay is not None:
            try:
                if overlay.takes_back_action():
                    return True
            except Exception:
                exception_once(logger, "app_overlay_takes_back_action_exc", "overlay.takes_back_action() failed")

        navigator = self._navigator
        if navigator is not None:
            try:
                return bool(navigator.takes_back_action())
            except Exception:
                exception_once(logger, "app_navigator_takes_back_action_exc", "navigator.takes_back_action() failed")
                return False

        return False

    def _back_claimant(self) -> Optional[FocusNode]:
        """Return the node on the focused chain that takes a back action now, or ``None``.

        An open overlay entry the claimant is not inside goes first: a popup
        that left focus in a field closes before the field's edit is undone. One
        a back action passes by, such as a snackbar, does not.
        """
        node = self._focused_node
        if node is None:
            return None
        try:
            claimant = node.back_claimant()
            overlay = self._overlay
            if claimant is None or overlay is None:
                return claimant
            region = claimant.region
            holder = region if isinstance(region, Widget) else None
            return claimant if overlay.lets_back_action_reach(holder) else None
        except Exception:
            exception_once(logger, "app_back_claimant_exc", "Focused chain back claim raised")
            return None

    async def handle_back_event(self) -> bool:
        """Handle a user back action (e.g. Esc).

        Priority:
        - The focused chain: a node that claims it, such as a field undoing its edit
        - Overlay: close the topmost entry that takes a back action
        - Navigator: pop one route if possible, or let a ``pop_guard`` on its
          first screen refuse

        A back action never reaches past a blocking layer. If the overlay has
        nothing to close but is painting one -- a dialog shown with
        ``dismiss_on_back=False``, or one already dismissed and animating out --
        the event stops, rather than popping the screen the user can still see
        behind it. This is the keyboard half of what ``Overlay.hit_test`` does
        for the pointer; a pass-through layer (a snackbar) blocks neither.

        The focused chain's and the overlay's back action run in one batch, as
        an input event does. The navigator's pop runs in the steps of its own
        task, as ``Navigator.pop`` does.
        """

        with batch():
            claimant = self._back_claimant()
            if claimant is not None:
                claimant.handle_back()
                return True

            overlay = self._overlay
            if overlay is not None:
                try:
                    if overlay.takes_back_action():
                        overlay.request_close_topmost()
                        return True
                except Exception:
                    exception_once(logger, "app_overlay_close_topmost_exc", "overlay.close_topmost() failed")

        navigator = self._navigator
        if navigator is not None:
            try:
                return bool(await navigator.request_back())
            except Exception:
                exception_once(logger, "app_navigator_back_exc", "Navigator back handling failed")
        return False

    def _build_default_navigator(self, content: Widget) -> "Navigator":
        """Wrap ``content`` in a default root Navigator.

        A design system's ``Window`` subclass overrides this to give its own
        Navigator.
        """
        from nuiitivet.navigation import Navigator

        return Navigator(content)

    def _build_default_overlay(self) -> "Overlay":
        """Return the overlay a window gets when ``overlay`` is not given.

        A design system's ``Window`` subclass overrides this to give its own
        Overlay.
        """
        from nuiitivet.overlay import Overlay

        return Overlay()

    # --- Lifecycle -----------------------------------------------------

    def _attach_app(self, app: "App") -> None:
        """Bind this window to its owning App (framework-internal)."""
        self._app_ref = weakref.ref(app)

    @property
    def app(self) -> "App":
        """The owning :class:`~nuiitivet.runtime.app.App`.

        Raises:
            RuntimeError: If the window is not attached to an App (it attaches
                at :meth:`open`, or when passed to the App constructor).
        """
        app = self._app_ref() if self._app_ref is not None else None
        if app is None:
            raise RuntimeError("Window is not attached to an App.")
        return app

    @property
    def parent(self) -> "Window | None":
        """The parent window, or ``None`` for a top-level window."""
        return self._parent

    @property
    def pixel_ratio(self) -> float:
        """Device pixels per logical pixel in this window: the UI scale.

        ``1.0`` before the window opens. It follows the OS unless
        :attr:`App.ui_scale <nuiitivet.runtime.app.App.ui_scale>` sets it. A
        widget that produces pixels itself multiplies its logical size by
        this to come out crisp.
        """
        return float(self._scale)

    def _to_window_units(self, logical: float) -> float:
        """Convert a logical length into the units of the platform's window API."""
        return float(logical) * float(self._scale) / float(self._window_unit_ratio or 1.0)

    def _os_window_size_in_units(self, window: Any) -> tuple[int, int]:
        """Return the OS window's client size in window units; pyglet reports it in device pixels."""
        ratio = float(self._window_unit_ratio or 1.0)
        return int(round(window.width / ratio)), int(round(window.height / ratio))

    def _set_scale(self, scale: float) -> None:
        """Set the UI scale; a change re-lays out the root and every widget whose layout reads the scale.

        A layout skips a child that is clean at the same logical size, so a
        widget that sizes a device-pixel buffer at layout would keep the old
        size without this.
        """
        if scale == self._scale:
            return
        self._scale = scale
        self._last_layout_size = None
        for widget in list(self._scale_readers):
            if widget._app is self:
                widget.mark_needs_layout()
            else:
                self._scale_readers.discard(widget)

    def relayout_on_scale_change(self, widget: Widget) -> None:
        """Mark ``widget`` for layout at each UI scale change while it is mounted in this window.

        Called from the widget's ``on_mount``; an unmounted widget is dropped
        at the next change.
        """
        self._scale_readers.add(widget)

    def _apply_ui_scale(self) -> None:
        """Hand a change of the app's UI scale to the backend."""
        sink = self._ui_scale_sink
        if sink is None:
            return
        try:
            sink()
        except Exception:
            exception_once(logger, "window_ui_scale_sink_exc", "UI scale sink raised")

    @property
    def modal(self) -> bool:
        """Whether this window blocks input to its parent chain while open."""
        return self._modal

    @property
    def is_open(self) -> "StateBase[bool]":
        """State open state: ``True`` between :meth:`open` and :meth:`close`."""
        return self._is_open_obs

    @property
    def is_main(self) -> bool:
        """Whether this is the App's main window."""
        app = self._app_ref() if self._app_ref is not None else None
        return app is not None and app._main_window is self

    @property
    def closed(self) -> Any:
        """An awaitable that resolves once the window has closed."""
        return self._wait_closed()

    async def _wait_closed(self) -> None:
        if self._lifecycle_state == "closed":
            return
        if self._closed_event is None:
            import asyncio

            self._closed_event = asyncio.Event()
        await self._closed_event.wait()

    @property
    def _theme_manager(self) -> "ThemeManager":
        """The App's theme manager (the theme is app-wide)."""
        return self.app._theme_manager

    def open(self) -> "Window":
        """Open the window and register it with the App.

        Before ``app.run()`` the window only waits: ``run()`` builds and
        mounts its tree inside the event loop, then creates its OS window.
        While the app runs, the tree is built and mounted now, and the running
        backend creates the OS window at once.

        Returns:
            ``self``, for chaining.

        Raises:
            RuntimeError: If the window is already open, is already closed
                (one object is one window lifetime), no App exists yet, or
                the parent window is not open.
        """
        if self._lifecycle_state == "open":
            raise RuntimeError("Window is already open.")
        if self._lifecycle_state == "closed":
            raise RuntimeError(
                "A closed Window is finished; construct a new Window to show its content again."
            )
        app = self._app_ref() if self._app_ref is not None else None
        if app is None:
            from nuiitivet.runtime.app import current_app

            app = current_app()
            if app is None:
                raise RuntimeError("Window.open() requires an App; construct the App first.")
            self._app_ref = weakref.ref(app)
        if self._parent is not None and self._parent._lifecycle_state != "open":
            raise RuntimeError("Window.open(): the parent window is not open.")

        if not app._windows_built:
            self._lifecycle_state = "open"
            self._is_open_obs.value = True
            app._register_window(self)
            return self

        built = self._assemble_content()
        self._lifecycle_state = "open"
        self._is_open_obs.value = True
        self._mount_content(built)
        app._register_window(self)
        return self

    def _build_content(self) -> None:
        """Build the tree of this open window and mount it, then resolve an ``auto`` size."""
        self._mount_content(self._assemble_content())

    def _assemble_content(self) -> _ContentRoot:
        """Build the tree from the root factory and adopt it, unmounted."""
        built = self._rebuild_content_root()
        # Nothing to unmount on the initial path, so adopt straight away; the
        # reload path defers this to :meth:`_commit_content_root`.
        self._navigator = built.navigator
        self._overlay = built.overlay
        # Wrapped in the chrome and the scopes by the build. That precedes the
        # auto-size measurement: the AppScope is what ``Theme.of`` resolves
        # against, so a tree measured before it exists is measured against the
        # default theme.
        self._root = built.widget

        self._update_background_color()
        self._subscribe_title_updates()
        return built

    def _mount_content(self, built: _ContentRoot) -> None:
        """Mount the adopted tree, then size an ``auto`` dimension from it."""
        root = built.widget
        # Mounting comes after every attribute a lifecycle hook might touch is
        # initialized (see ``__init__``): ``mount()`` runs on_mount for the
        # whole tree, and that user code can call straight back into the Window.
        try:
            root.mount(self)
        except Exception:
            exception_once(logger, "window_open_root_mount_exc", "root.mount(self) raised while opening a window")

        width_sizing = parse_window_sizing(self._width_spec)
        height_sizing = parse_window_sizing(self._height_spec)
        if width_sizing.kind == "auto" or height_sizing.kind == "auto":
            self._apply_auto_window_size(
                width=self._width_spec,
                height=self._height_spec,
                target=built.initial_route_widget,
                chrome=self.chrome,
            )

    def _discard_content(self) -> None:
        """Unmount the tree and let it go, so the next build makes it afresh."""
        root, self._root = self._root, None
        self._navigator = None
        self._overlay = None
        self._window_drag_area = None
        self._unsubscribe_title_updates()
        if root is not None:
            try:
                root.unmount()
            except Exception as exc:
                self._contain_root_failure(exc, "unmount", root)
            flush_view_model_stops()
        self._reset_interaction_state()
        self._last_layout_size = None
        self._paint_dirty = True

    def close(self) -> None:
        """Destroy the window: unmount the tree and close the OS window.

        Closing is one-way — the object is finished afterwards. Children close
        first, transitively. Closing a window that is not open is a no-op.
        """
        if self._lifecycle_state != "open":
            return
        app = self._app_ref() if self._app_ref is not None else None

        if app is not None:
            for child in [w for w in app.windows if w.parent is self]:
                try:
                    child.close()
                except Exception:
                    exception_once(logger, "window_close_child_exc", "Closing a child window raised")

        self._lifecycle_state = "closed"
        self._is_open_obs.value = False

        self._unsubscribe_title_updates()

        try:
            root = self._root
            if root is not None:
                root.unmount()
        except Exception:
            exception_once(logger, "window_close_root_unmount_exc", "root.unmount raised")
        flush_view_model_stops()

        self._reset_interaction_state()

        os_window = self._window
        self._window = None
        self._event_loop = None
        if os_window is not None:
            try:
                os_window.close()
            except Exception:
                exception_once(logger, "window_close_os_window_exc", "Backend window close raised")

        event = self._closed_event
        if event is not None:
            try:
                event.set()
            except Exception:
                exception_once(logger, "window_closed_event_set_exc", "closed event set raised")

        if app is not None:
            app._unregister_window(self)
        self._menubar_controller.window_closed()
        self._notify_visibility_changed()

    # --- Visibility ------------------------------------------------------

    @property
    def is_visible(self) -> "StateBase[bool]":
        """Whether the window is visible (or will be, once realized).

        Hidden is not closed: the object, its widget tree, and its geometry
        stay alive, and the window still counts for the App's exit policy.
        On Windows/Linux the taskbar entry follows this by itself.
        """
        return self._visible_obs

    def hide(self) -> None:
        """Hide the window, keeping the object and its widget tree alive.

        The counterpart of :meth:`show` — the pair a tray-resident app parks
        and summons its window with. Before the backend realizes the OS
        window this just records the desired state (so a window can start
        hidden); hiding a window that is not open is a no-op.
        """
        if self._lifecycle_state != "open" or not self._visible_obs.value:
            return
        self._visible_obs.value = False
        window = self._window
        if window is not None:
            try:
                window.set_visible(False)
            except Exception:
                exception_once(logger, "window_hide_exc", "Window.hide failed")
        self._notify_visibility_changed()

    def show(self) -> None:
        """Make the window visible and bring it to the front, focused.

        Also the "summon" action for an already-visible window: it raises
        and refocuses, and brings a minimized window back; a window that
        was maximized comes back maximized. Showing a window that is not
        open is a no-op (a closed Window is finished — construct a new one).
        """
        if self._lifecycle_state != "open":
            return
        was_hidden = not self._visible_obs.value
        self._visible_obs.value = True
        if was_hidden:
            # Before the OS window reappears, so a dock_visibility="auto"
            # tray restores the regular activation policy first.
            self._notify_visibility_changed()
        if self._window is not None:
            try:
                self._leave_minimized()
                self._show_os_window()
            except Exception:
                exception_once(logger, "window_show_exc", "Window.show failed")
            if was_hidden:
                self.invalidate(immediate=True)

    def _leave_minimized(self) -> None:
        """Take the OS window out of the minimized state, where the OS has a call for it.

        macOS and Linux have none: the activation that follows brings the window back.
        """
        from nuiitivet.backends.pyglet.window_state import leave_os_window_state, os_window_state

        window = self._window
        if os_window_state(window) == "minimized":
            leave_os_window_state(window, "minimized")

    def _show_os_window(self) -> None:
        """Show the OS window and bring it to the front, focused.

        Every show of the OS window goes through here: the backend's show after
        it creates the window, and :meth:`show`. The first one maximizes the
        still hidden window when ``maximized`` was given, so no frame at the
        normal size is ever on screen. On Windows the maximize is itself the
        show (``SW_MAXIMIZE`` shows the window maximized).
        """
        window = self._window
        if window is None:
            return
        if self._maximize_on_first_show:
            self._maximize_on_first_show = False
            self.maximize()
        window.set_visible(True)
        window.activate()

    def _notify_visibility_changed(self) -> None:
        app = self._app_ref() if self._app_ref is not None else None
        if app is None:
            return
        try:
            app._window_visibility_changed()
        except Exception:
            exception_once(logger, "window_visibility_notify_exc", "visibility change notify raised")

    def _handle_close_request(self) -> None:
        """Act on the OS close button per ``close_action`` (``"close"`` | ``"hide"``).

        Called by the backend. Hiding the last visible window while no tray
        icon is showing leaves the user no way back to the app; that is
        almost certainly an app bug, so it logs a warning — but behaves as
        written (bind ``close_action`` to ``TrayIcon.installed`` instead).
        """
        action = self._close_action
        if isinstance(action, StateBase):
            action = action.value
        if action != "hide":
            self.close()
            return
        app = self._app_ref() if self._app_ref is not None else None
        if app is not None and self._visible_obs.value:
            others_visible = any(
                w is not self and w._lifecycle_state == "open" and w._visible_obs.value
                for w in app.windows
            )
            tray = getattr(app, "tray", None)
            tray_showing = tray is not None and bool(tray.installed.value)
            if not others_visible and not tray_showing:
                warning_once(
                    logger,
                    "window_hide_no_way_back",
                    'close_action="hide" hid the last visible window with no tray icon '
                    "showing; the user may have no way back to the app. Bind "
                    "close_action to TrayIcon.installed so it falls back to closing.",
                )
        self.hide()

    def _modal_blocked(self) -> bool:
        """Whether an open modal child (transitively) blocks this window's input."""
        app = self._app_ref() if self._app_ref is not None else None
        if app is None:
            return False
        for w in app.windows:
            if w is self or not w._modal or w._lifecycle_state != "open":
                continue
            p = w._parent
            while p is not None:
                if p is self:
                    return True
                p = p._parent
        return False

    def _modal_child(self) -> "Window | None":
        """The open modal window blocking this one, if any (topmost found)."""
        app = self._app_ref() if self._app_ref is not None else None
        if app is None:
            return None
        for w in reversed(app.windows):
            if w is self or not w._modal or w._lifecycle_state != "open":
                continue
            p = w._parent
            while p is not None:
                if p is self:
                    return w
                p = p._parent
        return None

    def _debug_record_invalidate(self) -> None:
        if not self._debug_invalidate:
            return

        # Extract a small stack and pick the first meaningful callsite above
        # framework internals. This is intentionally lightweight and best-effort.
        ignore_suffixes = (
            "/nuiitivet/runtime/window.py",
            "/nuiitivet/widgeting/widget.py",
            "/nuiitivet/widgeting/widget_builder.py",
            "/nuiitivet/widgeting/widget_binding.py",
        )
        try:
            stack = traceback.extract_stack(limit=12)
        except Exception:
            exception_once(logger, "app_debug_extract_stack_exc", "traceback.extract_stack failed")
            return

        callsite = None
        # Walk from the immediate caller outward.
        for frame in reversed(stack[:-1]):
            filename = frame.filename.replace("\\", "/")
            if any(filename.endswith(sfx) for sfx in ignore_suffixes):
                continue
            callsite = f"{filename}:{frame.lineno} {frame.name}"
            break
        if callsite is None:
            fallback_frame = stack[-2] if len(stack) >= 2 else None
            if fallback_frame is None:
                return
            filename = fallback_frame.filename.replace("\\", "/")
            callsite = f"{filename}:{fallback_frame.lineno} {fallback_frame.name}"

        self._invalidate_interval_counts[callsite] = self._invalidate_interval_counts.get(callsite, 0) + 1
        self._invalidate_total_counts[callsite] = self._invalidate_total_counts.get(callsite, 0) + 1

        now = time.perf_counter()
        if now - self._invalidate_last_report < self._invalidate_report_every_s:
            return
        self._invalidate_last_report = now

        items = sorted(self._invalidate_interval_counts.items(), key=lambda kv: kv[1], reverse=True)
        self._invalidate_interval_counts = {}

        if not items:
            return
        top = items[:8]
        msg = ", ".join(f"{count}x {site}" for site, count in top)
        try:
            print(f"[nuiitivet] invalidate top: {msg}", file=sys.stderr, flush=True)
        except Exception:
            exception_once(logger, "app_invalidate_top_print_exc", "Failed to print invalidate top stats")

    def __del__(self):  # pragma: no cover - best-effort leak guard
        try:
            self._unsubscribe_title_updates()
        except Exception:
            exception_once(logger, "app_del_unsubscribe_title_exc", "_unsubscribe_title_updates raised in __del__")

    def render_to_png(self, path: str):
        """Render the current UI to a PNG file.

        Settles first: an interactive app reaches its final layout over the next
        frame or two (see :meth:`_settle_pending_size_changes`), which a single
        render would otherwise never draw.

        Before ``app.run()`` the tree is built and mounted for the render and
        unmounted after it, and a window it opened meanwhile is closed, so a
        later ``run()`` builds it afresh inside the event loop. Async work it
        starts in ``on_mount`` meanwhile is dropped, with a log line per owner,
        unless an event loop is running.
        """
        built_here = self._root is None and self._lifecycle_state == "open"
        opened_before = self.app.windows if built_here else ()
        if built_here:
            self._build_content()
        try:
            img = self._render_snapshot(scale=1.0, settle=True)
        finally:
            if built_here:
                self._discard_content()
                # A window the tree's on_mount opened is opened again by the run's build.
                for window in self.app.windows:
                    if window not in opened_before:
                        window.close()
        save_png(img, path)

    def _background_uses_theme(self) -> bool:
        from nuiitivet.theme.types import ColorToken

        val = self._background_value
        if isinstance(val, ColorToken):
            return True
        if isinstance(val, tuple) and len(val) >= 1:
            return isinstance(val[0], ColorToken)
        return False

    def _update_background_color(self) -> None:
        if self._background_value is None:
            raise ValueError("Window background color could not be resolved")
        try:
            rgba = resolve_color_to_rgba(self._background_value, theme=self._theme_manager.current)
        except Exception as exc:
            raise ValueError("Window background color could not be resolved") from exc
        if rgba is None:
            raise ValueError("Window background color could not be resolved")

        self._background_color = rgba

    def _background_clear_color(self):
        if self._background_color is None:
            self._update_background_color()
        return self._background_color

    def _subscribe_title_updates(self) -> None:
        if not isinstance(self._title_value, StateBase):
            return
        app_ref = weakref.ref(self)

        def _on_title(new_title: "str | None") -> None:
            app = app_ref()
            if app is not None:
                app._apply_window_title(new_title)

        try:
            self._title_disposable = self._title_value.subscribe(_on_title)
        except Exception:
            exception_once(logger, "app_title_subscribe_exc", "State title subscribe raised")

    @property
    def title(self) -> "str | None":
        """The window title's current value, or ``None`` if unset.

        Resolves the title given at construction: a plain string is returned as
        is; a :class:`~nuiitivet.observable.protocols.StateBase` is
        unwrapped to its current value. Exposed for dev tooling -- the dev
        bridge's ``status`` reports it so an agent can confirm *which* app is
        running -- and never raises: a State whose read fails reports
        ``None`` rather than propagating.
        """
        value = self._title_value
        if isinstance(value, StateBase):
            try:
                value = value.value
            except Exception:
                return None
        return str(value) if value is not None else None

    def _apply_window_title(self, title: "str | None") -> None:
        text = str(title) if title is not None else ""
        sink = self._title_sink
        if sink is not None:
            try:
                sink(text)
            except Exception:
                exception_once(logger, "window_title_sink_exc", "Title sink raised")
        window = getattr(self, "_window", None)
        if window is not None:
            try:
                window.set_caption(text)
            except Exception:
                exception_once(logger, "app_title_set_caption_exc", "window.set_caption raised")

    def _unsubscribe_title_updates(self) -> None:
        disp = getattr(self, "_title_disposable", None)
        if disp is None:
            return
        try:
            disp.dispose()
        except Exception:
            exception_once(logger, "app_title_unsubscribe_exc", "title disposable.dispose raised")
        self._title_disposable = None

    # Cap on how many frames' worth of settling a one-shot render simulates. A
    # callback that resizes what it measures would otherwise never converge.
    _MAX_SNAPSHOT_SETTLE_PASSES = 3

    def _settle_pending_size_changes(self, w: int, h: int) -> None:
        """Drive queued size callbacks to completion for a one-shot render.

        Size callbacks are dispatched *between* frames, so an effect one produces
        lands on the frame after the layout that measured it. An interactive app
        simply draws that frame; a single ``render_to_png`` never does and would
        capture the pre-callback state. This runs those frames' worth of work in
        place, while the root is mounted so no queued report is dropped.

        Snapshot-only: the live frame loop must not run user callbacks between
        layout and paint. See :meth:`_render_frame`.
        """
        root = self._root
        if root is None:
            return
        for _ in range(self._MAX_SNAPSHOT_SETTLE_PASSES):
            if not run_frame_queues(strict=True, only_if_resized=True):
                return
            root.layout(w, h)
            root.clear_needs_layout()

    def _mount_paint_unmount(self, canvas, x: int, y: int, w: int, h: int, *, settle: bool = False) -> None:
        """Temporarily mount the root widget, paint it, then unmount.

        A failure of a step is logged and reported to a test harness, and the
        next step still runs.
        """
        if self._root is None:
            return

        # Check if already mounted (e.g. running in App.run)
        is_mounted = getattr(self.root, "_app", None) is not None

        if not is_mounted:
            try:
                self.root.mount(self)
            except Exception as exc:
                self._contain_root_failure(exc, "mount")

        try:
            needs_layout = getattr(self.root, "needs_layout", True)
            last_size = getattr(self, "_last_layout_size", None)
            current_size = (w, h)

            layout_frame(self.root, w, h, root_pass=needs_layout or last_size != current_size)
            self._last_layout_size = current_size
            if settle:
                self._settle_pending_size_changes(w, h)
        except Exception as exc:
            self._contain_root_failure(exc, "layout")

        self._finish_layout()

        try:
            self.root.paint(canvas, x, y, w, h)
        except Exception as exc:
            self._contain_root_failure(exc, "paint()")

        if not is_mounted:
            try:
                self.root.unmount()
            except Exception as exc:
                self._contain_root_failure(exc, "unmount")
            flush_view_model_stops()

    def _contain_root_failure(self, exc: Exception, site: str, root: Optional[Widget] = None) -> None:
        owner = type(root if root is not None else self._root).__name__
        exception_once_per_exc(
            logger, f"app_snapshot_root_exc:{site}:{owner}", "The root's %s raised (root=%s)", site, owner
        )
        report_contained(exc, owner=owner, site=site)

    # --- Window / interactive runtime ---------------------------------
    def invalidate(self, immediate: bool = False, content: bool = True):
        """Request that the next frame be redrawn.

        This sets an internal dirty flag which the render loop checks to
        decide whether to re-render the UI.

        Args:
            immediate: If True and running in pyglet, bypass FPS throttle for next draw
            content: If True (default), mark the widget tree as changed so the next
                frame re-paints it. Pass False when the tree is unchanged and only
                what lies over it needs the frame: a surface-loss redraw (window
                show/activate) or a dev overlay. The renderer then reuses the tree
                it last painted instead of walking it again.
        """
        self._dirty = True
        if content:
            self._paint_dirty = True
        self._debug_record_invalidate()
        loop = self._event_loop
        if loop is not None:
            try:
                loop.request_draw(immediate=immediate)
            except Exception:
                exception_once(logger, "app_request_draw_exc", "Event loop request_draw raised")

    def _render_to_png_bytes(self, clip: Optional[tuple[float, float, float, float]] = None) -> bytes:
        """Render the root widget to PNG bytes (raster surface).

        Renders at the window's UI scale. ``clip`` is a logical
        ``(x, y, w, h)`` rect; only that region is rendered.
        """
        scale = float(self._scale)
        img = self._render_snapshot(scale=scale, settle=True, clip=clip)
        data = img.encodeToData()
        if data is None:
            raise RuntimeError("encodeToData() returned None (failed to encode image)")
        return bytes(data)

    def _render_snapshot(
        self,
        scale: float = 1.0,
        *,
        settle: bool = False,
        clip: Optional[tuple[float, float, float, float]] = None,
    ):
        """Create a Skia image snapshot of the widget tree at the given scale.

        The tree only: the dev overlays are painted by :meth:`_render_display_frame`,
        so a ``screenshot`` never contains them. Returns an image object. Raises
        RuntimeError if Skia is missing or the snapshot fails.

        Args:
            scale: Device-pixel scale factor for the raster surface.
            clip: A logical ``(x, y, w, h)`` rect to render instead of the whole
                window. Layout is unchanged; the surface is just that region,
                so paint outside it is culled rather than cropped afterwards.
            settle: When ``True`` this is a one-shot capture, so run the frame
                start and the reactive work that the next frames would have
                done (see :meth:`_settle_pending_size_changes`). Live frame
                paths leave it ``False``: the frame start has run before them,
                and the next frame does that work as usual.
        """
        if settle:
            run_frame_queues()
        require_skia()

        clip_x, clip_y, clip_w, clip_h = clip if clip is not None else (0.0, 0.0, self.width, self.height)
        phys_w = max(1, int(round(clip_w * scale)))
        phys_h = max(1, int(round(clip_h * scale)))

        surface = make_raster_surface(phys_w, phys_h)
        canvas = surface.getCanvas()

        # Map logical coordinates to device pixels
        if scale != 1.0:
            canvas.scale(scale, scale)
        if clip is not None:
            canvas.translate(-clip_x, -clip_y)

        # Clear with configured background (already normalized by
        # `_update_background_color` to either a backend color or an
        # (r,g,b,a) tuple).
        canvas.clear(rgba_to_skia_color(self._background_clear_color()))

        try:
            self._mount_paint_unmount(canvas, 0, 0, self.width, self.height, settle=settle)
        except Exception:
            exception_once(logger, "app_snapshot_mount_paint_unmount_exc", "_mount_paint_unmount raised")

        img = surface.makeImageSnapshot()
        if img is None:
            raise RuntimeError("makeImageSnapshot() returned None")
        return img

    def _render_display_frame(self, scale: float = 1.0):
        """Create the Skia image the raster path puts on screen: the tree with the dev overlays over it.

        The tree is painted only when it changed since the last display frame
        (``invalidate(content=True)``) or the window's pixel size changed; a
        frame requested with ``content=False`` composes the overlays over the
        tree image kept from the last paint. Raises RuntimeError if Skia is
        missing or the snapshot fails.

        Args:
            scale: Device-pixel scale factor for the raster surface.
        """
        require_skia()
        content = getattr(self, "_content_image", None)
        phys = (max(1, int(round(self.width * scale))), max(1, int(round(self.height * scale))))
        if content is None or self._paint_dirty or (content.width(), content.height()) != phys:
            content = self._render_snapshot(scale=scale)
            self._content_image = content
            self._paint_dirty = False

        surface = make_raster_surface(content.width(), content.height())
        canvas = surface.getCanvas()
        canvas.drawImage(content, 0, 0)
        if scale != 1.0:
            canvas.scale(scale, scale)
        self._paint_dev_overlays(canvas)
        img = surface.makeImageSnapshot()
        if img is None:
            raise RuntimeError("makeImageSnapshot() returned None")
        return img

    def _paint_dev_overlays(self, canvas: Any) -> None:
        """Paint the human-only dev overlays onto ``canvas``, in logical coordinates.

        On-screen frames only, never a screenshot: the agent must not read the
        markers back as app content. A no-op without the dev package.
        """
        try:
            from nuiitivet.dev import action_overlay, comment_overlay, layout_edit_overlay
        except ImportError:
            return
        try:
            action_overlay.paint_markers(canvas=canvas, app=self, width=self.width, height=self.height)
        except Exception:
            exception_once(logger, "app_snapshot_dev_action_overlay_exc", "dev action overlay paint raised")

        try:
            comment_overlay.paint_comments(self, canvas, self.width, self.height)
            layout_edit_overlay.paint_layout_edit(self, canvas, self.width, self.height)
            comment_overlay.paint_jump_list(self, canvas, self.width, self.height)
        except Exception:
            exception_once(logger, "app_snapshot_dev_comment_overlay_exc", "dev comment overlay paint raised")

    # Longest-side pixel budget for the blank-frame probe. Small on purpose: it
    # only decides whether the frame is a single uniform color, not what it is.
    _BLANK_PROBE_MAX_DIM = 64

    def _frame_is_blank(self) -> bool:
        """Return whether the current frame is a single uniform color.

        A render that produced nothing -- a build that returned no content, or a
        paint that raised and was swallowed -- leaves the frame filled with only
        the background clear color, so every pixel is identical. Any real content
        paints at least one differing pixel, so "one color everywhere" is a
        reliable "the screen is blank" signal that the widget tree alone cannot
        give (the tree can look right while nothing paints).

        Renders a small downscaled snapshot and reads its raw pixels -- no PNG
        encode, so no image tokens -- returning ``True`` only when the whole
        frame is one color. A splash or demo screen that is *intentionally* one
        solid color reads as blank too, so treat this as a heuristic hint, not a
        hard failure.

        Must be called on the UI thread (it renders the live tree). Never
        raises: if pixels cannot be read on this backend it reports ``False``
        (do not claim blank) rather than propagating.
        """
        longest = max(int(self.width), int(self.height), 1)
        scale = min(1.0, self._BLANK_PROBE_MAX_DIM / longest)
        img = self._render_snapshot(scale=scale)
        tobytes = getattr(img, "tobytes", None)
        if not callable(tobytes):
            return False
        rgba = tobytes()  # 4 bytes/pixel (RGBA); byte order is irrelevant here
        if len(rgba) < 8:
            return False
        # A single uniform color == the buffer equals its first pixel repeated.
        first = rgba[:4]
        return rgba == first * (len(rgba) // 4)

    @_batched
    def _dispatch_mouse_motion(self, x: int, y: int, *, buttons: int = 0, modifier_keys: Optional[int] = None):
        """Deliver a pointer move as a drag, hover, enter or leave, in one batch.

        ``x`` and ``y`` are logical pixels from the window's top left.
        ``modifier_keys`` is the mask the events carry. A backend whose move
        event reports no modifiers passes ``None``, and the events carry the
        keys the window holds.
        """
        if self._modal_blocked():
            self._apply_mouse_cursor(MouseCursor.DEFAULT)
            return
        held = self._modifier_keys if modifier_keys is None else modifier_keys
        _dispatch_mouse_motion_fn(self, x, y, buttons=buttons, modifier_keys=held)

    def _sync_mouse_cursor(self) -> None:
        """Re-resolve the cursor for the pointer where it is."""
        _sync_mouse_cursor_fn(self)

    def _apply_mouse_cursor(self, cursor: MouseCursor) -> None:
        """Show ``cursor`` on the OS window; the same shape twice reaches the backend once."""
        if cursor is self._mouse_cursor:
            return
        self._mouse_cursor = cursor
        sink = self._mouse_cursor_sink
        if sink is None:
            return
        try:
            sink(cursor)
        except Exception:
            exception_once(logger, "window_mouse_cursor_sink_exc", "Mouse cursor sink raised")

    # --- Keyboard / focus helpers ---------------------------------
    @_batched
    def request_focus(self, node: Optional[FocusNode], source: FocusSource = FocusSource.KEYBOARD) -> None:
        """Set focus to the given FocusNode. Pass ``None`` to clear focus.

        A keyboard focus scrolls the widget on screen after the next layout,
        also when the node is already focused. A pointer focus does not scroll.
        A request for the node already focused tells it the new source.
        On macOS and Windows, a text input the focus leaves keeps the text of
        its open IME composition. On Linux and in the browser, the composition
        moves on to the text input that takes the focus.
        """
        # First: the commit runs the app's on_change, which may focus a node itself.
        if self._focused_node is not node:
            self._end_ime_composition(node)
        self._focus_handoff = None
        # A pointer focus leaves the content where it is: the clicked widget is under the cursor.
        keyboard = source is FocusSource.KEYBOARD
        self._focus_to_reveal = node if keyboard else None
        if keyboard and node is not None:
            self.invalidate()

        if self._focused_node is node:
            # Same node, possibly a different source: a pointer press on the widget
            # that Tab already focused still has to hide its focus ring.
            if node is not None:
                node.notify_focus_source(source)
            return

        left = self._focus_left
        left.append(self._focused_node)
        del left[:-_FOCUS_LEFT_KEPT]

        # Blur previous node
        if self._focused_node:
            self._focused_node._set_focused(False)

        # Focus new node
        self._focused_node = node
        if node is not None and node.owner is not None and not self._menubar_controller.contains(node.owner):
            self._intent_focus = weakref.ref(node)
        if node:
            node._set_focused(True, source)
            # Also update legacy target if the node belongs to a widget
            if node.region:
                self._focused_target = node.region
        else:
            self._focused_target = None

    def release_focus(self, node: FocusNode) -> None:
        """Take the focus from ``node``, if it holds it, leaving the window with none.

        A disabled member of a :class:`FocusScope` gets its focus handed on
        after the next layout: to the next enabled member in the policy's
        order, else to the previous one, under the source ``node`` was focused
        with. Members disabled together are all passed over. The move runs no
        boundary action of the policy, so a popup menu stays open. A focus
        requested before that layout cancels the move.
        """
        if self._focused_node is not node:
            return
        source = node.focus_source
        self.request_focus(None)
        if node.state.disabled:
            self._focus_handoff = (node, source)

    def _hand_focus_on(self) -> None:
        """Give the focus a disabled member released to another member of its scope."""
        handoff, self._focus_handoff = self._focus_handoff, None
        if handoff is None or self._focused_node is not None:
            return
        node, source = handoff
        if not node.state.disabled and self._is_focus_reachable(node):
            target: Optional[FocusNode] = node
        else:
            target = self._member_to_take_focus_from(node)
        if target is not None:
            self.request_focus(target, source)

    def _member_to_take_focus_from(self, node: FocusNode) -> Optional[FocusNode]:
        """Return the member of ``node``'s scope that takes its focus, or ``None``.

        ``node`` is a member when it is no Tab stop and an ancestor of its
        widget hosts the scope. Its place among the members is its place in
        the tree, since a policy may leave a disabled member out.
        """
        owner = node.owner
        scope = self._focus_scope_for(node)
        host = scope.owner if scope is not None else None
        if scope is None or node.traversable or owner is None or host is None or host is owner:
            return None
        order = {id(widget): index for index, widget in enumerate(self._iter_subtree(host))}
        here = order.get(id(owner))
        if here is None:
            return None
        after: list[FocusNode] = []
        before: list[FocusNode] = []
        for member in scope.policy.member_focus_nodes():
            at = order.get(id(member.owner))
            if member is not node and at is not None:
                (after if at > here else before).append(member)
        for member in after + before[::-1]:
            if not member.state.disabled and self._is_focus_reachable(member):
                return member
        return None

    def _iter_subtree(self, widget: Widget) -> Iterator[Widget]:
        """Yield ``widget`` and the widgets Tab's walk descends into below it, the blockers' subtrees included."""
        yield widget
        for child in self._focus_traversal_descendants(widget):
            yield from self._iter_subtree(child)

    def _finish_layout(self, *, strict: bool = False) -> None:
        """Settle focus, and which widgets are shown, against the layout just made.

        Every frame path runs it between layout and paint.

        A settle that stands in for a frame runs it at the same place. ``strict``
        lets an exception reach the caller; off, each step logs it once.
        """
        if strict:
            self._release_focus_if_blocked()
            self._reveal_focus()
            flush_shown_changes()
            return
        try:
            self._release_focus_if_blocked()
        except Exception:
            exception_once(logger, "app_release_focus_if_blocked_exc", "_release_focus_if_blocked raised")
        try:
            self._reveal_focus()
        except Exception:
            exception_once(logger, "app_reveal_focus_exc", "_reveal_focus raised")
        flush_shown_changes()

    def _reveal_focus(self) -> None:
        """Scroll the keyboard-focused widget on screen; run after a layout pass.

        The request is tried once, after the first layout that follows it.
        """
        node = self._focus_to_reveal
        self._focus_to_reveal = None
        if node is None or node is not self._focused_node or node.owner is None:
            return
        reveal_widget(node.owner)

    def semantics_tree(self) -> SemanticsTree:
        """Return what this window says to assistive technology now.

        The entries are the widgets Tab can reach, and the disabled controls
        among them. While a modal is open they are the modal's and those of
        the entries above it.
        """
        return build_semantics_tree(self)

    @_batched
    def perform_semantics_action(self, entry_id: int, action: SemanticsAction) -> bool:
        """Do what assistive technology asked of one entry of the tree.

        The handlers it runs write in one batch, as an input event's do. While
        an open modal child blocks this window, nothing happens.

        Args:
            entry_id: The entry's id in :meth:`semantics_tree`.
            action: What to do.

        Returns:
            Whether the entry exists and takes the action; False while a modal
            child blocks this window.
        """
        if self._modal_blocked():
            return False
        return perform_semantics_action(self, entry_id, action)

    def _focus_trapping_overlay_content(self) -> Optional[Widget]:
        """Return the content of the topmost overlay entry that traps the keyboard, if any."""
        overlay = self._overlay
        if overlay is None:
            # No App-installed overlay (e.g. a bare widget tree in a test).
            return None
        try:
            return overlay.focus_trapping_content_widget()
        except Exception:
            exception_once(
                logger, "app_focus_trapping_overlay_content_exc", "focus_trapping_content_widget raised"
            )
            return None

    def _focus_traversal_roots(self) -> list[Widget]:
        """Return the widgets the Tab sequence walks, in order.

        The app root, normally. While a modal (or any other input-blocking
        overlay entry) is open, the sequence is trapped inside that entry and
        the entries above it: everything behind it is already unreachable to
        the pointer, and the keyboard has to agree — Tab must not walk out of a
        dialog into controls the user cannot see or click. An entry that lets
        its anchor through traps nothing: the anchor stays reachable to the
        pointer.
        """
        overlay = self._overlay
        reachable: Optional[list[Widget]] = None
        if overlay is not None:
            try:
                reachable = overlay.keyboard_reachable_content_widgets()
            except Exception:
                exception_once(
                    logger,
                    "app_keyboard_reachable_overlay_contents_exc",
                    "keyboard_reachable_content_widgets raised",
                )
        if reachable is not None:
            return reachable
        root = self._root
        return [root] if root is not None else []

    def _focus_traversal_descendants(self, widget: Widget) -> list[Widget]:
        """Return the widgets one traversal step below ``widget``."""
        try:
            children = list(widget.focus_traversal_children())
        except Exception:
            exception_once(logger, "app_focus_traversal_children_exc", "focus_traversal_children raised")
            children = []

        # Also traverse built child (for widgets that use build() but don't add to children_store)
        try:
            built = getattr(widget, "built_child", None)
            if built is not None and built is not widget:
                children.append(built)
        except Exception:
            exception_once(logger, "app_collect_focus_nodes_built_child_exc", "Traversing built_child raised")
        return children

    def _iter_focus_traversal(self, widget: Widget) -> Iterator[Widget]:
        """Yield ``widget`` and everything Tab can reach below it, in tree order.

        A :class:`FocusTraversalBlocker` that is currently blocking hides its
        whole subtree (a disabled ``Clickable``, a closed
        :class:`~nuiitivet.layout.collapsible.Collapsible`, a hidden
        ``visible()``), so the walk does not descend into it at all. A container
        that keeps content mounted off screen narrows the walk more finely,
        through :meth:`~nuiitivet.widgeting.widget.Widget.focus_traversal_children`.
        A modifier's region whose widget a ``visible()`` inside it hides is left
        out alone: what it still shows, such as a badge, keeps its stops.
        Each call asks the blockers and the containers anew; nothing is cached.
        """
        try:
            if isinstance(widget, FocusTraversalBlocker) and widget.blocks_focus_traversal:
                return
        except Exception:
            exception_once(logger, "app_focus_traversal_blocker_exc", "blocks_focus_traversal raised")

        if not isinstance(widget, InteractionHostMixin) or takes_input(widget):
            yield widget
        for child in self._focus_traversal_descendants(widget):
            yield from self._iter_focus_traversal(child)

    def _collect_focus_nodes(self) -> list[FocusNode]:
        """Return the Tab stops — the traversable FocusNodes — in tree order.

        Nodes marked non-traversable are skipped: they can still hold focus and
        receive keys, but an enclosing :class:`FocusScope` decides when they do,
        not the global Tab sequence. Of the nodes that share a stop group, only
        the group's stop is left.
        """
        return one_stop_per_group(self._traversable_focus_nodes())

    def stop_group_members(self, stop_group: object) -> list[FocusNode]:
        """Return the traversable FocusNodes Tab reaches in ``stop_group``, in tree order."""
        return [node for node in self._traversable_focus_nodes() if node.stop_group is stop_group]

    def _traversable_focus_nodes(self) -> list[FocusNode]:
        res: list[FocusNode] = []
        for root in self._focus_traversal_roots():
            try:
                for widget in self._iter_focus_traversal(root):
                    try:
                        if isinstance(widget, InteractionHostMixin):
                            node = widget.get_node(FocusNode)
                            if isinstance(node, FocusNode) and node.traversable:
                                res.append(node)
                    except Exception:
                        exception_once(logger, "app_collect_focus_nodes_walk_exc", "Collecting FocusNodes raised")
            except Exception:
                exception_once(logger, "app_collect_focus_nodes_root_exc", "Collecting FocusNodes from root raised")
        return res

    def _is_focus_reachable(self, node: Optional[FocusNode]) -> bool:
        """Return True if ``node``'s widget is still displayed.

        Reachability is the same walk the Tab sequence uses, so "displayed" means
        exactly one thing across the focus system. It is asked of the widget
        rather than of the node because a node may deliberately sit outside the
        Tab sequence (``traversable=False``) while remaining perfectly visible.
        """
        if node is None:
            return False
        owner = node.owner
        if owner is None:
            return False
        try:
            return any(
                widget is owner for root in self._focus_traversal_roots() for widget in self._iter_focus_traversal(root)
            )
        except Exception:
            exception_once(logger, "app_focus_reachable_exc", "Focus reachability walk raised")
            return True

    def _release_focus_if_blocked(self) -> None:
        """Keep focus on something the user can actually see.

        Content stops being displayed outside the focus system — a
        ``Collapsible`` closes, a ``visible()`` flips to ``False``, a ``Deck``
        switches page, a route is pushed over another, a modal opens — so focus
        left behind has to be dealt with here. Run once per frame, this
        maintains the modal focus trap, hands a disabled member's focus to
        another member of its scope, and drops focus that is no longer
        reachable.
        """
        self._sync_overlay_focus_trap()
        self._hand_focus_on()

        node = self._focused_node
        if node is None:
            return
        if not self._is_focus_reachable(node):
            self.request_focus(None)

    def _sync_overlay_focus_trap(self) -> None:
        """Move focus into a blocking overlay entry, and give it back on close.

        A modal takes focus with it: the user tabs inside the dialog, and when it
        goes away focus returns to whatever invoked it. Neither half can be
        expressed as a traversal rule — on close the dialog is already detached,
        so there is no tree left to reason about — which is why the invoker is
        remembered here, one frame at a time. Content that focused itself as it
        mounted, such as a popup menu, keeps that focus; its invoker is the last
        node the focus left outside it.
        """
        left, self._focus_left = self._focus_left, []
        trapping = self._focus_trapping_overlay_content()
        trap = self._overlay_focus_trap

        if trapping is None or any(widget is trapping for widget, _ in trap):
            self._give_back_overlay_focus()
            return
        focused = self._focused_node
        if not self._is_focus_reachable(focused):
            trap.append((trapping, focused))
            self._focus_first_stop()
            return
        outside = [node for node in left if node is not None and not self._is_focus_reachable(node)]
        trap.append((trapping, outside[-1] if outside else focused))

    def _give_back_overlay_focus(self) -> None:
        """Return the focus the closed blocking entries took, down to the one that traps it now.

        Safe between frames. While an entry that has not taken the focus yet
        blocks the window, it does nothing: that entry has no layout to pick a
        first Tab stop from, so :meth:`_sync_overlay_focus_trap` handles both in
        the next frame.
        """
        trapping = self._focus_trapping_overlay_content()
        trap = self._overlay_focus_trap
        if trapping is not None and not any(widget is trapping for widget, _ in trap):
            return
        while trap and trap[-1][0] is not trapping:
            self._restore_focus_to(trap.pop()[1])

    def _focus_first_stop(self) -> None:
        """Focus the first Tab stop of the current traversal root, or clear focus."""
        nodes = self._collect_focus_nodes()
        self.request_focus(nodes[0] if nodes else None, self._last_input_source)

    def _restore_focus_to(self, node: Optional[FocusNode]) -> None:
        """Give focus back to ``node``, or clear it when that widget is gone."""
        self.request_focus(node if self._is_focus_reachable(node) else None, self._last_input_source)

    def _focus_scope_for(self, node: Optional[FocusNode]) -> Optional[FocusScope]:
        """Return the innermost FocusScope enclosing ``node``, if any.

        Walking up from the node means nested scopes resolve inside-out: with a
        submenu open, its scope answers for the focus inside it, not the parent
        menu's.
        """
        if node is None:
            return None

        widget: Optional[Widget] = node.owner
        while widget is not None:
            if isinstance(widget, InteractionHostMixin):
                scope = widget.get_node(FocusScope)
                if isinstance(scope, FocusScope):
                    return scope
            widget = getattr(widget, "_parent", None)
        return None

    def _scope_owner_node(self, scope: Optional[FocusScope], nodes: list[FocusNode]) -> Optional[FocusNode]:
        """Return ``scope``'s own Tab stop — the FocusNode of the widget hosting it."""
        if scope is None:
            return None

        owner = scope.owner
        if not isinstance(owner, InteractionHostMixin):
            return None

        node = owner.get_node(FocusNode)
        if isinstance(node, FocusNode) and node in nodes:
            return node
        return None

    def _focus_traversal_target(self, node: FocusNode, go_back: bool) -> None:
        """Focus ``node`` as a Tab traversal target, then enter the innermost scope around it.

        A scope entered from the outside starts at its last member on Shift+Tab
        and at its first otherwise, so Shift+Tab into a range slider lands on the
        far handle rather than walking the whole widget again.
        """
        self.request_focus(node, FocusSource.KEYBOARD)
        try:
            scope = self._focus_scope_for(node)
            if scope is not None:
                scope.on_enter(go_back)
        except Exception:
            exception_once(logger, "app_focus_scope_enter_exc", "Focus scope entry raised")

    @_batched
    def _dispatch_key_press(self, key, modifier_keys=0):
        """Route a key press. Returns True if handled.

        Tab moves the focus. Any other key goes to the focused node, then to the
        shortcut bindings.

        Escape goes to a back action first. When something takes one (see
        :meth:`can_handle_back_event`), the press is consumed and only latched:
        :meth:`_dispatch_key_release` runs :meth:`handle_back_event` on the
        release, so a held key repeats nothing and a full key tap pops once.
        When nothing takes one, Escape goes to the focused node and then to the
        ``key_shortcut`` bindings like any other key; when nothing takes it
        there either, it returns False and the window does nothing with it.

        While an open modal child blocks this window, the key is delivered to
        nothing and the call returns True.

        ``modifier_keys`` holds the physical modifier masks only, never
        ``MOD_ACCEL``; a sender resolves the primary modifier first.
        """
        # Framework modal: key input to a window blocked by an open modal
        # child is consumed (True), never delivered — reporting it unhandled
        # would let the backend's key defaults act on the blocked window.
        if self._modal_blocked():
            return True

        self._last_input_source = FocusSource.KEYBOARD

        kname = None
        try:
            if isinstance(key, str):
                kname = key.lower()
        except Exception:
            debug_once(logger, "app_key_name_lower_exc", "Failed to normalize key name")
            kname = None

        if kname == "escape":
            self._escape_takes_back = self.can_handle_back_event()
            if self._escape_takes_back:
                # Consume without acting -- the release half runs back navigation.
                return True

        if kname == "tab":
            # Treat bit0 as shift (matches pyglet MOD_SHIFT in practice).
            go_back = bool(int(modifier_keys) & 1)

            # 1. The scope enclosing the focused node decides first. It may rove
            #    between its own members or consume Tab at its boundary (a menu
            #    dismisses itself), and it must get the chance before the global
            #    sequence does — the focused node may not even be a Tab stop.
            scope = None
            try:
                scope = self._focus_scope_for(self._focused_node)
                if scope is not None and scope.handle_tab(go_back):
                    # Roving inside the scope leaves the focused node as it is (a
                    # slider keeps focus while Tab moves between its handles), so
                    # announce that the focus is keyboard-driven again — the user
                    # may have been dragging it a moment ago.
                    if self._focused_node is not None:
                        self._focused_node.notify_focus_source(FocusSource.KEYBOARD)
                    return True
            except Exception:
                exception_once(logger, "app_dispatch_tab_scope_exc", "Focus scope Tab handling raised")

            # 2. Global traversal over the Tab stops.
            nodes = self._collect_focus_nodes()
            if nodes:
                try:
                    cur = self._focused_node
                    if cur not in nodes:
                        # The focused node is no Tab stop (a menu item, say). If Tab
                        # just escaped its scope, resume from the scope's own stop so
                        # the group is left in the direction the user asked for.
                        cur = self._scope_owner_node(scope, nodes)

                    if cur is None:
                        self._focus_traversal_target(nodes[0], go_back)
                        return True

                    idx = nodes.index(cur)
                    next_idx = (idx - 1) % len(nodes) if go_back else (idx + 1) % len(nodes)
                    self._focus_traversal_target(nodes[next_idx], go_back)
                    return True
                except Exception:
                    exception_once(logger, "app_dispatch_tab_traversal_exc", "Tab focus traversal raised")

            return False

        # 2. Try FocusNode bubbling (New System)
        if self._focused_node:
            try:
                if self._focused_node.handle_key_event(kname or str(key), modifier_keys):
                    return True
            except Exception as exc:
                self._contain_focused_failure(exc, "key event")

        # 3. Unhandled by the focused widget: offer it to the key_shortcut
        #    bindings, narrowest scope first.
        if self._dispatch_shortcut(kname or str(key), modifier_keys):
            return True

        return False

    def _dispatch_shortcut(self, key: str, modifier_keys: int) -> bool:
        """Offer a key press the focused widget declined to the ``key_shortcut`` bindings.

        The scopes are consulted narrowest first, so whatever is closest to the
        user's attention wins: bindings enclosing the focused node, then bindings
        on the topmost interactable layer, then merely-mounted ones. The first
        scope that matches decides; the rest are not consulted. Returns True if a
        binding was triggered.

        A focused text field declines printable keys on the ``on_key`` route even
        though it is about to insert them as text through ``on_text``, so
        "declined" cannot be taken at face value here: a key the field will type
        is withheld from the bindings outright.
        """
        if self._text_input_claims(key, modifier_keys):
            return False

        if self._dispatch_focus_scoped_shortcut(key, modifier_keys):
            return True

        nodes = self._collect_nodes(ShortcutNode)
        if self._dispatch_unordered_shortcut(nodes, key, modifier_keys, ShortcutScope.FOREGROUND):
            return True
        return self._dispatch_unordered_shortcut(nodes, key, modifier_keys, ShortcutScope.MOUNT)

    def _text_input_claims(self, key: str, modifier_keys: int) -> bool:
        """Return True if the focused node will consume ``key`` as text input.

        Two questions, both of which must hold: does the focused chain take text
        at all (a fact — it is the chain ``on_text`` is delivered along), and is
        this key one that text input may claim (an approximation, deliberately
        biased toward text; see :func:`produces_text`).
        """
        node = self._focused_node
        if node is None:
            return False
        try:
            if not node.accepts_text_input:
                return False
        except Exception:
            exception_once(logger, "app_accepts_text_input_exc", "FocusNode.accepts_text_input raised")
            return False
        return produces_text(key, modifier_keys)

    def _dispatch_focus_scoped_shortcut(self, key: str, modifier_keys: int) -> bool:
        """Trigger the innermost FOCUS-scoped binding enclosing the focused node."""
        node = self._focused_node
        if node is None:
            return False

        widget: Optional[Widget] = node.owner
        while widget is not None:
            try:
                if isinstance(widget, InteractionHostMixin):
                    shortcut_node = widget.get_node(ShortcutNode)
                    if isinstance(shortcut_node, ShortcutNode):
                        binding = shortcut_node.match(key, modifier_keys, ShortcutScope.FOCUS)
                        if binding is not None:
                            shortcut_node.trigger(binding)
                            return True
            except Exception:
                exception_once(logger, "app_dispatch_focus_shortcut_exc", "Focus-scoped shortcut dispatch raised")
            widget = getattr(widget, "_parent", None)

        return False

    def _dispatch_unordered_shortcut(
        self,
        nodes: list[ShortcutNode],
        key: str,
        modifier_keys: int,
        scope: ShortcutScope,
    ) -> bool:
        """Trigger the one binding matching ``key`` in ``scope``, if it is unambiguous.

        FOREGROUND and MOUNT bindings have no ordering between them — two
        displayed panes can bind the same gesture with nothing to choose between
        them. Rather than picking arbitrarily, an ambiguous match fires nothing
        and warns (as Qt does). ``ShortcutScope.FOCUS`` is the way to express a
        gesture whose target depends on which pane is active.
        """
        matches: list[Tuple[ShortcutNode, ShortcutBinding]] = []
        for node in nodes:
            try:
                if scope is ShortcutScope.FOREGROUND:
                    owner = node.owner
                    if owner is None or not is_foreground(owner):
                        continue
                binding = node.match(key, modifier_keys, scope)
                if binding is not None:
                    matches.append((node, binding))
            except Exception:
                exception_once(logger, "app_dispatch_shortcut_match_exc", "Shortcut match raised")

        if not matches:
            return False

        if len(matches) > 1:
            owners = ", ".join(type(node.owner).__name__ for node, _ in matches)
            warning_once(
                logger,
                f"app_ambiguous_shortcut:{scope.value}:{key}:{modifier_keys}",
                "Ambiguous %s shortcut: %s is bound by %d widgets (%s). Firing none — "
                "use ShortcutScope.FOCUS if the target depends on which one is active.",
                scope.value,
                key,
                len(matches),
                owners,
            )
            return False

        node, binding = matches[0]
        node.trigger(binding)
        return True

    def _collect_nodes(self, node_type: type[_NodeT]) -> list[_NodeT]:
        """Collect every ``node_type`` node in the widget tree, in tree order."""
        res: list[_NodeT] = []

        def walk(w: Widget) -> None:
            try:
                if isinstance(w, InteractionHostMixin):
                    node = w.get_node(node_type)
                    if isinstance(node, node_type):
                        res.append(node)
            except Exception:
                exception_once(logger, "app_collect_nodes_walk_exc", "Collecting interaction nodes raised")
            try:
                for c in w.children_snapshot():
                    walk(c)
            except Exception:
                exception_once(
                    logger,
                    "app_collect_nodes_children_exc",
                    "Traversing children_snapshot raised",
                )
            try:
                built = getattr(w, "built_child", None)
                if built is not None and built is not w:
                    walk(built)
            except Exception:
                exception_once(
                    logger,
                    "app_collect_nodes_built_child_exc",
                    "Traversing built_child raised",
                )

        try:
            root = self._root
            if root is not None:
                walk(root)
        except Exception:
            exception_once(logger, "app_collect_nodes_root_exc", "Collecting interaction nodes from root raised")
        return res

    def _intent_targets(self) -> IntentTargets:
        """The intent handlers of the tree as it is now, for one look."""
        return IntentTargets(self)

    def _intent_origin(self) -> Optional[Widget]:
        """The widget a ``FOCUS`` intent handler is looked for around, or ``None``.

        The one focused last outside the menu bar: opening a menu moves the
        focus, and must not change what its entries act on. ``None`` once that
        widget has left the tree.
        """
        node = self._intent_focus() if self._intent_focus is not None else None
        owner = node.owner if node is not None else None
        if owner is None or self._root is None:
            return None
        return owner if is_self_or_descendant(owner, self._root) else None

    @_batched
    def _dispatch_key_release(self, key, modifier_keys=0) -> bool:
        """Handle key releases, mirroring :meth:`_dispatch_key_press`.

        The release of an Escape press a back action took runs
        :meth:`handle_back_event` and reaches nothing else. Every other release,
        an Escape no back action took among them, is routed to the focused
        :class:`FocusNode` via :meth:`FocusNode.handle_key_release_event`, with
        the same bubbling semantics as key press. Unlike a press there is no Tab
        traversal — traversal is a press-time action. Returns True if handled.

        While an open modal child blocks this window, the key is delivered to
        nothing and the call returns True.

        ``modifier_keys`` holds the physical modifier masks only, never
        ``MOD_ACCEL``; a sender resolves the primary modifier first.
        """
        if self._modal_blocked():
            return True

        kname = None
        try:
            if isinstance(key, str):
                kname = key.lower()
        except Exception:
            debug_once(logger, "app_key_release_name_lower_exc", "Failed to normalize key name")
            kname = None

        if kname == "escape" and self._escape_takes_back:
            self._escape_takes_back = False
            spawn_task(self.handle_back_event(), owner_name="App.on_key_release(escape)")
            return True

        if self._focused_node:
            try:
                if self._focused_node.handle_key_release_event(kname or str(key), modifier_keys):
                    return True
            except Exception as exc:
                self._contain_focused_failure(exc, "key release")

        return False

    @property
    def last_input_source(self) -> FocusSource:
        """Whether the user drove this window last with the keyboard or a pointer.

        A widget that takes focus on its own, such as a menu that focuses its
        first item when it opens, passes it on, so a mouse-opened menu shows no
        keyboard focus ring.
        """
        return self._last_input_source

    @property
    def modifier_keys(self) -> int:
        """The keyboard-modifier keys currently held down.

        A bitmask of ``MOD_SHIFT``/``MOD_CTRL``/``MOD_ALT``/``MOD_META``. This is
        the single authoritative source of "which modifier keys are down",
        maintained by the backend on every key press and release and cleared on
        window deactivation. It is exposed for framework internals only and must
        not be treated as mutable application state.
        """
        return self._modifier_keys

    def _set_modifier_keys(self, modifier_keys: int) -> None:
        """Update the authoritative modifier-key mask (framework-internal).

        When the mask actually changes, a synthetic pointer event is delivered
        to the widget under (or capturing) the pointer via
        :meth:`_dispatch_modifier_keys_change` so ``pointer_input`` handlers can
        react to a modifier press/release even while the pointer is stationary.
        While an open modal child blocks this window, the mask changes and no
        event is delivered.
        """
        try:
            new_mask = int(modifier_keys)
        except Exception:
            debug_once(logger, "app_set_modifier_keys_exc", "Failed to set modifier-key mask")
            new_mask = 0
        if new_mask == self._modifier_keys:
            return
        self._modifier_keys = new_mask
        if not self._modal_blocked():
            self._dispatch_modifier_keys_change()

    def _clear_modifier_keys(self) -> None:
        """Clear the authoritative modifier-key mask (framework-internal).

        Called when the window loses focus so that a modifier released while the
        app was inactive cannot leave a permanently stuck mask. It drops the
        latch of an Escape press as well, so a release that comes after focus
        returns runs no back action. The synthetic pointer event goes out even
        while an open modal child blocks this window.
        """
        self._escape_takes_back = False
        if self._modifier_keys == 0:
            return
        self._modifier_keys = 0
        # Opening a modal deactivates its parent: a gated reset would leave a handler holding the modifier.
        self._dispatch_modifier_keys_change()

    @_batched
    def _dispatch_modifier_keys_change(self) -> None:
        """Notify ``pointer_input`` handlers that the modifier-key mask changed.

        The synthetic event is placed at the last known pointer position and
        routed to the widget currently capturing the pointer, or failing that
        the widget under the pointer. Only :class:`PointerListenerNode` instances
        that are inside or captured respond (see
        :meth:`InteractionHostMixin.dispatch_modifier_keys_change`).
        """
        pos = self._last_pointer_pos
        if pos is None:
            return

        manager = self._pointer_capture_manager
        target: Any = None
        if manager is not None:
            target = manager.owner_of(self._primary_pointer_id)
        if target is None:
            target = self._last_hover_target
        if target is None:
            return

        event = PointerEvent.mouse_event(
            self._primary_pointer_id,
            PointerEventType.MOVE,
            pos[0],
            pos[1],
            buttons=self._last_pointer_buttons,
            modifier_keys=self._modifier_keys,
        )

        current = target
        visited: set[int] = set()
        while current is not None and id(current) not in visited:
            visited.add(id(current))
            dispatcher = getattr(current, "dispatch_modifier_keys_change", None)
            if callable(dispatcher):
                try:
                    if dispatcher(event):
                        self.invalidate()
                        return
                except Exception:
                    exception_once(
                        logger,
                        "app_dispatch_modifier_keys_change_exc",
                        "dispatch_modifier_keys_change raised (target=%s)",
                        type(current).__name__,
                    )
            current = getattr(current, "_parent", None)

    @_batched
    def _dispatch_text(self, text: str) -> bool:
        """Deliver text to the focused node. Returns True if handled.

        While an open modal child blocks this window, the text is delivered to
        nothing and the call returns True.
        """
        if self._modal_blocked():
            return True
        if self._focused_node:
            try:
                if self._focused_node.handle_text_event(text):
                    return True
            except Exception as exc:
                self._contain_focused_failure(exc, "text event")
        return False

    @_batched
    def _dispatch_text_motion(self, motion: int, select: bool = False) -> bool:
        """Handle text motion events (arrow keys, home/end, etc).

        While an open modal child blocks this window, the motion is delivered
        to nothing and the call returns True.
        """
        if self._modal_blocked():
            return True
        if self._focused_node:
            try:
                if self._focused_node.handle_text_motion_event(motion, select):
                    return True
            except Exception as exc:
                self._contain_focused_failure(exc, "text motion")
        return False

    @_batched
    def _dispatch_ime_composition(self, text: str, start: int, length: int) -> bool:
        """Handle IME composition events.

        While an open modal child blocks this window, the composition is
        delivered to nothing and the call returns True.
        """
        if self._modal_blocked():
            return True
        if self._focused_node:
            try:
                if hasattr(self._focused_node, "handle_ime_composition_event"):
                    if self._focused_node.handle_ime_composition_event(text, start, length):
                        return True
            except Exception as exc:
                self._contain_focused_failure(exc, "IME composition")
        return False

    def _contain_focused_failure(self, exc: Exception, site: str) -> None:
        node = self._focused_node
        owner = type(getattr(node, "owner", None) or node).__name__
        exception_once_per_exc(
            logger, f"app_focused_node_exc:{site}:{owner}", "The focused node's %s raised (owner=%s)", site, owner
        )
        report_contained(exc, owner=owner, site=site)

    @_batched
    def _dispatch_mouse_press(self, x: int, y: int, *, button: Optional[int] = None, modifier_keys: int = 0):
        """Deliver a button press at ``(x, y)``, in logical pixels from the window's top left.

        The press handler and the focus change the press causes run in one batch.
        """
        if self._modal_blocked():
            return
        self._last_input_source = FocusSource.POINTER
        _dispatch_mouse_press_fn(self, x, y, button=button, modifier_keys=modifier_keys)

    @_batched
    def _dispatch_mouse_release(self, x: int, y: int, *, button: Optional[int] = None, modifier_keys: int = 0):
        """Deliver a button release at ``(x, y)``, in logical pixels from the window's top left, in one batch."""
        if self._modal_blocked():
            return
        _dispatch_mouse_release_fn(self, x, y, button=button, modifier_keys=modifier_keys)

    @_batched
    def _dispatch_mouse_scroll(
        self, x: int, y: int, scroll_x: float, scroll_y: float, *, modifier_keys: Optional[int] = None
    ) -> Optional[Widget]:
        """Deliver a wheel event in one batch; return the widget that consumed it, if any.

        ``x`` and ``y`` are logical pixels from the window's top left.
        ``modifier_keys`` is the mask the event carries. A backend whose wheel
        event reports no modifiers passes ``None``, and the event carries the
        keys the window holds.
        """
        if self._modal_blocked():
            return None
        held = self._modifier_keys if modifier_keys is None else modifier_keys
        return _dispatch_mouse_scroll_fn(self, x, y, scroll_x, scroll_y, modifier_keys=held)

    @_batched
    def _dispatch_file_drop(self, x: int, y: int, paths: Sequence[str]) -> Optional[Widget]:
        """Deliver an OS file drop in one batch; return the widget that consumed it, if any.

        ``x`` and ``y`` are logical pixels from the window's top left.
        """
        if self._modal_blocked():
            return None
        return _dispatch_file_drop_fn(self, x, y, paths)

    def _handle_pointer_cancel(
        self,
        pointer_id: int,
        widget: Optional[Widget],
        last_event: Optional[PointerEvent],
    ) -> None:
        if widget is None:
            return
        pivot = last_event or PointerEvent(
            id=pointer_id,
            type=PointerEventType.CANCEL,
            x=0.0,
            y=0.0,
            pointer_type=PointerType.UNKNOWN,
            timestamp=time.time(),
        )
        cancel_event = PointerEvent(
            id=pointer_id,
            type=PointerEventType.CANCEL,
            x=pivot.x,
            y=pivot.y,
            pointer_type=pivot.pointer_type,
            button=pivot.button,
            buttons=pivot.buttons,
            timestamp=time.time(),
            modifier_keys=pivot.modifier_keys,
        )
        try:
            widget.dispatch_pointer_event(cancel_event)
        except Exception as exc:
            owner = type(widget).__name__
            exception_once_per_exc(
                logger,
                f"app_pointer_cancel_dispatch_exc:{owner}",
                "dispatch_pointer_event(CANCEL) raised (target=%s)",
                owner,
            )
            report_contained(exc, owner=owner, site="pointer event")

    def _render_frame(self, dt: float) -> None:
        """Draw this window's frame on its OS window and flip it."""
        window = self._window
        if window is None or getattr(window, "has_exit", False):
            return
        # A hidden window produces no frames; :meth:`show` invalidates, so the
        # first frame after reappearing repaints everything that changed.
        if not self._visible_obs.value:
            return
        self._flush_frame_queues()
        try:
            window.switch_to()
            window.dispatch_event("on_draw")
            window.flip()
            # Not after a draw that raised: one that raises every frame would ask for frames without end.
            self._request_frame_for_pending_layout()
        except RendererError:
            raise
        except Exception:
            exception_once(logger, "app_window_draw_flip_exc", "Window draw/flip raised")

    def _request_frame_for_pending_layout(self) -> None:
        """Ask for the next frame while a subtree waits to be laid out, or a widget to hear it is shown.

        A frame's last step. A widget mounted during the paint waits so.
        The frame just drawn cleared the dirty flags, so a request made
        earlier in it would re-blit the frame with the blank in it.
        """
        if has_pending_layout(self) or shown_changes_waiting():
            self.invalidate()

    def _flush_frame_queues(self) -> None:
        """Run what is queued for the start of a frame: size callbacks, builds, then ViewModel stops."""
        run_frame_queues()

    def _rebuild_content_root(self, new_factory: "RootFactory | None" = None) -> _ContentRoot:
        """Rebuild the content subtree from the root factory.

        Re-invokes the root factory, rebuilds the Navigator/Overlay stack and
        re-wraps it with the preserved chrome shell and AppScope. The window's
        shell — OS window, chrome, theme — is left untouched, and so is its
        current navigator/overlay: the result is **not** mounted, swapped in, or
        adopted until :meth:`_commit_content_root` takes it. Splitting build from
        commit lets the hot-reload orchestrator snapshot old state and restore it
        into the new tree before it is mounted, and keeps a failed commit from
        leaving the window pointing at a tree that never went on screen.

        Args:
            new_factory: Optional replacement factory re-fetched from a reloaded
                module. When given, it becomes the new source of truth (the
                factory captured at construction may reference stale module
                globals after a reload). When ``None``, the current factory is
                reused.

        Returns:
            The freshly built content root, its ``widget`` chrome + AppScope
            wrapped.
        """
        if new_factory is not None:
            self._root_factory = new_factory

        content_root = self._root_factory()
        if not isinstance(content_root, Widget):
            raise TypeError("root factory must return a Widget instance.")

        from nuiitivet.navigation import Navigator

        if isinstance(content_root, Navigator):
            navigator = content_root
        else:
            navigator = self._build_default_navigator(content_root)

        content = self._build_root_navigation_stack(
            navigator=navigator,
            overlay_factory=self._overlay_factory,
        )
        return replace(content, widget=self._wrap_with_chrome_and_scope(content.widget))

    def _commit_content_root(self, content: _ContentRoot) -> None:
        """Swap in a rebuilt content root: unmount the old tree, mount the new.

        The counterpart to :meth:`_rebuild_content_root`. Unmounts the previous
        root, installs the new widget as ``self.root``, adopts its navigator and
        overlay, mounts it against this window, and forces a repaint. Intended
        for the hot-reload path; the window's shell and its OS window are
        preserved across the swap.

        Adoption happens here rather than at build time so that a reload which
        builds cleanly but fails on the way in leaves ``self.navigator`` and
        ``self.overlay`` pointing at the tree the user can still see.

        Args:
            content: A content root produced by :meth:`_rebuild_content_root`.
        """
        new_root = content.widget
        old_root = self._root
        if old_root is not None and old_root is not new_root:
            try:
                old_root.unmount()
            except Exception:
                exception_once(logger, "app_reload_unmount_exc", "old root.unmount() raised")
            # The old tree's ViewModels stop before the new tree's start.
            flush_view_model_stops()

        # Drop interaction state that pointed into the now-unmounted tree.
        # These are strong references (focus/hover/pressed targets), so leaving
        # them set would retain the old tree until the next interaction replaces
        # them — a leak counter to the reload's "no stale old-tree references"
        # goal. Pointer captures are weak but are released too so a subsequent
        # motion/release does not route to a dead capture.
        self._reset_interaction_state()

        self.root = new_root
        self._navigator = content.navigator
        self._overlay = content.overlay
        try:
            new_root.mount(self)
        except Exception:
            exception_once(logger, "app_reload_mount_exc", "new root.mount() raised")

        self._last_layout_size = None
        self._paint_dirty = True
        self.invalidate()

    def _reset_interaction_state(self) -> None:
        """Clear focus/hover/pressed targets and pointer captures.

        Used by the hot-reload swap and by :meth:`close` so no strong reference
        into the old, unmounted tree survives. Safe to call at any time; it only
        nulls window-held references and drops capture records (without dispatching a
        cancel to the — now unmounted — captured widgets).
        """
        self._focused_node = None
        self._focus_to_reveal = None
        self._focus_handoff = None
        self._focused_target = None
        self._overlay_focus_trap.clear()
        self._focus_left.clear()
        self._last_hover_target = None
        self._last_hover_refusing = frozenset()
        self._last_hover_pos = None
        self._apply_mouse_cursor(MouseCursor.DEFAULT)
        manager = getattr(self, "_pointer_capture_manager", None)
        if manager is not None:
            try:
                for pointer_id in manager.captured_pointer_ids():
                    manager.release(pointer_id)
            except Exception:
                exception_once(logger, "app_reload_capture_release_exc", "pointer capture release raised")

    # --- Window operations ---------------------------------------------
    # Each is a no-op when the OS window does not exist (not realized yet, or
    # already closed).

    def center(self) -> None:
        """Center the window on its screen."""
        window = self._window
        if window is None:
            return
        try:
            screen = window.screen
            if screen:
                width, height = self._os_window_size_in_units(window)
                x = (screen.width - width) // 2
                y = (screen.height - height) // 2
                window.set_location(x, y)
        except Exception:
            exception_once(logger, "window_center_exc", "Window.center failed")

    def maximize(self) -> None:
        """Maximize the window."""
        window = self._window
        if window is None:
            return
        self._maximize_on_first_show = False
        try:
            # Save current window rect before maximizing
            try:
                wx, wy = window.get_location()
                ww, wh = self._os_window_size_in_units(window)
                self._saved_window_rect = (wx, wy, ww, wh)
            except Exception:
                self._saved_window_rect = None

            if sys.platform == "darwin":
                try:
                    from pyglet.libs.darwin import cocoapy
                    from pyglet.libs.darwin.cocoapy import cocoatypes

                    ns_window = window._nswindow
                    screen = ns_window.screen()
                    if screen is None:
                        # A window whose frame is on no screen.
                        screen = cocoapy.ObjCClass("NSScreen").mainScreen()
                    # visibleFrame returns NSRect
                    visible_frame = cocoapy.send_message(screen, "visibleFrame", restype=cocoatypes.NSRect)
                    # setFrame:display:
                    # void setFrame:(NSRect)frameRect display:(BOOL)flag
                    cocoapy.send_message(
                        ns_window,
                        "setFrame:display:",
                        visible_frame,
                        True,
                        argtypes=[cocoatypes.NSRect, ctypes.c_bool],
                    )
                except Exception:
                    # Fallback if something goes wrong (e.g. older pyglet)
                    window.maximize()
            else:
                window.maximize()
        except Exception:
            exception_once(logger, "window_maximize_exc", "Window.maximize failed")

    def minimize(self) -> None:
        """Minimize the window."""
        window = self._window
        if window is None:
            return
        try:
            window.minimize()
        except Exception:
            exception_once(logger, "window_minimize_exc", "Window.minimize failed")

    def restore(self) -> None:
        """Restore the window from maximized/minimized/full-screen state.

        From maximized the window returns to the size and place it had when
        :meth:`maximize` ran, or the ``width``, ``height`` and
        ``window_position`` it was opened with under ``maximized=True``.
        """
        window = self._window
        if window is None:
            return
        self._maximize_on_first_show = False
        try:
            if window.fullscreen:
                window.set_fullscreen(False)
                return

            from nuiitivet.backends.pyglet.window_state import leave_os_window_state, os_window_state

            state = os_window_state(window)
            if state == "normal":
                # Left maximized through the OS: the saved rect no longer applies.
                self._saved_window_rect = None
            else:
                try:
                    leave_os_window_state(window, state)
                except Exception:
                    exception_once(logger, "window_restore_os_state_exc", "Leaving the OS window state failed")

            # Brings a minimized window back on macOS and Linux, and raises it.
            if hasattr(window, "activate"):
                window.activate()

            if state != "minimized" and self._saved_window_rect is not None:
                try:
                    rx, ry, rw, rh = self._saved_window_rect
                    window.set_location(rx, ry)
                    window.set_size(rw, rh)
                    self._saved_window_rect = None
                except Exception:
                    exception_once(logger, "window_restore_rect_exc", "Failed to restore window rect")
        except Exception:
            exception_once(logger, "window_restore_exc", "Window.restore failed")

    def full_screen(self) -> None:
        """Enter full screen mode (no toggle; :meth:`restore` is the way back)."""
        window = self._window
        if window is None:
            return
        try:
            window.set_fullscreen(True)
        except Exception:
            exception_once(logger, "window_full_screen_exc", "Window.full_screen failed")

    def move_to(self, x: int, y: int) -> None:
        """Move the window to the screen position ``(x, y)``, in the platform's window units."""
        window = self._window
        if window is None:
            return
        try:
            window.set_location(int(x), int(y))
        except Exception:
            exception_once(logger, "window_move_to_exc", "Window.move_to failed")

    def resize(self, width: int, height: int) -> None:
        """Resize the window to ``width`` x ``height`` logical pixels."""
        window = self._window
        if window is None:
            return
        try:
            window.set_size(int(round(self._to_window_units(width))), int(round(self._to_window_units(height))))
        except Exception:
            exception_once(logger, "window_resize_exc", "Window.resize failed")
