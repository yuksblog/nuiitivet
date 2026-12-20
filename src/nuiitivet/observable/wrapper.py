"""Lifetime contract for States that subscribe to an upstream source.

``map`` and ``compute`` derive a value from what their function reads.
``debounce``, ``throttle``, ``filter`` and anything else that shapes *when* or
*whether* a source's values are republished must stay subscribed to one source
for as long as they live. That subscription is an edge the garbage
collector can see, and pointing it the wrong way makes the whole chain
uncollectable. :class:`SourceSubscribingState` owns that edge so each
operator does not re-decide it.

**The source must not keep the wrapper alive.** ``source.subscribe(self._on_x)``
stores a *bound method*, which strongly references the wrapper, so the source
outliving the wrapper keeps it — and every State it in turn holds —
reachable forever. The subscription therefore goes through a weak reference to
``self``, the same shape :class:`~nuiitivet.observable.computed.ComputedState`
already uses for its dependency edges.

**So a wrapper lives exactly as long as something holds it.** The object itself
(``self.results = query.debounce(0.3)``), the owner a method subscriber belongs
to, or the ``Disposable`` that :meth:`~SourceSubscribingState.subscribe`
returns, whose closure holds the wrapper. A widget or a ViewModel holds the
subscription of its own method, and the chain with it::

    self.query.debounce(0.3).subscribe(self._on_query)

Dropping the ``Disposable`` of any other callback drops the chain with it,
which is the same rule ``compute`` and ``map`` already follow: a derived State
nobody holds does not exist.

**A wrapper holds the value it last emitted.** Shaping is not a property of the
notification path alone: ``.value`` reports what this State last emitted,
seeded from the source when the wrapper is constructed. That is what makes
``nv.Text(query.debounce(0.3))`` show debounced text — reading through to the
source instead would silently ignore the operator the caller asked for. Between
construction and the first emission a wrapper therefore reports the seed: for
``debounce``, the construction-time value until the input first settles.

**Teardown releases the source and disarms the clock.** :meth:`dispose` is
idempotent. ``__del__`` releases the source and leaves the clock alone: an armed
callback holds the wrapper, so nothing is armed by the time it is collected.

**Two type parameters, because some operators change the type.** ``debounce``,
``throttle`` and ``filter`` reshape *when* or *whether* a value is republished
and hand on what they were given, so their input and output types agree;
:class:`ShapingState` names that case and seeds them from the source.
``switch_map`` and ``scan`` map ``TIn`` to a different ``TOut`` and cannot be
seeded from the source at all, which is why the seed is a method rather than a
line in ``__init__``.
"""

from __future__ import annotations

import logging
import weakref
from typing import Any, Awaitable, Callable, Generic, List, Optional, Sequence, TypeVar, TYPE_CHECKING, Union

from nuiitivet.common.logging_once import debug_once

from ._notify import notify_all
from .contexts import _tracking_context
from .equality import named_after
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
    from .computed import ComputedState
    from .filtered import FilteredState
    from .scanned import ScannedState
    from .switched import CancelToken, SwitchMappedState
    from .timed import DebouncedState, ThrottledState

T = TypeVar("T")
TIn = TypeVar("TIn")
TOut = TypeVar("TOut")
_R = TypeVar("_R")
_A = TypeVar("_A")


logger = logging.getLogger(__name__)


def _untracked(fn: Callable[[], _R]) -> _R:
    """Run ``fn`` with dependency tracking suppressed.

    Whatever a wrapper reads internally — its source, or a user callback that
    happens to read a State — is read on behalf of the wrapper itself,
    never on behalf of whatever derivation is recording dependencies at the time.
    """
    token = _tracking_context.set(None)
    try:
        return fn()
    finally:
        _tracking_context.reset(token)


def _read_untracked(source: ReadOnlyStateProtocol[T]) -> T:
    """Read ``source.value`` without registering it with the tracking context."""
    return _untracked(lambda: source.value)


class SourceSubscribingState(StateBase[TOut], Generic[TIn, TOut]):
    """Base for States that hold a live subscription to an upstream source.

    Subclasses implement :meth:`_seed` (what :attr:`value` reports before the
    first emission) and :meth:`_on_source_changed` (what to do with an upstream
    value), and decide when to call :meth:`_emit_to_subscribers`, which is also
    what updates the value this wrapper reports. Any clock callbacks they arm go
    in :meth:`_clock_callbacks` so teardown can disarm them.

    A wrapper emits on the thread its source notified on. What it emits from
    a timer or a run, it emits on the clock's thread.

    ``TIn`` is what the source publishes, ``TOut`` what this State does.
    Operators that hand values on unchanged subclass :class:`ShapingState`
    instead, which fixes the two together.
    """

    # Class-level defaults so ``__del__`` is safe on an instance whose
    # ``__init__`` raised before ``super().__init__()`` ran: ``dispose`` sees
    # ``_disposed`` already true and returns without touching what is missing.
    _disposed: bool = True
    _source_subscription: Optional[Disposable] = None

    def __init__(self, source: ReadOnlyStateProtocol[TIn]):
        self._source = source
        self._subscribers: List[Callable[[TOut], None]] = []
        self._held_value: TOut = self._seed(source)
        self._disposed = False
        self._source_subscription = self._subscribe_weakly(source)

    def _seed(self, source: ReadOnlyStateProtocol[TIn]) -> TOut:
        """What :attr:`value` reports before this State has emitted anything.

        Called from ``__init__`` before the source subscription exists, so an
        implementation that reads the source sees its construction-time value.
        """
        raise NotImplementedError

    # -- lifetime ----------------------------------------------------------

    def _subscribe_weakly(self, source: ReadOnlyStateProtocol[TIn]) -> Disposable:
        """Subscribe to ``source`` without letting it hold this object alive.

        The callback closes over a ``weakref`` and never over ``self``; once the
        wrapper is collected the callback becomes a no-op until ``__del__``
        removes it.
        """
        weak_self = weakref.ref(self)

        def on_source_changed(value: TIn) -> None:
            target = weak_self()
            if target is not None:
                target._on_source_changed(value)

        return source.subscribe(mark_internal_subscription(on_source_changed))

    # -- reading ------------------------------------------------------------

    @property
    def value(self) -> TOut:
        """Value this wrapper last emitted, registering **it** as the dependency.

        A derivation built on a wrapper must depend on the wrapper, not on what
        the wrapper reads. Letting an inner read register the source as well
        would hand the derivation a second edge that is unshaped and fires
        first, so the shaping would be bypassed entirely: ``q.debounce(0.3).map(f)``
        recomputed on the keystroke rather than 0.3 s after it. Reads inside
        :meth:`_current_value` are therefore untracked, which matters for any
        subclass that does read its source there.
        """
        tracker = _tracking_context.get()
        if tracker is not None and tracker is not self:
            tracker._register_dependency(self)
        token = _tracking_context.set(None)
        try:
            return self._current_value()
        finally:
            _tracking_context.reset(token)

    def _current_value(self) -> TOut:
        """What :attr:`value` reports: the last emitted value, or the seed.

        Reads made here are not tracked. A subclass that reports something other
        than what it emitted overrides this.
        """
        return self._held_value

    def _flush_depth(self) -> int:
        """The source's depth: a wrapper reacts while its source notifies."""
        source = self._source
        return source._flush_depth() if isinstance(source, StateBase) else 0

    def _clock_callbacks(self) -> Sequence[Callable[[float], None]]:
        """Callbacks this State may have armed, for :meth:`dispose` to disarm.

        Returned rather than tracked at schedule time because the clock matches
        by equality (see :func:`~nuiitivet.observable.runtime._same_callback`), so
        unscheduling a callback that was never armed is free and harmless.
        """
        return ()

    def dispose(self) -> None:
        """Release the source subscription, disarm timers, drop subscribers.

        Idempotent. After this the wrapper emits nothing and holds nothing.
        """
        if self._disposed:
            return
        for callback in self._clock_callbacks():
            runtime.clock.unschedule(callback)
        self._release()

    def _release(self) -> None:
        """Release the source subscription and drop subscribers, leaving the clock alone."""
        self._disposed = True
        if self._source_subscription is not None:
            self._source_subscription.dispose()
            self._source_subscription = None
        self._subscribers.clear()

    def __del__(self) -> None:
        # The clock is not touched. An armed callback holds this wrapper, so
        # nothing is armed by the time it is collected; and the collection can
        # run inside the clock's own work, where a call back into it deadlocks
        # HarnessClock and corrupts pyglet's heap. Interpreter shutdown can
        # clear module globals out from under this, and an exception in __del__
        # is printed and swallowed rather than raised.
        if self._disposed:
            return
        try:
            self._release()
        except Exception:  # pragma: no cover - shutdown ordering
            pass

    # -- protocol ----------------------------------------------------------

    def _on_source_changed(self, value: TIn) -> None:  # pragma: no cover - overridden
        raise NotImplementedError

    def _emit_to_subscribers(self, value: TOut) -> None:
        """Publish ``value`` and make it what :attr:`value` reports from now on.

        Held before the callbacks run, so a subscriber that reads back through
        the wrapper sees the value it was just handed.

        A subscriber that raises does not stop the rest from being notified; see
        :mod:`~nuiitivet.observable._notify`.
        """
        self._held_value = value
        notify_all(self._subscribers, lambda: value, logger=logger, key=type(self).__name__)

    def _attach(self, callback: Callable[[TOut], None]) -> Disposable:
        self._subscribers.append(callback)

        def _dispose() -> None:
            try:
                self._subscribers.remove(callback)
            except ValueError:
                debug_once(
                    logger,
                    f"wrapper_dispose_remove_missing:{type(self).__name__}",
                    "Subscriber callback was already removed",
                )

        return Disposable(_dispose)

    # -- operators ---------------------------------------------------------
    #
    # The same set ``_StateValue`` and ``ComputedState`` expose, so a
    # chain does not run out of operators partway through. Deliberately not
    # factored into a shared mixin: those two propagate the ``dispatch=False``
    # opt-out into what they build and a wrapper has no opt-out to propagate
    # (it emits inside a notification its source already marshalled), so
    # the bodies only look alike. ``tests/observable/test_operator_parity.py``
    # asserts the three surfaces stay equal instead.

    def map(self, fn: Callable[[TOut], Any], *, compare: Optional[CompareFunc[Any]] = None) -> "ComputedState[Any]":
        """State of ``fn`` applied to this one's value.

        A change of the derived State from another thread is delivered on the
        UI thread.

        Args:
            fn: Computes the derived value from this State's value.
            compare: ``compare(old, new)`` returning whether two results of
                ``fn`` are equal; an equal result notifies nobody. ``==`` when
                omitted.
        """
        from .computed import ComputedState

        def compute_fn() -> Any:
            return fn(self.value)

        return ComputedState(named_after(compute_fn, fn), compare=compare)

    def combine(self, *others: ReadOnlyStateProtocol[Any]) -> "CombineBuilder":
        from .combine import CombineBuilder

        return CombineBuilder(self, *others)

    def filter(self, pred: Callable[[TOut], bool], *, initial: TOut) -> "FilteredState[TOut]":
        """State of the values passing ``pred``, seeded with ``initial``.

        ``initial`` is required because a filtered State has no value of
        its own until something passes; see
        :class:`~nuiitivet.observable.filtered.FilteredState`.
        """
        from .filtered import FilteredState

        return FilteredState(self, pred, initial=initial)

    def debounce(self, seconds: float) -> "DebouncedState[TOut]":
        from .timed import DebouncedState

        return DebouncedState(self, seconds)

    def throttle(self, seconds: float) -> "ThrottledState[TOut]":
        from .timed import ThrottledState

        return ThrottledState(self, seconds)

    def switch_map(
        self,
        fn: Union[Callable[[TOut, "CancelToken"], _R], Callable[[TOut], Awaitable[_R]]],
        *,
        initial: _R,
    ) -> "SwitchMappedState[TOut, _R]":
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
        fn: Callable[[_A, TOut], _A],
        *,
        initial: _A,
    ) -> "ScannedState[TOut, _A]":
        """State of ``fn`` folded over every value this one emits.

        ``initial`` is required because the accumulator has no value until the
        source emits; see
        :class:`~nuiitivet.observable.scanned.ScannedState`.
        """
        from .scanned import ScannedState

        return ScannedState(self, fn, initial=initial)


class ShapingState(SourceSubscribingState[T, T]):
    """A wrapper that changes *when* or *whether* a value is republished, not what.

    ``debounce``, ``throttle`` and ``filter`` all hand the source's own values
    on, so their input and output types are the same one and the seed is simply
    the source's construction-time value. Naming that here keeps the rule in one
    place: reading the source to seed is correct **because** the types agree,
    which is exactly what ``switch_map`` and ``scan`` cannot claim.
    """

    def _seed(self, source: ReadOnlyStateProtocol[T]) -> T:
        return _read_untracked(source)
