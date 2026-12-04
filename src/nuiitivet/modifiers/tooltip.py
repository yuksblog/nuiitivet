"""tooltip() modifier for transient anchored tooltips."""

from __future__ import annotations

import weakref
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Optional, Tuple

from nuiitivet.input.pointer import PointerEvent, PointerType
from nuiitivet.layout.alignment import AlignmentLike
from nuiitivet.modifiers.popup import PopupBox
from nuiitivet.observable import runtime
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.interaction import (
    FocusNode,
    InteractionHostMixin,
    ensure_interaction_region,
    FocusChangeCallback,
    FocusSource,
)

if TYPE_CHECKING:
    from nuiitivet.transition.spec import TransitionSpec

_Rect = Tuple[float, float, float, float]

# How often the pointer is re-read while it is off the anchor but on the tooltip.
_POINTER_CHECK_INTERVAL = 1.0 / 60.0

# The tooltip each window opened last. Opening another hides it, so one shows at a time.
_shown: "weakref.WeakKeyDictionary[Any, weakref.ReferenceType[TooltipBox]]" = weakref.WeakKeyDictionary()


def _contains(rect: _Rect, x: float, y: float) -> bool:
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


def _axis_gap(a0: float, a1: float, b0: float, b1: float) -> Optional[Tuple[float, float]]:
    if a1 <= b0:
        return (a1, b0)
    if b1 <= a0:
        return (b1, a0)
    return None


def _gap_between(a: _Rect, b: _Rect) -> Optional[_Rect]:
    """Return the band a pointer crosses going from ``a`` to ``b``, or ``None`` when they overlap.

    The band lies between the facing edges and spans both rects, so a pointer
    heading for ``b`` at a slant stays inside it.
    """
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x_gap = _axis_gap(ax, ax + aw, bx, bx + bw)
    y_gap = _axis_gap(ay, ay + ah, by, by + bh)
    if x_gap is None and y_gap is None:
        return None
    left, right = min(ax, bx), max(ax + aw, bx + bw)
    top, bottom = min(ay, by), max(ay + ah, by + bh)
    if x_gap is None and y_gap is not None:
        top, bottom = y_gap
    elif y_gap is None and x_gap is not None:
        left, right = x_gap
    return (left, top, right - left, bottom - top)


class TooltipBox(PopupBox):
    """PopupBox variant that opens and hides a tooltip from pointer, touch and focus events."""

    def __init__(
        self,
        child: Widget,
        content: Widget,
        *,
        delay: float = 0.5,
        touch_dismiss_delay: float = 1.5,
        target_anchor: AlignmentLike = "top-center",
        content_anchor: AlignmentLike = "bottom-center",
        offset: Tuple[float, float] = (0.0, -4.0),
        transition: Optional["TransitionSpec"] = None,
        width: SizingLike = None,
        height: SizingLike = None,
    ) -> None:
        """Initialize tooltip wrapper around anchor widget.

        Args:
            child: Anchor widget that owns tooltip interactions.
            content: Tooltip content widget.
            delay: Seconds before opening.
            touch_dismiss_delay: Seconds the tooltip stays after a touch release.
            target_anchor: Reference point on the anchor widget.
            content_anchor: Reference point on the tooltip content.
            offset: Additional ``(dx, dy)`` offset in pixels.
            transition: Optional overlay transition.
            width: Width sizing for this wrapper.
            height: Height sizing for this wrapper.
        """
        super().__init__(
            child,
            content,
            is_open=None,
            # A tooltip never blocks the UI behind it and is dismissed by the
            # pointer leaving the anchor, not by an outside tap.
            passthrough=True,
            target_anchor=target_anchor,
            content_anchor=content_anchor,
            offset=offset,
            transition=transition,
            width=width,
            height=height,
        )
        self.delay = max(0.0, float(delay))
        self.touch_dismiss_delay = max(0.0, float(touch_dismiss_delay))
        self._open_callback: Optional[Callable[[float], None]] = None
        self._close_callback: Optional[Callable[[float], None]] = None
        self._pointer_check_callback: Optional[Callable[[float], None]] = None
        self._is_hovered = False
        # Keyboard focus only: focus from a pointer press does not hold a tooltip.
        self._is_focused = False
        self._active_touch_pointer_id: Optional[int] = None
        self._focus_node: Optional[FocusNode] = None
        self._prev_focus_callback: Optional[FocusChangeCallback] = None
        self._focus_callback_wrapper: Optional[FocusChangeCallback] = None
        self._user_dismissed: bool = False
        self._dismiss_reset_callback: Optional[Callable[[float], None]] = None
        self._install_interactions()

    def on_unmount(self) -> None:
        self._hide()
        self._cancel_dismiss_reset()
        # A remount starts closed: no event will clear what the old mount saw.
        self._is_hovered = False
        self._is_focused = False
        self._active_touch_pointer_id = None
        self._user_dismissed = False
        self._restore_focus_callback()
        self._uninstall_interactions()
        super().on_unmount()

    def _install_interactions(self) -> None:
        if not isinstance(self._child, InteractionHostMixin):
            # TooltipModifier.apply() guarantees an InteractionHostMixin anchor.
            # This guard prevents wiring callbacks to a detached wrapper.
            return
        region = self._child
        region.add_hover_listener(self._on_hover_change)
        region.add_press_listener(self._on_press)
        region.add_release_listener(self._on_release)

        focus_node = region.get_node(FocusNode)
        if focus_node is None:
            region.add_node(FocusNode(on_focus_change=self._on_focus_change))
            return

        if not isinstance(focus_node, FocusNode):
            return
        if self._focus_node is focus_node and self._focus_callback_wrapper is not None:
            if focus_node._on_focus_change is self._focus_callback_wrapper:
                return
        prev_callback = focus_node._on_focus_change

        def _chained(on: bool, source: FocusSource) -> None:
            if prev_callback is not None:
                prev_callback(on, source)
            self._on_focus_change(on, source)

        self._focus_node = focus_node
        self._prev_focus_callback = prev_callback
        self._focus_callback_wrapper = _chained
        focus_node._on_focus_change = _chained

    def _uninstall_interactions(self) -> None:
        if not isinstance(self._child, InteractionHostMixin):
            return
        region = self._child
        region.remove_hover_listener(self._on_hover_change)
        region.remove_press_listener(self._on_press)
        region.remove_release_listener(self._on_release)

    def _restore_focus_callback(self) -> None:
        focus_node = self._focus_node
        wrapper = self._focus_callback_wrapper
        if focus_node is not None and wrapper is not None:
            if focus_node._on_focus_change is wrapper:
                focus_node._on_focus_change = self._prev_focus_callback
        self._focus_node = None
        self._prev_focus_callback = None
        self._focus_callback_wrapper = None

    def _on_closed_externally(self) -> None:
        if self._is_hovered:
            self._user_dismissed = True

    def _on_hover_change(self, hovered: bool) -> None:
        self._is_hovered = bool(hovered)
        if self._is_hovered:
            if not self._user_dismissed:
                self._schedule_open(self.delay)
            return
        # Deferred: crossing between the anchor's children sends a leave and an enter in one dispatch.
        self._schedule_pointer_check(0.0)
        if self._user_dismissed:
            self._schedule_dismiss_reset()

    def _on_focus_change(self, focused: bool, source: FocusSource) -> None:
        self._is_focused = bool(focused) and source != FocusSource.POINTER
        if self._is_focused:
            self._schedule_open(self.delay)
            return
        if not focused:
            self._schedule_pointer_check(0.0)

    def _on_press(self, event: PointerEvent) -> None:
        self._hide()
        if event.pointer_type == PointerType.TOUCH:
            self._active_touch_pointer_id = event.id
            self._schedule_open(self.delay)
            return
        if self._is_hovered:
            self._user_dismissed = True

    def _on_release(self, event: PointerEvent) -> None:
        if self._active_touch_pointer_id != event.id:
            return
        self._active_touch_pointer_id = None
        self._schedule_close(self.touch_dismiss_delay)

    def _schedule_open(self, delay: float) -> None:
        self._cancel_close()
        if self._is_open.value or self._open_callback is not None:
            return
        if delay <= 0.0:
            self._set_open(True)
            return

        def _open(_dt: float) -> None:
            self._open_callback = None
            self._set_open(True)

        self._open_callback = _open
        runtime.clock.schedule_once(_open, delay)

    def _schedule_close(self, delay: float) -> None:
        if self._is_open.value and (self._is_hovered or self._is_focused):
            return
        self._cancel_open()
        self._cancel_close()
        if delay <= 0.0:
            self._set_open(False)
            return

        def _close(_dt: float) -> None:
            self._close_callback = None
            self._set_open(False)

        self._close_callback = _close
        runtime.clock.schedule_once(_close, delay)

    def _schedule_pointer_check(self, delay: float) -> None:
        self._cancel_pointer_check()

        def _check(_dt: float) -> None:
            self._pointer_check_callback = None
            self._check_pointer()

        self._pointer_check_callback = _check
        runtime.clock.schedule_once(_check, delay)

    def _check_pointer(self) -> None:
        """Hide the tooltip unless the pointer, keyboard focus or a touch still holds it.

        A pointer on the tooltip, or in the gap it crosses to get there, holds
        it too, so a ``RichTooltip``'s buttons can be reached.
        """
        if self._is_hovered or self._is_focused or self._active_touch_pointer_id is not None:
            return
        if self._is_open.value and self._pointer_on_tooltip():
            self._schedule_pointer_check(_POINTER_CHECK_INTERVAL)
            return
        self._hide()

    def _pointer_on_tooltip(self) -> bool:
        pos = getattr(self._app, "_last_pointer_pos", None)
        content_rect = self._content.global_visual_rect
        anchor_rect = self._rect_provider()
        if pos is None or content_rect is None or anchor_rect is None:
            return False
        x, y = pos
        if _contains(content_rect, x, y):
            return True
        gap = _gap_between(anchor_rect, content_rect)
        return gap is not None and _contains(gap, x, y)

    def _hide(self) -> None:
        self._cancel_open()
        self._cancel_close()
        self._cancel_pointer_check()
        self._set_open(False)

    def _cancel_open(self) -> None:
        callback = self._open_callback
        if callback is None:
            return
        self._open_callback = None
        runtime.clock.unschedule(callback)

    def _cancel_close(self) -> None:
        callback = self._close_callback
        if callback is None:
            return
        self._close_callback = None
        runtime.clock.unschedule(callback)

    def _cancel_pointer_check(self) -> None:
        callback = self._pointer_check_callback
        if callback is None:
            return
        self._pointer_check_callback = None
        runtime.clock.unschedule(callback)

    def _schedule_dismiss_reset(self) -> None:
        if self._dismiss_reset_callback is not None:
            return

        def _reset(_dt: float) -> None:
            self._dismiss_reset_callback = None
            if not self._is_hovered:
                self._user_dismissed = False

        self._dismiss_reset_callback = _reset
        runtime.clock.schedule_once(_reset, 0.0)

    def _cancel_dismiss_reset(self) -> None:
        cb = self._dismiss_reset_callback
        if cb is None:
            return
        self._dismiss_reset_callback = None
        runtime.clock.unschedule(cb)

    def _set_open(self, open_state: bool) -> None:
        if self._is_open.value == open_state:
            return
        window = self._app
        if open_state and window is not None:
            shown = _shown.get(window)
            other = shown() if shown is not None else None
            if other is not None and other is not self:
                other._hide()
            _shown[window] = weakref.ref(self)
        self._is_open.value = open_state


@dataclass(slots=True)
class TooltipModifier(ModifierElement):
    """Modifier that attaches transient tooltip behavior to an anchor widget."""

    content: Widget
    delay: float = 0.5
    touch_dismiss_delay: float = 1.5
    target_anchor: AlignmentLike = "top-center"
    content_anchor: AlignmentLike = "bottom-center"
    offset: Tuple[float, float] = (0.0, -4.0)
    transition: Optional["TransitionSpec"] = None

    def apply(self, widget: Widget) -> Widget:
        """Wrap widget in TooltipBox and wire transient interaction behavior."""
        anchor_widget: Widget
        if isinstance(widget, InteractionHostMixin):
            anchor_widget = widget
        else:
            anchor_widget = ensure_interaction_region(widget)
        return TooltipBox(
            anchor_widget,
            self.content,
            delay=self.delay,
            touch_dismiss_delay=self.touch_dismiss_delay,
            target_anchor=self.target_anchor,
            content_anchor=self.content_anchor,
            offset=self.offset,
            transition=self.transition,
            width=anchor_widget.width_sizing,
            height=anchor_widget.height_sizing,
        )


def tooltip(
    content: Widget,
    *,
    delay: float = 0.5,
    touch_dismiss_delay: float = 1.5,
    target_anchor: AlignmentLike = "top-center",
    content_anchor: AlignmentLike = "bottom-center",
    offset: tuple[float, float] = (0.0, -4.0),
    transition: Optional["TransitionSpec"] = None,
) -> TooltipModifier:
    """Attach a transient tooltip to any widget.

    The tooltip opens ``delay`` seconds after the pointer rests on the widget,
    keyboard focus arrives, or a touch is held on it. It hides at once when the
    pointer or focus leaves. A click on the widget hides it too, until the
    pointer leaves and comes back. A pointer that moves onto the tooltip keeps
    it open, so a ``RichTooltip``'s buttons can be clicked. After a touch
    release it stays ``touch_dismiss_delay`` seconds to be read. Opening a
    tooltip hides any other.

    Args:
        content: Tooltip content widget, such as a ``Tooltip`` or ``RichTooltip``
            from the design system.
        delay: Seconds before opening.
        touch_dismiss_delay: Seconds the tooltip stays after a touch release.
        target_anchor: Reference point on the anchor widget.
        content_anchor: Reference point on the tooltip content.
        offset: Additional ``(dx, dy)`` offset in pixels.
        transition: Optional overlay transition.

    Returns:
        A ``TooltipModifier`` suitable for :meth:`Widget.modifier`.

    Raises:
        TypeError: ``content`` is not a ``Widget``.
    """
    if not isinstance(content, Widget):
        raise TypeError(f"tooltip() content must be a Widget, not {type(content).__name__}")
    return TooltipModifier(
        content=content,
        delay=delay,
        touch_dismiss_delay=touch_dismiss_delay,
        target_anchor=target_anchor,
        content_anchor=content_anchor,
        offset=offset,
        transition=transition,
    )


__all__ = ["TooltipBox", "TooltipModifier", "tooltip"]
