from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Optional, Tuple, Union

from nuiitivet.common.logging_once import exception_once
from nuiitivet.layout.alignment import alignment_to_point, normalize_alignment
from nuiitivet.observable import StateBase
from nuiitivet.widgeting.unlaid_child import warn_child_without_rect
from ..rendering.sizing import SizingLike
from ..rendering.skia.color import save_opacity_layer
from ..rendering.visual_bounds import transformed_outsets
from ..widgeting.paint_reach import subtree_paint_bounds
from ..widgeting.modifier import ModifierElement
from ..widgeting.paint_replay import replay_safe
from ..widgeting.widget import Widget


logger = logging.getLogger(__name__)


AngleLike = Union[float, StateBase[float]]
ScaleLike = Union[float, Tuple[float, float], StateBase[float]]
TranslateLike = Union[Tuple[float, float], StateBase[Tuple[float, float]]]
OpacityLike = Union[float, StateBase[float]]
OriginLike = Union[str, Tuple[float, float]]


class TransformBox(Widget):
    """A wrapper widget that applies paint-only transforms to its child.

    Supports rotation, scale, translation, and opacity transforms.
    All transforms are paint-only: layout and hit-testing remain untransformed.

    This widget consolidates multiple transform operations into a single
    save/restore cycle for better performance.
    """

    _paint_dependencies = ("rotation", "scale_x", "scale_y", "translate_x", "translate_y", "opacity")

    def __init__(
        self,
        child: Widget,
        *,
        rotation: Optional[AngleLike] = None,
        scale: Optional[ScaleLike] = None,
        translation: Optional[TranslateLike] = None,
        opacity: Optional[OpacityLike] = None,
        transform_origin: OriginLike = "center",
        width: SizingLike = None,
        height: SizingLike = None,
    ) -> None:
        super().__init__(width=width, height=height, max_children=1, overflow_policy="replace_last")
        self._transform_origin = transform_origin
        self._rotation: float = 0.0
        self._scale_x: float = 1.0
        self._scale_y: float = 1.0
        self._translate_x: float = 0.0
        self._translate_y: float = 0.0
        self._opacity: float = 1.0
        self._rotation_source: Optional[AngleLike] = None
        self._scale_source: Optional[ScaleLike] = None
        self._translation_source: Optional[TranslateLike] = None
        self._opacity_source: Optional[OpacityLike] = None
        self.add_child(child)

        if rotation is not None:
            self._bind_rotation(rotation)
        if scale is not None:
            self._bind_scale(scale)
        if translation is not None:
            self._bind_translation(translation)
        if opacity is not None:
            self._bind_opacity(opacity)

    def _child(self) -> Optional[Widget]:
        if not self.children:
            return None
        child = self.children[0]
        if isinstance(child, Widget):
            return child
        return None

    def _bind_rotation(self, rotation: AngleLike) -> None:
        self._rotation_source = rotation
        if isinstance(rotation, StateBase):
            try:
                self.observe(rotation, self._set_rotation)
                return
            except Exception:
                exception_once(
                    logger,
                    "transform_box_bind_rotation_exc",
                    "TransformBox failed to bind to rotation State",
                )
        self._set_rotation(rotation)  # type: ignore[arg-type]

    def _set_rotation(self, value: float) -> None:
        try:
            self._rotation = float(value)
        except Exception:
            self._rotation = 0.0
        self._paint_outsets_changed()
        self.invalidate()

    def _bind_scale(self, scale: ScaleLike) -> None:
        self._scale_source = scale
        if isinstance(scale, StateBase):
            try:
                self.observe(scale, self._set_scale)
                return
            except Exception:
                exception_once(
                    logger,
                    "transform_box_bind_scale_exc",
                    "TransformBox failed to bind to scale State",
                )
        self._set_scale(scale)  # type: ignore[arg-type]

    def _set_scale(self, value: Union[float, Tuple[float, float]]) -> None:
        try:
            if isinstance(value, (tuple, list)):
                sx, sy = value
                self._scale_x = float(sx)
                self._scale_y = float(sy)
            else:
                self._scale_x = self._scale_y = float(value)
        except Exception:
            self._scale_x = self._scale_y = 1.0
        self._paint_outsets_changed()
        self.invalidate()

    def _bind_translation(self, translation: TranslateLike) -> None:
        self._translation_source = translation
        if isinstance(translation, StateBase):
            try:
                self.observe(translation, self._set_translation)
                return
            except Exception:
                exception_once(
                    logger,
                    "transform_box_bind_translation_exc",
                    "TransformBox failed to bind to translation State",
                )
        self._set_translation(translation)  # type: ignore[arg-type]

    def _set_translation(self, value: Tuple[float, float]) -> None:
        try:
            dx, dy = value
            self._translate_x = float(dx)
            self._translate_y = float(dy)
        except Exception:
            self._translate_x = self._translate_y = 0.0
        self._paint_outsets_changed()
        self.invalidate()

    def _bind_opacity(self, opacity: OpacityLike) -> None:
        self._opacity_source = opacity
        if isinstance(opacity, StateBase):
            try:
                self.observe(opacity, self._set_opacity)
                return
            except Exception:
                exception_once(
                    logger,
                    "transform_box_bind_opacity_exc",
                    "TransformBox failed to bind to opacity State",
                )
        self._set_opacity(opacity)  # type: ignore[arg-type]

    def _set_opacity(self, value: float) -> None:
        try:
            self._opacity = max(0.0, min(1.0, float(value)))
        except Exception:
            self._opacity = 1.0
        self.invalidate()

    def on_mount(self) -> None:
        super().on_mount()
        bindings = getattr(self, "_bindings", None)
        if isinstance(bindings, list) and len(bindings) > 0:
            return

        if self._rotation_source is not None:
            self._bind_rotation(self._rotation_source)
        if self._scale_source is not None:
            self._bind_scale(self._scale_source)
        if self._translation_source is not None:
            self._bind_translation(self._translation_source)
        if self._opacity_source is not None:
            self._bind_opacity(self._opacity_source)

    def _resolve_origin(self, width: int, height: int) -> Tuple[float, float]:
        if isinstance(self._transform_origin, str):
            axes = normalize_alignment(self._transform_origin, default=("center", "center"))
            return alignment_to_point(axes, width, height)
        try:
            ox, oy = self._transform_origin
            return (float(ox), float(oy))
        except Exception:
            return (float(width) / 2.0, float(height) / 2.0)

    def _has_transforms(self) -> bool:
        """Check if any transforms are active."""
        return (
            self._rotation != 0.0
            or self._scale_x != 1.0
            or self._scale_y != 1.0
            or self._translate_x != 0.0
            or self._translate_y != 0.0
            or self._opacity != 1.0
        )

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        child = self._child()
        if child is None:
            return super().preferred_size(max_width=max_width, max_height=max_height)
        try:
            return child.preferred_size(max_width=max_width, max_height=max_height)
        except Exception:
            exception_once(logger, "transform_box_preferred_size_exc", "Child preferred_size raised")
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
            exception_once(logger, "transform_box_layout_exc", "Child layout/set_layout_rect raised")

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        # The transform moves the child's pixels; a container deciding whether
        # this widget can be seen at all has to know where they end up.
        rect = self.layout_rect
        width, height = (rect[2], rect[3]) if rect is not None else (0, 0)
        child = self._child()
        return transformed_outsets(
            width,
            height,
            translate=(self._translate_x, self._translate_y),
            scale=(self._scale_x, self._scale_y),
            rotation=self._rotation,
            origin=self._resolve_origin(width, height),
            outsets=child.paint_outsets() if child is not None else (0, 0, 0, 0),
        )

    def _moves_child(self) -> bool:
        return (
            self._rotation != 0.0
            or self._scale_x != 1.0
            or self._scale_y != 1.0
            or self._translate_x != 0.0
            or self._translate_y != 0.0
        )

    def _drawn_outsets(self) -> Optional[Tuple[int, int, int, int]]:
        return None if self._moves_child() else super()._drawn_outsets()

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        self.set_last_rect(x, y, width, height)
        hints = self._take_paint_hints()
        child = self._child()
        if child is None:
            return

        if child.layout_rect is None:
            if __debug__:
                warn_child_without_rect(child)
            return

        # Fast path: no transforms
        if canvas is None or not self._has_transforms():
            try:
                child.set_last_rect(x, y, width, height)
                if hints:
                    child._give_paint_hints(hints)
                child.paint(canvas, x, y, width, height)
            except Exception:
                exception_once(logger, "transform_box_paint_no_transform_exc", "Child paint raised")
            return

        # Apply transforms
        ox, oy = self._resolve_origin(width, height)
        layer_saved = False
        try:
            canvas.save()
            # Apply geometric transforms relative to origin
            if self._translate_x != 0.0 or self._translate_y != 0.0:
                canvas.translate(self._translate_x, self._translate_y)

            if self._rotation != 0.0 or self._scale_x != 1.0 or self._scale_y != 1.0:
                canvas.translate(x + ox, y + oy)
                if self._rotation != 0.0:
                    canvas.rotate(self._rotation)
                if self._scale_x != 1.0 or self._scale_y != 1.0:
                    canvas.scale(self._scale_x, self._scale_y)
                canvas.translate(-(x + ox), -(y + oy))

            if self._opacity < 1.0:
                # Saved under the transform, the layer covers the child's rect and overflow wherever they land.
                try:
                    bounds = subtree_paint_bounds(child, x, y, width, height)
                    layer_saved = save_opacity_layer(canvas, self._opacity, bounds)
                except Exception:
                    exception_once(logger, "transform_box_opacity_exc", "Failed to apply opacity layer")

            child.set_last_rect(x, y, width, height)
            if hints and not self._moves_child():
                # Opacity alone leaves the child where it was laid out.
                child._give_paint_hints(hints)
            child.paint(canvas, x, y, width, height)
        except Exception:
            exception_once(logger, "transform_box_paint_exc", "TransformBox paint raised")
        finally:
            try:
                if layer_saved:
                    canvas.restore()  # Restore opacity layer
                canvas.restore()  # Restore geometric transforms
            except Exception:
                exception_once(logger, "transform_box_restore_exc", "TransformBox canvas.restore failed")

    def hit_test(self, x: int, y: int):
        child = self._child()
        if child is not None:
            hit = child.hit_test(x, y)
            if hit is not None:
                return hit
        return super().hit_test(x, y)


@dataclass(slots=True)
class TransformModifier(ModifierElement):
    """Apply paint-only transforms (rotation, scale, translation, opacity)."""

    rotation: Optional[AngleLike] = None
    scale: Optional[ScaleLike] = None
    translation: Optional[TranslateLike] = None
    opacity: Optional[OpacityLike] = None
    transform_origin: OriginLike = "center"

    def apply(self, widget: Widget) -> Widget:
        # Merge with existing TransformBox in-place to preserve active State
        # bindings from previously applied transform modifiers.
        if isinstance(widget, TransformBox):
            widget._transform_origin = self.transform_origin
            widget._paint_outsets_changed()
            if self.rotation is not None:
                widget._bind_rotation(self.rotation)
            if self.scale is not None:
                widget._bind_scale(self.scale)
            if self.translation is not None:
                widget._bind_translation(self.translation)
            if self.opacity is not None:
                widget._bind_opacity(self.opacity)
            return widget
        return TransformBox(
            widget,
            rotation=self.rotation,
            scale=self.scale,
            translation=self.translation,
            opacity=self.opacity,
            transform_origin=self.transform_origin,
            width=widget.width_sizing,
            height=widget.height_sizing,
        )


def rotate(angle: AngleLike, origin: OriginLike = "center") -> TransformModifier:
    """Return a modifier that rotates a widget during paint.

    Args:
        angle: Rotation angle in degrees, or a State providing degrees.
        origin: Rotation origin. Accepts any of the nine-point alignment tokens
            in canonical hyphen form ("center", "top-left", "top-center",
            "top-right", "center-left", "center-right", "bottom-left",
            "bottom-center", "bottom-right"); the underscore form ("top_left")
            is accepted as an alias. Alternatively an (x, y) tuple in local
            coords. Defaults to "center".

    Note:
        Rotation is paint-only. The widget keeps the rect its layout gave it
        and takes clicks there, not where it is painted.
    """
    return TransformModifier(rotation=angle, transform_origin=origin)


def scale(factor: ScaleLike, origin: OriginLike = "center") -> TransformModifier:
    """Return a modifier that scales a widget during paint.

    Args:
        factor: Scale factor (uniform) or (sx, sy) tuple, or a State.
        origin: Scale origin. Accepts any of the nine-point alignment tokens
            in canonical hyphen form ("center", "top-left", "top-center",
            "top-right", "center-left", "center-right", "bottom-left",
            "bottom-center", "bottom-right"); the underscore form ("top_left")
            is accepted as an alias. Alternatively an (x, y) tuple in local
            coords. Defaults to "center".

    Note:
        Scale is paint-only. The widget keeps the rect its layout gave it
        and takes clicks there, not where it is painted.
    """
    return TransformModifier(scale=factor, transform_origin=origin)


def translate(offset: TranslateLike) -> TransformModifier:
    """Return a modifier that translates a widget during paint.

    Args:
        offset: Translation offset as (dx, dy) tuple, or a State.

    Note:
        Translation is paint-only. The widget keeps the rect its layout gave it
        and takes clicks there, not where it is painted.
    """
    return TransformModifier(translation=offset)


def opacity(value: OpacityLike) -> TransformModifier:
    """Return a modifier that applies opacity to a widget during paint.

    Args:
        value: Opacity value between 0.0 (transparent) and 1.0 (opaque),
            or a State providing opacity.

    Note:
        Opacity is paint-only. A widget at 0.0 still takes its space and its
        clicks.
    """
    return TransformModifier(opacity=value)
