from __future__ import annotations

import logging
import threading
from contextlib import AbstractAsyncContextManager, AbstractContextManager
from typing import Any, Awaitable, Callable, Generic, List, Literal, Optional, TypeVar, TYPE_CHECKING, Union

from nuiitivet.common.back_reference import back_reference
from nuiitivet.common.logging_once import debug_once, warning_once
from nuiitivet.runtime.threading import is_ui_thread

from ._notify import notify_all
from ._sentinel import UNSET, _Unset
from .contexts import _batch_context, _tracking_context
from .equality import named_after, qualified_name, values_equal
from .protocols import CompareFunc, Disposable, MutableStateBase, ReadOnlyStateProtocol
from . import runtime

if TYPE_CHECKING:
    from .combine import CombineBuilder
    from .computed import ComputedState
    from .filtered import FilteredState
    from .scanned import ScannedState
    from .switched import CancelToken, SwitchMappedState
    from .timed import DebouncedState, ThrottledState

T = TypeVar("T")
_R = TypeVar("_R")
_A = TypeVar("_A")


logger = logging.getLogger(__name__)

# ``None`` in a plain run; a dev session sets it to roll back writes of unfinished work in a snapshot.
_write_listener: Optional[Callable[["_StateValue[Any]"], None]] = None


def _warn_written_in_derivation(tracker: Any, written: "_StateValue[Any]") -> None:
    """Warn once per function that a derived State's function wrote a State."""
    fn = qualified_name(getattr(tracker, "_compute", tracker))
    warning_once(
        logger,
        f"state_written_in_derivation:{fn}",
        "The function of a derived State, %s, wrote %s. It runs again whenever its sources change, "
        "and the write repeats each time. Return the value from the function and bind the widget "
        "to the State that map() or compute() returns",
        fn,
        written._subject(),
    )


def set_write_listener(
    listener: Optional[Callable[["_StateValue[Any]"], None]],
) -> Optional[Callable[["_StateValue[Any]"], None]]:
    """Install the function called with each ``State`` about to take a new value, or clear it with ``None``.

    The State still holds its old value during the call. A write equal to the
    held value calls nothing.

    Args:
        listener: Called on the thread that applies the write.

    Returns:
        The listener that was installed.
    """
    global _write_listener
    previous = _write_listener
    _write_listener = listener
    return previous


# A reload's forwarding State overrides value, _apply, _latest_value and _attach:
# every read, write and subscription goes through them.
class _StateValue(MutableStateBase[T]):
    def __init__(
        self,
        initial: T,
        owner: Optional[Any] = None,
        name: Optional[str] = None,
        compare: Optional[CompareFunc[T]] = None,
        dispatch: bool = True,
    ):
        self._value = initial
        self._subs: List[Callable[[T], None]] = []
        self._owner_ref = back_reference(owner)
        self._name = name
        self._compare = compare
        self._dispatch_to_ui = dispatch

        self._lock = threading.Lock()
        self._pending_value: T | _Unset = UNSET
        self._pending_number = 0
        self._is_scheduled = False
        # Each write queued for the UI thread is numbered; a queued write older than one applied is dropped.
        self._queued_number = 0
        self._applied_number = 0
        self._latest_queued: T | _Unset = UNSET

    @property
    def _owner(self) -> Optional[Any]:
        # The object this value is an attribute of, while it lives; it holds
        # the value, so the link back is weak.
        return self._owner_ref()

    @property
    def _owner_name(self) -> str:
        owner = self._owner
        return type(owner).__name__ if owner is not None else "StateOwner"

    def _values_equal(self, a: T, b: T) -> bool:
        return values_equal(self._compare, a, b, self._subject)

    def _subject(self) -> str:
        return "State" if self._name is None else f"State '{self._name}' on {self._owner_name}"

    def _is_equal(self, candidate: T) -> bool:
        return self._values_equal(self._value, candidate)

    @property
    def value(self) -> T:
        tracker = _tracking_context.get()
        if tracker is not None:
            tracker._register_dependency(self)
        with self._lock:
            return self._value

    @value.setter
    def value(self, v: T) -> None:
        should_dispatch = self._dispatch_to_ui and not is_ui_thread()

        if should_dispatch:
            batch_ctx = _batch_context.get()
            with self._lock:
                self._queued_number += 1
                number = self._queued_number
                self._latest_queued = v
                if batch_ctx is not None and batch_ctx.is_open and batch_ctx.record_deferred(self, v, number):
                    return
                self._pending_value = v
                self._pending_number = number
                if not self._is_scheduled:
                    self._is_scheduled = True
                    runtime.clock.schedule_once(self._process_pending_update, 0)
            return

        self._apply(v)

    def _apply(self, v: T) -> None:
        """Store ``v`` and notify, skipping the dispatch decision entirely.

        The setter routes here once it has decided not to dispatch, and the
        deferred flush routes here because the decision was already made when
        the write was queued. Re-entering the setter instead would re-evaluate
        ``should_dispatch`` on whatever thread the clock used, and a clock that
        fires off the main thread would queue the value again, forever.
        """
        if self._is_equal(v):
            return

        tracker = _tracking_context.get()
        if tracker is not None:
            _warn_written_in_derivation(tracker, self)

        listener = _write_listener
        if listener is not None:
            listener(self)
        self._value = v
        self._notify_subs()

    def _process_pending_update(self, dt: float) -> None:
        with self._lock:
            self._is_scheduled = False
            pending = self._pending_value
            self._pending_value = UNSET
            if isinstance(pending, _Unset) or not self._claim(self._pending_number):
                return

        self._apply(pending)

    def _land_queued(self, v: T, number: int) -> None:
        """Apply the write numbered ``number`` that a batch off the UI thread held, unless a newer one was applied."""
        with self._lock:
            if not self._claim(number):
                return

        self._apply(v)

    def _claim(self, number: int) -> bool:
        """Under ``_lock``: mark the queued write ``number`` applied, or answer False when a newer one was."""
        if number <= self._applied_number:
            return False
        self._applied_number = number
        if number == self._queued_number:
            self._latest_queued = UNSET
        return True

    def _notify_subs(self) -> None:
        notify_all(self._subs, lambda: self._value, logger=logger, key="state")

    def _latest_value(self) -> T:
        """The most recent write, whether applied or still queued for the UI thread."""
        with self._lock:
            latest = self._latest_queued
            return self._value if isinstance(latest, _Unset) else latest

    def while_value(self, value: T) -> "WhileValue[T]":
        """Hold ``value`` for the duration of a block, then restore the previous value.

        Supports both ``with`` and ``async with``::

            async def save(self) -> None:
                async with self.busy.while_value(True):
                    await api.save(...)

        Re-entry is not guarded. An app whose runs must not overlap adds the
        guard itself::

            async def save(self) -> None:
                if self.busy.value:
                    return
                async with self.busy.while_value(True):
                    ...

        The State must have a single writer; a value written by someone else
        during the block is logged as a warning on exit and overwritten by the
        restore.
        """
        return WhileValue(self, value)

    def map(self, fn: Callable[[T], Any], *, compare: Optional[CompareFunc[Any]] = None) -> "ComputedState[Any]":
        """State of ``fn`` applied to this one's value.

        The derived State keeps this one's ``dispatch``.

        Args:
            fn: Computes the derived value from this State's value.
            compare: ``compare(old, new)`` returning whether two results of
                ``fn`` are equal; an equal result notifies nobody. ``==`` when
                omitted.
        """
        from .computed import ComputedState

        def compute_fn() -> Any:
            return fn(self.value)

        # The opt-out propagates: a logic-layer State's derivations are
        # logic-layer too, and re-enabling dispatch here would silently start
        # coalescing values the source was declared to deliver in full.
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

    def _attach(self, cb: Callable[[T], None]) -> Disposable:
        self._subs.append(cb)

        def _dispose() -> None:
            try:
                self._subs.remove(cb)
            except ValueError:
                debug_once(logger, "value_state_dispose_remove_missing", "Subscriber callback was already removed")

        return Disposable(_dispose)


class WhileValue(AbstractContextManager[None], AbstractAsyncContextManager[None], Generic[T]):
    """Context manager that holds a temporary value on a State.

    Returned by :meth:`_StateValue.while_value`; see that docstring for
    the semantics and caveats. Supports both ``with`` and ``async with``.
    """

    def __init__(self, obs: _StateValue[T], value: T) -> None:
        self._obs = obs
        self._temporary = value
        self._saved: T | _Unset = UNSET

    def __enter__(self) -> None:
        # _latest_value, not .value: saving an applied-but-stale value while a
        # write is still queued for the UI thread would restore the wrong one.
        self._saved = self._obs._latest_value()
        self._obs.value = self._temporary
        return None

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> Literal[False]:
        saved = self._saved
        self._saved = UNSET
        if isinstance(saved, _Unset):
            return False
        if not self._obs._values_equal(self._obs._latest_value(), self._temporary):
            logger.warning(
                "State '%s' on %s was written while while_value held it; restoring the saved value anyway",
                self._obs._name,
                self._obs._owner_name,
            )
        self._obs.value = saved
        return False

    async def __aenter__(self) -> None:
        return self.__enter__()

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        return self.__exit__(exc_type, exc, tb)


class State(_StateValue[T]):
    """Descriptor for a per-instance State that can also be used standalone.

    Writes from a thread other than the UI thread are marshalled onto it and
    coalesced, so a subscriber may safely touch widgets whichever thread set
    the value. Pass ``dispatch=False`` for a State no widget will ever
    bind to: notification then stays synchronous on the writing thread, and
    every intermediate value is delivered rather than only the latest per tick.
    """

    def __init__(
        self,
        default: T,
        *,
        compare: Optional[CompareFunc[T]] = None,
        dispatch: bool = True,
    ):
        """Initialize State.

        Args:
            default: Initial value; as a class attribute, the value each instance
                starts from.
            compare: ``compare(old, new)`` returning whether the two are equal; a
                write of an equal value notifies nobody. ``==`` when omitted.
            dispatch: Whether a write from another thread is delivered on the UI
                thread. ``False`` is for a State no widget binds to.
        """
        super().__init__(initial=default, owner=None, name=None, compare=compare, dispatch=dispatch)
        self.name: Optional[str] = None
        self.compare = compare
        self.dispatch = dispatch

    def __set_name__(self, owner, name):
        self._name = name
        self.name = name
        self._class_default()

    def _class_default(self) -> T:
        """The value each instance starts from: the one held when the State was first seen on a class."""
        # Not kept by any other State: it would keep its first value alive after a write replaced it.
        default: T = self.__dict__.setdefault("default", self._value)
        return default

    def _storage_name(self) -> str:
        """The instance attribute that keeps the State of a ``name = State(...)`` in a class body."""
        return "_obs_" + (self.name if self.name is not None else "")

    def _ensure(self, instance) -> _StateValue[T]:
        storage_name = self._storage_name()
        storage = instance.__dict__.get(storage_name)
        if storage is None:
            storage = _StateValue(
                self._class_default(),
                owner=instance,
                name=self.name,
                compare=self.compare,
                dispatch=self.dispatch,
            )
            instance.__dict__[storage_name] = storage
        return storage

    def __get__(self, instance, owner=None):
        if instance is None:
            self._class_default()
            return self
        return self._ensure(instance)

    def __set__(self, instance, value: T) -> None:
        self._ensure(instance).value = value

    @staticmethod
    def compute(
        fn: Callable[[], T],
        *,
        compare: Optional[CompareFunc[T]] = None,
        dispatch: bool = True,
    ) -> "ComputedState[T]":
        """Create a read-only State whose value is ``fn()``.

        It recomputes when a State that *fn* read changes.

        Args:
            fn: Computes the value from the ``.value`` of other States.
            compare: ``compare(old, new)`` returning whether two results of
                ``fn`` are equal; an equal result notifies nobody. ``==`` when
                omitted.
            dispatch: Whether a change from another thread is delivered on
                the UI thread. ``False`` is for a value no widget binds to.
        """
        from .computed import ComputedState

        return ComputedState(fn, dispatch=dispatch, compare=compare)
