"""visible() modifier - conditional widget visibility with optional animation.

``visible()`` is a *thin composition* over three paint-time / input primitives:

* :func:`opacity` — drives the visual fade between hidden (``0.0``) and shown
  (``1.0``).
* :func:`passthrough_pointer` — lets clicks pass through while the widget is
  logically hidden so that invisible widgets do not consume input.
* :func:`block_focus_traversal` — takes the hidden subtree out of the Tab
  sequence so that keyboard focus cannot land on what nobody can see.

It adds one thing the three do not: a widget that works by itself under it,
such as a looping indicator, pauses while hidden.

The wrapped widget continues to occupy its normal layout space while hidden;
``visible()`` no longer collapses layout to zero size. Use a layout-aware
Widget for animated layout-size changes.

When *condition* is a static ``bool`` or a ``State[bool]`` and no
*transition* is provided, ``visible()`` collapses to that composition with no
animation driver. With a *transition*
provided, an internal
animation driver wires the ``opacity`` (and any pattern-driven ``scale`` /
``translate``) to an :class:`Animatable` retargeted on each condition change.

Usage::

    widget.modifier(visible(self.vm.is_open))

    widget.modifier(
        visible(
            self.vm.is_open,
            transition=TransitionDefinition(
                motion=LinearMotion(0.2),
                pattern=FadePattern(start_alpha=0.0, end_alpha=1.0),
            ),
        )
    )
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, List, Optional, Tuple, Union

from nuiitivet.animation.animatable import Animatable
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import TransitionVisuals
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc
from nuiitivet.layout.child_transition import (
    contain_child_paint,
    displaces,
    has_visual_effect,
    paint_with_visuals,
    resolve_visuals,
    visual_outsets,
)
from nuiitivet.observable import StateBase
from nuiitivet.observable.computed import ComputedState
from nuiitivet.widgeting.modifier import Modifier, ModifierElement
from nuiitivet.widgeting.shown import shown_children_changed
from nuiitivet.widgeting.widget import Widget

from .block_focus_traversal import BlockFocusTraversalBox
from .passthrough_pointer import PassthroughPointerBox, passthrough_pointer
from .transform import opacity
from nuiitivet.widgeting.paint_replay import replay_safe

if TYPE_CHECKING:
    from nuiitivet.observable.protocols import Disposable


logger = logging.getLogger(__name__)


VisibleConditionLike = Union[bool, StateBase[bool]]


def _read_initial_condition(condition: VisibleConditionLike, owner: str) -> bool:
    if isinstance(condition, StateBase):
        try:
            return bool(condition.value)
        except Exception as exc:
            exception_once_per_exc(
                logger,
                f"visible_initial_condition_exc:{owner}",
                "Failed to read visible() initial condition State (owner=%s)",
                owner,
            )
            report_contained(exc, owner=owner, site="condition read")
            # Shown, as the pointer and Tab boxes around it are off then too.
            return True
    return bool(condition)


def _contain_child(exc: Exception, child: Widget, site: str) -> None:
    owner = type(child).__name__
    exception_once_per_exc(logger, f"visible_child_exc:{site}:{owner}", "Child %s raised (child=%s)", site, owner)
    report_contained(exc, owner=owner, site=site)


class _InputStoppingBox(BlockFocusTraversalBox):
    """While *active*, keeps its subtree out of the Tab sequence, and input off the modifiers applied later."""

    def _stops_input(self) -> bool:
        return self._active


class _HiddenSubtreeBox(_InputStoppingBox):
    """While *active*, also shows none of its subtree."""

    def _set_active(self, value: bool) -> None:
        super()._set_active(value)
        shown_children_changed()

    def _shown_children(self) -> Optional[List[Widget]]:
        return [] if self._active else None


@dataclass(slots=True)
class _HideSubtreeModifier(ModifierElement):
    """Wraps with a :class:`_HiddenSubtreeBox`."""

    hidden: VisibleConditionLike

    def apply(self, widget: Widget) -> Widget:
        return _HiddenSubtreeBox(widget, self.hidden)


class _AnimatedVisibleBox(Widget):
    """Single-child paint wrapper that animates pattern visuals on visibility change.

    The child is always mounted and occupies its natural layout space. Visuals
    (opacity / scale / translate, and translate-as-fraction-of-size) are
    derived from the supplied :class:`TransitionDefinition` and applied at
    paint time. Hit-test blocking while hidden is the responsibility of an
    outer ``passthrough_pointer`` wrapper applied by :class:`_AnimatedVisibleModifier`.
    """

    def __init__(
        self,
        child: Widget,
        condition: VisibleConditionLike,
        transition: TransitionDefinition,
        transition_out: Optional[TransitionDefinition] = None,
    ) -> None:
        super().__init__(
            width=child.width_sizing,
            height=child.height_sizing,
            max_children=1,
            overflow_policy="replace_last",
        )
        self._condition: VisibleConditionLike = condition
        self._transition_in: TransitionDefinition = transition
        self._transition_out: TransitionDefinition = transition_out if transition_out is not None else transition
        self._logical_visible: bool = _read_initial_condition(condition, type(self).__name__)
        self._active_transition: TransitionDefinition = (
            self._transition_in if self._logical_visible else self._transition_out
        )
        self._progress: float = 1.0 if self._logical_visible else 0.0
        self._animatable: Optional[Animatable[float]] = None
        self._animatable_subscription: Optional["Disposable"] = None
        self.add_child(child)

    def on_mount(self) -> None:
        super().on_mount()
        if isinstance(self._condition, StateBase):
            self._observe(self._condition, self._on_condition_changed)

    def on_unmount(self) -> None:
        self._stop_animation_subscription()
        animatable = self._animatable
        if animatable is not None:
            # A running animation stays on the clock's frame ticker until it
            # lands: land it now. The next mount makes a new one and follows it.
            animatable.snap_to(animatable.target)
            self._progress = float(animatable.value)
            self._animatable = None
        super().on_unmount()

    def _on_condition_changed(self, value: bool) -> None:
        next_visible = bool(value)
        if next_visible == self._logical_visible:
            return
        self._logical_visible = next_visible
        self._active_transition = self._transition_in if next_visible else self._transition_out
        animatable = self._ensure_animatable()
        animatable.set_motion(self._active_transition.motion)
        animatable.target = 1.0 if next_visible else 0.0
        shown_children_changed()
        self._paint_outsets_changed()
        self.invalidate()

    def _ensure_animatable(self) -> Animatable[float]:
        if self._animatable is not None:
            return self._animatable
        animatable: Animatable[float] = Animatable(self._progress, motion=self._active_transition.motion)
        self._animatable = animatable

        def _on_progress(value: float) -> None:
            self._progress = float(value)
            if self._is_gone:
                shown_children_changed()
            self._paint_outsets_changed()
            self.invalidate()

        self._animatable_subscription = animatable.subscribe(_on_progress)
        return animatable

    def _stop_animation_subscription(self) -> None:
        sub = self._animatable_subscription
        if sub is None:
            return
        try:
            dispose = getattr(sub, "dispose", None)
            if callable(dispose):
                dispose()
        except Exception:
            exception_once(
                logger,
                "visible_animation_unsubscribe_exc",
                "_AnimatedVisibleBox failed to dispose animation subscription",
            )
        self._animatable_subscription = None

    @property
    def _is_gone(self) -> bool:
        """Whether the child is hidden and its exit transition has ended."""
        return not self._logical_visible and self._progress == 0.0

    def _shown_children(self) -> Optional[List[Widget]]:
        return [] if self._is_gone else None

    def _child(self) -> Optional[Widget]:
        if not self.children:
            return None
        child = self.children[0]
        if isinstance(child, Widget):
            return child
        return None

    def _resolve_visuals(self) -> Optional[TransitionVisuals]:
        return resolve_visuals(self._active_transition, self._progress)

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
            _contain_child(exc, child, "preferred_size()")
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
            _contain_child(exc, child, "layout()")

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        # A slide or scale moves the child's pixels; a container deciding
        # whether this widget can be seen at all has to know where they end up.
        child = self._child()
        inner = child.paint_outsets() if child is not None else (0, 0, 0, 0)
        visuals = self._resolve_visuals()
        if visuals is None:
            return inner
        rect = self.layout_rect
        width, height = (rect[2], rect[3]) if rect is not None else (0, 0)
        return visual_outsets(visuals, width, height, inner)

    def _drawn_outsets(self) -> Optional[Tuple[int, int, int, int]]:
        visuals = self._resolve_visuals()
        if visuals is None:
            return super()._drawn_outsets()
        rect = self.layout_rect
        width, height = (rect[2], rect[3]) if rect is not None else (0, 0)
        if displaces(visuals, width, height):
            return None
        return super()._drawn_outsets()

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        self.set_last_rect(x, y, width, height)
        hints = self._take_paint_hints()
        child = self._child()
        if child is None:
            return

        visuals = self._resolve_visuals()
        if visuals is None or canvas is None or not has_visual_effect(visuals):
            try:
                child.set_last_rect(x, y, width, height)
                if hints:
                    child._give_paint_hints(hints)
                child.paint(canvas, x, y, width, height)
            except Exception as exc:
                contain_child_paint(exc, child)
            return
        paint_with_visuals(child, visuals, canvas, x, y, width, height)


def _hidden_state(
    condition: VisibleConditionLike,
) -> Union[bool, StateBase[bool]]:
    if isinstance(condition, StateBase):
        source = condition
        return ComputedState(lambda: not bool(source.value))
    return not bool(condition)


def _opacity_state(
    condition: VisibleConditionLike,
) -> Union[float, StateBase[float]]:
    if isinstance(condition, StateBase):
        source = condition
        return ComputedState(lambda: 1.0 if bool(source.value) else 0.0)
    return 1.0 if bool(condition) else 0.0


@dataclass(slots=True)
class _AnimatedVisibleModifier(ModifierElement):
    """Animated branch of :func:`visible`. Wraps with a paint box and passthrough_pointer."""

    condition: VisibleConditionLike
    transition: TransitionDefinition
    transition_out: Optional[TransitionDefinition] = None

    def apply(self, widget: Widget) -> Widget:
        paint_box = _AnimatedVisibleBox(widget, self.condition, self.transition, self.transition_out)
        hidden = _hidden_state(self.condition)
        return PassthroughPointerBox(_InputStoppingBox(paint_box, hidden), hidden)


def visible(
    condition: VisibleConditionLike,
    *,
    transition: Optional[TransitionDefinition] = None,
    transition_out: Optional[TransitionDefinition] = None,
) -> ModifierElement:
    """Toggle a widget's visibility as a thin composition of paint / input primitives.

    When *condition* is ``False`` the widget is rendered fully transparent,
    ignores pointer / hit events, and is skipped by Tab traversal; when ``True``
    it is fully opaque and interactive. The widget continues to occupy its
    normal layout space in both states (use a layout-aware Widget if you need
    the layout to collapse). Pointer input and Tab stop as the condition turns
    ``False``, before an exit transition starts, for the modifiers applied
    before this one and after it alike. A looping indicator and a
    ``RasterSurface`` under it pause while hidden, once an exit transition has
    ended.

    Args:
        condition: Static ``bool`` or a ``State[bool]`` driving visibility.
        transition: Optional :class:`TransitionDefinition` whose pattern drives
            the ``opacity`` (and optional ``scale`` / ``translate``) animation
            on enter / exit. When omitted, visibility flips instantly.
        transition_out: Optional :class:`TransitionDefinition` applied only on
            exit (becoming hidden). When omitted, *transition* is used for both
            directions. Has no effect unless *transition* is also provided.

    Returns:
        A :class:`ModifierElement` to apply via ``widget.modifier(...)``.

    Note:
        ``visible()`` is a paint-time / input-time convenience and does *not*
        manage layout. The child is always eagerly mounted and keeps its
        layout space while hidden. Widget-local state is therefore preserved
        across hide / show cycles.
    """
    if transition is None:
        composed: Modifier = Modifier()
        composed = composed.then(opacity(_opacity_state(condition)))
        composed = composed.then(_HideSubtreeModifier(_hidden_state(condition)))
        composed = composed.then(passthrough_pointer(_hidden_state(condition)))
        return composed
    return _AnimatedVisibleModifier(
        condition=condition,
        transition=transition,
        transition_out=transition_out,
    )


__all__ = [
    "visible",
]
