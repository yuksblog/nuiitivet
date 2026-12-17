"""Binding helpers for widgets."""

from __future__ import annotations

import functools
import logging
import weakref
from types import MethodType
from typing import Any, Callable, Dict, List, Optional, Protocol, Set, Tuple, TypeVar, cast

from nuiitivet.common.logging_once import exception_once
from .binding_probe import notify_binding_probe
from .callbacks import report_contained
from .widget_builder import flush_scope_recompositions
from nuiitivet.observable.protocols import DisposableProtocol, ReadOnlyStateProtocol, StateBase

_logger = logging.getLogger(__name__)

T = TypeVar("T")

_DEPENDENCY_ALL = object()
_PendingEntry = Tuple[weakref.ReferenceType[Any], Set[object], Set[str]]
_pending_invalidation: Dict[int, _PendingEntry] = {}


def _make_finalizer(key: int):
    def _cleanup(_ref: Optional[Any]) -> None:
        _pending_invalidation.pop(key, None)

    return _cleanup


def _queue_binding_invalidation(widget: Any, dependency: Optional[str], scope_id: Optional[str]) -> bool:
    key = id(widget)
    entry = _pending_invalidation.get(key)
    if entry is None:
        ref = weakref.ref(widget, _make_finalizer(key))
        deps: Set[object] = set()
        scopes: Set[str] = set()
        entry = (ref, deps, scopes)
        _pending_invalidation[key] = entry
        first_insert = True
    else:
        deps = entry[1]
        scopes = entry[2]
        first_insert = False

    if dependency is None:
        deps.clear()
        deps.add(_DEPENDENCY_ALL)
    else:
        if _DEPENDENCY_ALL in deps:
            return first_insert
        deps.add(dependency)

    if scope_id is not None:
        scopes.add(scope_id)
    return first_insert


def flush_binding_invalidations(only: Optional[object] = None) -> None:
    """Hand each queued widget what its changes invalidated, then flush the queued recompositions.

    A widget gone since its change is skipped.

    Args:
        only: Flush this widget's queue entry and recompositions, and no other.
    """
    if only is None:
        pending = list(_pending_invalidation.values())
        _pending_invalidation.clear()
    else:
        own = _pending_invalidation.pop(id(only), None)
        pending = [] if own is None else [own]
    if not pending:
        return
    for ref, deps, scopes in pending:
        widget = ref()
        if widget is None:
            continue
        handler = getattr(widget, "_handle_dependency_invalidation", None)
        if callable(handler):
            handled_scope = False
            for scope_id in list(scopes):
                try:
                    result = handler(scope_id)
                except Exception as exc:
                    exception_once(
                        _logger,
                        f"widget_binding_handle_dependency_invalidation_scope_exc:{type(widget).__name__}",
                        "Exception in _handle_dependency_invalidation(scope_id=%s) for widget=%s",
                        scope_id,
                        type(widget).__name__,
                    )
                    report_contained(
                        exc,
                        owner=type(widget).__name__,
                        site="_handle_dependency_invalidation(scope_id)",
                    )
                    continue
                if result:
                    handled_scope = True
            if handled_scope:
                continue
            if not deps or _DEPENDENCY_ALL in deps:
                try:
                    handler(None)
                except Exception as exc:
                    exception_once(
                        _logger,
                        f"widget_binding_handle_dependency_invalidation_all_exc:{type(widget).__name__}",
                        "Exception in _handle_dependency_invalidation(None) for widget=%s",
                        type(widget).__name__,
                    )
                    report_contained(
                        exc,
                        owner=type(widget).__name__,
                        site="_handle_dependency_invalidation(None)",
                    )
            else:
                for dep in list(deps):
                    if isinstance(dep, str):
                        try:
                            handler(dep)
                        except Exception as exc:
                            exception_once(
                                _logger,
                                f"widget_binding_handle_dependency_invalidation_dep_exc:{type(widget).__name__}",
                                "Exception in _handle_dependency_invalidation(dep=%s) for widget=%s",
                                dep,
                                type(widget).__name__,
                            )
                            report_contained(
                                exc,
                                owner=type(widget).__name__,
                                site=f"_handle_dependency_invalidation(dep={dep!r})",
                            )
            continue
        invalidate = getattr(widget, "invalidate", None)
        if callable(invalidate):
            try:
                invalidate()
            except Exception as exc:
                exception_once(
                    _logger,
                    f"widget_binding_invalidate_exc:{type(widget).__name__}",
                    "Exception in widget.invalidate() during binding flush for widget=%s",
                    type(widget).__name__,
                )
                report_contained(
                    exc,
                    owner=type(widget).__name__,
                    site="invalidate() during a binding flush",
                )
    try:
        flush_scope_recompositions(only)
    except Exception:
        exception_once(
            _logger,
            "widget_binding_flush_scope_recompositions_exc",
            "Exception in flush_scope_recompositions()",
        )


class _NoSubscription:
    """What :meth:`BindingHostMixin._observe` returns when ``subscribe`` raised."""

    def dispose(self) -> None:
        pass


class _Holder(Protocol):
    """A widget's ``LifecycleHostMixin._hold``, seen from the binding mixin."""

    def _hold(
        self,
        state: StateBase[Any],
        callback: Callable[[Any], None],
        *,
        after_deliver: Optional[Callable[[Any], None]] = None,
    ) -> DisposableProtocol: ...


def _invalidate_dependency(widget: "BindingHostMixin", *, dependency: Optional[str], scope_id: Optional[str]) -> None:
    widget._invalidate_binding_dependency(dependency, scope_id)


class BindingHostMixin:
    """Stores disposables tied to widget lifetime."""

    _bindings: List[DisposableProtocol]
    # A class default, created at the first State a property follows.
    _followed: Optional[Dict[str, DisposableProtocol]] = None

    def __init__(self, *args, **kwargs) -> None:  # type: ignore[override]
        self._bindings = []
        super().__init__(*args, **kwargs)

    def _observe(
        self,
        state: ReadOnlyStateProtocol[T],
        callback: Callable[[T], None],
        *,
        dependency: Optional[str] = None,
        scope_id: Optional[str] = None,
    ) -> DisposableProtocol:
        """Call ``callback`` with the value of ``state`` now and at each change.

        A method of this widget is held by the widget: called only while it is
        mounted, and once at a mount when the value changed meanwhile. One made
        by ``on_mount`` ends at the next unmount, as the next mount makes it
        again. Any other callable is called until the next unmount.

        ``dependency`` or ``scope_id`` names what a change invalidates. The call
        made now invalidates nothing. A change invalidates at the start of the
        next frame, or at once on a widget with no app.

        Args:
            state: The State to follow.
            callback: Receives the value.
            dependency: The cache a change drops, or the dependency a scope reads.
            scope_id: The scope a change recomposes.

        Returns:
            The subscription. Its ``dispose()`` ends it early.
        """
        try:
            if hasattr(state, "value"):
                callback(state.value)
        except Exception:
            exception_once(
                _logger,
                f"widget_binding_observe_initial_exc:{type(self).__name__}",
                "Exception in observe initial callback for widget=%s",
                type(self).__name__,
            )
        invalidates = dependency is not None or scope_id is not None

        if isinstance(state, StateBase) and type(callback) is MethodType and callback.__self__ is self:
            after = (
                functools.partial(_invalidate_dependency, dependency=dependency, scope_id=scope_id)
                if invalidates
                else None
            )
            try:
                return cast(_Holder, self)._hold(state, callback, after_deliver=after)
            except Exception:
                exception_once(
                    _logger,
                    f"widget_binding_observe_subscribe_exc:{type(self).__name__}",
                    "Failed to subscribe in observe for widget=%s",
                    type(self).__name__,
                )
                return _NoSubscription()

        def _on_change(val: T) -> None:
            notify_binding_probe(self)
            try:
                callback(val)
            except Exception:
                exception_once(
                    _logger,
                    f"widget_binding_observe_callback_exc:{type(self).__name__}",
                    "Exception in observe callback for widget=%s",
                    type(self).__name__,
                )
            if invalidates:
                self._invalidate_binding_dependency(dependency, scope_id)

        try:
            sub = state.subscribe(_on_change)
        except Exception:
            exception_once(
                _logger,
                f"widget_binding_observe_subscribe_exc:{type(self).__name__}",
                "Failed to subscribe in observe for widget=%s",
                type(self).__name__,
            )
            return _NoSubscription()
        self.bind(sub)
        return sub

    def _follow(self, key: str, value: object, apply: Callable[[Any], None]) -> None:
        """Pass ``value`` to ``apply``, or :meth:`_observe` it with ``apply`` when it is a State.

        A State ends the State an earlier call with the same ``key`` followed.
        A plain value is applied and leaves the followed State in place: the
        next change of that State overrides it. ``apply`` is a method of this
        widget.
        """
        if not isinstance(value, StateBase):
            apply(value)
            return
        followed = self._followed
        if followed is None:
            followed = self._followed = {}
        previous = followed.pop(key, None)
        if previous is not None:
            previous.dispose()
        followed[key] = self._observe(value, apply)

    def bind(self, disposable: DisposableProtocol) -> None:
        """Dispose ``disposable`` when this widget unmounts.

        It accepts any object with a ``dispose()`` method, such as the
        ``Disposable`` that ``subscribe()`` returns. The next unmount calls
        its ``dispose()`` once and drops it, so a later unmount does not call
        it again. An object bound while the widget is not mounted waits for the
        next unmount: on a widget that is never mounted again, it is never
        disposed. An exception from one ``dispose()`` does not stop the others.

        Args:
            disposable: The object to dispose at the next unmount.
        """
        try:
            self._bindings.append(disposable)
        except Exception:
            exception_once(
                _logger,
                f"widget_binding_bind_append_exc:{type(self).__name__}",
                "Failed to append binding disposable for widget=%s",
                type(self).__name__,
            )

    def _invalidate_binding_dependency(self, dependency: Optional[str], scope_id: Optional[str]) -> None:
        should_request_frame = _queue_binding_invalidation(self, dependency, scope_id)
        invalidate = getattr(self, "invalidate", None)
        if should_request_frame and callable(invalidate):
            try:
                invalidate()
            except Exception:
                exception_once(
                    _logger,
                    f"widget_binding_request_frame_invalidate_exc:{type(self).__name__}",
                    "Exception in invalidate() after binding change for widget=%s",
                    type(self).__name__,
                )
        if getattr(self, "_app", None) is None:
            from .frame_start import run_frame_queues  # frame_start imports this module

            run_frame_queues(widget=self)

    def _dispose_bindings(self) -> None:
        for disposable in list(self._bindings):
            try:
                disposable.dispose()
            except Exception:
                exception_once(
                    _logger,
                    f"widget_binding_dispose_exc:{type(self).__name__}",
                    "Exception while disposing binding for widget=%s",
                    type(self).__name__,
                )
        self._bindings.clear()

    def on_unmount(self) -> None:
        self._dispose_bindings()
        super().on_unmount()  # type: ignore


__all__ = ["BindingHostMixin", "flush_binding_invalidations"]
