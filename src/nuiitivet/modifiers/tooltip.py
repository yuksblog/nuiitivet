"""tooltip() modifier for transient anchored tooltips."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Optional, Tuple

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


class TooltipBox(PopupBox):
    """PopupBox variant that opens and hides a tooltip from pointer, touch and focus events.

    Its one child is the widget ``tooltip`` was applied to when that widget
    takes input itself, an ``InteractionHostMixin``. Any other widget is first
    wrapped in an ``InteractionRegion``, which becomes the child.
    """

    def __init__(
        self,
        child: Widget,
        content: Widget,
        *,
        show_delay: float = 0.5,
        hide_delay: float = 0.0,
        touch_show_delay: float = 0.5,
        touch_hide_delay: float = 1.5,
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
            show_delay: Seconds the pointer rests on the anchor, or keyboard
                focus stays on it, before the tooltip opens.
            hide_delay: Seconds after the pointer or keyboard focus leaves
                before the tooltip hides.
            touch_show_delay: Seconds a touch is held on the anchor before the
                tooltip opens.
            touch_hide_delay: Seconds the tooltip stays after the touch lifts.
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
        self.show_delay = max(0.0, float(show_delay))
        self.hide_delay = max(0.0, float(hide_delay))
        self.touch_show_delay = max(0.0, float(touch_show_delay))
        self.touch_hide_delay = max(0.0, float(touch_hide_delay))
        self._open_callback: Optional[Callable[[float], None]] = None
        self._close_callback: Optional[Callable[[float], None]] = None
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

    def on_mount(self) -> None:
        """Put back the listeners the last unmount took off the anchor."""
        super().on_mount()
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
        if focus_node._on_focus_change == self._on_focus_change:
            # The node this box added when the anchor had none.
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
                self._schedule_open(self.show_delay)
            return
        self._schedule_close(self.hide_delay)
        if self._user_dismissed:
            self._schedule_dismiss_reset()

    def _on_focus_change(self, focused: bool, source: FocusSource) -> None:
        self._is_focused = bool(focused) and source != FocusSource.POINTER
        if self._is_focused:
            self._schedule_open(self.show_delay)
            return
        if not focused:
            self._schedule_close(self.hide_delay)

    def _on_press(self, event: PointerEvent) -> None:
        self._hide()
        if event.pointer_type == PointerType.TOUCH:
            self._active_touch_pointer_id = event.id
            self._schedule_open(self.touch_show_delay)
            return
        if self._is_hovered:
            self._user_dismissed = True

    def _on_release(self, event: PointerEvent) -> None:
        if self._active_touch_pointer_id != event.id:
            return
        self._active_touch_pointer_id = None
        self._schedule_close(self.touch_hide_delay)

    def _is_held(self) -> bool:
        return self._is_hovered or self._is_focused or self._active_touch_pointer_id is not None

    def _schedule_open(self, delay: float) -> None:
        self._cancel_close()
        if self._is_open.value or self._open_callback is not None:
            return
        if delay <= 0.0:
            self._set_open(True)
            return

        def _open(_dt: float) -> None:
            self._open_callback = None
            if self._is_held():
                self._set_open(True)

        self._open_callback = _open
        runtime.clock.schedule_once(_open, delay)

    def _schedule_close(self, delay: float) -> None:
        """Hide after ``delay`` unless the pointer, keyboard focus or a touch holds the tooltip again.

        The first check waits one frame even at zero delay: crossing between
        the anchor's children sends a leave and an enter in one dispatch. That
        check drops a pending open, so a pointer that comes back rests for the
        whole ``show_delay`` again.
        """
        self._cancel_close()

        def _hide_if_released(_dt: float) -> None:
            self._close_callback = None
            if not self._is_held():
                self._hide()

        def _check(_dt: float) -> None:
            self._close_callback = None
            if self._is_held():
                return
            self._cancel_open()
            if delay <= 0.0:
                self._hide()
                return
            self._close_callback = _hide_if_released
            runtime.clock.schedule_once(_hide_if_released, delay)

        self._close_callback = _check
        runtime.clock.schedule_once(_check, 0.0)

    def _hide(self) -> None:
        self._cancel_open()
        self._cancel_close()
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
        self._is_open.value = open_state


@dataclass(slots=True)
class TooltipModifier(ModifierElement):
    """Modifier that attaches transient tooltip behavior to an anchor widget."""

    content: Widget
    show_delay: float = 0.5
    hide_delay: float = 0.0
    touch_show_delay: float = 0.5
    touch_hide_delay: float = 1.5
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
            show_delay=self.show_delay,
            hide_delay=self.hide_delay,
            touch_show_delay=self.touch_show_delay,
            touch_hide_delay=self.touch_hide_delay,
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
    show_delay: float = 0.5,
    hide_delay: float = 0.0,
    touch_show_delay: float = 0.5,
    touch_hide_delay: float = 1.5,
    target_anchor: AlignmentLike = "top-center",
    content_anchor: AlignmentLike = "bottom-center",
    offset: tuple[float, float] = (0.0, -4.0),
    transition: Optional["TransitionSpec"] = None,
) -> TooltipModifier:
    """Attach a transient tooltip to any widget.

    The tooltip opens when the pointer rests on the widget, when keyboard focus
    arrives, or when a touch is held on it. It hides when the pointer or focus
    leaves, and after the touch lifts. A press on the widget hides it. After a
    mouse or pen press it stays hidden until the pointer leaves and comes back.
    The tooltip is display-only: the pointer leaving the widget for it hides
    it. Show a ``RichTooltip`` with action buttons through ``popup()`` instead.

    Args:
        content: Tooltip content widget, such as a ``Tooltip`` or ``RichTooltip``
            from the design system.
        show_delay: Seconds the pointer rests on the widget, or keyboard focus
            stays on it, before the tooltip opens.
        hide_delay: Seconds after the pointer or keyboard focus leaves before
            the tooltip hides.
        touch_show_delay: Seconds a touch is held on the widget before the
            tooltip opens.
        touch_hide_delay: Seconds the tooltip stays after the touch lifts.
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
        show_delay=show_delay,
        hide_delay=hide_delay,
        touch_show_delay=touch_show_delay,
        touch_hide_delay=touch_hide_delay,
        target_anchor=target_anchor,
        content_anchor=content_anchor,
        offset=offset,
        transition=transition,
    )


__all__ = ["TooltipBox", "TooltipModifier", "tooltip"]
