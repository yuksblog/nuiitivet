"""``HeldSubscription``: one ``State`` subscription a ``SubscriptionOwner`` holds."""

from __future__ import annotations

import functools
import logging
from types import MethodType
from typing import Any, Callable, Generic, List, Optional, TypeVar

from nuiitivet.observable._notify import notify_all
from nuiitivet.observable.computed import ComputedState
from nuiitivet.observable.contexts import _tracking_context
from nuiitivet.observable.equality import values_equal
from nuiitivet.observable.protocols import Disposable, OwnedSubscription, StateBase
from nuiitivet.observable.value import _StateValue

_logger = logging.getLogger(__name__)

T = TypeVar("T")


def untracked_value(state: StateBase[T]) -> T:
    """``state.value``, read without making a running derivation depend on it."""
    token = _tracking_context.set(None)
    try:
        return state.value
    finally:
        _tracking_context.reset(token)


class HeldSubscription(Generic[T]):
    """One ``State`` subscription an owner holds, attached only while the owner listens."""

    __slots__ = (
        "state",
        "callback",
        "is_own_method",
        "attached",
        "seen",
        "disposed",
        "until_detach",
        "on_deliver",
        "after_deliver",
    )

    def __init__(
        self,
        state: StateBase[T],
        callback: Callable[[T], None],
        owner: Any,
        *,
        until_detach: bool = False,
        on_deliver: Optional[Callable[[Any], None]] = None,
        after_deliver: Optional[Callable[[Any], None]] = None,
    ) -> None:
        self.state = state
        # Set for a subscription its owner makes again each time it starts listening.
        self.until_detach = until_detach
        # Called with the owner around each value delivered.
        self.on_deliver = on_deliver
        self.after_deliver = after_deliver
        # The owner keeps this record. Its own method is kept as the plain
        # function, so that the record does not hold the owner in a cycle.
        self.is_own_method = type(callback) is MethodType and callback.__self__ is owner
        self.callback: Callable[..., None] = callback.__func__ if self.is_own_method else callback  # type: ignore
        self.attached: Optional[Disposable] = None
        # Set by the handle's dispose: an attach that is under way skips the record.
        self.disposed = False
        # The value the callback's owner last knew.
        self.seen: T = untracked_value(state)

    def attach(self, owner: Any) -> None:
        """Attach the callback, and call it when the value changed while it was detached."""
        if self.attached is not None or self.disposed:
            return
        callback: Callable[[T], None] = MethodType(self.callback, owner) if self.is_own_method else self.callback
        if self.on_deliver is not None or self.after_deliver is not None:
            callback = functools.partial(_deliver, self.on_deliver, self.after_deliver, owner, callback)
        self.attached = self.state._attach(callback)
        current = untracked_value(self.state)
        if self._is_change(current, owner):
            self.seen = current
            notify_all([callback], lambda: current, logger=_logger, key="held_subscription")

    def detach(self) -> None:
        """Detach the callback and keep the value its owner last knew."""
        if self.attached is None:
            return
        self.attached.dispose()
        self.attached = None
        self.seen = untracked_value(self.state)

    def _is_change(self, current: T, owner: Any) -> bool:
        state = self.state
        compare = state._compare if isinstance(state, (_StateValue, ComputedState)) else None
        subject = f"{type(state).__name__} {type(owner).__name__} subscribed to"
        return not values_equal(compare, self.seen, current, lambda: subject)


def _deliver(
    on_deliver: Optional[Callable[[Any], None]],
    after_deliver: Optional[Callable[[Any], None]],
    owner: Any,
    callback: Callable[[T], None],
    value: T,
) -> None:
    if on_deliver is not None:
        on_deliver(owner)
    try:
        callback(value)
    finally:
        if after_deliver is not None:
            after_deliver(owner)


def detach_all(holds: List[HeldSubscription[Any]]) -> None:
    """Detach each record of ``holds``, and drop the ones made to last until the detach."""
    for held in list(holds):
        held.detach()
        if held.until_detach:
            held.disposed = True
            holds.remove(held)


def hold(
    holds: List[HeldSubscription[Any]],
    state: StateBase[T],
    callback: Callable[[T], None],
    owner: Any,
    *,
    listening: bool,
    until_detach: bool = False,
    on_deliver: Optional[Callable[[Any], None]] = None,
    after_deliver: Optional[Callable[[Any], None]] = None,
) -> OwnedSubscription:
    """Add a record of ``callback`` on ``state`` to ``holds``; attach it at once when ``listening``.

    The handle detaches the record and removes it from ``holds``. With
    ``until_detach``, :func:`detach_all` removes it too. ``on_deliver`` and
    ``after_deliver`` are called with ``owner`` before and after each value
    delivered.
    """
    held = HeldSubscription(
        state, callback, owner, until_detach=until_detach, on_deliver=on_deliver, after_deliver=after_deliver
    )
    holds.append(held)
    if listening:
        held.attach(owner)

    def _dispose() -> None:
        held.disposed = True
        held.detach()
        if held in holds:
            holds.remove(held)

    return OwnedSubscription(_dispose)


__all__ = ["HeldSubscription", "detach_all", "hold", "untracked_value"]
