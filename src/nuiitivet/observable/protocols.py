from __future__ import annotations

from types import MethodType
from typing import TYPE_CHECKING, Any, Callable, Generic, Optional, Protocol, TypeVar, runtime_checkable

from .contexts import _constructing

if TYPE_CHECKING:
    from .computed import ComputedState

T = TypeVar("T")
CompareFunc = Callable[[T, T], bool]

# The read-only protocol only ever hands a value *out* -- from ``value``, and
# into the callback ``subscribe`` is given -- so it is covariant, and a
# ``ReadOnlyStateProtocol[Dog]`` is usable where one of ``Animal`` is
# wanted. ``StateProtocol`` re-declares the parameter as invariant,
# because writing ``value`` puts a T back in.
T_co = TypeVar("T_co", covariant=True)


# Called with every Disposable as it is constructed, when something is watching.
#
# ``None`` in production, and the ``is not None`` below is the whole cost there.
# It is installed by ``nuiitivet.testing`` alone
# (``testing/_leaks.py``), which is the only place that can do anything with a
# subscription: a widget that forgets to dispose one keeps mutating an unmounted
# tree, and this is the one point every subscription passes through. Every
# node's ``_attach``, every owner's ``_hold_subscription`` and
# ``Topic.subscribe`` return a ``Disposable`` built here, and
# ``Animatable._attach`` delegates to a ``State``'s, so watching this
# constructor watches all of them without patching any.
_subscription_tracker: Optional[Callable[["Disposable"], None]] = None


def _set_subscription_tracker(tracker: Optional[Callable[["Disposable"], None]]) -> None:
    """Test-support only: install or clear the subscription tracker."""
    global _subscription_tracker
    _subscription_tracker = tracker


# Set on a subscriber callback that is an edge of the observable graph itself --
# a wrapper's subscription to its source, a computed's to a dependency -- rather
# than an app or widget subscribing to observe a value.
_INTERNAL_SUBSCRIPTION_ATTR = "_nuiitivet_internal_subscription"

_C = TypeVar("_C", bound=Callable[..., None])


def mark_internal_subscription(callback: _C) -> _C:
    """Tag ``callback`` as the observable graph subscribing to itself.

    The leak check reports subscriptions that outlive the widget that made them;
    these belong to no widget and are released with the State that owns
    them, so they must be exempt. Marking is explicit rather than inferred
    because the shape these callbacks happen to have -- a closure over a
    ``weakref`` and nothing else -- is an implementation detail that has already
    drifted once: it left ``ComputedState``'s dependency edges classified as
    app subscriptions while ``debounce``'s were exempt, though the leak check
    documented both as exempt.

    An exception in a marked callback passes through ``notify_all()``. A
    marked callback that runs app code catches what that code raises.
    """
    setattr(callback, _INTERNAL_SUBSCRIPTION_ATTR, True)
    return callback


def is_internal_subscription(callback: object) -> bool:
    """Whether ``callback`` was tagged by :func:`mark_internal_subscription`."""
    return getattr(callback, _INTERNAL_SUBSCRIPTION_ATTR, False) is True


def _already_disposed() -> None:
    """Stand-in installed by :meth:`Disposable.dispose`, so the real closure frees."""


class Disposable:
    def __init__(self, dispose_fn: Callable[[], None]):
        self._dispose_fn = dispose_fn
        self._disposed = False
        if _subscription_tracker is not None:
            _subscription_tracker(self)

    @property
    def is_disposed(self) -> bool:
        """Whether :meth:`dispose` has run.

        Public because a test asserting that a widget cleaned up after itself has
        no other way to ask, and the harness's own leak check reads it.
        """
        return self._disposed

    def dispose(self) -> None:
        if not self._disposed:
            self._dispose_fn()
            self._disposed = True
            # Drop the closure, which holds the State and the subscriber --
            # and, for an operator chain, every wrapper between them. Keeping it
            # would pin all of that for as long as this object lives, which for a
            # widget's ``bind()`` list is until the widget itself is collected.
            # Safe because ``dispose`` never runs the closure twice, and the leak
            # check only reads ``_dispose_fn`` on subscriptions still undisposed.
            self._dispose_fn = _already_disposed


class OwnedSubscription(Disposable):
    """The handle of a subscription a :class:`SubscriptionOwner` holds.

    It stays open while the owner has the callback detached.
    """


class StateBase(Generic[T]):
    """Concrete base for all States (read-capable).

    Every built-in State subclasses this so hot paths can use a pure-C
    ``isinstance(value, StateBase)`` check instead of the much slower
    ``@runtime_checkable`` Protocol instance check (which, on CPython < 3.12,
    runs the metaclass ``__instancecheck__`` in Python and ``hasattr``-probes
    every member on every call).

    The read interface is declared here so a ``StateBase`` value is also a
    structural :class:`ReadOnlyStateProtocol`, letting callers keep the
    Protocol as the wider static type where duck typing is still wanted.
    ``map``, which every State has, is declared here too, so a property
    typed ``StateBase`` can be mapped. Subclasses provide the real
    implementations; the stubs never run.
    """

    __slots__ = ()

    def subscribe(self, cb: Callable[[T], None]) -> Disposable:
        """Call ``cb`` with each new value from now on.

        A method of a widget is called only while the widget is mounted. A
        subscription that belongs to a ``ViewModel`` is paused while the
        ViewModel is not active: one made with a method of the ViewModel, or
        made while its constructor runs. When the owner resumes, ``cb`` is
        called once with the current value if it changed meanwhile.

        Args:
            cb: Receives each new value.

        A node does not override this. It adds a callback in :meth:`_attach`.

        Returns:
            A ``Disposable`` that ends the subscription.
        """
        # Inline: every binding of every widget subscribes through here.
        if type(cb) is MethodType and isinstance(cb.__self__, SubscriptionOwner):
            return cb.__self__._hold_subscription(self, cb)
        constructing: Optional[SubscriptionOwner] = _constructing.owner
        if constructing is not None and not is_internal_subscription(cb):
            return constructing._hold_subscription(self, cb)
        return self._attach(cb)

    def _attach(self, cb: Callable[[T], None]) -> Disposable:  # pragma: no cover - overridden
        """Add ``cb`` to the subscribers; the ``Disposable`` removes it.

        The ``Disposable``'s closure holds a State as ``self`` and ``cb`` as
        ``cb`` or ``callback``: the leak check reads them by those names.
        """
        raise NotImplementedError

    @property
    def value(self) -> T:  # pragma: no cover - overridden
        """The current value. A read registers this State with the running derivation."""
        raise NotImplementedError

    def map(
        self, fn: Callable[[T], Any], /, *, compare: Optional[CompareFunc[Any]] = None
    ) -> ComputedState[Any]:  # pragma: no cover - overridden
        """State of ``fn`` applied to this one's value.

        Args:
            fn: Computes the derived value from this State's value.
            compare: ``compare(old, new)`` returning whether two results of
                ``fn`` are equal; an equal result notifies nobody. ``==`` when
                omitted.
        """
        raise NotImplementedError

    def _flush_depth(self) -> int:
        """How many derivations deep this node is, the order of a batch flush.

        0 for a node no other node feeds. A derivation answers one more than
        the deepest node its last run read. A node that notifies while another
        node notifies answers at least that node's depth.
        """
        return 0


class MutableStateBase(StateBase[T]):
    """Concrete base for States whose ``value`` is writable.

    Runtime counterpart of :class:`StateProtocol` (mirrors what
    :class:`StateBase` is to :class:`ReadOnlyStateProtocol`).
    """

    __slots__ = ()

    @property
    def value(self) -> T:  # pragma: no cover - overridden
        raise NotImplementedError

    @value.setter
    def value(self, v: T) -> None:  # pragma: no cover - overridden
        raise NotImplementedError

    def set(self, value: T) -> None:
        """Write *value*, for places where a statement is not allowed.

        A Python lambda cannot assign, so writes in expression position - a
        callback prop, a ``subscribe`` lambda - would otherwise need
        ``setattr(obs, "value", v)``::

            on_click=lambda: expanded.set(not expanded.value)

        Prefer the plain ``obs.value = v`` wherever a statement fits; this is
        the same write, not a second write path, so equality de-duping,
        ``compare``, UI-thread dispatch and batching all behave identically.
        """
        self.value = value


class Listener:
    """An owner a ``Topic`` asks before it calls one of its bound methods.

    The ``Topic`` calls the method only while :meth:`_is_listening` is true. It
    skips the value otherwise, and the subscription stays. A widget is a
    ``Listener`` that listens while mounted: one that left the tree lives until
    the cycle collector runs, and a publish must not reach it meanwhile.

    The ``Topic`` asks on the thread that calls the method.

    A concrete base for the reason :class:`StateBase` is one.
    """

    __slots__ = ()

    def _is_listening(self) -> bool:  # pragma: no cover - overridden
        raise NotImplementedError


class SubscriptionOwner(Listener):
    """An owner a ``State`` hands its subscriptions to instead of attaching them.

    Handed over: a subscription made with one of the owner's bound methods,
    and any made while a ``ViewModel``'s constructor runs. The owner attaches
    the callback while it listens and detaches it while it does not. A State
    that kept the callback would keep an owner nobody uses alive.
    """

    __slots__ = ()

    def _hold_subscription(
        self, state: "StateBase[T]", callback: Callable[[T], None]
    ) -> OwnedSubscription:  # pragma: no cover - overridden
        """Take over the subscription of ``callback`` to ``state``."""
        raise NotImplementedError


class DisposableProtocol(Protocol):
    """Any object with a ``dispose()`` method, such as :class:`Disposable`.

    The match is structural: the object needs no base class.
    """

    def dispose(self) -> None: ...


@runtime_checkable
class ReadOnlyStateProtocol(Protocol, Generic[T_co]):
    def subscribe(self, cb: Callable[[T_co], None]) -> Disposable: ...

    @property
    def value(self) -> T_co: ...


@runtime_checkable
class StateProtocol(ReadOnlyStateProtocol[T], Protocol, Generic[T]):
    """Mutable State protocol: supports reading and writing .value.

    Note:
        ``isinstance`` against a runtime-checkable protocol only inspects
        attribute *presence*, and a property's setter is invisible to it - so
        this check separates mutable from read-only only because ``set`` exists
        on one and not the other. A duck-typed State that has a writable
        ``value`` but no ``set`` therefore does not match; subclass
        :class:`MutableStateBase` to get both.
    """

    @property
    def value(self) -> T: ...

    @value.setter
    def value(self, v: T) -> None: ...

    def set(self, value: T) -> None: ...
