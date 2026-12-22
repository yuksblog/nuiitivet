"""Children shown and hidden with a transition, and the drawing of a child at a transition's progress.

A container that swaps one child for another, such as ``Deck`` and ``Slot``,
keeps a :class:`ChildTransitions`: the progress of each child still entering
or leaving. :func:`paint_with_visuals` draws a child moved, scaled and faded
as a transition's pattern says at that progress; ``visible()`` draws its child
with it too.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from nuiitivet.animation.animatable import Animatable
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import TransitionVisuals
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc
from nuiitivet.observable.protocols import Disposable
from nuiitivet.rendering.skia.color import save_opacity_layer
from nuiitivet.rendering.visual_bounds import transformed_outsets
from nuiitivet.widgeting.paint_reach import subtree_paint_bounds
from nuiitivet.widgeting.widget import Widget

from .layout_utils import paint_pending_child

logger = logging.getLogger(__name__)

Outsets = Tuple[int, int, int, int]


def resolve_visuals(definition: TransitionDefinition, progress: float) -> Optional[TransitionVisuals]:
    """The look ``definition``'s pattern gives at ``progress``; ``None`` when the pattern raises.

    Args:
        definition: The transition whose pattern is resolved.
        progress: ``0.0`` hidden to ``1.0`` shown.
    """
    try:
        return definition.pattern.resolve(progress)
    except Exception:
        exception_once(logger, "child_transition_resolve_exc", "TransitionPattern.resolve raised")
        return None


def has_visual_effect(visuals: TransitionVisuals) -> bool:
    """Whether ``visuals`` changes anything about how a child is drawn."""
    return any(
        v is not None
        for v in (
            visuals.opacity,
            visuals.scale_x,
            visuals.scale_y,
            visuals.translate_x,
            visuals.translate_y,
            visuals.translate_x_fraction,
            visuals.translate_y_fraction,
        )
    )


def translation(visuals: TransitionVisuals, width: float, height: float) -> Tuple[float, float]:
    """Total ``(dx, dy)`` of ``visuals`` for a rect of this size: absolute plus size-relative."""
    tx = visuals.translate_x if visuals.translate_x is not None else 0.0
    ty = visuals.translate_y if visuals.translate_y is not None else 0.0
    if visuals.translate_x_fraction is not None:
        tx += visuals.translate_x_fraction * float(width)
    if visuals.translate_y_fraction is not None:
        ty += visuals.translate_y_fraction * float(height)
    return (tx, ty)


def _scale(visuals: TransitionVisuals) -> Tuple[float, float]:
    return (
        visuals.scale_x if visuals.scale_x is not None else 1.0,
        visuals.scale_y if visuals.scale_y is not None else 1.0,
    )


def displaces(visuals: TransitionVisuals, width: float, height: float) -> bool:
    """Whether ``visuals`` draws a rect of this size away from where it lies: moved or scaled."""
    return _scale(visuals) != (1.0, 1.0) or translation(visuals, width, height) != (0.0, 0.0)


def visual_outsets(visuals: TransitionVisuals, width: float, height: float, inner: Outsets) -> Outsets:
    """How far a rect of this size, reaching ``inner`` past itself, is drawn outside itself under ``visuals``."""
    if not has_visual_effect(visuals):
        return inner
    return transformed_outsets(
        width,
        height,
        translate=translation(visuals, width, height),
        scale=_scale(visuals),
        outsets=inner,
    )


def paint_with_visuals(
    child: Widget, visuals: TransitionVisuals, canvas, x: int, y: int, width: int, height: int
) -> None:
    """Paint ``child`` at its rect, moved, scaled and faded as ``visuals`` says.

    The fade is a layer cut to what the child's subtree paints. A child the
    layout left pending is painted from its last layout. A child that raises
    is reported and the canvas is restored.

    Args:
        child: The child to paint.
        visuals: The look of the child at its transition's progress.
        canvas: The canvas to paint on.
        x: The left edge of the child's rect on the canvas.
        y: The top edge of the child's rect on the canvas.
        width: The width of the child's rect.
        height: The height of the child's rect.
    """
    op = max(0.0, min(1.0, float(visuals.opacity))) if visuals.opacity is not None else 1.0
    sx, sy = _scale(visuals)
    tx, ty = translation(visuals, width, height)

    layer_saved = False
    try:
        canvas.save()
        if tx != 0.0 or ty != 0.0:
            canvas.translate(tx, ty)
        if sx != 1.0 or sy != 1.0:
            cx = float(x) + float(width) / 2.0
            cy = float(y) + float(height) / 2.0
            canvas.translate(cx, cy)
            canvas.scale(sx, sy)
            canvas.translate(-cx, -cy)

        if op < 1.0:
            # Saved under the transform, the layer covers the child's rect and overflow wherever they land.
            try:
                bounds = subtree_paint_bounds(child, x, y, width, height)
                layer_saved = save_opacity_layer(canvas, op, bounds)
            except Exception:
                exception_once(logger, "child_transition_opacity_layer_exc", "Failed to apply a transition's fade")

        if child._layout_pending:
            paint_pending_child(child, canvas, x, y, width, height)
        else:
            child.set_last_rect(x, y, width, height)
            child.paint(canvas, x, y, width, height)
    except Exception as exc:
        contain_child_paint(exc, child)
    finally:
        try:
            if layer_saved:
                canvas.restore()
            canvas.restore()
        except Exception:
            exception_once(logger, "child_transition_restore_exc", "canvas.restore failed after a transition's paint")


def contain_child_paint(exc: Exception, child: Widget) -> None:
    """Report a child's paint that raised, once per kind of failure."""
    owner = type(child).__name__
    exception_once_per_exc(logger, f"child_transition_paint_exc:{owner}", "Child paint raised (child=%s)", owner)
    report_contained(exc, owner=owner, site="paint()")


# Each look a transition sets, and its value when the pattern leaves it unset.
_LOOK_FIELDS: Tuple[Tuple[str, float], ...] = (
    ("opacity", 1.0),
    ("scale_x", 1.0),
    ("scale_y", 1.0),
    ("translate_x", 0.0),
    ("translate_y", 0.0),
    ("translate_x_fraction", 0.0),
    ("translate_y_fraction", 0.0),
)


@dataclass
class _Correction:
    """What a child turned mid-motion is drawn off its new pattern by, fading out as it reaches its target."""

    deltas: Tuple[float, ...]
    turn: float
    target: float

    @classmethod
    def between(cls, drawn: TransitionVisuals, new: TransitionVisuals, turn: float, target: float) -> _Correction:
        """The correction that draws ``new`` as ``drawn`` at ``turn``."""
        deltas = tuple(
            _field(drawn, name, identity) - _field(new, name, identity) for name, identity in _LOOK_FIELDS
        )
        return cls(deltas, turn, target)

    def apply(self, look: TransitionVisuals, progress: float) -> TransitionVisuals:
        """``look`` at ``progress``, plus what is left of the correction there."""
        factor = max(0.0, min(1.0, (progress - self.target) / (self.turn - self.target)))
        values: Dict[str, Optional[float]] = {}
        for (name, identity), delta in zip(_LOOK_FIELDS, self.deltas):
            value: Optional[float] = getattr(look, name)
            if delta != 0.0 and factor != 0.0:
                value = (value if value is not None else identity) + delta * factor
            values[name] = value
        return TransitionVisuals(**values)


def _field(visuals: TransitionVisuals, name: str, identity: float) -> float:
    value: Optional[float] = getattr(visuals, name)
    return float(value) if value is not None else identity


@dataclass
class _Motion:
    """One child on its way in or out."""

    child: Widget
    animatable: Animatable[float]
    subscription: Disposable
    definition: TransitionDefinition
    shows: bool
    correction: Optional[_Correction] = None

    def look(self) -> Optional[TransitionVisuals]:
        """How the child is drawn now; ``None`` when the pattern raises."""
        progress = float(self.animatable.value)
        look = resolve_visuals(self.definition, progress)
        if look is None or self.correction is None:
            return look
        return self.correction.apply(look, progress)


class ChildTransitions:
    """The progress of each child a container is showing or hiding with a transition.

    The progress runs from ``0.0`` to ``1.0`` as a child enters, under
    ``transition``, and back to ``0.0`` as it leaves, under ``transition_out``.
    A child with no motion here is settled: its container knows whether it
    shows it. Each child keeps its own progress. A child that changes
    direction part-way goes on from its progress under the new direction's
    transition, pattern and timing, from the look it is drawn with: the
    difference from the new pattern's look fades out as it reaches its
    target. The container calls :meth:`land` from its ``on_unmount``: a
    motion left running holds the container on the clock.
    """

    def __init__(
        self,
        transition: TransitionDefinition,
        transition_out: Optional[TransitionDefinition],
        *,
        on_step: Callable[[], None],
        on_settled: Callable[[Widget, bool], None],
    ) -> None:
        """Initialize the transitions of one container.

        Args:
            transition: The transition a child enters with.
            transition_out: The transition a child leaves with; ``transition``
                when ``None``. Its pattern is written from hidden to shown.
            on_step: Called after each step of any child's progress. A
                container passes a weak call to its own method.
            on_settled: Called with the child and whether it is now shown,
                once its motion has ended. A container passes a weak call to
                its own method.
        """
        self._in = transition
        self._out = transition_out if transition_out is not None else transition
        self._on_step = on_step
        self._on_settled = on_settled
        # In the order the children started to move: the first to leave is drawn first.
        self._moving: Dict[int, _Motion] = {}

    def show(self, child: Widget, start: float) -> None:
        """Move ``child`` in under ``transition``.

        A settled child starts at ``start``; a moving one goes on from its
        progress and the look it is drawn with.
        """
        self._move(child, start, True)

    def hide(self, child: Widget, start: float) -> None:
        """Move ``child`` out under ``transition_out``.

        A settled child starts at ``start``; a moving one goes on from its
        progress and the look it is drawn with.
        """
        self._move(child, start, False)

    def _move(self, child: Widget, start: float, shows: bool) -> None:
        definition = self._in if shows else self._out
        target = 1.0 if shows else 0.0
        motion = self._moving.get(id(child))
        if motion is None:
            if start == target:
                return
            animatable: Animatable[float] = Animatable(float(start), motion=definition.motion)
            key = id(child)
            subscription = animatable.subscribe(lambda value: self._stepped(key, value))
            motion = _Motion(child, animatable, subscription, definition, shows)
            self._moving[key] = motion
        elif motion.shows != shows:
            self._turn(motion, definition, shows, target)
        motion.animatable.target = target
        if float(motion.animatable.value) == target:
            # Already there: no step will come to say so.
            self._settle(id(child))

    def _turn(self, motion: _Motion, definition: TransitionDefinition, shows: bool, target: float) -> None:
        # Under the new pattern the same progress is another look: the child is drawn off
        # it by the difference, less and less as it nears the target, so it does not jump.
        progress = float(motion.animatable.value)
        drawn = motion.look()
        new = resolve_visuals(definition, progress)
        motion.correction = None
        if progress != target and drawn is not None and new is not None:
            motion.correction = _Correction.between(drawn, new, progress, target)
        motion.definition = definition
        motion.shows = shows
        motion.animatable.set_motion(definition.motion)

    def _stepped(self, key: int, value: float) -> None:
        motion = self._moving.get(key)
        if motion is None:
            return
        self._on_step()
        if float(value) == float(motion.animatable.target):
            self._settle(key)

    def _settle(self, key: int) -> None:
        motion = self._moving.pop(key, None)
        if motion is None:
            return
        motion.animatable.snap_to(motion.animatable.target)
        motion.subscription.dispose()
        self._on_settled(motion.child, motion.shows)

    def progress(self, child: Widget) -> Optional[float]:
        """The progress of ``child``; ``None`` when it is settled."""
        motion = self._moving.get(id(child))
        return None if motion is None else float(motion.animatable.value)

    def leaving(self) -> List[Widget]:
        """The children on their way out, in the order they started to move."""
        return [motion.child for motion in self._moving.values() if not motion.shows]

    def visuals(self, child: Widget) -> Optional[TransitionVisuals]:
        """The look of ``child`` at its progress; ``None`` when it is settled or the look has no effect."""
        motion = self._moving.get(id(child))
        if motion is None:
            return None
        visuals = motion.look()
        if visuals is None or not has_visual_effect(visuals):
            return None
        return visuals

    def displaced(self) -> bool:
        """Whether a moving child is drawn away from its layout rect: moved or scaled."""
        for motion in self._moving.values():
            visuals = self.visuals(motion.child)
            rect = motion.child.layout_rect
            width, height = (rect[2], rect[3]) if rect is not None else (0, 0)
            if visuals is not None and displaces(visuals, width, height):
                return True
        return False

    def outsets(self, width: int, height: int) -> Outsets:
        """How far the moving children are drawn outside a container rect of this size."""
        left = top = right = bottom = 0
        for motion in self._moving.values():
            visuals = self.visuals(motion.child)
            rect = motion.child.layout_rect
            if visuals is None or rect is None:
                continue
            cx, cy, cw, ch = rect
            out_l, out_t, out_r, out_b = visual_outsets(visuals, cw, ch, motion.child.paint_outsets())
            left = max(left, out_l - cx)
            top = max(top, out_t - cy)
            right = max(right, cx + cw + out_r - width)
            bottom = max(bottom, cy + ch + out_b - height)
        return (left, top, right, bottom)

    def forget(self, child: Widget) -> None:
        """Stop ``child``'s motion where it is, and say nothing of it."""
        motion = self._moving.pop(id(child), None)
        if motion is None:
            return
        motion.animatable.stop()
        motion.subscription.dispose()

    def land(self) -> None:
        """End every motion at its target now; each child is settled as its motion would have left it."""
        for key in list(self._moving):
            self._settle(key)


__all__ = [
    "ChildTransitions",
    "contain_child_paint",
    "displaces",
    "has_visual_effect",
    "paint_with_visuals",
    "resolve_visuals",
    "translation",
    "visual_outsets",
]
