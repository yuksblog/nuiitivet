"""``AppHarness`` -- drive a whole screen in-process, with no window."""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Tuple

from nuiitivet._interaction import action as _action
from nuiitivet._interaction.perception import find_targets

from ._support import _describe_query, _HarnessBase, _require_one_identifier
from .errors import ActionNotHandledError, TargetNotFoundError


class AppHarness(_HarnessBase):
    """A real ``App``, arranged for a test: fixed size, settled, drivable.

    Everything a window would otherwise decide is pinned, so the same test gives
    the same answer on every machine::

        with AppHarness(CounterScreen(), size=(800, 600)) as app:
            app.click(key="increment")
            assert app.get(key="count").text == "Count: 1"

    The App it builds is ``nv.App`` -- the same class the app under test runs
    under, with the same overlay, theme and navigator -- so a screen that needs
    no setup in the app needs none here. ``app=`` swaps the class for a test
    that is about a different one.

    Under pytest, prefer the ``nuiitivet_app`` fixture, which owns the ``with``
    on the test's behalf -- the harness must be closed, and a test that forgets
    leaves its tree mounted and subscribed.

    The action verbs are the dev bridge's, targeting by the same ``key`` /
    ``label``, so what an author learns writing E2E carries straight down.
    :meth:`hover` is the one verb the bridge lacks. Two things differ, both
    because a test cannot read a result and judge the way an agent can: an
    ambiguous target raises instead of silently taking the first match, and a
    verb nothing consumed raises
    :class:`~nuiitivet.testing.errors.ActionNotHandledError` instead of reporting
    ``handled: False``.

    Not named ``TestApp``: pytest would try to collect it, and warn on the import
    line of every module that imported it.
    """

    __test__ = False

    def __init__(
        self,
        content: Any,
        *,
        size: Tuple[float, float],
        theme: Optional[Any] = None,
        app: Optional[Callable[..., Any]] = None,
        leak_check: Optional[str] = None,
        callback_errors: Optional[str] = None,
        **app_kwargs: Any,
    ) -> None:
        """Build an ``App`` around ``content`` and mount it at ``size``.

        Args:
            content: The screen under test -- a ``Widget`` instance (the normal
                form: the test keeps it and asserts on its ``State``s) or a
                zero-argument factory returning one, for the rebuild path.
            size: ``(width, height)``, **required**. There is no default on
                purpose: ``App`` would otherwise resolve ``"auto"`` against the
                root's preferred size, which is a machine-dependent number nobody
                chose, and every geometry failure downstream would read as a
                harness bug.
            theme: The theme to install. Defaults to the App's own default.
            app: The App class to build, defaulting to ``nv.App``
                (``MaterialApp``) -- the one an app author actually writes, so a
                screen that needs no setup in the app needs none here either.
                Pass ``app=App`` for the core ``nuiitivet.runtime.app.App``, the
                same downgrade the app would be making.
            leak_check: ``"error"``, ``"warn"`` or ``"off"`` for the
                subscription-leak check at teardown, overriding the suite default
                in ``[tool.nuiitivet.testing]`` and the test's ``nuiitivet``
                marker. The narrowest of the three wins.
            callback_errors: ``"error"``, ``"warn"`` or ``"off"`` for the check
                that a callback the framework contained fails the test, scoped
                and overridden the same way.
            **app_kwargs: Passed through to the main window's constructor
                (``overlay``, ``background``, ...).
        """
        # Defaulting to the Material App is what keeps the harness standing in
        # for the app rather than for a stripped-down cousin of it: the overlay,
        # the theme and the navigator all differ between the two, and a screen
        # written against ``nv.App`` would fail here on all three. The import is
        # deferred so the design system is only pulled in when it is the one
        # being built -- ``app=App`` never reaches it.
        if app is None:
            from nuiitivet.material.app import MaterialApp

            app = MaterialApp

        # The window class follows the app class: the core App hosts a core
        # Window; anything else (MaterialApp and its subclasses) hosts a
        # MaterialWindow, keeping the Material overlay/navigator defaults.
        if app.__module__ == "nuiitivet.runtime.app":
            from nuiitivet.runtime.window import Window as window_cls
        else:
            from nuiitivet.material.window import MaterialWindow as window_cls

        width, height = size
        super().__init__(leak_check=leak_check, callback_errors=callback_errors)
        # Before the tree mounts: anything it schedules on the way must land on
        # a clock we can pump rather than on the fallback clock's servicing thread.
        self._ensure_clock()
        try:
            self._app = app(
                window_cls(
                    content=content,
                    width=int(width),
                    height=int(height),
                    title=None,
                    chrome=None,
                    **app_kwargs,
                ),
                theme=theme,
            )
            # What run() does inside its loop; an async test is inside pytest-asyncio's.
            self._app._build_windows()
        except BaseException:
            # Nothing else will: the harness never reached the open-harness
            # registry, so no teardown sweep knows about its task observer.
            self._stop_observing()
            raise
        # The host surface (tree, size, dispatch) lives on the main window;
        # the App keeps only the runtime (theme, exit policy, dispatch).
        self._host = self._app._main_window
        # Registered as soon as there is a mounted tree to tear down, so a
        # screen whose first settle raises is still cleaned up.
        self._register()
        self.settle()

    # -- harness surface ---------------------------------------------------

    @property
    def app(self) -> Any:
        """The underlying ``App``. The escape hatch, greppable on purpose."""
        self._require_open()
        return self._app

    @property
    def window(self) -> Any:
        """The underlying main ``Window`` (the host the tree mounts against)."""
        self._require_open()
        return self._host

    @property
    def _settle_target(self) -> Any:
        return self._host

    @property
    def _query_root(self) -> Any:
        return self._host.root

    @property
    def size(self) -> Tuple[float, float]:
        """The size the tree is laid out at."""
        return (self._host.width, self._host.height)

    # -- action verbs ------------------------------------------------------
    #
    # Each core verb settles on its own -- non-strict, because the bridge must
    # survive a bad frame. The harness settles again afterwards, strictly and
    # pumping the clock, and that second settle is the one the test observes: a
    # layout error the bridge's settle swallowed is raised by ours on the next
    # pass, and a marshalled write the action produced is applied.

    def click(
        self,
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        x: Optional[float] = None,
        y: Optional[float] = None,
        button: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Press and release at a target, or at raw root coordinates.

        Raises:
            ValueError: No target and no complete ``x`` / ``y`` pair, or a modal
                window blocks this one.
            TypeError: Both ``key`` and ``label`` were given.
            TargetNotFoundError: The identifier matched nothing, matched more
                than one widget on screen, or matched a widget with no layout rect.
            TargetNotVisibleError: The target is scrolled out of view, covered,
                or on a page that is not shown. ``scroll_into_view`` fixes the
                first.
        """
        return self._act(
            "click",
            lambda: _action.click(self._host, key=key, label=label, x=x, y=y, button=button),
            key=key,
            label=label,
        )

    def hover(
        self,
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        x: Optional[float] = None,
        y: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Move the pointer, no button held, to a target or to raw root coordinates.

        A move to a point off the target is how the pointer leaves it::

            app.hover(key="save")
            await app.wait_for(label="Save the file")
            app.hover(x=0, y=0)

        Raises:
            ValueError: No target and no complete ``x`` / ``y`` pair, or a modal
                window blocks this one.
            TypeError: Both ``key`` and ``label`` were given.
            TargetNotFoundError: The identifier matched nothing, matched more
                than one widget on screen, or matched a widget with no layout rect.
            TargetNotVisibleError: The target is scrolled out of view, covered,
                or on a page that is not shown.
        """
        return self._act(
            "hover",
            lambda: _action.hover(self._host, key=key, label=label, x=x, y=y),
            key=key,
            label=label,
        )

    def scroll(
        self,
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        dx: float = 0.0,
        dy: float = 0.0,
    ) -> Dict[str, Any]:
        """Send wheel notches to a scroll *region*.

        The target is the region itself, never a row inside it -- naming a row
        raises with the region to use instead, which is a diagnostic worth
        keeping rather than a restriction to work around.
        """
        return self._act(
            "scroll",
            lambda: _action.scroll(self._host, key=key, label=label, dx=dx, dy=dy),
            key=key,
            label=label,
        )

    def scroll_into_view(
        self,
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        align: str = "nearest",
    ) -> Dict[str, Any]:
        """Scroll until the target is reachable -- the fix for a ``False``
        :attr:`~nuiitivet.testing.node.Node.is_reachable`."""
        return self._act(
            "scroll_into_view",
            lambda: _action.scroll_into_view(self._host, key=key, label=label, align=align),
            key=key,
            label=label,
        )

    def type(
        self,
        text: str,
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        require_handled: bool = True,
    ) -> Dict[str, Any]:
        """Type ``text``, optionally clicking a target to focus it first.

        Text is injected into whatever is *focused*, which is a precondition the
        bridge states nowhere and an author arriving from E2E has a human's
        memory of having satisfied. Passing ``key=`` / ``label=`` clicks the
        target and then types, in one call with no hidden ordering.

        Raises:
            ActionNotHandledError: Nothing was focused, so the text went nowhere.
                Pass ``require_handled=False`` to get the result dict instead and
                assert on the negative deliberately.
        """
        if key is not None or label is not None:
            self.click(key=key, label=label)
        return self._act(
            "type",
            lambda: _action.type_text(self._host, text),
            require_handled=require_handled,
            what=f"type({text!r})",
        )

    def key(
        self,
        name: str,
        modifiers: Any = 0,
        *,
        require_handled: bool = True,
    ) -> Dict[str, Any]:
        """Press and release a key (``"enter"``, ``"tab"``, ``"a"``).

        ``modifiers`` takes an int mask or names (``["accel", "shift"]``), so
        shortcuts and focus traversal behave as they do under real input.

        The editing keys -- ``"backspace"``, ``"delete"``, ``"left"``,
        ``"right"``, ``"home"``, ``"end"`` -- also edit a focused text field,
        and hold ``"shift"`` with one to extend its selection.

        Raises:
            ActionNotHandledError: Nothing consumed the keystroke. Pass
                ``require_handled=False`` to assert on that deliberately.
        """
        return self._act(
            "key",
            lambda: _action.press_key(self._host, name, modifiers),
            require_handled=require_handled,
            what=f"key({name!r})",
        )

    def resize(self, width: float, height: float) -> None:
        """Re-lay-out at a new size, running the size-change callbacks.

        The only way to reach the code path that runs when a size *changes* --
        ``on_size_changed`` and everything derived from it -- without launching a
        window and dragging its edge.
        """
        self._require_open()
        self._host.width = int(width)
        self._host.height = int(height)
        self._last_action.description = f"resize({int(width)}, {int(height)})"
        self.settle()

    # -- plumbing ----------------------------------------------------------

    def _act(
        self,
        verb: str,
        call: Callable[[], Dict[str, Any]],
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        require_handled: bool = False,
        what: Optional[str] = None,
    ) -> Dict[str, Any]:
        self._require_open()
        if key is not None or label is not None:
            self._require_one_target(key, label)
        description = what
        if description is None:
            target = ""
            if key is not None:
                target = f"key={key!r}"
            elif label is not None:
                target = f"label={label!r}"
            description = f"{verb}({target})"
        self._last_action.description = description
        result = call()
        self.settle()
        if require_handled and not result.get("handled", True):
            raise ActionNotHandledError(
                f"{description} was dispatched and nothing consumed it "
                f"(handled={result.get('handled')!r}). "
                + (
                    "Text goes to the focused widget: click the field first, or "
                    "pass the target as .type(text, key=...). "
                    if verb == "type"
                    else "Nothing is bound to that key in the focused subtree. "
                )
                + "Pass require_handled=False if the test means to assert that."
            )
        return result

    def _require_one_target(self, key: Optional[str], label: Optional[str]) -> None:
        """Refuse a target the interaction core would resolve by taking its first match.

        The core matches ``key`` or ``label`` and acts on the first widget on
        screen, which suits the dev bridge, whose caller reads the result. A
        test cannot, so two identifiers or two matches raise here, as a query does.
        """
        _require_one_identifier(key, label)
        matches = find_targets(self._query_root, key=key, label=label)
        if len(matches) > 1:
            raise TargetNotFoundError(self._ambiguous_message(_describe_query(key, label), matches))

    # -- navigation / overlay ----------------------------------------------
    #
    # Widgets, not stack elements or entries: the screen class is the identity a
    # test already has a vocabulary for -- `isinstance`, `is`, `len`.
    #
    # None of these builds a widget: `OverlayEntry.build_widget()` constructs on
    # demand, so reading through it would change what is on screen.

    @property
    def route_stack(self) -> Tuple[Any, ...]:
        """The screens on the root navigator's stack, bottom to top.

        A screen being animated out is still here, so a pop is something to wait
        for rather than assume::

            app.click(key="back")
            await app.wait_for(lambda: len(app.route_stack) == 1)

        There is no ``route_depth``: ``len(app.route_stack)`` is not something
        anyone writes wrong, and one vocabulary is the point.
        """
        self._require_open()
        return tuple(self._navigator.stack)

    @property
    def current_screen(self) -> Optional[Any]:
        """The screen on top of the root navigator's stack.

        The value is the live widget instance, so it is also the thing a test
        wants next::

            assert isinstance(app.current_screen, DetailScreen)
            assert app.current_screen.vm.loaded.value
        """
        stack = self.route_stack
        return stack[-1] if stack else None

    @property
    def in_transition(self) -> bool:
        """Whether a navigation is in flight on the root navigator.

        Wider than "an animation is running", and deliberately: a pop runs as a
        task, so the narrow reading would be ``False`` for the window between the
        click and the task starting, and a test waiting on it would go through
        having waited for nothing.

        Prefer waiting on what changed -- :attr:`route_stack` or
        :attr:`current_screen`. This is for when the depth is not what moved.
        """
        self._require_open()
        return bool(self._navigator.in_transition)

    @property
    def open_overlays(self) -> Tuple[Optional[Any], ...]:
        """The content widget of each open overlay layer, bottom to top.

        The *content* -- the dialog, the sheet, the toast -- not the composed
        layer with its backdrop and input blocker around it, so
        ``isinstance(app.top_overlay, ConfirmDialog)`` asks what it looks like it
        asks. ``app.get(...)`` still targets whatever is inside them.

        A layer stays here until its exit animation finalizes, not merely until
        it is dismissed, so an empty tuple means gone rather than closing::

            app.click(key="cancel")
            await app.wait_for(lambda: not app.open_overlays)

        ``None`` is possible only for the low-level ``Overlay.insert_entry``
        path; anything shown through ``Overlay.show`` -- every dialog, sheet and
        toast -- has its content from before the first build.
        """
        self._require_open()
        return tuple(entry.content for entry in self._overlay.open_entries)

    @property
    def top_overlay(self) -> Optional[Any]:
        """The content of the topmost open overlay layer, or ``None`` if none is open."""
        overlays = self.open_overlays
        return overlays[-1] if overlays else None

    @property
    def _navigator(self) -> Any:
        """The App's root navigator.

        The root one only. A nested navigator (tabs, a wizard inside a page) has
        its own stack, and guessing which one the test meant is worse than making
        it say: ``app.get(key="tabs").widget.stack``. ``Navigator.of()`` on the
        nested navigator would return the one above it.
        """
        return self._host.navigator

    @property
    def _overlay(self) -> Any:
        """The App's root overlay, for the same reason as :attr:`_navigator`."""
        return self._host.overlay

    def _teardown(self) -> None:
        root = getattr(self._host, "_root", None)
        if root is not None:
            root.unmount()


__all__ = ["AppHarness"]
