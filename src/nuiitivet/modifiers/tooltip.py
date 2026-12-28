"""tooltip() modifier for transient anchored tooltips."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Optional, Sequence, Tuple

from nuiitivet.input.codes import is_primary_button
from nuiitivet.input.pointer import PointerEvent, PointerEventType, PointerType
from nuiitivet.layout.alignment import AlignmentLike
from nuiitivet.modifiers.popup import PopupBox
from nuiitivet.observable import runtime
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.shown import stays_shown
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.interaction import (
    FocusNode,
    InteractionHostMixin,
    InteractionNode,
    ensure_interaction_region,
    FocusSource,
)

if TYPE_CHECKING:
    from nuiitivet.transition.spec import TransitionSpec


class _TooltipPointerNode(InteractionNode):
    """Tells a :class:`TooltipBox` what the pointer does on its anchor, and takes no event.

    It hears the pointer while the anchor is disabled too. Every event goes on
    to the anchor's other nodes and to its parents as if the node were not
    there, so of two tooltips one inside the other both would hear it: the
    inner one tells the enclosing one to pass the event over. A press there
    still hides the enclosing tooltip.
    """

    def __init__(
        self,
        *,
        on_hover_change: Callable[[bool], None],
        on_press: Callable[[PointerEvent], None],
        on_inner_press: Callable[[], None],
        on_release: Callable[[PointerEvent], None],
        enclosing: Callable[[], Optional["_TooltipPointerNode"]],
    ) -> None:
        super().__init__()
        self._on_hover_change = on_hover_change
        self._on_press = on_press
        self._on_inner_press = on_inner_press
        self._on_release = on_release
        self._enclosing = enclosing
        self._hovered = False
        self._passed_over: Optional[PointerEvent] = None
        # The last event was over an inner tooltip.
        self._over_inner = False

    def handle_pointer_event(self, event: PointerEvent, bounds: Optional[Sequence[float]] = None) -> bool:
        """Report ``event`` to the tooltip. Always returns False."""
        # A handler that ran earlier in this dispatch may have unmounted the anchor.
        if self.owner is None:
            return False
        # A drag still comes here after its anchor was hidden, and no leave follows it.
        if not stays_shown(self.owner):
            return False
        enclosing = self._enclosing()
        if enclosing is not None:
            enclosing._passed_over = event
        kind = event.type
        if event is self._passed_over:
            self._over_inner = True
            self._set_hovered(False)
            if kind == PointerEventType.PRESS and is_primary_button(event.button):
                self._on_inner_press()
            return False

        if kind == PointerEventType.MOVE and self._over_inner:
            # A drag goes straight to the widget that took the press, past the inner tooltip.
            return False
        self._over_inner = False
        if kind == PointerEventType.PRESS:
            if is_primary_button(event.button) and (bounds is None or self._inside(event, bounds)):
                self._on_press(event)
        elif kind in (PointerEventType.RELEASE, PointerEventType.CANCEL):
            self._on_release(event)
        elif event.pointer_type == PointerType.TOUCH:
            # A finger only presses. No leave follows its lift, so a hover would never end.
            return False
        elif kind == PointerEventType.ENTER:
            self._set_hovered(True)
        elif kind == PointerEventType.LEAVE:
            self._set_hovered(False)
        elif kind in (PointerEventType.HOVER, PointerEventType.MOVE):
            self._set_hovered(self._inside(event, bounds))
        return False

    def forget_pointer(self) -> None:
        """Take the next event over the anchor as the pointer arriving, without a report now."""
        self._hovered = False
        self._over_inner = False

    def _inside(self, event: PointerEvent, bounds: Optional[Sequence[float]]) -> bool:
        if bounds is None:
            return False
        x, y, width, height = bounds
        return x <= event.x <= x + width and y <= event.y <= y + height

    def _set_hovered(self, hovered: bool) -> None:
        if self._hovered == hovered:
            return
        self._hovered = hovered
        self._on_hover_change(hovered)


class TooltipBox(PopupBox):
    """PopupBox variant that opens and hides a tooltip from pointer, touch and focus events.

    Its one child is the widget ``tooltip`` was applied to when that widget
    takes input itself, an ``InteractionHostMixin``. Any other widget is first
    wrapped in an ``InteractionRegion``, which becomes the child. The box hears
    the pointer through a node of its own on the child, so a disabled child
    opens the tooltip as an enabled one does.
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
        # Keyboard focus only, until a press: focus from a pointer does not hold a tooltip.
        self._is_focused = False
        self._active_touch_pointer_id: Optional[int] = None
        self._user_dismissed: bool = False
        self._dismiss_reset_callback: Optional[Callable[[float], None]] = None
        # On the anchor from construction to unmount, and made again at a remount.
        self._pointer_node: Optional[_TooltipPointerNode] = None
        self._install_interactions()

    def on_mount(self) -> None:
        """Put back the pointer node and the focus listener the last unmount took off the anchor."""
        super().on_mount()
        self._install_interactions()

    def on_unmount(self) -> None:
        self._start_over()
        self._uninstall_interactions()
        super().on_unmount()

    def _on_staying_changed(self, staying: bool) -> None:
        super()._on_staying_changed(staying)
        if not staying:
            self._start_over()

    def _start_over(self) -> None:
        """Hide, and forget the pointer, the focus and the touch.

        No event says that they left: an anchor that comes back waits for a new one.
        """
        self._hide()
        self._cancel_dismiss_reset()
        self._is_hovered = False
        self._is_focused = False
        self._active_touch_pointer_id = None
        self._user_dismissed = False
        if self._pointer_node is not None:
            self._pointer_node.forget_pointer()

    def _install_interactions(self) -> None:
        if not isinstance(self._child, InteractionHostMixin):
            # TooltipModifier.apply() guarantees an InteractionHostMixin anchor.
            # This guard prevents wiring callbacks to a detached wrapper.
            return
        region = self._child
        if self._pointer_node is None:
            self._pointer_node = _TooltipPointerNode(
                on_hover_change=self._on_hover_change,
                on_press=self._on_press,
                on_inner_press=self._hide_for_press,
                on_release=self._on_release,
                enclosing=self._enclosing_pointer_node,
            )
            region.add_node(self._pointer_node)

        # The anchor's own node only: one added here would be a Tab stop of its own.
        focus_node = region.get_node(FocusNode)
        if isinstance(focus_node, FocusNode):
            focus_node.add_focus_change_listener(self._on_focus_change)

    def _uninstall_interactions(self) -> None:
        if not isinstance(self._child, InteractionHostMixin):
            return
        region = self._child
        if self._pointer_node is not None:
            region.remove_node(self._pointer_node)
            self._pointer_node = None
        focus_node = region.get_node(FocusNode)
        if isinstance(focus_node, FocusNode):
            focus_node.remove_focus_change_listener(self._on_focus_change)

    def _enclosing_pointer_node(self) -> Optional[_TooltipPointerNode]:
        enclosing = self.find_ancestor(TooltipBox)
        return enclosing._pointer_node if enclosing is not None else None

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

    def _hide_for_press(self) -> None:
        self._is_focused = False
        self._hide()

    def _on_press(self, event: PointerEvent) -> None:
        self._hide_for_press()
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

    The tooltip opens when the pointer rests on the widget, and when keyboard
    focus arrives on a widget that takes the focus itself, such as a button.
    It adds no Tab stop: on a plain text, a ``TextField`` or a disabled widget
    it opens for the pointer only. It hides when the pointer or focus leaves.
    A press on the widget hides it until the pointer leaves and comes back.
    It hides when the widget is hidden too. Once the widget is shown again, a
    pointer that has not moved does not open it.
    The tooltip takes no click or hover from the widget or from a parent, and
    one inside another tooltip's widget opens alone.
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
            tooltip opens. No backend reports a touch yet: a browser sends a
            finger as a mouse.
        touch_hide_delay: Seconds the tooltip stays after a touch lifts on the
            widget.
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
