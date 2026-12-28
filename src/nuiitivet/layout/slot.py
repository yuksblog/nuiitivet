"""Slot: one child built from a State's value, built again when the value changes."""

from __future__ import annotations

import logging
from typing import Any, Callable, Generic, List, Optional, Tuple, TypeVar, Union

from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.common.back_reference import weak_method_call
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once_per_exc
from nuiitivet.observable.equality import values_equal
from nuiitivet.observable.protocols import StateBase
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.widgeting.paint_replay import replay_safe
from nuiitivet.widgeting.shown import shown_children_changed
from nuiitivet.widgeting.widget import Widget

from .alignment import AlignmentLike, normalize_alignment
from .child_transition import ChildTransitions, paint_with_visuals
from .layout_utils import paint_children_at_layout_rects
from .stack import lay_out_stacked, stacked_size

logger = logging.getLogger(__name__)

T = TypeVar("T")

# The value of a Slot that has built nothing yet.
_UNBUILT: Any = object()


class Slot(Widget, Generic[T]):
    """One child built from a State's value, or none.

    The child is built at the mount, and built again each time the value
    changes to one that is not equal to the last. With no ``width`` or
    ``height`` the Slot takes its child's size, and no room with no child.

    With a ``transition``, the old child keeps showing while it leaves, and
    is unmounted when it has left. A value that comes back builds a new
    child. Until the old child has left, the Slot is as large as the larger
    of the children it shows, on each axis. Pointer input and Tab reach
    only the new child from the moment the value changes.
    """

    def __init__(
        self,
        value: StateBase[T],
        builder: Callable[[T], Optional[Widget]],
        *,
        transition: Optional[TransitionDefinition] = None,
        transition_out: Optional[TransitionDefinition] = None,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: Union[int, Tuple[int, int], Tuple[int, int, int, int]] = 0,
        alignment: AlignmentLike = "top-left",
        key: Optional[str] = None,
    ) -> None:
        """Initialize the Slot.

        Args:
            value: The State the child is built from. It is first read at the
                mount.
            builder: Called as ``builder(value)`` with every value, ``None``
                included; returns the child, or ``None`` for no child.
            transition: The transition the new child enters with, while the
                old child plays it in reverse. Going to no child plays only
                the exit; coming from none, only the enter. A child whose
                transition is cut short by another change goes on from
                where it is drawn: the entering child leaves as
                ``transition_out`` says, and a leaving child the builder
                hands back comes back as ``transition`` says. The switch is
                immediate when omitted.
            transition_out: The transition the old child leaves with, in
                place of ``transition`` in reverse. Its progress runs from 1
                to 0, so its pattern is written from hidden to shown, as
                ``transition``'s is. Has no effect without ``transition``.
            width: Slot width. The child's when omitted.
            height: Slot height. The child's when omitted.
            padding: Padding around the child.
            alignment: Where the child sits when it is smaller than the Slot:
                a ``(horizontal, vertical)`` tuple or a string such as
                ``"top-left"`` or ``"center"``.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(width=width, height=height, padding=padding, key=key)
        self._source: StateBase[T] = value
        self._builder = builder
        self.alignment = normalize_alignment(alignment, default=("start", "start"))
        self._built_for: Any = _UNBUILT
        self._current: Optional[Widget] = None
        self._transitions: Optional[ChildTransitions] = (
            ChildTransitions(
                transition,
                transition_out,
                on_step=weak_method_call(self._transition_stepped),
                on_settled=weak_method_call(self._transition_settled),
            )
            if transition is not None
            else None
        )

    @property
    def child(self) -> Optional[Widget]:
        """The child built from the current value; ``None`` before the mount or when the builder gave none."""
        return self._current

    def on_mount(self) -> None:
        """Follow the State while mounted; the value read now builds the child unless it is the last one built."""
        super().on_mount()
        self._observe(self._source, self._on_value)

    def on_unmount(self) -> None:
        """End every transition where it was going: a child still leaving is unmounted."""
        if self._transitions is not None:
            self._transitions.land()
        super().on_unmount()

    def _on_value(self, value: T) -> None:
        if self._built_for is not _UNBUILT and values_equal(
            None, self._built_for, value, lambda: f"{type(self).__name__} value"
        ):
            return
        self._built_for = value
        old = self._current
        new = self._build(value)
        self._current = new
        if new is old:
            # The builder handed back the child on show: it stays as it is.
            return
        transitions = self._transitions
        animate = transitions is not None and self._mounted and not self._mounting
        if old is not None:
            if animate and transitions is not None:
                transitions.hide(old, 1.0)
            else:
                if transitions is not None:
                    transitions.forget(old)
                self.remove_child(old)
        if new is not None:
            # A child the builder kept may still be leaving: it turns back from where it is.
            if not any(child is new for child in self.children_snapshot()):
                self.add_child(new)
            if animate and transitions is not None:
                transitions.show(new, 0.0)
        # A child that only starts to leave, or turns back, changes no list of children.
        shown_children_changed()
        self.mark_needs_layout()
        self.invalidate()

    def _build(self, value: T) -> Optional[Widget]:
        try:
            built = self._builder(value)
            if built is not None and not isinstance(built, Widget):
                raise TypeError(f"Slot builder must return a Widget or None, got {type(built).__name__}")
        except Exception as exc:
            exception_once_per_exc(logger, "slot_builder_exc", "Slot builder failed")
            report_contained(exc, owner=type(self).__name__, site="Slot builder")
            return None
        return built

    def _transition_stepped(self) -> None:
        transitions = self._transitions
        if transitions is not None and transitions.displaced():
            self._paint_outsets_changed()
        self.invalidate()

    def _transition_settled(self, child: Widget, shown: bool) -> None:
        if not shown and child is not self._current:
            self.remove_child(child)
            self.mark_needs_layout()
        self._paint_outsets_changed()
        self.invalidate()

    def focus_traversal_children(self) -> List[Widget]:
        """Return only the current child: Tab skips a child that is leaving."""
        return [] if self._current is None else [self._current]

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        # Every child counts: a leaving one until it has left.
        return stacked_size(self, self.children_snapshot(), max_width, max_height)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        lay_out_stacked(self, self.children_snapshot(), width, height, self.alignment)

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        transitions = self._transitions
        rect = self.layout_rect
        if transitions is None or rect is None:
            return super().paint_outsets()
        return transitions.outsets(rect[2], rect[3])

    def _drawn_outsets(self) -> Optional[Tuple[int, int, int, int]]:
        if self._transitions is not None and self._transitions.displaced():
            return None
        return super()._drawn_outsets()

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        """Paint each child still leaving, then the current child over them."""
        # A child may lie outside the Slot, so the Slot inside the clip says nothing about it.
        self._take_inside_clip()
        transitions = self._transitions
        for child in self.children_snapshot():
            visuals = transitions.visuals(child) if transitions is not None else None
            rect = child.layout_rect
            if visuals is None or rect is None or canvas is None:
                paint_children_at_layout_rects([child], canvas, x, y)
                continue
            rel_x, rel_y, w, h = rect
            paint_with_visuals(child, visuals, canvas, x + rel_x, y + rel_y, w, h)

    def hit_test(self, x: int, y: int):
        """Hit-test only the current child; the Slot itself is never the target."""
        current = self._current
        child_hit = current.hit_test(x, y) if current is not None else None
        return self._resolve_hit(x, y, child_hit=child_hit, self_opaque=False)


__all__ = ["Slot"]
