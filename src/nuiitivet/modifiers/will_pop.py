from __future__ import annotations

from dataclasses import dataclass
import inspect
import logging
from typing import Optional, Tuple

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc
from nuiitivet.widgeting.unlaid_child import warn_child_without_rect

from ..rendering.sizing import SizingLike
from ..widgeting.callbacks import WillPopCallback
from ..widgeting.modifier import ModifierElement
from ..widgeting.widget import Widget
from nuiitivet.widgeting.paint_replay import replay_safe

_logger = logging.getLogger(__name__)


class WillPopScope(Widget):
    """A wrapper widget that can intercept back navigation.

    This widget is created by the `will_pop()` modifier.
    """

    def __init__(
        self,
        child: Widget,
        *,
        on_will_pop: WillPopCallback,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: Optional[Tuple[int, int, int, int]] = None,
    ) -> None:
        super().__init__(width=width, height=height, padding=padding, max_children=1, overflow_policy="replace_last")
        self._on_will_pop = on_will_pop
        self._handling: bool = False
        self.add_child(child)

    def _child(self) -> Optional[Widget]:
        if not self.children:
            return None
        child = self.children[0]
        if isinstance(child, Widget):
            return child
        return None

    async def handle_back_event(self) -> bool:
        """Return True to continue back action, False to cancel."""

        child = self._child()
        if child is not None:
            handler = getattr(child, "handle_back_event", None)
            if callable(handler):
                try:
                    result = handler()
                    if inspect.isawaitable(result):
                        result = await result
                    if not bool(result):
                        return False
                except Exception as exc:
                    # Fail open to avoid trapping navigation.
                    owner = type(child).__name__
                    exception_once_per_exc(
                        _logger,
                        f"will_pop_child_handle_back_exc:{owner}",
                        "Child handle_back_event raised (child=%s)",
                        owner,
                    )
                    report_contained(exc, owner=owner, site="handle_back_event")
                    return True

        if self._handling:
            return False

        self._handling = True
        try:
            result = self._on_will_pop()
            if inspect.isawaitable(result):
                return bool(await result)
            return bool(result)
        except Exception as exc:
            exception_once_per_exc(_logger, "will_pop_callback_exc", "on_will_pop callback raised")
            report_contained(exc, owner=type(self).__name__, site="on_will_pop")
            return True
        finally:
            self._handling = False

    def on_unmount(self) -> None:
        self._handling = False
        super().on_unmount()

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        child = self._child()
        if child is None:
            return super().preferred_size(max_width=max_width, max_height=max_height)
        try:
            return child.preferred_size(max_width=max_width, max_height=max_height)
        except Exception:
            exception_once(_logger, "will_pop_child_preferred_size_exc", "Child preferred_size raised")
            return super().preferred_size(max_width=max_width, max_height=max_height)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        child = self._child()
        if child is None:
            return
        try:
            child.layout(width, height)
            child.set_layout_rect(0, 0, width, height)
        except Exception:
            exception_once(_logger, "will_pop_child_layout_exc", "Child layout/set_layout_rect raised")

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        self.set_last_rect(x, y, width, height)
        child = self._child()
        if child is None:
            return

        if child.layout_rect is None:
            if __debug__:
                warn_child_without_rect(child)
            self._take_paint_hints()
            return
        try:
            child.set_last_rect(x, y, width, height)
            self._pass_paint_hints(child)
            child.paint(canvas, x, y, width, height)
        except Exception as exc:
            owner = type(child).__name__
            exception_once_per_exc(_logger, f"will_pop_child_paint_exc:{owner}", "Child paint raised (child=%s)", owner)
            report_contained(exc, owner=owner, site="paint()")

    def hit_test(self, x: int, y: int):
        child = self._child()
        if child is not None:
            hit = child.hit_test(x, y)
            if hit is not None:
                return hit
        return super().hit_test(x, y)


@dataclass(slots=True)
class WillPopModifier(ModifierElement):
    on_will_pop: WillPopCallback

    def apply(self, widget: Widget) -> Widget:
        return WillPopScope(
            widget,
            on_will_pop=self.on_will_pop,
            width=widget.width_sizing,
            height=widget.height_sizing,
            padding=widget.padding,
        )


def will_pop(on_will_pop: WillPopCallback) -> WillPopModifier:
    """Create a will-pop modifier.

    A back action asks the scopes nested inside this one first; a refusal
    there stops it before ``on_will_pop`` runs. A back action that arrives
    while ``on_will_pop`` runs is refused. A callback that raises lets the
    back action through.

    The back action reaches this scope through the wrapper of every modifier
    applied after it, such as ``clickable`` or ``opacity``, and through a
    ``ComposableWidget``.

    Args:
        on_will_pop: Callback that returns True to continue pop, False to cancel.
    """

    return WillPopModifier(on_will_pop=on_will_pop)
