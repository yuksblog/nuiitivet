from __future__ import annotations

import logging
import threading
from typing import Any, Awaitable, Callable, List, Optional, Set, TypeVar, TYPE_CHECKING, Union

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import debug_once, exception_once_per_exc
from nuiitivet.runtime.threading import is_ui_thread

from ._notify import notify_all
from ._sentinel import UNSET, _Unset
from .contexts import _batch_context, _tracking_context
from .equality import named_after, qualified_name, values_equal
from .protocols import (
    CompareFunc,
    Disposable,
    ReadOnlyStateProtocol,
    StateBase,
    mark_internal_subscription,
)
from . import runtime

if TYPE_CHECKING:
    from .combine import CombineBuilder
    from .filtered import FilteredState
    from .scanned import ScannedState
    from .switched import CancelToken, SwitchMappedState
    from .timed import DebouncedState, ThrottledState

T = TypeVar("T")
_R = TypeVar("_R")
_A = TypeVar("_A")


logger = logging.getLogger(__name__)


class ComputedState(StateBase[T]):
    """Computed State with automatic dependency tracking (Signals pattern)."""

    def __init__(
        self,
        compute: Callable[[], T],
        dispatch: bool = True,
        *,
        compare: Optional[CompareFunc[T]] = None,
    ):
        """Run ``compute`` once and record the States it read.

        Args:
            compute: Computes the value from the ``.value`` of other States.
            dispatch: Whether a change from another thread is delivered on
                the UI thread. ``False`` is for a value no widget binds to.
            compare: ``compare(old, new)`` returning whether two results of
                ``compute`` are equal; an equal result notifies nobody.
                ``==`` when omitted.
        """
        self._compute = compute
        self._compare = compare
        self._value: Optional[T] = None
        self._subs: List[Callable[[T], None]] = []
        self._deps: Set[Any] = set()
        self._dep_disposables: List[Disposable] = []
        self._dispatch_to_ui = dispatch
        self._disposed = False
        self._depth = 0

        self._lock = threading.Lock()
        self._is_scheduled = False

        self._recompute()

    def _register_dependency(self, dep: Any) -> None:
        with self._lock:
            self._deps.add(dep)

    def _recompute(self) -> None:
        """Re-run the derivation, re-arm its dependency edges, store the result.

        A derivation that raises is a bug in the caller's function rather than a
        value this State could publish, so it is logged and the previous
        value kept. Nothing is raised at any caller: the
        thread that triggered the recompute is whichever one happened to write
        the source -- a clock callback, a ``debounce`` timer -- and none of them
        is a handler for the derivation's bug.

        The dependency edges are re-armed **whether or not the run succeeded**.
        They are torn down before the run, so leaving them down after a failure
        would make this State permanently deaf: the derivation would never
        be retried, not even once the source that fixes it changes. A run that
        raised before reading anything registers no edge to re-arm, which is the
        one case that stays stuck -- and one that could not have recovered
        anyway, having no source to recover from.
        """
        if self._disposed:
            return

        for disp in self._dep_disposables:
            disp.dispose()
        self._dep_disposables.clear()
        self._deps = set()

        new_value: T | _Unset = UNSET
        token = _tracking_context.set(self)
        try:
            new_value = self._compute()
        except Exception as exc:
            # Keyed by the failure itself, so two broken derivations are
            # reported separately and one that keeps failing stays a single
            # line -- the compute function's name cannot do that job, since two
            # derivations can share one function.
            exception_once_per_exc(
                logger,
                "computed_fn_raised",
                "Computed function raised; keeping the previous value",
            )
            report_contained(exc, owner=qualified_name(self._compute), site="computed function")
        finally:
            _tracking_context.reset(token)

        self._depth = 1 + max((dep._flush_depth() for dep in self._deps), default=0)

        for dep in self._deps:
            import weakref

            def make_callback(weak_self):
                def callback(v):
                    self_obj = weak_self()
                    if self_obj is not None:
                        self_obj._on_dep(v)

                return callback

            weak_ref = weakref.ref(self)
            cb = mark_internal_subscription(make_callback(weak_ref))

            disp = dep.subscribe(cb)
            self._dep_disposables.append(disp)

        if new_value is not UNSET:
            self._value = new_value

    def _flush_depth(self) -> int:
        """One more than the deepest node the last run read."""
        return self._depth

    @property
    def value(self) -> T:
        tracker = _tracking_context.get()
        if tracker is not None and tracker is not self:
            tracker._register_dependency(self)
        with self._lock:
            return self._value  # type: ignore[return-value]

    def _on_dep(self, _v: Any) -> None:
        batch_ctx = _batch_context.get()
        if batch_ctx is not None and batch_ctx.is_open:
            batch_ctx.record_computed(self)
            return

        should_dispatch = self._dispatch_to_ui and not is_ui_thread()

        if should_dispatch:
            with self._lock:
                if not self._is_scheduled:
                    self._is_scheduled = True
                    runtime.clock.schedule_once(self._process_pending_update, 0)
            return

        self._recompute_and_notify()

    def _process_pending_update(self, dt: float) -> None:
        with self._lock:
            self._is_scheduled = False
        self._recompute_and_notify()

    def _recompute_and_notify(self) -> None:
        old_value = self._current_value()
        self._recompute()
        new_value = self._current_value()

        if not values_equal(self._compare, old_value, new_value, self._subject):
            self._notify_subs()

    def _subject(self) -> str:
        return f"Derived State of {qualified_name(self._compute)}"

    def _current_value(self) -> T:
        """What a subscriber is handed, read afresh for each one.

        ``_value`` is ``Optional[T]`` only because a derivation that raised at
        construction never produced one; every read of it makes the same
        claim, which :attr:`value` already states the same way.
        """
        return self._value  # type: ignore[return-value]

    def _notify_subs(self) -> None:
        should_dispatch = self._dispatch_to_ui and not is_ui_thread()

        if should_dispatch:

            def notify_on_ui(dt: float) -> None:
                notify_all(self._subs, self._current_value, logger=logger, key="computed")

            runtime.clock.schedule_once(notify_on_ui, 0)
            return

        notify_all(self._subs, self._current_value, logger=logger, key="computed")

    def _attach(self, cb: Callable[[T], None]) -> Disposable:
        self._subs.append(cb)

        def _dispose() -> None:
            try:
                self._subs.remove(cb)
            except ValueError:
                debug_once(logger, "computed_dispose_remove_missing", "Subscriber callback was already removed")

        return Disposable(_dispose)

    def map(self, fn: Callable[[T], Any], *, compare: Optional[CompareFunc[Any]] = None) -> "ComputedState[Any]":
        """State of ``fn`` applied to this one's value.

        The derived State keeps this one's ``dispatch``.

        Args:
            fn: Computes the derived value from this State's value.
            compare: ``compare(old, new)`` returning whether two results of
                ``fn`` are equal; an equal result notifies nobody. ``==`` when
                omitted.
        """

        def compute_fn() -> Any:
            return fn(self.value)

        return ComputedState(named_after(compute_fn, fn), dispatch=self._dispatch_to_ui, compare=compare)

    def combine(self, *others: ReadOnlyStateProtocol[Any]) -> "CombineBuilder":
        """This State and ``others`` combined, as ``combine(self, *others)`` does."""
        from .combine import CombineBuilder

        return CombineBuilder(self, *others)

    def filter(self, pred: Callable[[T], bool], *, initial: T) -> "FilteredState[T]":
        """State of the values passing ``pred``, seeded with ``initial``.

        ``initial`` is required because a filtered State has no value of
        its own until something passes; see
        :class:`~nuiitivet.observable.filtered.FilteredState`.
        """
        from .filtered import FilteredState

        return FilteredState(self, pred, initial=initial)

    def debounce(self, seconds: float) -> "DebouncedState[T]":
        """State of this one's value once no new value has come for ``seconds``.

        Hold it, as an attribute or through what :meth:`subscribe` returns; one
        nothing holds stops emitting.
        """
        from .timed import DebouncedState

        return DebouncedState(self, seconds)

    def throttle(self, seconds: float) -> "ThrottledState[T]":
        """State of this one's value: a change at once, then the latest of each ``seconds`` that follows.

        Hold it, as an attribute or through what :meth:`subscribe` returns; one
        nothing holds stops emitting.
        """
        from .timed import ThrottledState

        return ThrottledState(self, seconds)

    def switch_map(
        self,
        fn: Union[Callable[[T, "CancelToken"], _R], Callable[[T], Awaitable[_R]]],
        *,
        initial: _R,
    ) -> "SwitchMappedState[T, _R]":
        """Asynchronous :meth:`map`: the newest run's result, older runs discarded.

        ``fn`` is a plain function of ``(value, CancelToken)``, run on a
        thread, or a coroutine function of ``(value)`` such as a ``@server``
        function, run as a task. See
        :class:`~nuiitivet.observable.switched.SwitchMappedState`.
        """
        from .switched import SwitchMappedState

        return SwitchMappedState(self, fn, initial=initial)

    def scan(
        self,
        fn: Callable[[_A, T], _A],
        *,
        initial: _A,
    ) -> "ScannedState[T, _A]":
        """State of ``fn`` folded over every value this one emits.

        ``initial`` is required because the accumulator has no value until the
        source emits; see
        :class:`~nuiitivet.observable.scanned.ScannedState`.
        """
        from .scanned import ScannedState

        return ScannedState(self, fn, initial=initial)

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        for disp in self._dep_disposables:
            disp.dispose()
        self._dep_disposables.clear()
        self._deps.clear()
        self._subs.clear()

    def __del__(self):
        self.dispose()
