"""Hit-participation wrapper box: whether a subtree takes part in hit testing.

Taking part in hit testing is independent of painting, so the box lives here
rather than with the modifiers: the overlay builds its blocking and
click-through layers from it directly. The public modifiers
(:func:`passthrough_pointer`, :func:`defer_pointer`, :func:`block_pointer`,
:func:`absorb_pointer`) all wrap their child in a
:class:`HitParticipationBox` configured with two boolean axes:

* ``descend_children`` — the **C** axis: whether hit-testing descends into the
  wrapped subtree.
* ``self_opaque`` — the **S** axis: whether the box's own rectangle catches a
  hit that no child claimed.

These map onto the internal S / C hit-testing model without ever exposing the
S tri-state or any string enum publicly. Each modifier fixes the two flags to name one posture:

========================== ================ ================
Modifier                   ``descend``      ``self_opaque``
========================== ================ ================
``defer_pointer()``        ``True``         ``False``
``block_pointer()``        ``True``         ``True``
``absorb_pointer()``       ``False``        ``True``
``passthrough_pointer()``  ``False``        ``False``
========================== ================ ================

The box only overrides hit-testing while its *condition* is truthy; when the
condition is falsy it falls back to the ``auto`` default (a transparent wrapper
that defers to its child). Layout and painting are always pass-through.
"""

from __future__ import annotations

import logging
from typing import Optional, Tuple, Union

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once_per_exc
from nuiitivet.observable import StateBase
from nuiitivet.widgeting.widget import Widget

logger = logging.getLogger(__name__)


HitConditionLike = Union[bool, StateBase[bool]]


class HitParticipationBox(Widget):
    """Single-child wrapper that overrides its subtree's hit participation.

    While *condition* is truthy the box resolves hits through the shared
    :meth:`WidgetKernel._resolve_hit` helper using the fixed ``descend_children``
    (C) and ``self_opaque`` (S) axes. It descends through the wrapped widget's
    ``_hit_test_children``, never its ``hit_test``. A point its own rect takes
    hits the box itself, not the wrapped widget, so a handler on the wrapped
    widget never sees it. While falsy it defers to the ``auto`` default.
    Layout, painting and focus traversal are unaffected.
    """

    def __init__(
        self,
        child: Widget,
        condition: HitConditionLike = True,
        *,
        descend_children: bool,
        self_opaque: bool,
    ) -> None:
        super().__init__(
            width=child.width_sizing,
            height=child.height_sizing,
            max_children=1,
            overflow_policy="replace_last",
        )
        self._condition: HitConditionLike = condition
        self._descend_children: bool = descend_children
        self._self_opaque: bool = self_opaque
        # Validate / read the condition now, at construction -- not at first click.
        self._active: bool = self._read_initial(condition)
        self.add_child(child)

    def _read_initial(self, condition: HitConditionLike) -> bool:
        if isinstance(condition, StateBase):
            try:
                return bool(condition.value)
            except Exception as exc:
                owner = type(self).__name__
                exception_once_per_exc(
                    logger,
                    f"hit_participation_initial_condition_exc:{owner}",
                    "Failed to read hit-participation initial condition State (owner=%s)",
                    owner,
                )
                report_contained(exc, owner=owner, site="condition read")
                return True
        return bool(condition)

    @staticmethod
    def _contain_child(exc: Exception, child: Widget, site: str) -> None:
        owner = type(child).__name__
        exception_once_per_exc(
            logger, f"hit_participation_child_exc:{site}:{owner}", "Child %s raised (child=%s)", site, owner
        )
        report_contained(exc, owner=owner, site=site)

    def on_mount(self) -> None:
        super().on_mount()
        if isinstance(self._condition, StateBase):
            self._observe(self._condition, self._set_active)

    @property
    def is_inert(self) -> bool:
        """Whether the whole subtree takes no hit right now: active with both axes off."""
        return self._active and not self._descend_children and not self._self_opaque

    def _set_active(self, value: bool) -> None:
        next_active = bool(value)
        if next_active == self._active:
            return
        self._active = next_active
        self.invalidate()

    def _child(self) -> Optional[Widget]:
        if not self.children:
            return None
        child = self.children[0]
        if isinstance(child, Widget):
            return child
        return None

    def preferred_size(
        self,
        max_width: Optional[int] = None,
        max_height: Optional[int] = None,
    ) -> Tuple[int, int]:
        child = self._child()
        if child is None:
            return super().preferred_size(max_width=max_width, max_height=max_height)
        try:
            return child.preferred_size(max_width=max_width, max_height=max_height)
        except Exception as exc:
            self._contain_child(exc, child, "preferred_size()")
            return super().preferred_size(max_width=max_width, max_height=max_height)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        child = self._child()
        if child is None:
            return
        try:
            child.layout(width, height)
            child.set_layout_rect(0, 0, width, height)
        except Exception as exc:
            self._contain_child(exc, child, "layout()")

    def hit_test(self, x: int, y: int):
        if not self._active:
            # Inactive: behave as a transparent wrapper (the ``auto`` default),
            # deferring to the child's own hit_test (self + children).
            return super().hit_test(x, y)
        # The wrapped widget fills this box at the origin, so its C axis (its own
        # children) is reached with the same coordinates. Descending into the
        # child's *children* -- rather than the child itself -- lets the S axis
        # (the wrapped widget's own surface) be governed entirely by this box,
        # so e.g. ``defer_pointer`` suppresses a painted widget's self-catch.
        child_hit = None
        if self._descend_children:
            child = self._child()
            if child is not None:
                child_hit = child._hit_test_children(x, y)
        return self._resolve_hit(x, y, child_hit=child_hit, self_opaque=self._self_opaque)


__all__ = [
    "HitConditionLike",
    "HitParticipationBox",
]
