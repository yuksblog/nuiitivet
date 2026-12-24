"""``mount(widget)`` -- test one widget, with no App stack under it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, NamedTuple, Optional, cast

from nuiitivet.observable import State
from nuiitivet.platform.badge import BadgeValue
from nuiitivet.theme.manager import ThemeManager

from ._support import _HarnessBase

if TYPE_CHECKING:
    from nuiitivet.runtime.app import App
    from nuiitivet.runtime.protocols import AppProtocol


class Invalidation(NamedTuple):
    """One recorded repaint request, with the flags it carried."""

    immediate: bool
    content: bool


class WidgetHost(_HarnessBase):
    """The minimal app a mounted widget is hosted by.

    Implements the whole host contract a widget can reach for -- the full
    ``invalidate`` signature, a ``ThemeManager`` behind an ``AppScope``, every
    ``AppProtocol`` member (``App.of`` returns the host), and the
    ``root`` / ``width`` / ``height`` the interaction core settles against -- so
    nobody has to reverse-engineer it from whichever widget they happen to be
    testing. Construct it through :func:`mount`.

    It observes; it does not drive. The action verbs go through an ``App``'s own
    pointer dispatch, which this deliberately does not reimplement, so clicking
    and typing are :class:`~nuiitivet.testing.AppHarness`'s half of the package.

    Attributes:
        width: The width :meth:`layout` was given; ``None`` before it.
        height: The height :meth:`layout` was given; ``None`` before it.
        invalidations: Each repaint the tree requested since mount, in order.
            Clear it before a change to count that change's alone.
        exit_requests: The exit code of each ``App.of(widget).exit()``. Nothing
            exits.
        theme_requests: Each theme passed to ``set_theme()``. The tree keeps its
            theme; :meth:`push_theme` changes it.
        theme_registry: The themes passed to ``register_themes()``.
    """

    __test__ = False

    def __init__(
        self,
        widget: Any,
        *,
        theme: Optional[Any] = None,
        scope: bool = True,
        leak_check: Optional[str] = None,
        callback_errors: Optional[str] = None,
    ) -> None:
        if theme is not None and not scope:
            raise ValueError(
                "theme= and scope=False contradict each other: scope=False mounts "
                "the widget with no AppScope, so there is no provider for a theme "
                "to be served through. Pass one or the other."
            )
        super().__init__(leak_check=leak_check, callback_errors=callback_errors)

        self.width: Optional[float] = None
        self.height: Optional[float] = None
        self.invalidations: List[Invalidation] = []
        self.exit_requests: List[int] = []
        self.theme_requests: List[Any] = []
        self.theme_registry: dict[str, Any] = {}
        self._badge: State[BadgeValue] = State(None)
        self._ui_scale: State[Optional[float]] = State(None)

        if theme is None:
            # The theme ``nv.App`` installs, as AppHarness defaults to MaterialApp:
            # under a theme with no Material extension every Material color role
            # resolves transparent. Deferred, so a test that passes its own theme
            # never pulls in the design system.
            from nuiitivet.material.theme.material_theme import MaterialThemeFactory

            theme = MaterialThemeFactory.light("#6750A4")
        self._theme_manager = ThemeManager(initial=theme)
        self._scope_installed = scope
        self._widget = widget

        if scope:
            from nuiitivet.layout.geometry import Geometry
            from nuiitivet.runtime.app import AppScope

            # The same wrapping the App builds, for the same reason: Theme.of and
            # Geometry.of must resolve here exactly as they do in a real app, or a
            # widget passes its test against a fallback it never runs against.
            #
            # AppScope is typed for an App and reads its ``_theme_manager``. The
            # host stands in for one: ``App.of`` returns it, so it needs every
            # ``AppProtocol`` member, and the annotation makes mypy check that.
            app: AppProtocol = self
            self.root: Any = AppScope(app=cast("App", app), child=Geometry(widget))
        else:
            self.root = widget

        # The real App fans a theme change out to each open window's tree
        # (invalidate the marked readers, request a repaint); the host mimics
        # that so pushing a theme through :attr:`theme_manager` behaves the way
        # it does in an app.
        if scope:
            self._theme_manager.on_change = self._on_theme_changed

        # Registered before the mount, so a widget whose ``on_mount`` raises is
        # still unmounted at teardown rather than left attached.
        self._register()
        self.root.mount(self)

    def _on_theme_changed(self, _theme: Any) -> None:
        from nuiitivet.theme.dependency import invalidate_theme_readers

        invalidate_theme_readers(self.root)
        self.invalidate()

    # -- the host contract -------------------------------------------------

    def invalidate(self, immediate: bool = False, content: bool = True) -> None:
        """Record a repaint request. The full signature, so nothing has to guess."""
        self.invalidations.append(Invalidation(immediate=immediate, content=content))

    # ``App.of(context)`` resolves to this host, so it answers the
    # ``AppProtocol`` members a widget can reach. With no real app there is
    # nothing to act *on*, so the host records each call and holds each State
    # -- which is also the assertion a widget test wants: "tapping this exited
    # the app".

    def exit(self, exit_code: int = 0) -> None:
        """Record an exit request. Read :attr:`exit_requests`."""
        self.exit_requests.append(exit_code)

    def set_theme(self, theme: Any) -> None:
        """Record a theme switch request. Read :attr:`theme_requests`.

        Recorded, not applied: to actually push a theme through the tree, use
        :meth:`push_theme`.
        """
        self.theme_requests.append(theme)

    def register_themes(self, themes: dict[str, Any]) -> None:
        """Record registered themes into :attr:`theme_registry`."""
        self.theme_registry.update(themes)

    @property
    def badge(self) -> State[BadgeValue]:
        """The app's badge. Read ``value`` for what the widget wrote; ``None`` until then."""
        return self._badge

    @property
    def ui_scale(self) -> State[Optional[float]]:
        """The app's UI scale. Read ``value`` for what the widget wrote; ``None`` until then.

        Held, not applied: the layout stays at the size :meth:`layout` gave.
        """
        return self._ui_scale

    @property
    def invalidate_count(self) -> int:
        """How many repaints :attr:`invalidations` holds: since mount, or since it was cleared.

        :meth:`settle` requests none.

        Assert ``> 0`` or ``== 0``. An exact count is an implementation detail:
        coalesce two invalidations into one and ``== 2`` breaks with no change in
        behaviour. What the counter is genuinely for is "this must not repaint per
        keystroke", which ``== 0`` says and a number does not.
        """
        return len(self.invalidations)

    @property
    def theme_manager(self) -> ThemeManager:
        """The manager behind the ``AppScope``. Push a theme to test adoption."""
        return self._theme_manager

    @property
    def widget(self) -> Any:
        """The widget under test, as passed to :func:`mount`."""
        return self._widget

    # -- harness surface ---------------------------------------------------

    @property
    def _settle_target(self) -> Any:
        return self

    @property
    def _query_root(self) -> Any:
        return self.root

    def layout(self, width: float, height: float) -> None:
        """Lay the tree out at this size, then settle.

        Explicit, with no default, on purpose: a size nobody chose makes every
        geometry failure -- and every ``TargetNotFoundError`` on a widget that was
        never laid out -- read as a harness bug rather than a missing call. Call
        it again to re-lay-out at a new size.
        """
        self._require_open()
        self.width = float(width)
        self.height = float(height)
        self.settle()

    def settle(self) -> None:
        """Flush what a change set off and lay the tree out again at the same size.

        A worker thread's ``State`` write lands; a ``debounce`` or any other
        delayed callback keeps waiting.

        Raises:
            RuntimeError: Before the first :meth:`layout`.
        """
        self._require_open()
        if self.width is None or self.height is None:
            raise RuntimeError(
                "nothing has been laid out yet: call host.layout(width, height) "
                "before settling. mount() gives the widget no size of its own, so "
                "there is no geometry to flush into."
            )
        super().settle()

    def push_theme(self, theme: Any) -> None:
        """Install a new theme and settle, so adoption is observable.

        The question this answers is "does my widget follow a theme change",
        which is a different one from "did it pick the theme up at mount".
        """
        self._require_open()
        self._theme_manager.set_theme(theme)
        self.settle()

    def _teardown(self) -> None:
        self.root.unmount()


def mount(
    widget: Any,
    *,
    theme: Optional[Any] = None,
    scope: bool = True,
    leak_check: Optional[str] = None,
    callback_errors: Optional[str] = None,
) -> WidgetHost:
    """Mount ``widget`` on a minimal host, for a single-widget test.

    Use it as a context manager; the widget is unmounted on exit, so a test
    cannot leave one subscribed to a live State for the rest of the
    session::

        with mount(card) as host:
            host.layout(400, 200)
            card.expanded.value = True
            host.settle()
            assert host.get(key="body").is_reachable

    Args:
        widget: The widget under test.
        theme: The theme served to it. Defaults to the theme ``nv.App``
            installs, the light Material theme of the seed color ``#6750A4``.
            An app on the plain theme passes ``theme=PlainTheme.light()``,
            from ``nuiitivet.theme.plain_theme``.
        scope: Whether to install the ``AppScope`` / ``Geometry`` providers a real
            app installs. ``False`` mounts the widget bare, which is what a test
            of the detached path -- a widget deliberately measured outside an App,
            as offscreen sizing does -- actually wants. Passing ``theme=`` with
            ``scope=False`` is a contradiction and raises.
        leak_check: ``"error"``, ``"warn"`` or ``"off"`` for the
            subscription-leak check at teardown, overriding the suite default in
            ``[tool.nuiitivet.testing]`` and the test's ``nuiitivet`` marker. The
            narrowest of the three wins.
        callback_errors: ``"error"``, ``"warn"`` or ``"off"`` for the check that a
            callback the framework contained fails the test, scoped and
            overridden the same way.

    Returns:
        The :class:`WidgetHost`, which is also the query surface.
    """
    return WidgetHost(
        widget,
        theme=theme,
        scope=scope,
        leak_check=leak_check,
        callback_errors=callback_errors,
    )


__all__ = ["Invalidation", "WidgetHost", "mount"]
