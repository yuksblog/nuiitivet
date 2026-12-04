"""``ViewModel``: app state and logic, active while the widget that created it is mounted."""

from __future__ import annotations

import inspect
import logging
import sys
import weakref
from abc import ABCMeta
from types import FrameType, MethodType
from typing import TYPE_CHECKING, Any, Awaitable, Callable, Generic, List, Optional, Self, Tuple, TypeVar, Union

from nuiitivet.common.call_probe import call_probe
from nuiitivet.common.logging_once import exception_once_per_exc
from nuiitivet.observable._notify import notify_all
from nuiitivet.observable.computed import ComputedState
from nuiitivet.observable.contexts import _constructing, _tracking_context
from nuiitivet.observable.equality import values_equal
from nuiitivet.observable.protocols import (
    Disposable,
    DisposableProtocol,
    OwnedSubscription,
    StateBase,
    SubscriptionOwner,
)
from nuiitivet.observable.value import _StateValue

from .callbacks import report_contained, schedule_handler
from .widget_lifecycle import LifecycleHostMixin

_logger = logging.getLogger(__name__)

T = TypeVar("T")

#: What a start function returns: what undoes it, or ``None`` for nothing to undo.
Undo = Union[Callable[[], object], DisposableProtocol, None]
#: A function given to :meth:`ViewModel.while_active`.
StartFunction = Union[Callable[[], Undo], Callable[[], Awaitable[None]]]

_MOUNT_CODE = LifecycleHostMixin.mount.__code__

# The owner's attribute that lists its ViewModels. A name no widget of an app takes.
_OWNED = "__nuiitivet_view_models__"

# The stops of the ViewModels whose owner unmounted, until the frame's update
# ends. An owner that a rebuild unmounts and mounts again takes its stop back.
_pending_stops: List[Callable[[], None]] = []


def flush_view_model_stops() -> None:
    """Stop each ViewModel whose owner unmounted and has not mounted again."""
    if not _pending_stops:
        return
    stops = list(_pending_stops)
    _pending_stops.clear()
    for stop in stops:
        try:
            stop()
        except Exception:
            exception_once_per_exc(_logger, "view_model_flush_exc", "Stopping a ViewModel raised")


def view_models_of(widget: object) -> Tuple["ViewModel", ...]:
    """The ViewModels ``widget`` owns, in the order its ``__init__`` created them."""
    return tuple(getattr(widget, _OWNED, ()))


def _constructing_widget() -> Optional[LifecycleHostMixin]:
    """The widget whose ``__init__`` is creating a ViewModel, or ``None``.

    The nearest widget ``__init__`` on the call stack. A ``mount`` met first
    ends the search: under it run the hooks and ``build()``, not a constructor.
    """
    frame: Optional[FrameType] = sys._getframe(1)
    while frame is not None:
        code = frame.f_code
        if code is _MOUNT_CODE:
            return None
        if code.co_name == "__init__" and code.co_argcount:
            candidate = frame.f_locals.get(code.co_varnames[0])
            if isinstance(candidate, LifecycleHostMixin):
                return candidate
        frame = frame.f_back
    return None


def _untracked_value(state: StateBase[T]) -> T:
    """``state.value``, read without making a running derivation depend on it."""
    token = _tracking_context.set(None)
    try:
        return state.value
    finally:
        _tracking_context.reset(token)


class _Held(Generic[T]):
    """One ``State`` subscription a ViewModel holds."""

    __slots__ = ("state", "callback", "is_own_method", "attached", "seen", "disposed")

    def __init__(self, state: StateBase[T], callback: Callable[[T], None], owner: "ViewModel") -> None:
        self.state = state
        # The owner keeps this record. Its own method is kept as the plain
        # function, so that the record does not hold the owner in a cycle.
        self.is_own_method = type(callback) is MethodType and callback.__self__ is owner
        self.callback: Callable[..., None] = callback.__func__ if self.is_own_method else callback  # type: ignore
        self.attached: Optional[Disposable] = None
        # Set by the handle's dispose: a start that is under way skips the record.
        self.disposed = False
        # The value the callback's owner last knew.
        self.seen: T = _untracked_value(state)

    def attach(self, owner: "ViewModel") -> None:
        """Attach the callback, and call it when the value changed while it was detached."""
        if self.attached is not None or self.disposed:
            return
        callback: Callable[[T], None] = MethodType(self.callback, owner) if self.is_own_method else self.callback
        self.attached = self.state._attach(callback)
        current = _untracked_value(self.state)
        if self._is_change(current):
            self.seen = current
            notify_all([callback], lambda: current, logger=_logger, key="view_model")

    def detach(self) -> None:
        if self.attached is None:
            return
        self.attached.dispose()
        self.attached = None
        self.seen = _untracked_value(self.state)

    def _is_change(self, current: T) -> bool:
        state = self.state
        compare = state._compare if isinstance(state, (_StateValue, ComputedState)) else None
        subject = f"{type(state).__name__} a ViewModel subscribed to"
        return not values_equal(compare, self.seen, current, lambda: subject)


class _ViewModelMeta(ABCMeta):
    """Marks the ViewModel being constructed for the length of its constructor.

    A metaclass and not a wrapper around ``__init__``: a subclass need not
    define ``__init__``, and need not call the base one.
    """

    if not TYPE_CHECKING:  # a ``__call__`` here would hide the subclass's ``__init__`` signature

        def __call__(cls, *args, **kwargs):
            # ``type.__call__``, with the mark held around ``__init__``.
            self = cls.__new__(cls, *args, **kwargs)
            if not isinstance(self, cls):
                return self
            outer = _constructing.owner
            _constructing.owner = self
            try:
                self.__init__(*args, **kwargs)
            finally:
                _constructing.owner = outer
            return self


class ViewModel(SubscriptionOwner, metaclass=_ViewModelMeta):
    """Base class of a ViewModel: the state and the logic a widget shows and calls.

    A ViewModel created in a widget's ``__init__`` belongs to that widget, and
    is active while the widget is mounted. One created anywhere else belongs to
    no widget and is always active. A widget that its parent's rebuild takes
    out and puts back keeps its ViewModel active.

    While the ViewModel is not active, a ``Topic`` does not call its methods
    and a ``State`` does not call its subscribers. A subscriber is one of its
    methods, or any callable subscribed while its ``__init__`` runs. When the
    ViewModel becomes active again, a ``State`` whose value changed meanwhile
    calls its subscriber with the current value.

    For what it holds outside the framework, such as a callback on a service:
    :meth:`while_active`. A subclass ``__init__`` need not call
    ``super().__init__()``.
    """

    # Private by name mangling: a subclass sets its own ``_active`` or ``_owner``.
    __starts: List[StartFunction]
    __stops: List[Callable[[], object]]
    __held: List[_Held[Any]]
    __owner: Optional[weakref.ReferenceType[LifecycleHostMixin]]
    __active: bool

    def __new__(cls, *args: Any, **kwargs: Any) -> Self:
        self = super().__new__(cls)
        self.__starts = []
        self.__stops = []
        self.__held = []
        owner = _constructing_widget()
        self.__owner = None
        self.__active = owner is None
        if owner is not None:
            self.__owner = weakref.ref(owner)
            vars(owner).setdefault(_OWNED, []).append(self)
            owner._add_pre_mount_hook(self.__owner_mounted)
            owner._add_unmount_hook(self.__owner_unmounted)
        return self

    def while_active(self, start: StartFunction) -> None:
        """Run ``start`` each time this ViewModel becomes active.

        ``start`` returns what undoes it: a function, or an object with
        ``dispose()``. It is called when the ViewModel stops being active.
        ``None`` means nothing to undo. A coroutine function is started as a
        task, and the task is cancelled.

        On an active ViewModel ``start`` runs at once. Start functions run in
        the order given, and what undoes them in the reverse order. An exception
        from ``start`` or from what undoes it is logged, and the others still
        run.

        Args:
            start: Takes no argument. Acquires what the ViewModel holds outside
                the framework.
        """
        self.__starts.append(start)
        if self.__active:
            self.__run(start)

    def _is_listening(self) -> bool:
        return self.__active

    def _hold_subscription(self, state: StateBase[T], callback: Callable[[T], None]) -> OwnedSubscription:
        held = _Held(state, callback, self)
        holds = self.__held
        holds.append(held)
        if self.__active:
            held.attach(self)

        def _dispose() -> None:
            held.disposed = True
            held.detach()
            if held in holds:
                holds.remove(held)

        return OwnedSubscription(_dispose)

    def __owner_mounted(self) -> None:
        try:
            _pending_stops.remove(self.__stop)
        except ValueError:
            self.__start()

    def __owner_unmounted(self) -> None:
        if not self.__active:
            return
        owner = self.__owner() if self.__owner is not None else None
        if owner is None or owner._app is None:
            # No frame will come to flush the queue.
            self.__stop()
        else:
            _pending_stops.append(self.__stop)

    def __start(self) -> None:
        if self.__active:
            return
        self.__active = True
        for held in list(self.__held):
            held.attach(self)
        for start in list(self.__starts):
            self.__run(start)

    def __stop(self) -> None:
        if not self.__active:
            return
        self.__active = False
        # First: an undo that writes a State must not reach a ViewModel that is stopping.
        for held in self.__held:
            held.detach()
        stops, self.__stops = self.__stops, []
        for stop in reversed(stops):
            try:
                stop()
            except Exception as exc:
                self.__report(exc, "view_model_stop", "What undoes a ViewModel start function raised")

    def __run(self, start: StartFunction) -> None:
        probe = call_probe()
        try:
            result = start() if probe is None else probe.call("start function", start)
        except Exception as exc:
            self.__report(exc, "view_model_start", "ViewModel start function raised")
            return
        if result is None:
            return
        if inspect.isawaitable(result):
            task = schedule_handler(
                start,
                result,
                error_key="view_model_start",
                error_msg="ViewModel start function raised",
                owner_name=type(self).__name__,
                kind="start function",
            )
            self.__stops.append(task.cancel)
        elif callable(result):
            self.__stops.append(result)
        elif callable(getattr(result, "dispose", None)):
            self.__stops.append(result.dispose)
        else:
            _logger.error(
                "%s: a start function returned %s; expected a function, an object with dispose(), or None",
                type(self).__name__,
                type(result).__name__,
            )

    def __report(self, exc: Exception, key: str, message: str) -> None:
        name = type(self).__name__
        exception_once_per_exc(_logger, f"{key}_exc:{name}", f"{message} (owner=%s)", name)
        report_contained(exc, owner=name, site=key)


__all__ = ["StartFunction", "Undo", "ViewModel", "flush_view_model_stops", "view_models_of"]
