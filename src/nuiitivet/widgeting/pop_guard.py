"""Pop guards: whether a back action may take a screen or an overlay entry away.

A guard registers with the nearest :class:`PopGuardHost` above its widget at
mount, and leaves it at unmount. The host asks its guards synchronously before
it takes one of its children away: a navigator before it pops a screen, the
overlay before it dismisses an entry.
"""

from __future__ import annotations

import weakref
from typing import TYPE_CHECKING, List, Optional, Union

from nuiitivet.observable.protocols import StateBase
from nuiitivet.widgeting.callbacks import VoidCallback, handler_batch, invoke_event_handler

if TYPE_CHECKING:
    from nuiitivet.widgeting.widget import Widget

__all__ = ["CanPopLike", "PopGuard", "PopGuardHost", "ask_pop_guards", "find_pop_guard_host"]

#: Whether a back action may leave: a fixed answer, or a ``State`` read at the back action.
CanPopLike = Union[bool, StateBase[bool]]


class PopGuard:
    """One guard a widget holds; it answers for the widget while registered."""

    def __init__(self, widget: "Widget", can_pop: CanPopLike, on_pop_blocked: Optional[VoidCallback]) -> None:
        """Create a guard for ``widget``. It registers when :meth:`attach` is called.

        Args:
            widget: The widget the guard answers for, held weakly.
            can_pop: Whether a back action may leave now.
            on_pop_blocked: Called when a back action is refused, or ``None``.
        """
        self._widget_ref: "weakref.ReferenceType[Widget]" = weakref.ref(widget)
        self._can_pop = can_pop
        self._on_pop_blocked = on_pop_blocked
        self._host: Optional[PopGuardHost] = None

    @property
    def widget(self) -> Optional["Widget"]:
        """The widget the guard answers for, or ``None`` once it is freed."""
        return self._widget_ref()

    def can_pop(self) -> bool:
        """Return the declared answer, read now."""
        value = self._can_pop.value if isinstance(self._can_pop, StateBase) else self._can_pop
        return bool(value)

    def refusing_guard(self) -> Optional["PopGuard"]:
        """Return the guard whose ``on_pop_blocked`` answers a refusal, or ``None`` if it allows the pop.

        A guard that stands for the guards of a subtree, such as a nested
        navigator's, returns the innermost of them that refuses.
        """
        return None if self.can_pop() else self

    def run_blocked(self) -> None:
        """Run ``on_pop_blocked`` as an event handler, if there is one."""
        callback = self._on_pop_blocked
        if callback is None:
            return
        widget = self.widget
        invoke_event_handler(
            callback,
            error_key="pop_guard_on_pop_blocked",
            error_msg="on_pop_blocked raised",
            owner_name=type(widget).__name__ if widget is not None else type(self).__name__,
        )

    def attach(self) -> None:
        """Register with the nearest host above the widget; nothing happens when there is none."""
        self.detach()
        widget = self.widget
        if widget is None:
            return
        host = find_pop_guard_host(widget)
        if host is None:
            return
        host._add_pop_guard(self)
        self._host = host

    def detach(self) -> None:
        """Leave the host the guard registered with."""
        host = self._host
        self._host = None
        if host is not None:
            host._remove_pop_guard(self)


class PopGuardHost:
    """A widget whose children a back action takes away: a navigator's screens, the overlay's entries.

    Mixed into a :class:`~nuiitivet.widgeting.widget.Widget` subclass. The
    guards under its widgets register with the nearest host above them. Every
    path of a host that takes a child away calls :func:`ask_pop_guards` with
    that child first, unless its caller forced the removal, as
    ``Navigator.pop(force=True)`` and ``OverlayHandle.close()`` do.
    """

    _pop_guard_list: Optional[List[PopGuard]] = None

    def _pop_guards(self) -> List[PopGuard]:
        guards = self._pop_guard_list
        if guards is None:
            guards = []
            self._pop_guard_list = guards
        return guards

    def _add_pop_guard(self, guard: PopGuard) -> None:
        guards = self._pop_guards()
        if guard not in guards:
            guards.append(guard)

    def _remove_pop_guard(self, guard: PopGuard) -> None:
        guards = self._pop_guards()
        if guard in guards:
            guards.remove(guard)

    def _refusing_pop_guard(self, child: Optional["Widget"]) -> Optional[PopGuard]:
        """Return the innermost guard under ``child`` that refuses a pop, or ``None``.

        The innermost is the one deepest in the tree; between two on one widget,
        the one registered first.
        """
        if child is None:
            return None
        found: Optional[PopGuard] = None
        found_depth = -1
        for guard in list(self._pop_guards()):
            widget = guard.widget
            if widget is None:
                continue
            depth = _depth_below(widget, child)
            if depth is None:
                continue
            refusing = guard.refusing_guard()
            if refusing is None:
                continue
            refusing_widget = refusing.widget
            if refusing_widget is not widget and refusing_widget is not None:
                inner = _depth_below(refusing_widget, child)
                depth = inner if inner is not None else depth
            if depth > found_depth:
                found, found_depth = refusing, depth
        return found


def ask_pop_guards(host: PopGuardHost, child: Optional["Widget"]) -> bool:
    """Ask the guards under ``child`` whether a back action may take it away.

    A refusal runs the ``on_pop_blocked`` of the innermost refusing guard
    only, in one batch, as an input event's handler runs. A failure of that
    batch's flush is logged, not raised into the host's pop.

    Args:
        host: The host the guards registered with.
        child: The screen or the entry widget the back action would take away.

    Returns:
        ``True`` if the pop may go ahead.
    """
    refusing = host._refusing_pop_guard(child)
    if refusing is None:
        return True
    with handler_batch(error_key="pop_guard_on_pop_blocked", owner_name="PopGuard"):
        refusing.run_blocked()
    return False


def find_pop_guard_host(widget: "Widget") -> Optional[PopGuardHost]:
    """Return the nearest :class:`PopGuardHost` above ``widget``, not ``widget`` itself."""
    current = widget.parent
    while current is not None:
        if isinstance(current, PopGuardHost):
            return current
        current = current.parent
    return None


def _depth_below(widget: "Widget", ancestor: "Widget") -> Optional[int]:
    """Return how many parents up ``ancestor`` is from ``widget``, or ``None`` if it is not above it."""
    depth = 0
    current: Optional[Widget] = widget
    while current is not None:
        if current is ancestor:
            return depth
        depth += 1
        current = current.parent  # type: ignore[assignment]
    return None
