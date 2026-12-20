"""Mount/unmount support for widgets."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, List, Optional, Tuple, TypeVar

from ..common.contained import callback_owner, report_contained
from ..common.logging_once import exception_once, exception_once_per_exc
from ..observable.protocols import OwnedSubscription, StateBase, SubscriptionOwner
from ..runtime.threading import assert_ui_thread
from .binding_probe import notify_binding_probe
from .callbacks import PendingTask, VoidCallback, invoke_event_handler
from .context_lookup import forget_app_scope
from .held_subscription import HeldSubscription, detach_all, hold


_logger = logging.getLogger(__name__)

T = TypeVar("T")

# ``None`` in a plain run. A reload sets it for the length of its commit, a restored start for its ``main()``.
_mount_listener: Optional[Callable[["LifecycleHostMixin"], None]] = None


def set_mount_listener(
    listener: Optional[Callable[["LifecycleHostMixin"], None]],
) -> Optional[Callable[["LifecycleHostMixin"], None]]:
    """Install the function called with each widget as its mount begins, or clear it with ``None``.

    The widget is as its constructor left it, with its parent set: no hook has
    run, and ``on_mount`` has not. A mount to the app the widget is mounted to
    does not call it.

    Args:
        listener: Called on the UI thread. An exception it raises is logged.

    Returns:
        The listener that was installed.
    """
    global _mount_listener
    previous = _mount_listener
    _mount_listener = listener
    return previous


class LifecycleHostMixin(SubscriptionOwner):
    """Manages app association and lifecycle hooks."""

    # The base hooks below end both super() chains, so a flag set there tells
    # ``mount``/``unmount`` whether an override chained -- it is silent otherwise.
    _requires_on_mount_chain: bool = False
    _on_mount_chained: bool = False
    _on_unmount_chained: bool = False

    # A class default: a Topic may ask a widget that subscribed above
    # ``super().__init__()``.
    _mounted: bool = False

    # Class defaults: few widgets carry a hook, and one is added above
    # ``super().__init__()``.
    _pre_mount_hooks: Tuple[Callable[[], None], ...] = ()
    _unmount_hooks: Tuple[Callable[[], None], ...] = ()

    # A class default, created at the first hold: a widget may subscribe above
    # ``super().__init__()``.
    _held_subscriptions: Optional[List[HeldSubscription[Any]]] = None
    # True while this widget's own ``mount`` runs. A subscription made then is
    # made again by the next mount, so the unmount drops it.
    _mounting: bool = False
    # True from the detach of the held subscriptions to the end of ``unmount``:
    # one made then waits for the next mount.
    _unmounting: bool = False

    _app: Any
    _mount_callbacks: List[VoidCallback]
    _unmount_callbacks: List[VoidCallback]
    _dispose_callbacks: List[Callable[[], None]]
    _mount_tasks: List["asyncio.Task[None] | PendingTask"]

    def __init__(self, *args, **kwargs) -> None:  # type: ignore[override]
        super().__init__(*args, **kwargs)
        self._app = None
        self._mount_callbacks = []
        self._unmount_callbacks = []
        self._dispose_callbacks = []
        self._mount_tasks = []
        self._unmounted = False
        self._mounted = False

    def _is_listening(self) -> bool:
        return self._mounted

    def _hold_subscription(self, state: StateBase[T], callback: Callable[[T], None]) -> OwnedSubscription:
        return self._hold(state, callback)

    def _hold(
        self,
        state: StateBase[T],
        callback: Callable[[T], None],
        *,
        after_deliver: Optional[Callable[[Any], None]] = None,
    ) -> OwnedSubscription:
        """Hold ``callback`` on ``state``: attached while mounted, dropped at the unmount when made by a mount.

        ``after_deliver`` is called with the widget after each value delivered.
        A hold made above ``super().__init__()`` is kept.
        """
        holds = self._held_subscriptions
        if holds is None:
            holds = self._held_subscriptions = []
        return hold(
            holds,
            state,
            callback,
            self,
            listening=self._mounted and not self._unmounting,
            until_detach=self._mounting,
            on_deliver=notify_binding_probe,
            after_deliver=after_deliver,
        )

    # --- Lifecycle ---------------------------------------------------------
    def mount(self, app) -> None:
        """Mount the widget to ``app``, then its children.

        A mount to the app the widget is mounted to returns at once.

        Args:
            app: The window the tree is shown in, or ``None`` for a tree no
                window owns.

        Raises:
            RuntimeError: In a debug run, after the mount, when the ``on_mount``
                of a ``ComposableWidget`` ran clean but never reached the base.
        """
        if __debug__:
            assert_ui_thread()
        # Mounting is idempotent: a widget already mounted to this app must not
        # re-run its lifecycle. Providers such as ForEach add their children to
        # the child store (mounting them eagerly) and are then walked again by
        # the parent's mount loop; without this guard every such child would
        # fire on_mount twice. (``app`` may legitimately be None, so a dedicated
        # flag rather than ``_app`` tracks whether we are already mounted.)
        if self._mounted and self._app is app:
            return
        listener = _mount_listener
        if listener is not None:
            self._safe_call(listener, self)
        self._unmounted = False
        self._mounted = True
        self._app = app
        # Entering a tree: whatever an earlier placement resolved is stale.
        forget_app_scope(self)
        for hook in self._pre_mount_hooks:
            self._safe_call(hook)
        for held in list(self._held_subscriptions or ()):
            held.attach(self)
        if __debug__:
            # Per mount, not per instance: a re-mount is checked again.
            self._on_mount_chained = False
        self._mounting = True
        try:
            ran_clean = self._call_contained(self.on_mount)[0]
            for callback in list(self._mount_callbacks):
                self._invoke_mount_callback(callback)
        finally:
            self._mounting = False
        for child in self._safe_children_snapshot():
            self._safe_call(child.mount, app)
        # After the mount, so the widget is not left half-mounted. ``ran_clean``
        # excludes an override that raised before it could reach ``super()``.
        if __debug__ and ran_clean and self._requires_on_mount_chain and not self._on_mount_chained:
            self._raise_missing_super(
                "on_mount",
                "The base implementation is what runs build(), so the widget "
                "mounted with no children -- a blank screen.",
            )

    def unmount(self) -> None:
        """Unmount the widget, then its children, cancel its pointer captures, and drop its app.

        A second unmount with no mount between returns at once.

        Raises:
            RuntimeError: In a debug run, after the unmount, when ``on_unmount``
                ran clean but never reached the base.
        """
        if __debug__:
            assert_ui_thread()
        if self._unmounted:
            return
        # First: a State that ``on_unmount`` writes must not reach the widget leaving.
        self._unmounting = True
        if self._held_subscriptions:
            detach_all(self._held_subscriptions)
        # Call parent's on_unmount first
        if __debug__:
            self._on_unmount_chained = False
        ran_clean = self._call_contained(self.on_unmount)[0]
        # Then the registered unmount callbacks. Unlike dispose callbacks these
        # persist, so they fire again if the widget is re-mounted and unmounted.
        for callback in list(self._unmount_callbacks):
            invoke_event_handler(
                callback,
                error_key="widget_lifecycle_unmount_callback",
                error_msg="Exception in unmount callback",
                owner_name=type(self).__name__,
            )
        # Call dispose callbacks (one-shot)
        for dispose_callback in self._dispose_callbacks:
            try:
                dispose_callback()
            except Exception as exc:
                exception_once_per_exc(
                    _logger,
                    "widget_lifecycle_dispose_callback_exc",
                    "Exception in dispose callback: callback=%r",
                    dispose_callback,
                )
                report_contained(
                    exc,
                    owner=type(self).__name__,
                    site=f"dispose callback {callback_owner(dispose_callback)}",
                )
        self._dispose_callbacks.clear()
        # Cancel any still-running async mount callbacks
        self._cancel_mount_tasks()
        # Then unmount children
        for child in self._safe_children_snapshot():
            self._safe_call(child.unmount)
        manager = self._pointer_capture_manager()
        if manager is not None:
            try:
                manager.cancel_all_for(self)
            except Exception:
                exception_once(
                    _logger,
                    "widget_lifecycle_cancel_all_for_exc",
                    "Exception while canceling pointer captures for widget",
                )
        for hook in self._unmount_hooks:
            self._safe_call(hook)
        self._app = None
        forget_app_scope(self)
        self._unmounted = True
        self._mounted = False
        self._unmounting = False
        # As in ``mount``: after the teardown, and only if the override ran clean.
        if __debug__ and ran_clean and not self._on_unmount_chained:
            self._raise_missing_super(
                "on_unmount",
                "The base implementation disposes the widget's bindings, so "
                "every bind() subscription leaks and accumulates on each "
                "re-mount.",
            )

    def on_mount(self) -> None:
        """Called at each mount, after the pre-mount hooks, with the held subscriptions attached.

        A held subscription whose value changed while the widget was unmounted
        has already been called with the current value. The mount callbacks and
        the children's mounts follow. A subscription made here with a method of
        the widget ends at the next unmount. An override calls
        ``super().on_mount()``: a ``ComposableWidget`` builds its subtree there.
        """
        if __debug__:
            self._on_mount_chained = True

    def on_unmount(self) -> None:
        """Called at each unmount, with the held subscriptions detached.

        A ``State`` written here does not reach the widget's own methods. The
        unmount callbacks, the dispose callbacks and the children's unmounts
        follow. A subscription made here with a method of the widget is
        attached at the next mount. An override calls ``super().on_unmount()``:
        the bindings are disposed there.
        """
        if __debug__:
            self._on_unmount_chained = True

    # --- Callback registration ---------------------------------------------
    def _add_pre_mount_hook(self, hook: Callable[[], None]) -> None:
        """Run ``hook`` at each mount, ahead of :meth:`on_mount`.

        ``on_mount`` runs ``build()``, so what the hook resolves from the
        ancestors is there for the first build. On a mounted widget the hook
        also runs at once. A hook added above ``super().__init__()`` is kept.
        """
        self._pre_mount_hooks = (*self._pre_mount_hooks, hook)
        if self._mounted:
            self._safe_call(hook)

    def _add_unmount_hook(self, hook: Callable[[], None]) -> None:
        """Run ``hook`` at each unmount, once the children have unmounted.

        The widget still has its app while the hook runs. A hook added above
        ``super().__init__()`` is kept.
        """
        self._unmount_hooks = (*self._unmount_hooks, hook)

    def add_mount_callback(self, callback: VoidCallback) -> None:
        """Register a callback to be invoked when this widget is mounted.

        The callback runs during ``mount()``, right after :meth:`on_mount` and
        before children are mounted. A coroutine function is started as a task
        that is cancelled when the widget unmounts.

        Registering after the widget is already mounted invokes the callback
        immediately, so that modifiers applied to a live widget still fire. A
        subscription the callback makes with a method of the widget ends at the
        next unmount.

        Args:
            callback: A no-argument callable, sync or async.
        """
        self._mount_callbacks.append(callback)
        if self._app is not None and not self._unmounted:
            self._invoke_mount_callback(callback)

    def add_unmount_callback(self, callback: VoidCallback) -> None:
        """Register a callback to be invoked when this widget is unmounted.

        The callback runs during ``unmount()``, after :meth:`on_unmount` and
        before children are unmounted. A coroutine function is scheduled as a
        task, which may outlive the widget — prefer a synchronous callback for
        cleanup that must complete.

        Args:
            callback: A no-argument callable, sync or async.
        """
        self._unmount_callbacks.append(callback)

    def on_dispose(self, callback: Callable[[], None]) -> None:
        """Register a callback to be called when this widget is disposed.

        The callback will be invoked during unmount(), after on_unmount() is called
        but before children are unmounted. This is useful for cleaning up resources
        when the widget is being removed from the tree.

        Args:
            callback: A function to call when the widget is disposed.
                     Should take no arguments and return None.

        Example:
            def cleanup():
                print("Widget is being disposed")

            widget.on_dispose(cleanup)
        """
        self._dispose_callbacks.append(callback)

    # --- Helpers -----------------------------------------------------------
    def _invoke_mount_callback(self, callback: VoidCallback) -> None:
        task = invoke_event_handler(
            callback,
            error_key="widget_lifecycle_mount_callback",
            error_msg="Exception in mount callback",
            owner_name=type(self).__name__,
        )
        if task is None:
            return
        self._mount_tasks.append(task)
        task.add_done_callback(self._discard_mount_task)

    def _discard_mount_task(self, task: "asyncio.Task[None] | PendingTask") -> None:
        try:
            self._mount_tasks.remove(task)
        except ValueError:
            pass

    def _cancel_mount_tasks(self) -> None:
        for task in list(self._mount_tasks):
            if not task.done():
                task.cancel()
        self._mount_tasks.clear()

    def _raise_missing_super(self, hook: str, consequence: str) -> None:
        """Report a lifecycle override that never chained to its base."""
        raise RuntimeError(
            f"{type(self).__name__}.{hook}() did not call super().{hook}(). "
            f"{consequence} Add super().{hook}() to the override -- first or "
            "last, whichever the body needs."
        )

    def _safe_call(self, func, *args, **kwargs) -> Optional[Any]:
        return self._call_contained(func, *args, **kwargs)[1]

    def _call_contained(self, func, *args, **kwargs) -> Tuple[bool, Optional[Any]]:
        """Like :meth:`_safe_call`, but returns ``(ran_clean, result)``.

        ``_safe_call`` cannot tell "returned None" from "raised"; the checks do.
        """
        try:
            return True, func(*args, **kwargs)
        except Exception as exc:
            name = getattr(func, "__name__", "<unknown>")
            exception_once_per_exc(
                _logger,
                f"widget_lifecycle_safe_call_exc:{name}",
                "Exception in lifecycle hook: %s",
                name,
            )
            # on_mount / on_unmount are the user-overridable half of what runs
            # through here. The recursive child.mount / child.unmount calls also
            # land here, but a hook that raised inside one has already been
            # contained and reported one level down, so this sees only a genuine
            # framework failure -- worth reporting for the same reason.
            report_contained(
                exc,
                owner=type(self).__name__,
                site=f"lifecycle hook {name}",
            )
            return False, None

    def _safe_children_snapshot(self):
        snapshot_fn = getattr(self, "children_snapshot", None)
        if callable(snapshot_fn):
            try:
                return list(snapshot_fn())
            except Exception:
                exception_once(
                    _logger,
                    "widget_lifecycle_children_snapshot_exc",
                    "Exception while taking children snapshot",
                )
                return []
        return []

    def _pointer_capture_manager(self):  # pragma: no cover - helper
        app = getattr(self, "_app", None)
        if app is None:
            return None
        return getattr(app, "_pointer_capture_manager", None)
