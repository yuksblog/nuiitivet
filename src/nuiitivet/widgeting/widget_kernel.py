"""Foundational attributes shared by all widgets."""

from __future__ import annotations

from nuiitivet.widgeting.paint_replay import replay_safe
import logging
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Tuple, TypeAlias, Union

from ..common.back_reference import back_reference
from ..input.cursor import MouseCursor
from ..common.logging_once import exception_once
from ..rendering.padding import PaddingLike, parse_padding
from ..rendering.size import Size
from ..rendering.sizing import Sizing, SizingLike, parse_sizing
from ..runtime.threading import assert_ui_thread
from .widget_size_change import SizeCallback, invoke_size_callback, queue_size_change
from nuiitivet.observable.protocols import StateBase

if TYPE_CHECKING:
    from ..widgets.semantics import SemanticsNode


_logger = logging.getLogger(__name__)

Rect: TypeAlias = Tuple[int, int, int, int]
# Root-space rect *as painted*; float because a scroll offset is not pixel-aligned.
VisualRect: TypeAlias = Tuple[float, float, float, float]


def _grown_outsets(
    kept: Tuple[List[Any], Tuple[int, int, int, int]], child: Any, below: Any
) -> Optional[Tuple[List[Any], Tuple[int, int, int, int]]]:
    """``kept`` grown to the outsets of ``child`` and ``below``; ``None`` when one cannot say.

    ``below`` stands for the container's own child when ``child`` provides
    its children. Grown and never shrunk, the outsets only widen the span a
    paint visits, and the next layout narrows it again.
    """
    left, top, right, bottom = kept[1]
    for widget in (child, below):
        if widget is None:
            continue
        try:
            out_l, out_t, out_r, out_b = widget.paint_outsets()
        except Exception:
            return None
        left, top, right, bottom = max(left, out_l), max(top, out_t), max(right, out_r), max(bottom, out_b)
    return (kept[0], (left, top, right, bottom))


class WidgetKernel:
    """Provides layout primitives and shared widget state."""

    _parent_ref: Callable[[], Optional["WidgetKernel"]]
    _last_rect: Optional[Rect]
    _layout_rect: Optional[Rect]
    # ``None`` until a size callback is attached: every widget carries these, so
    # the common case must not allocate a list.
    _size_callbacks: Optional[List[SizeCallback]]
    _reported_size: Optional[Size]
    # Memoized preferred_size results, owned by ``layout.measure``; ``None``
    # until first measured. Dropped by ``mark_needs_layout()`` so any change
    # that dirties layout also re-measures.
    _measure_cache: Optional[List[Tuple[Optional[int], Optional[int], int, int]]] = None
    # The ``AppScope`` this widget resolved on its first ``.of()`` lookup after
    # mounting; owned by ``context_lookup.find_app_scope``, reset by mount/unmount.
    _app_scope: Any = None
    # Set by ``attach_semantics``; ``None`` while the widget says nothing.
    _semantics_node: Optional["SemanticsNode"] = None
    # The widget a modifier put this wrapper around; ``None`` on every other
    # widget but one that is only the box of its child, as a search bar's pane.
    # A ``cursor()`` on the wrapper finds the control it is for through it, a
    # ``defer_pointer()`` the surface it turns off, a ``semantics()`` the widget
    # it names, and ``is_shown()`` and ``takes_input()`` the widget a
    # ``visible()`` inside the wrapper hides.
    _wrapped_widget: Optional["WidgetKernel"] = None
    # Owned by ``LifecycleHostMixin``: true from an unmount to the next mount.
    _unmounted: bool = False

    def __init__(
        self,
        *,
        width: Union[SizingLike, StateBase] = None,
        height: Union[SizingLike, StateBase] = None,
        padding: Union[PaddingLike, StateBase] = None,
        **_: Any,
    ) -> None:
        super().__init__()
        self._parent_ref = back_reference(None)
        self._last_rect = None
        self._layout_rect = None
        self._size_callbacks = None
        self._reported_size = None

        # Defaults first: the setters below may follow a State instead of applying a value.
        self._width_sizing = parse_sizing(None)
        self._height_sizing = parse_sizing(None)
        self._padding = (0, 0, 0, 0)

        self._layout_align: Optional[Union[str, Tuple[str, str]]] = None
        self._cross_align: Optional[str] = None

        # Now use property setters which handle States
        self.width_sizing = width  # type: ignore
        self.height_sizing = height  # type: ignore
        self.padding = padding  # type: ignore

    @property
    def parent(self) -> Optional["WidgetKernel"]:
        return self._parent_ref()

    # The parent holds the child; the child's link back is weak, so a subtree
    # dropped by its parent is freed at once instead of waiting for the collector.
    @property
    def _parent(self) -> Optional["WidgetKernel"]:
        return self._parent_ref()

    @_parent.setter
    def _parent(self, parent: Optional["WidgetKernel"]) -> None:
        self._parent_ref = back_reference(parent)

    # Set by a parent container on a child that lies wholly inside the canvas clip,
    # for the paint that follows; a container reads it to skip culling.
    _paint_inside_clip: bool = False

    # Set by ``layout_child_if_needed`` on a child it left pending: the child has
    # its rect and nothing below it has run. Cleared by ``layout``.
    _layout_pending: bool = False

    # The size of this widget's last layout; ``None`` before the first. A pending
    # child is painted and hit at it. ``layout_utils`` writes it too: an override
    # of ``layout`` may not reach the kernel's.
    _laid_out_size: Optional[Tuple[int, int]] = None

    # What the parent container keeps to replay this widget.
    # ``_replay_dirty``: something at or below it invalidated since its last paint.
    # ``_replay_key``: the size and scale of that paint, ``None`` before the first.
    # ``_replay_skip``: not recorded until a layout mark at or below it.
    _replay_dirty: bool = True
    # ``_paint_generation``: advanced by ``_mark_replay_dirty``, so a paint can tell whether its measure still holds.
    _paint_generation: int = 0
    _replay_picture: Any = None
    _replay_origin: Optional[Tuple[float, float]] = None
    _replay_key: Optional[tuple] = None
    _replay_skip: bool = False

    # What a container that answers which children a clip reaches keeps between paints.
    # ``_children_outsets``: its child list and the largest outset of any child on each side.
    # ``_painted_span``: its child list and the ``(start, stop)`` its last paint visited.
    _children_outsets: Optional[Tuple[List[Any], Tuple[int, int, int, int]]] = None
    _painted_span: Optional[Tuple[List[Any], int, int]] = None

    def _take_inside_clip(self) -> bool:
        """Return whether this paint was told it lies inside the clip, and forget it."""
        if self._paint_inside_clip:
            self._paint_inside_clip = False
            return True
        return False

    def _take_paint_hints(self) -> int:
        """Return the hints this paint was given, and forget them.

        A wrapper that neither clips nor moves its child hands them on with
        :meth:`_give_paint_hints` on the child it is about to paint.
        """
        hints = 0
        if self._paint_inside_clip:
            self._paint_inside_clip = False
            hints = 1
        return hints

    def _give_paint_hints(self, hints: int) -> None:
        """Receive the hints a parent took for the paint that follows."""
        if hints & 1:
            self._paint_inside_clip = True

    def _pass_paint_hints(self, child: Any) -> None:
        """Hand this paint's hints to ``child``, which is about to be painted in place."""
        hints = self._take_paint_hints()
        if hints:
            child._give_paint_hints(hints)

    def _paint_outsets_changed(self) -> None:
        """Tell the containers above that ``paint_outsets()`` changed without a layout.

        A container keeps its children's largest outsets until its next
        layout. Without this call it misses a child that now reaches into the
        clip from outside its rect.
        """
        below: Any = None
        child: Any = self
        node: Any = getattr(self, "_parent", None)
        while node is not None:
            kept = node._children_outsets
            if kept is not None:
                node._children_outsets = _grown_outsets(kept, child, below)
            below, child, node = child, node, getattr(node, "_parent", None)

    def _mark_replay_dirty(self) -> None:
        """Mark this widget and every ancestor as changed since it was recorded."""
        node: Any = self
        while node is not None:
            node._replay_dirty = True
            node._paint_generation += 1
            node = getattr(node, "_parent", None)

    @property
    def needs_layout(self) -> bool:
        return bool(getattr(self, "_needs_layout", True))

    def clear_needs_layout(self) -> None:
        """Mark this widget laid out; its ancestors keep their flags."""
        self._needs_layout = False

    @property
    def layout_cache_token(self) -> Optional[int]:
        return None

    @property
    def layout_rect(self) -> Optional[Rect]:
        return self._layout_rect

    @property
    def global_layout_rect(self) -> Optional[Rect]:
        """Return this widget's layout rectangle in root (global) coordinates.

        This is derived purely from layout state by accumulating ancestor
        layout offsets. It intentionally does not depend on paint-time state
        like `last_rect`.
        """

        rect = self._layout_rect
        if rect is None:
            return None
        x, y, w, h = rect

        current = self._parent
        visited: set[int] = set()
        while current is not None:
            ident = id(current)
            if ident in visited:
                break
            visited.add(ident)

            parent_rect = getattr(current, "layout_rect", None)
            if parent_rect:
                px, py, _pw, _ph = parent_rect
                x += int(px)
                y += int(py)
            current = getattr(current, "parent", None)

        return (int(x), int(y), int(w), int(h))

    @property
    def global_visual_rect(self) -> Optional[VisualRect]:
        """Return this widget's rectangle in root coordinates *as painted*.

        :attr:`global_layout_rect` accumulates layout offsets only, so inside a
        scrolled region it is content space, off by the scroll offset. This adds
        each ancestor's ``visual_offset()`` -- the displacement a container
        applies to its painted children (a scroll viewport today) -- giving the
        coordinates pointer events arrive in. Anything that checks "is this
        point inside me" after ``hit_test`` has already resolved the target, or
        anchors an overlay to a widget, must read this one.

        Paint state (``last_rect``) is deliberately not used: it is ``None``
        until the first paint and stale for one frame after a scroll, and a
        harness lays the tree out without ever painting it.
        """

        rect = self.global_layout_rect
        if rect is None:
            return None
        x, y, w, h = rect
        dx = dy = 0.0

        current = self._parent
        visited: set[int] = set()
        while current is not None:
            ident = id(current)
            if ident in visited:
                break
            visited.add(ident)

            probe = getattr(current, "visual_offset", None)
            if callable(probe):
                try:
                    adx, ady = probe()
                    dx += float(adx)
                    dy += float(ady)
                except Exception:
                    pass
            current = getattr(current, "parent", None)

        return (float(x) + dx, float(y) + dy, float(w), float(h))

    def set_layout_rect(self, x: int, y: int, width: int, height: int) -> None:
        """Set the rect this widget's parent laid it out at, in the parent's coordinates.

        The size is queued for the size callbacks, which run after the layout.
        """
        self._layout_rect = (int(x), int(y), int(width), int(height))
        if self._size_callbacks:
            # Queue only; the callbacks run after layout. Position is not part of
            # the report, so a widget that merely moves does not fire.
            queue_size_change(self, Size(int(width), int(height)))

    @property
    def last_rect(self) -> Optional[Rect]:
        """The rect this widget was last painted at, in canvas coordinates; ``None`` before its first paint.

        A layout no paint has followed leaves it stale: a settle and a test
        harness lay the tree out without painting it. Code that asks where a
        widget is reads :attr:`global_visual_rect` instead.
        """
        return self._last_rect

    def set_last_rect(self, x: int, y: int, width: int, height: int) -> None:
        """Set the rect this widget was last painted at, in canvas coordinates."""
        self._last_rect = (int(x), int(y), int(width), int(height))

    def clear_last_rect(self) -> None:
        """Forget the rect this widget was last painted at."""
        self._last_rect = None

    def invalidate(self, immediate: bool = False) -> None:
        """Request a frame from the window.

        The kernel alone has no window and does nothing; ``Widget`` asks its window.

        Args:
            immediate: Ask the window to skip its frame-rate throttle for the next frame.
        """

    # --- Size reporting ----------------------------------------------------
    def add_size_callback(self, callback: SizeCallback) -> None:
        """Register *callback* to receive this widget's own measured size.

        The callback is dispatched between frames (never inline from
        :meth:`set_layout_rect`), and only when the size actually changed. It
        fires once with the first measurement: registering on a widget that has
        already been laid out invokes it immediately, since registration happens
        at build time and is therefore outside the layout pass.

        Args:
            callback: A callable taking a :class:`Size`, sync or async.
        """
        if self._size_callbacks is None:
            self._size_callbacks = []
        self._size_callbacks.append(callback)
        rect = self._layout_rect
        if rect is None:
            return
        size = Size(rect[2], rect[3])
        if self._reported_size is None:
            self._reported_size = size
        invoke_size_callback(callback, size, owner_name=type(self).__name__)

    @property
    def reported_size(self) -> Optional[Size]:
        """The size last delivered to the size callbacks; ``None`` before the first."""
        return self._reported_size

    def dispatch_size_change(self, size: Size) -> bool:
        """Deliver a size measured by the layout to the size callbacks.

        The frame start calls it for each size the layout queued. Nothing runs
        on a widget unmounted since its last mount, on one with no size
        callbacks, or for a size equal to :attr:`reported_size`.

        Args:
            size: The measured size.

        Returns:
            Whether the callbacks ran.
        """
        if self._unmounted:
            return False
        callbacks = self._size_callbacks
        if not callbacks:
            return False
        if size == self._reported_size:
            return False
        self._reported_size = size
        owner_name = type(self).__name__
        for callback in list(callbacks):
            invoke_size_callback(callback, size, owner_name=owner_name)
        return True

    def _follow_or_apply(self, key: str, value: object, apply: Callable[[Any], None]) -> None:
        """Hand ``value`` to the widget's ``_follow``; without one, apply a plain value and drop a State."""
        follow = getattr(self, "_follow", None)
        if follow is not None:
            follow(key, value, apply)
        elif not isinstance(value, StateBase):
            apply(value)

    # --- Sizing helpers -------------------------------------------------
    @property
    def width_sizing(self) -> Sizing:
        return self._width_sizing

    @width_sizing.setter
    def width_sizing(self, value: Union[SizingLike, StateBase]) -> None:
        self._follow_or_apply("width_sizing", value, self._apply_width_sizing)

    def _apply_width_sizing(self, value: SizingLike) -> None:
        self._width_sizing = parse_sizing(value)
        self._notify_layout_param_changed()

    @property
    def height_sizing(self) -> Sizing:
        return self._height_sizing

    @height_sizing.setter
    def height_sizing(self, value: Union[SizingLike, StateBase]) -> None:
        self._follow_or_apply("height_sizing", value, self._apply_height_sizing)

    def _apply_height_sizing(self, value: SizingLike) -> None:
        self._height_sizing = parse_sizing(value)
        self._notify_layout_param_changed()

    # --- Padding helpers ---------------------------------------------------
    @property
    def padding(self) -> Tuple[int, int, int, int]:
        return self._padding

    @padding.setter
    def padding(self, pad: Union[PaddingLike, StateBase]) -> None:
        self._follow_or_apply("padding", pad, self._apply_padding)

    def _apply_padding(self, pad: PaddingLike) -> None:
        try:
            self._padding = parse_padding(pad)
        except Exception:
            self._padding = (0, 0, 0, 0)
        self._notify_layout_param_changed()

    @property
    def layout_align(self) -> Optional[Union[str, Tuple[str, str]]]:
        return self._layout_align

    @layout_align.setter
    def layout_align(self, value: Optional[Union[str, Tuple[str, str]]]) -> None:
        self._layout_align = value
        self._notify_layout_param_changed()

    @property
    def cross_align(self) -> Optional[str]:
        return self._cross_align

    @cross_align.setter
    def cross_align(self, value: Optional[str]) -> None:
        self._cross_align = str(value) if value is not None else None
        self._notify_layout_param_changed()

    def content_rect(self, x: int, y: int, width: int, height: int) -> Tuple[int, int, int, int]:
        """Return the inner rectangle after subtracting padding."""

        l, t, r, b = self._padding
        cx = x + int(l)
        cy = y + int(t)
        cw = max(0, int(width) - int(l) - int(r))
        ch = max(0, int(height) - int(t) - int(b))
        return (cx, cy, cw, ch)

    def mark_needs_layout(self) -> None:
        """Mark this widget and every ancestor as needing layout.

        The measurements of this widget and of every ancestor are dropped,
        and those of no other widget.
        """
        self._needs_layout = True
        self._replay_dirty = True
        self._replay_skip = False
        self._measure_cache = None
        if self._parent:
            marker = getattr(self._parent, "mark_needs_layout", None)
            if callable(marker):
                marker()

    # --- Rendering helpers -------------------------------------------------
    def layout(self, width: int, height: int) -> None:
        """Compute layout geometry for this widget and its children.

        Default implementation accepts the assigned size.

        Child layout must be performed by container widgets (e.g. Row/Column/Box).
        Automatically laying out children here causes duplicate/exponential layout
        passes when containers also lay out children.
        """
        if __debug__:
            assert_ui_thread()
        self.clear_needs_layout()
        self._layout_pending = False
        self._laid_out_size = (int(width), int(height))
        # Preserve the widget's position in its parent.
        # `layout_rect` is defined in parent coordinate space.
        current = self._layout_rect
        x = int(current[0]) if current is not None else 0
        y = int(current[1]) if current is not None else 0
        self.set_layout_rect(x, y, width, height)

    # --- Hit testing -------------------------------------------------------
    #
    # Hit participation factors into two internal axes:
    #   S -- self surface: does this widget's own rect become the hit target?
    #   C -- children:     does hit-testing descend into this subtree?
    #
    # The default resolves S as ``auto``: a widget catches on its own surface
    # only when it paints a visible surface or is interactive; a bare,
    # non-painting layout/alignment container defers to its children. The
    # S tri-state (none/painted/all) is intentionally internal -- there is no
    # public string enum or raw S API here.

    def hit_test(self, x: int, y: int):
        """Return the widget located at the coordinate if any.

        Resolves the internal S x C hit-participation model: descends into
        children first, then falls back to this widget's own surface via the
        ``auto`` policy (see :meth:`_hit_self_opaque`).
        """

        return self._resolve_hit(x, y, child_hit=self._hit_test_children(x, y))

    def _hit_test_children(self, x: int, y: int):
        """Descend into children (C axis) and return the first hit, or ``None``.

        Children are visited top-most first (reverse order) for correct
        Z-order hit testing.
        """

        # A pending widget shows its last layout; one never laid out shows nothing.
        if self._layout_pending and self._laid_out_size is None:
            return None
        children: Tuple = getattr(self, "children", tuple())
        for child in reversed(children):
            hit = self._hit_test_child(child, x, y)
            if hit:
                return hit

        return None

    @staticmethod
    def _hit_test_child(child: "WidgetKernel", x: int, y: int) -> Optional["WidgetKernel"]:
        """Hit-test ``child`` at a point of this widget's space; ``None`` outside its layout rect."""
        rect = getattr(child, "layout_rect", None)

        # A provider such as ForEach lifts its children into this space: the
        # zero-area rect it gets while empty encloses none of them. With no rect
        # to translate by, the point passes down as-is.
        if not rect or ((rect[2] <= 0 or rect[3] <= 0) and hasattr(child, "provide_layout_children")):
            return child.hit_test(x, y)
        rx, ry, rw, rh = rect
        if rx <= x < rx + rw and ry <= y < ry + rh:
            return child.hit_test(x - rx, y - ry)
        return None

    def _resolve_hit(
        self,
        x: int,
        y: int,
        *,
        child_hit: Optional["WidgetKernel"],
        self_opaque: Optional[bool] = None,
    ) -> Optional["WidgetKernel"]:
        """Combine a child-descent result (C) with the self-surface policy (S).

        Args:
            child_hit: The target found by descending into children, or ``None``.
            self_opaque: Whether this widget's own surface catches the hit
                (resolved S). ``None`` resolves it via the ``auto`` default
                (:meth:`_hit_self_opaque`); pass ``False`` for pure pass-through
                wrappers that must never become the hit target.
        """

        if child_hit is not None:
            return child_hit

        opaque = self._hit_self_opaque() if self_opaque is None else self_opaque

        if opaque and self._in_local_bounds(x, y):
            return self
        return None

    def _hit_self_opaque(self) -> bool:
        """Resolve the ``auto`` policy for this widget's own surface (S axis).

        Returns ``True`` when this widget should catch a hit on its own rect.
        A widget catches when it is interactive (see :meth:`_hit_is_interactive`);
        widgets that also paint a visible surface (e.g. :class:`Box`) widen this.
        The bare widget paints only its children, so it defers by default.
        """

        return self._hit_is_interactive()

    @property
    def mouse_cursor(self) -> Optional["MouseCursor"]:
        """The cursor shown while the pointer rests on this widget.

        ``None`` leaves the choice to the nearest ancestor that answers; the
        window shows the arrow when no ancestor does. A widget that hosts
        interaction answers from its role, a button the pointing hand, a text
        field the I-beam, unless the ``cursor()`` modifier set one.
        """
        return None

    @property
    def semantics_node(self) -> Optional["SemanticsNode"]:
        """The node this widget answers assistive technology with, or ``None``.

        A widget with none has no entry of its own in the semantics tree; its
        children still do.
        """
        return self._semantics_node

    def _hit_is_interactive(self) -> bool:
        """Whether this widget participates in pointer input (drives ``auto``).

        Overridden by :class:`InputHubMixin` to detect pointer/scroll handling.
        The bare kernel has no input surface, so it reports ``False``.
        """

        return False

    def _in_local_bounds(self, x: int, y: int) -> bool:
        """Whether the local point ``(x, y)`` lies within this widget's rect.

        ``x``/``y`` are in this widget's local coordinate space, so the rect is
        evaluated at the origin using the widget's own size.
        """

        my_rect = getattr(self, "layout_rect", None)
        if not my_rect:
            return False
        _, _, w, h = my_rect
        return 0 <= x < w and 0 <= y < h

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int):
        """Render this widget; default implementation paints children."""
        if __debug__:
            assert_ui_thread()

        hints = self._take_paint_hints()
        for child in getattr(self, "children", tuple()):
            if hints:
                child._give_paint_hints(hints)
            child.paint(canvas, x, y, width, height)

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        """Return preferred (width, height) under optional max constraints.

        If a constraint is provided, implementations should treat it as an upper
        bound on the allocated size they will receive from the parent.
        """

        _ = (max_width, max_height)
        return (0, 0)

    # --- Layout cache helpers ---------------------------------------------
    def _notify_layout_param_changed(self) -> None:
        handler = getattr(self, "_invalidate_layout_cache", None)
        if callable(handler):
            try:
                handler()
            except Exception:
                exception_once(
                    _logger,
                    "widget_kernel_invalidate_layout_cache_exc",
                    "_invalidate_layout_cache raised",
                )


class DerivedMetadataMixin(WidgetKernel):
    """A widget that lays out as the one it stands for, wherever it declares nothing itself.

    A value set on this widget wins. One left out is read from the source each
    time it is asked for, so a later change of the source is the answer from
    then on. ``None`` leaves a value out again; ``"auto"`` declares it. A fixed
    size grows by the padding of this widget, which lies around the source.
    """

    # Class-level defaults so the getters are safe before ``__init__`` has run the setters.
    _width_declared: bool = False
    _height_declared: bool = False

    def _derives_sizing(self, axis: str) -> bool:
        """Whether the size on ``axis``, ``"width"`` or ``"height"``, is read from the source."""
        declared = self._width_declared if axis == "width" else self._height_declared
        return not declared and self._derived_metadata_source() is not None

    def _derived_metadata_source(self) -> Optional[WidgetKernel]:
        """The widget the undeclared values are read from: the first child."""
        children = self._children_store.view()  # type: ignore[attr-defined]
        return children[0] if children else None

    @property
    def width_sizing(self) -> Sizing:
        if not self._width_declared:
            source = self._derived_metadata_source()
            if source is not None:
                sizing = source.width_sizing
                pad = self._padding
                if pad != (0, 0, 0, 0) and sizing.kind == "fixed":
                    return Sizing.fixed(sizing.value + pad[0] + pad[2])
                return sizing
        return self._width_sizing

    @width_sizing.setter
    def width_sizing(self, value: Union[SizingLike, StateBase]) -> None:
        WidgetKernel.width_sizing.fset(self, value)  # type: ignore[attr-defined]

    def _apply_width_sizing(self, value: SizingLike) -> None:
        super()._apply_width_sizing(value)
        # ``None`` is the "undeclared" marker; an explicit "auto" is a
        # declaration and pins the intrinsic size (the opt-out from derivation).
        # A value that raised above declares nothing.
        self._width_declared = value is not None

    @property
    def height_sizing(self) -> Sizing:
        if not self._height_declared:
            source = self._derived_metadata_source()
            if source is not None:
                sizing = source.height_sizing
                pad = self._padding
                if pad != (0, 0, 0, 0) and sizing.kind == "fixed":
                    return Sizing.fixed(sizing.value + pad[1] + pad[3])
                return sizing
        return self._height_sizing

    @height_sizing.setter
    def height_sizing(self, value: Union[SizingLike, StateBase]) -> None:
        WidgetKernel.height_sizing.fset(self, value)  # type: ignore[attr-defined]

    def _apply_height_sizing(self, value: SizingLike) -> None:
        super()._apply_height_sizing(value)
        self._height_declared = value is not None

    @property
    def layout_align(self) -> Optional[Union[str, Tuple[str, str]]]:
        own = self._layout_align
        if own is None:
            source = self._derived_metadata_source()
            if source is not None:
                return source.layout_align
        return own

    @layout_align.setter
    def layout_align(self, value: Optional[Union[str, Tuple[str, str]]]) -> None:
        WidgetKernel.layout_align.fset(self, value)  # type: ignore[attr-defined]

    @property
    def cross_align(self) -> Optional[str]:
        own = self._cross_align
        if own is None:
            source = self._derived_metadata_source()
            if source is not None:
                return source.cross_align
        return own

    @cross_align.setter
    def cross_align(self, value: Optional[str]) -> None:
        WidgetKernel.cross_align.fset(self, value)  # type: ignore[attr-defined]


class UnpaddedWrapperMixin(DerivedMetadataMixin):
    """A wrapper that gives its child its whole rect: a padding written on it is dropped."""

    def _apply_padding(self, pad: PaddingLike) -> None:
        """Keep no padding: the size read from the child would grow by it, and the child stretch."""
