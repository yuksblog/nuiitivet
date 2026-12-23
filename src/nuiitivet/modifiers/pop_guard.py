from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..widgeting.callbacks import VoidCallback
from ..widgeting.modifier import ModifierElement
from ..widgeting.pop_guard import CanPopLike, PopGuard
from ..widgeting.widget import Widget


@dataclass(slots=True)
class PopGuardModifier(ModifierElement):
    """Element of :func:`pop_guard`."""

    can_pop: CanPopLike
    on_pop_blocked: Optional[VoidCallback]

    def apply(self, widget: Widget) -> Widget:
        guard = PopGuard(widget, self.can_pop, self.on_pop_blocked)
        widget.add_mount_callback(guard.attach)
        widget.add_unmount_callback(guard.detach)
        return widget


def pop_guard(can_pop: CanPopLike, *, on_pop_blocked: Optional[VoidCallback] = None) -> PopGuardModifier:
    """Keep a back action from leaving the screen or the overlay entry while ``can_pop`` is false.

    The widget is changed in place, with no wrapper. While mounted, the guard
    stands for the nearest screen of a ``Navigator`` or entry of the overlay
    that holds the widget, under any other modifier and at any depth.

    A navigator asks it before ``pop()`` and Escape; ``pop(force=True)``
    leaves regardless. The overlay asks it before Escape, a tap outside and
    ``OverlayHandle.request_close()``; ``close()`` and the timeout do not.
    On the first screen of a window, with nothing below it, a refusing guard
    still takes Escape: ``on_pop_blocked`` runs, and the Escape reaches no
    ``key_shortcut``.

    Several guards for one screen: the back action is refused if any refuses,
    and only the ``on_pop_blocked`` of the innermost refusing one runs. A
    nested navigator's top screen answers for the screen that holds it. A
    guard counts while mounted, hidden or not.

    Args:
        can_pop: Whether a back action may leave now. A ``State`` is read at
            the back action, not followed.
        on_pop_blocked: Called when a back action is refused, for instance to
            ask whether to discard changes. The app leaves afterwards with
            ``Navigator.pop(force=True)`` or ``OverlayHandle.close()``.

    Returns:
        The modifier to apply.
    """
    return PopGuardModifier(can_pop=can_pop, on_pop_blocked=on_pop_blocked)
