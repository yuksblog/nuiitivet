"""Composable Widget built from modular responsibilities."""

from __future__ import annotations

import logging
from typing import Iterable, Mapping, Optional, Tuple, Type, TypeVar, Union

from ..rendering.padding import PaddingLike
from ..rendering.sizing import Sizing, SizingLike
from nuiitivet.common.logging_once import exception_once
from nuiitivet.input.events import FocusEvent
from nuiitivet.input.pointer import PointerEvent
from nuiitivet.observable.protocols import ReadOnlyStateProtocol, StateBase
from .modifier import Modifier, ModifierElement
from .widget_binding import BindingHostMixin
from .widget_builder import BuilderHostMixin
from .widget_children import ChildContainerMixin
from .widget_input import InputHubMixin
from .widget_kernel import WidgetKernel
from .widget_lifecycle import LifecycleHostMixin

T = TypeVar("T")


logger = logging.getLogger(__name__)


class Widget(
    BindingHostMixin,
    LifecycleHostMixin,
    InputHubMixin,
    ChildContainerMixin,
    WidgetKernel,
):
    """Leaf-friendly widget base composed from mixins.

    This class intentionally does not participate in build/recomposition.
    Widgets that need `build()`/`rebuild()`/`scope()` must inherit
    `ComposableWidget`.
    """

    _layout_dependencies: Tuple[str, ...] = ()
    _paint_dependencies: Tuple[str, ...] = ()

    def __init__(
        self,
        *,
        width: Union[SizingLike, ReadOnlyStateProtocol] = None,
        height: Union[SizingLike, ReadOnlyStateProtocol] = None,
        padding: Union[PaddingLike, ReadOnlyStateProtocol] = None,
        max_children: Optional[int] = None,
        overflow_policy: str = "none",
        key: Optional[str] = None,
    ) -> None:
        self._layout_cache_token = 0
        self._needs_layout = True
        # A stable, layout-independent identity (a "testID"). It serves two
        # purposes: the dev action bridge targets widgets by ``key`` instead of
        # brittle pixel coordinates, and hot reload uses it as a stable
        # anchor so state survives a structural edit.
        self.key: Optional[str] = str(key) if key is not None else None
        super().__init__(
            width=width,
            height=height,
            padding=padding,
            max_children=max_children,
            overflow_policy=overflow_policy,
        )

    @classmethod
    def editable_parameters(cls) -> Mapping[str, type]:
        """The constructor keywords layout edit mode edits from its bar, and the type each value is picked from.

        The mode builds a box per keyword named here from the type: a class
        with presets offers its classmethods that take only optional
        ``Literal`` arguments (``ButtonStyle.filled("m")``), or its uppercase
        attributes (``TypeScale.TITLE_LARGE``). The sizes and spacing a drag
        edits are read from the constructor's signature and are not listed. A
        widget with nothing for the bar returns an empty mapping.
        """
        return {}

    @property
    def layout_cache_token(self) -> int:
        return int(self._layout_cache_token)

    def mark_needs_layout(self) -> None:
        """Mark this widget and every ancestor as needing layout; a widget that was clean requests a frame.

        The measurements of this widget and of every ancestor are dropped,
        and those of no other widget.
        """
        already_dirty = self._needs_layout
        self._needs_layout = True
        self._replay_dirty = True
        self._replay_skip = False
        self._measure_cache = None
        parent = getattr(self, "_parent", None)
        if isinstance(parent, Widget):
            # Always up to the root: an ancestor can stay dirty under a clean
            # root, such as one a layout skipped, and stopping there would leave the root clean.
            try:
                parent.mark_needs_layout()
            except Exception:
                exception_once(
                    logger,
                    f"widget_mark_needs_layout_parent_exc:{type(parent).__name__}",
                    "Widget.mark_needs_layout() failed for parent=%s",
                    type(parent).__name__,
                )
        if not already_dirty:
            self.invalidate()

    def invalidate(self, immediate: bool = False) -> None:
        """Mark this widget and its ancestors changed, and request a frame from the window.

        Args:
            immediate: Ask the window to skip its frame-rate throttle for the next frame.
        """
        self._mark_replay_dirty()
        app = getattr(self, "_app", None)
        if app is None:
            return
        try:
            app.invalidate(immediate=immediate)
        except TypeError:
            try:
                app.invalidate()
            except Exception:
                exception_once(
                    logger,
                    f"widget_invalidate_fallback_exc:{type(app).__name__}",
                    "App.invalidate() fallback call raised for app=%s",
                    type(app).__name__,
                )
        except Exception:
            exception_once(
                logger,
                f"widget_invalidate_exc:{type(app).__name__}",
                "App.invalidate(immediate=%s) raised for app=%s",
                immediate,
                type(app).__name__,
            )

    # --- Context lookup ----------------------------------------------------
    def find_ancestor(self, widget_type: Type[T]) -> Optional[T]:
        """Find the nearest ancestor of the specified type.

        Traverses up the widget tree looking for an ancestor that matches the given type.
        This is used to implement context lookup patterns like Navigator.of(context).

        Args:
            widget_type: The type of widget to find.

        Returns:
            The nearest ancestor of the specified type, or None if not found.

        Example:
            navigator = self.find_ancestor(Navigator)
            if navigator:
                navigator.push(...)
        """
        current = self._parent
        while current is not None:
            if isinstance(current, widget_type):
                return current  # type: ignore
            current = getattr(current, "_parent", None)
        return None

    # --- Modifiers ---------------------------------------------------------
    def modifier(self, modifier: Union[Modifier, ModifierElement]) -> Widget:
        """Apply a modifier to this widget, returning the wrapped result.

        Args:
            modifier: The modifier (or modifier element) to apply.

        Returns:
            The wrapped widget (e.g. ModifierBox) or the widget itself if modified in-place.
        """
        return modifier.apply(self)

    # --- Dependency invalidation ------------------------------------------
    def _invalidate_layout_cache(self) -> None:
        """Clear layout-related cached state (override in subclasses)."""

        self._layout_cache_token += 1
        self.mark_needs_layout()
        layout = getattr(self, "_layout", None)
        invalidate = getattr(layout, "invalidate_cache", None)
        if callable(invalidate):
            try:
                invalidate()
            except Exception:
                exception_once(
                    logger,
                    f"widget_invalidate_layout_cache_exc:{type(layout).__name__}",
                    "layout.invalidate_cache() failed for layout=%s",
                    type(layout).__name__,
                )

    def _invalidate_paint_cache(self) -> None:
        """Clear paint-related cached state (override in subclasses)."""

    def _handle_dependency_invalidation(self, dependency: Optional[str]) -> bool:
        layout_deps = getattr(type(self), "_layout_dependencies", ())
        paint_deps = getattr(type(self), "_paint_dependencies", ())
        if dependency is None:
            self._invalidate_layout_cache()
            self._invalidate_paint_cache()
            return True
        if isinstance(dependency, str):
            if dependency.startswith("scope:"):
                handler = getattr(self, "_handle_scope_invalidation", None)
                if callable(handler):
                    try:
                        handled = handler(dependency)
                    except Exception:
                        exception_once(
                            logger,
                            f"widget_handle_scope_invalidation_exc:{type(self).__name__}",
                            "_handle_scope_invalidation(dep=%s) raised for widget=%s",
                            dependency,
                            type(self).__name__,
                        )
                        handled = False
                    if handled:
                        return True
                return False
            scope_router = getattr(self, "_handle_scope_dependency", None)
            if callable(scope_router):
                try:
                    if scope_router(dependency):
                        return True
                except Exception:
                    exception_once(
                        logger,
                        f"widget_handle_scope_dependency_exc:{type(self).__name__}",
                        "_handle_scope_dependency(dep=%s) raised for widget=%s",
                        dependency,
                        type(self).__name__,
                    )
        handled = False
        if dependency in layout_deps:
            self._invalidate_layout_cache()
            handled = True
        if dependency in paint_deps:
            self._invalidate_paint_cache()
            handled = True
        if not handled:
            self._invalidate_layout_cache()
            self._invalidate_paint_cache()
        return True

    def invalidate_paint_cache(self) -> None:
        self._invalidate_paint_cache()
        self.invalidate()

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        """How far this widget draws beyond its layout rect, as ``(left, top, right, bottom)``.

        A container's clip test reads it. A change without a layout calls
        :meth:`_paint_outsets_changed`.
        """
        return (0, 0, 0, 0)

    def _drawn_outsets(self) -> Optional[Tuple[int, int, int, int]]:
        """How far this widget's own pixels reach past its layout rect; ``None`` when it cannot say.

        ``None`` also when it paints itself or a child away from the layout
        rect without clipping it to its own.
        """
        return self.paint_outsets()


class ComposableWidget(BuilderHostMixin, Widget):
    """Widget base that participates in build/recomposition.

    Composition widgets can override `build()` and use `scope()` /
    `render_scope()` for fine-grained recomposition.

    Layout metadata is transparent: a
    value declared on this widget wins, and an undeclared one is derived from
    the widget its `build()` returned — so extracting a subtree into a
    composable does not change how the tree lays out.
    """

    # Class-level defaults so the derivation getters are safe before
    # ``__init__`` has run the sizing setters.
    _width_declared: bool = False
    _height_declared: bool = False

    def _derived_metadata_source(self) -> Optional[Widget]:
        """The built child that undeclared layout metadata derives from."""
        built = getattr(self, "_built", None)
        if built is None or built is self:
            return None
        return built

    @property
    def width_sizing(self) -> Sizing:
        if not self._width_declared:
            built = self._derived_metadata_source()
            if built is not None:
                return built.width_sizing
        return self._width_sizing

    @width_sizing.setter
    def width_sizing(self, value: Union[SizingLike, StateBase]) -> None:
        WidgetKernel.width_sizing.fset(self, value)  # type: ignore[attr-defined]

    def _apply_width_sizing(self, value: SizingLike) -> None:
        # ``None`` is the "undeclared" marker; an explicit "auto" is a
        # declaration and pins the intrinsic size (the opt-out from derivation).
        self._width_declared = value is not None
        super()._apply_width_sizing(value)

    @property
    def height_sizing(self) -> Sizing:
        if not self._height_declared:
            built = self._derived_metadata_source()
            if built is not None:
                return built.height_sizing
        return self._height_sizing

    @height_sizing.setter
    def height_sizing(self, value: Union[SizingLike, StateBase]) -> None:
        WidgetKernel.height_sizing.fset(self, value)  # type: ignore[attr-defined]

    def _apply_height_sizing(self, value: SizingLike) -> None:
        self._height_declared = value is not None
        super()._apply_height_sizing(value)

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        """Return the built child's measure, with a fixed width or height declared here winning.

        The built child is measured within a declared fixed size.
        """
        fixed_w = self._width_sizing if self._width_declared and self._width_sizing.kind == "fixed" else None
        fixed_h = self._height_sizing if self._height_declared and self._height_sizing.kind == "fixed" else None
        if fixed_w is not None:
            max_width = int(fixed_w.value)
        if fixed_h is not None:
            max_height = int(fixed_h.value)
        width, height = super().preferred_size(max_width=max_width, max_height=max_height)
        if fixed_w is not None:
            width = int(fixed_w.value)
        if fixed_h is not None:
            height = int(fixed_h.value)
        return (width, height)

    @property
    def layout_align(self) -> Optional[Union[str, Tuple[str, str]]]:
        own = self._layout_align
        if own is None:
            built = self._derived_metadata_source()
            if built is not None:
                return getattr(built, "layout_align", None)
        return own

    @layout_align.setter
    def layout_align(self, value: Optional[Union[str, Tuple[str, str]]]) -> None:
        WidgetKernel.layout_align.fset(self, value)  # type: ignore[attr-defined]

    @property
    def cross_align(self) -> Optional[str]:
        own = self._cross_align
        if own is None:
            built = self._derived_metadata_source()
            if built is not None:
                return getattr(built, "cross_align", None)
        return own

    @cross_align.setter
    def cross_align(self, value: Optional[str]) -> None:
        WidgetKernel.cross_align.fset(self, value)  # type: ignore[attr-defined]


def _normalize_dependencies(names: Iterable[Optional[str]]) -> Tuple[str, ...]:
    normalized = []
    for name in names:
        if name is None:
            continue
        value = str(name).strip()
        if value:
            normalized.append(value)
    return tuple(normalized)


def _extend_dependency_metadata(
    cls: type[Widget],
    attr: str,
    names: Iterable[str],
) -> type[Widget]:
    normalized = _normalize_dependencies(names)
    existing: Tuple[str, ...] = getattr(cls, attr, tuple())
    merged = tuple(sorted(set(existing).union(normalized)))
    setattr(cls, attr, merged)
    return cls


def layout_depends_on(*names: str):
    def decorator(cls: type[Widget]) -> type[Widget]:
        if not issubclass(cls, Widget):  # pragma: no cover - defensive guard
            raise TypeError("layout_depends_on can only decorate Widget subclasses")
        return _extend_dependency_metadata(cls, "_layout_dependencies", names)

    return decorator


def paint_depends_on(*names: str):
    def decorator(cls: type[Widget]) -> type[Widget]:
        if not issubclass(cls, Widget):  # pragma: no cover - defensive guard
            raise TypeError("paint_depends_on can only decorate Widget subclasses")
        return _extend_dependency_metadata(cls, "_paint_dependencies", names)

    return decorator


__all__ = [
    "Widget",
    "ComposableWidget",
    "FocusEvent",
    "PointerEvent",
    "layout_depends_on",
    "paint_depends_on",
]
