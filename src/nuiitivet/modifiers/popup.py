"""popup() modifier – anchored transient overlays."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional, Tuple

from nuiitivet.common.back_reference import weak_method_call
from nuiitivet.layout.alignment import AlignmentLike
from nuiitivet.layout.measure import preferred_size as _measure_preferred_size
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.overlay.overlay_position import OverlayPosition
from nuiitivet.rendering.size import Size
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.widgeting.context_lookup import find_window
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.shown import WorksWhileShown, is_shown, stays_shown
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgeting.paint_replay import replay_safe

if TYPE_CHECKING:
    from typing import Any

    from nuiitivet.transition.spec import TransitionSpec
    from nuiitivet.observable.value import State
    from nuiitivet.overlay.overlay_handle import OverlayHandle


def _resolve_dismiss_on_outside_tap(passthrough: bool, dismiss_on_outside_tap: bool | None) -> bool:
    """Resolve the dismissal axis against the passthrough axis.

    ``None`` means "whatever pairs naturally with *passthrough*", which keeps
    both legal combinations spellable with a single flag. The fourth cell —
    passing the tap through *and* observing it — needs multi-target dispatch and
    is rejected here rather than silently ignored.
    """
    if dismiss_on_outside_tap is None:
        return not passthrough
    resolved = bool(dismiss_on_outside_tap)
    if passthrough and resolved:
        raise ValueError(
            "passthrough=True cannot be combined with dismiss_on_outside_tap=True: "
            "a popup that lets a tap through cannot also observe it. "
            "Observing without consuming would need pass-behind (multi-target) "
            "dispatch, which the overlay does not do."
        )
    return resolved


class PopupBox(WorksWhileShown):
    """Wraps an anchor widget and shows a transient popup overlay anchored to it.

    The overlay is rendered by :meth:`Overlay.show` (above the widget tree) so it
    avoids clipping and sits at the top of the Z-order.

    Open/close behaviour is driven exclusively through *is_open*. When ``None``
    is passed, an internal :class:`~nuiitivet.observable.value.State` is
    created; callers can toggle it via :attr:`is_open`. The State is also
    set to ``False`` when the overlay is dismissed externally, and as the
    anchor starts to be hidden.
    """

    def __init__(
        self,
        child: Widget,
        content: Widget,
        *,
        is_open: Optional["State[bool]"] = None,
        passthrough: bool = False,
        dismiss_on_outside_tap: bool | None = None,
        dismiss_on_back: bool = True,
        anchor_passthrough: bool = False,
        target_anchor: AlignmentLike = "bottom-left",
        content_anchor: AlignmentLike = "top-left",
        offset: Tuple[float, float] = (0.0, 0.0),
        flip: bool = True,
        shift: bool = True,
        transition: Optional["TransitionSpec"] = None,
        width: SizingLike = None,
        height: SizingLike = None,
    ) -> None:
        """Initialize a popup wrapper around an anchor widget.

        Args:
            child: Anchor widget that determines popup attachment point.
            content: Widget rendered inside the popup overlay.
            is_open: Optional external State controlling open/close state.
            passthrough: Whether input reaches the content behind the popup.
            dismiss_on_outside_tap: Whether an outside tap closes the popup.
                ``None`` resolves to ``not passthrough``.
            dismiss_on_back: Whether a back action, such as Esc, closes the
                popup.
            anchor_passthrough: Whether the anchor's rect is exempted from the
                blocking layer, so a tap there reaches the anchor instead of
                counting as an outside tap.
            target_anchor: Reference point on the anchor widget.
            content_anchor: Reference point on the popup content.
            offset: Additional ``(dx, dy)`` offset in pixels.
            flip: Whether the content may be placed against the anchor's
                opposite edge when it does not fit against the anchored one.
            shift: Whether the content may slide along the cross axis to stay
                inside the viewport.
            transition: Optional transition passed to ``Overlay.show``.
            width: Width sizing for this wrapper.
            height: Height sizing for this wrapper.
        """
        super().__init__(width=width, height=height)
        self._content = content
        self._target_anchor = target_anchor
        self._content_anchor = content_anchor
        self._offset = offset
        self._flip = bool(flip)
        self._shift = bool(shift)
        self._transition = transition
        self._passthrough = bool(passthrough)
        self._dismiss_on_outside_tap = _resolve_dismiss_on_outside_tap(self._passthrough, dismiss_on_outside_tap)
        self._dismiss_on_back = bool(dismiss_on_back)
        self._anchor_passthrough = bool(anchor_passthrough)

        # Handle returned by Overlay.show(); None when the overlay is closed.
        self._handle: Optional["OverlayHandle[Any]"] = None
        # Set by the first open that came before the anchor had a rect.
        self._follows_size = False

        # Single State drives all open/close state.
        from nuiitivet.observable.value import State as _State

        self._is_open: "State[bool]" = is_open if is_open is not None else _State(False)

        self._child = child
        self.add_child(child)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def is_open(self) -> "State[bool]":
        """State that controls the open/close state of the popup."""
        return self._is_open

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_mount(self) -> None:
        """Subscribe to *is_open* and drive overlay open/close reactively."""
        super().on_mount()
        self._observe(self._is_open, self._on_is_open_changed)

    def on_unmount(self) -> None:
        """Close the overlay entry; *is_open* keeps its value, so a remount opens the popup again."""
        self._do_close()
        if not self._staying:
            # The anchor left with a transition, which ends in this unmount.
            self._cut_exit_motion()
        super().on_unmount()

    def _on_staying_changed(self, staying: bool) -> None:
        """Open a popup that waited for its anchor to be shown, or close it as the anchor leaves."""
        if staying:
            if self._is_open.value:
                self._do_open()
            return
        if self._handle is not None:
            # Not ``_do_close()``: ``_on_entry_ended`` then follows this close as it does Escape.
            self._handle.close()
        overlay = self._find_overlay()
        if overlay is not None:
            overlay._stop_input_of(self._content)

    def _on_shown_changed(self, shown: bool) -> None:
        """Cut the closing motion that would go on over what took the anchor's place."""
        # An unmount comes here too, of an anchor that was not hidden.
        if not shown and not is_shown(self):
            self._cut_exit_motion()

    def _cut_exit_motion(self) -> None:
        overlay = self._find_overlay()
        if overlay is not None:
            overlay._finish_exit_of(self._content)

    # ------------------------------------------------------------------
    # Open / close
    # ------------------------------------------------------------------

    def _on_is_open_changed(self, value: bool) -> None:
        if value:
            self._do_open()
        else:
            self._do_close()

    def _do_open(self) -> None:
        """Open the popup overlay, or wait: for the anchor to be shown, or for its first layout to give it a rect."""
        if self._handle is not None:
            # Already open.
            return
        if not stays_shown(self):
            self._ask_to_be_told()
            return
        if not self._staying:
            # The next frame tells it. Opened now, a popup whose anchor is hidden before that frame would stay.
            return
        if self._rect_provider() is None:
            self._open_once_measured()
            return
        overlay = self._find_overlay()
        if overlay is None:
            return

        overlay._finish_exit_of(self._content)
        if not self._is_open.value:
            # The content wrote it as it unmounted. That ends the last showing, not this one.
            self._is_open.value = True
            if self._handle is not None or not self._is_open.value:
                # The write has already run this method.
                return

        position = OverlayPosition.anchored(
            self._rect_provider,
            target_anchor=self._target_anchor,
            content_anchor=self._content_anchor,
            offset=self._offset,
            flip=self._flip,
            shift=self._shift,
        )
        self._handle = overlay.show(
            self._content,
            passthrough=self._passthrough,
            dismiss_on_outside_tap=self._dismiss_on_outside_tap,
            dismiss_on_back=self._dismiss_on_back,
            passthrough_rect=self._rect_provider if self._anchor_passthrough else None,
            position=position,
            transition=self._transition,
        )
        self._handle._on_ended(weak_method_call(self._on_entry_ended))
        if not self._is_open.value:
            # The content closed the popup as it mounted, before there was a handle to close.
            self._do_close()

    def _find_overlay(self) -> Optional[Overlay]:
        try:
            return Overlay.of(self, root=True)
        except RuntimeError:
            # A tree with no window has no overlay.
            return None

    def _open_once_measured(self) -> None:
        if self._follows_size:
            return
        self._follows_size = True
        self.add_size_callback(weak_method_call(self._on_measured))

    def _on_measured(self, _size: Size) -> None:
        if self._is_open.value:
            self._do_open()

    def _on_entry_ended(self) -> None:
        """Follow an entry something else closed, such as Escape or an outside tap."""
        handle = self._handle
        if handle is None or not handle.done():
            # This box closed it, and may have opened another since.
            return
        self._handle = None
        window = find_window(self)
        if window is not None:
            # The focus returns to the anchor while ``is_open`` is still True:
            # after it, an anchor that opens its popup on focus would open it again.
            window._give_back_overlay_focus()
        if self._is_open.value:
            self._on_closed_externally()
            self._is_open.value = False

    def _on_closed_externally(self) -> None:
        """Hook called when the overlay is closed by an external actor.

        Called while ``is_open`` is still ``True``, immediately before it is
        set to ``False``. Subclasses may override to react to
        externally-initiated closes (e.g. ESC, light-dismiss tap). The default
        implementation is a no-op.
        """

    def _do_close(self) -> None:
        """Close the popup overlay if it is open."""
        # Cleared first: the end of the entry then finds nothing to follow.
        handle, self._handle = self._handle, None
        if handle is not None:
            handle.close()

    # ------------------------------------------------------------------
    # Rect provider for OverlayPosition.anchored()
    # ------------------------------------------------------------------

    def _rect_provider(self) -> Optional[Tuple[float, float, float, float]]:
        """Return the anchor's rect as painted, so the popup opens where the
        anchor is drawn even inside a scrolled region."""
        return self.global_visual_rect

    # ------------------------------------------------------------------
    # Widget overrides
    # ------------------------------------------------------------------

    def preferred_size(
        self,
        max_width: Optional[int] = None,
        max_height: Optional[int] = None,
    ) -> Tuple[int, int]:
        """Preferred size follows the child (anchor widget)."""
        return _measure_preferred_size(self._child, max_width=max_width, max_height=max_height)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        self._child.layout(width, height)
        self._child.set_layout_rect(0, 0, width, height)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        self.set_last_rect(x, y, width, height)

        # Paint the child (anchor widget).
        rect = self._child.layout_rect
        if rect is not None:
            cx, cy, cw, ch = rect
            self._child.paint(canvas, x + cx, y + cy, cw, ch)

    def hit_test(self, x: int, y: int):
        hit = self._child.hit_test(x, y)
        if hit is not None:
            return hit
        return super().hit_test(x, y)


@dataclass(slots=True)
class PopupModifier(ModifierElement):
    """Modifier that attaches an anchored transient popup overlay to a widget."""

    content: Widget
    is_open: Optional["State[bool]"] = None
    passthrough: bool = False
    dismiss_on_outside_tap: bool | None = None
    dismiss_on_back: bool = True
    anchor_passthrough: bool = False
    target_anchor: AlignmentLike = "bottom-left"
    content_anchor: AlignmentLike = "top-left"
    offset: Tuple[float, float] = (0.0, 0.0)
    flip: bool = True
    shift: bool = True
    transition: Optional["TransitionSpec"] = None

    def apply(self, widget: Widget) -> Widget:
        """Wrap *widget* in a :class:`PopupBox`.

        Args:
            widget: The anchor widget to attach the popup to.

        Returns:
            A :class:`PopupBox` wrapping the anchor widget.
        """
        return PopupBox(
            widget,
            self.content,
            is_open=self.is_open,
            passthrough=self.passthrough,
            dismiss_on_outside_tap=self.dismiss_on_outside_tap,
            dismiss_on_back=self.dismiss_on_back,
            anchor_passthrough=self.anchor_passthrough,
            target_anchor=self.target_anchor,
            content_anchor=self.content_anchor,
            offset=self.offset,
            flip=self.flip,
            shift=self.shift,
            transition=self.transition,
            width=widget.width_sizing,
            height=widget.height_sizing,
        )


def popup(
    content: Widget,
    *,
    is_open: Optional["State[bool]"] = None,
    passthrough: bool = False,
    dismiss_on_outside_tap: bool | None = None,
    dismiss_on_back: bool = True,
    anchor_passthrough: bool = False,
    target_anchor: AlignmentLike = "bottom-left",
    content_anchor: AlignmentLike = "top-left",
    offset: Tuple[float, float] = (0.0, 0.0),
    flip: bool = True,
    shift: bool = True,
    transition: Optional["TransitionSpec"] = None,
) -> PopupModifier:
    """Return an anchored popup overlay modifier for the modified widget.

    The overlay is rendered above the widget tree via :meth:`Overlay.show`, so it
    avoids clipping and sits at the top of the Z-order.

    Behaviour is described by the same two input axes the core uses, not by a
    scenario name:

    ==================================================== =========================
    Call                                                 Result
    ==================================================== =========================
    ``popup(x)``                                         block + dismiss (menu)
    ``popup(x, passthrough=True)``                       pass through, no dismiss
    ==================================================== =========================

    Args:
        content: Widget to display as the popup overlay.
        is_open: ``State[bool]`` to control open/close state. ``True`` from the
            start, it opens the popup once the first layout has placed the
            widget. It is ``False`` as soon as Esc or an outside tap has
            closed the popup. Hiding the widget closes the popup and sets it
            to ``False``, as Esc does. Set to ``True`` while the widget is
            hidden, it opens the popup once the widget is shown.
            When ``None``, an internal State is created and exposed via
            :attr:`PopupBox.is_open`. Callers are responsible for toggling it.
        passthrough: Whether input reaches the content behind the popup.
            ``False`` (the default) blocks it, as a menu does, and moves the
            focus off the widget until the popup closes; ``True`` lets it
            through and leaves the focus where it is, as a toast or tooltip
            does.
        dismiss_on_outside_tap: Whether an outside tap closes the popup.
            ``None`` (the default) resolves to ``not passthrough``, so each of
            the two legal combinations is spellable with a single flag.
        dismiss_on_back: Whether a back action, such as Esc, closes the popup.
            ``False`` leaves it open: the back action does nothing, or goes
            past the popup with ``passthrough=True``.
        anchor_passthrough: The ``passthrough`` axis scoped to the anchor's
            rect: ``True`` exempts it from the blocking layer, so a tap there
            reaches the anchor instead of counting as an outside tap. Use it
            when the tap *means something on* the anchor — a search field
            where a click moves the caret. The focus stays on the anchor too.
            ``False`` (the default) suits a toggle anchor — a menu button
            re-tapped to put the menu away.
            Inert with ``passthrough=True``, where nothing is blocked to
            begin with.
        target_anchor: Reference point on the anchor widget (default
            ``"bottom-left"``).
        content_anchor: Reference point on the content widget (default
            ``"top-left"``).
        offset: Additional ``(dx, dy)`` offset in screen pixels.
        flip: Place the content against the anchor's opposite edge when it does
            not fit against the anchored one — a dropdown with no room below
            opens above instead. If neither side fits, the anchored side is kept
            and the content overflows.
        shift: Slide the content along the *cross* axis to keep it inside the
            viewport. The content is never moved along the placement axis, so it
            cannot end up covering the anchor.
        transition: Passed directly to :meth:`Overlay.show` for enter/exit
            animation.

    Returns:
        A :class:`PopupModifier` suitable for :meth:`Widget.modifier`.

    Raises:
        ValueError: ``passthrough=True`` with an explicit
            ``dismiss_on_outside_tap=True``: a popup that lets a tap through
            cannot also observe it.

    Example::

        # External state control (recommended)
        is_open: State[bool] = State(False)
        icon_button.modifier(popup(Menu(...), is_open=is_open))

        # Explicit positioning with animation
        icon_button.modifier(
            popup(
                Menu(...),
                target_anchor="bottom-left",
                content_anchor="top-left",
                offset=(0.0, 4.0),
                transition=MaterialTransitions.dialog(),
            )
        )
    """
    # Validate at declaration time rather than waiting for the first open.
    _resolve_dismiss_on_outside_tap(bool(passthrough), dismiss_on_outside_tap)
    return PopupModifier(
        content=content,
        is_open=is_open,
        passthrough=passthrough,
        dismiss_on_outside_tap=dismiss_on_outside_tap,
        dismiss_on_back=dismiss_on_back,
        anchor_passthrough=anchor_passthrough,
        target_anchor=target_anchor,
        content_anchor=content_anchor,
        offset=offset,
        flip=flip,
        shift=shift,
        transition=transition,
    )
