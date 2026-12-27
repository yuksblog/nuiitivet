"""Tests for tooltip widgets, styles, and modifier."""

from __future__ import annotations

from typing import Optional, Tuple

from nuiitivet.input.pointer import PointerEvent, PointerEventType, PointerType
from nuiitivet.material.tooltip_widgets import RichTooltip, Tooltip
from nuiitivet.material.styles.tooltip_style import RichTooltipStyle, TooltipStyle
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.modifiers.tooltip import TooltipBox, TooltipModifier, tooltip
from nuiitivet.testing.clock import HarnessClock
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.clickable import Clickable
from nuiitivet.widgets.interaction import FocusNode, FocusSource, InteractionRegion
from nuiitivet.widgets.box import Box


class _FixedWidget(Widget):
    """Widget with a fixed preferred size for testing."""

    def __init__(self, pref_w: int = 0, pref_h: int = 0) -> None:
        super().__init__()
        self._pref_w = int(pref_w)
        self._pref_h = int(pref_h)

    def preferred_size(
        self,
        max_width: Optional[int] = None,
        max_height: Optional[int] = None,
    ) -> Tuple[int, int]:
        return (self._pref_w, self._pref_h)


def test_tooltip_style_defaults_and_copy_with() -> None:
    style = TooltipStyle.standard()
    assert style.container_color is not None
    assert style.content_color is not None
    assert style.corner_radius == 4

    updated = style.copy_with(corner_radius=8)
    assert updated.corner_radius == 8
    assert style.corner_radius == 4


def test_tooltip_style_from_theme_returns_style_instance() -> None:
    from nuiitivet.theme.theme import Theme

    resolved = TooltipStyle.from_theme(Theme(mode="light", extensions=[]))
    assert isinstance(resolved, TooltipStyle)


def test_rich_tooltip_style_defaults_and_copy_with() -> None:
    style = RichTooltipStyle.standard()
    assert style.corner_radius == 12
    assert style.action_color is not None

    updated = style.copy_with(corner_radius=16)
    assert updated.corner_radius == 16
    assert style.corner_radius == 12


def test_rich_tooltip_container_matches_the_md3_spec() -> None:
    """The rich tooltip is an elevated ``surface-container``, per the MD3 spec.

    Both values were wrong in a way that hid the other: level 1 instead of the
    spec's level 2, over the highest container tone, which left the tooltip
    with neither much shadow nor much tonal separation from what it sat on.
    """
    style = RichTooltipStyle.standard()
    assert style.container_color is ColorRole.SURFACE_CONTAINER
    assert style.elevation == 2


def test_plain_tooltip_container_matches_the_md3_spec() -> None:
    """The plain tooltip is a flat inverse-surface chip: no elevation at all."""
    style = TooltipStyle.standard()
    assert style.container_color is ColorRole.INVERSE_SURFACE
    assert style.elevation == 0


def test_rich_tooltip_style_from_theme_returns_style_instance() -> None:
    from nuiitivet.theme.theme import Theme

    resolved = RichTooltipStyle.from_theme(Theme(mode="light", extensions=[]))
    assert isinstance(resolved, RichTooltipStyle)


def test_tooltip_build_returns_box() -> None:
    widget = Tooltip("Copy")
    built = widget.build()
    assert isinstance(built, Box)


def test_rich_tooltip_build_returns_box() -> None:
    widget = RichTooltip(
        "Supporting text",
        subhead="Title",
        action_label="Action",
        action_label_2="Dismiss",
    )
    built = widget.build()
    assert isinstance(built, Box)


def test_tooltip_box_hover_opens_at_once_when_show_delay_is_zero_and_hides_on_the_next_frame(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.0)

    box._on_hover_change(True)
    assert box._is_open.value is True

    box._on_hover_change(False)
    nuiitivet_clock.pump_immediate()
    assert box._is_open.value is False


def test_tooltip_box_pointer_leave_cancels_the_pending_open(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.2)

    box._on_hover_change(True)
    assert box._open_callback is not None

    box._on_hover_change(False)
    nuiitivet_clock.pump_immediate()
    assert box._open_callback is None
    assert box._close_callback is None


def test_tooltip_box_crossing_between_anchor_children_keeps_it_open(nuiitivet_clock) -> None:
    """A leave and an enter in one dispatch is the pointer crossing a child boundary."""
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.0)
    box._on_hover_change(True)
    box.show_delay = 0.5  # a hide and reopen would now leave it closed

    box._on_hover_change(False)
    box._on_hover_change(True)
    nuiitivet_clock.pump_immediate()

    assert box._is_open.value is True


def test_tooltip_box_touch_press_release_tracks_pointer(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), touch_show_delay=0.1, touch_hide_delay=0.1)

    press = PointerEvent(
        id=7,
        type=PointerEventType.PRESS,
        x=1.0,
        y=1.0,
        pointer_type=PointerType.TOUCH,
    )
    release = PointerEvent(
        id=7,
        type=PointerEventType.RELEASE,
        x=1.0,
        y=1.0,
        pointer_type=PointerType.TOUCH,
    )

    box._on_press(press)
    assert box._active_touch_pointer_id == 7
    assert box._open_callback is not None

    box._on_release(release)
    nuiitivet_clock.pump_immediate()
    assert box._active_touch_pointer_id is None
    assert box._close_callback is not None


# ---------------------------------------------------------------------------
# Each delay sets its own moment
# ---------------------------------------------------------------------------


def _touch(kind: PointerEventType) -> PointerEvent:
    return PointerEvent(id=7, type=kind, x=1.0, y=1.0, pointer_type=PointerType.TOUCH)


def _elapse(clock: HarnessClock, seconds: float) -> None:
    """Fire the one-shots armed for ``seconds`` or less, as if that much time had passed."""
    for pending in clock.pending():
        if not pending.is_interval and pending.delay <= seconds:
            clock.unschedule(pending.fn)
            pending.fn(pending.delay)


def test_show_delay_sets_when_the_pointer_opens_the_tooltip(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.8)
    box._on_hover_change(True)

    _elapse(nuiitivet_clock, 0.5)
    assert box._is_open.value is False

    _elapse(nuiitivet_clock, 0.8)
    assert box._is_open.value is True


def test_show_delay_sets_when_keyboard_focus_opens_the_tooltip(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.8)
    box._on_focus_change(True, FocusSource.KEYBOARD)

    _elapse(nuiitivet_clock, 0.5)
    assert box._is_open.value is False

    _elapse(nuiitivet_clock, 0.8)
    assert box._is_open.value is True


def test_hide_delay_sets_when_the_pointer_leave_hides_the_tooltip(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.0, hide_delay=0.4)
    box._on_hover_change(True)

    box._on_hover_change(False)
    nuiitivet_clock.pump_immediate()
    _elapse(nuiitivet_clock, 0.3)
    assert box._is_open.value is True

    _elapse(nuiitivet_clock, 0.4)
    assert box._is_open.value is False


def test_hide_delay_sets_when_keyboard_blur_hides_the_tooltip(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.0, hide_delay=0.4)
    box._on_focus_change(True, FocusSource.KEYBOARD)

    box._on_focus_change(False, FocusSource.KEYBOARD)
    nuiitivet_clock.pump_immediate()
    _elapse(nuiitivet_clock, 0.3)
    assert box._is_open.value is True

    _elapse(nuiitivet_clock, 0.4)
    assert box._is_open.value is False


def test_a_pointer_leave_drops_the_pending_open_even_with_a_hide_delay(nuiitivet_clock) -> None:
    """Otherwise a pointer back within ``hide_delay`` opens the tooltip on the old timer, without resting."""
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.5, hide_delay=0.3)
    box._on_hover_change(True)

    box._on_hover_change(False)
    nuiitivet_clock.pump_immediate()

    assert box._open_callback is None
    assert [p.delay for p in nuiitivet_clock.pending()] == [0.3]


def test_touch_show_delay_sets_when_a_held_touch_opens_the_tooltip(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.0, touch_show_delay=0.8)
    box._on_press(_touch(PointerEventType.PRESS))

    _elapse(nuiitivet_clock, 0.5)
    assert box._is_open.value is False

    _elapse(nuiitivet_clock, 0.8)
    assert box._is_open.value is True


def test_touch_hide_delay_sets_how_long_the_tooltip_stays_after_the_touch_lifts(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), touch_show_delay=0.0, touch_hide_delay=0.3)
    box._on_press(_touch(PointerEventType.PRESS))

    box._on_release(_touch(PointerEventType.RELEASE))
    nuiitivet_clock.pump_immediate()
    assert box._is_open.value is True

    _elapse(nuiitivet_clock, 0.3)
    assert box._is_open.value is False


def test_a_touch_release_keeps_the_tooltip_for_the_default_touch_hide_delay(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), touch_show_delay=0.0)
    box._on_press(_touch(PointerEventType.PRESS))

    box._on_release(_touch(PointerEventType.RELEASE))
    nuiitivet_clock.pump_immediate()

    assert box._is_open.value is True
    assert [p.delay for p in nuiitivet_clock.pending()] == [1.5]


def test_a_touch_lifted_before_touch_show_delay_opens_nothing(nuiitivet_clock) -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), touch_show_delay=0.5)
    box._on_press(_touch(PointerEventType.PRESS))
    box._on_release(_touch(PointerEventType.RELEASE))

    _elapse(nuiitivet_clock, 0.5)

    assert box._is_open.value is False


def test_tooltip_factory_returns_modifier() -> None:
    content = _FixedWidget(20, 20)
    result = tooltip(content)
    assert isinstance(result, TooltipModifier)
    assert result.target_anchor == "top-center"
    assert result.content_anchor == "bottom-center"
    assert result.offset == (0.0, -4.0)


def test_tooltip_modifier_apply_returns_tooltip_box() -> None:
    anchor = _FixedWidget(10, 10)
    content = _FixedWidget(20, 20)
    result = tooltip(content).apply(anchor)
    assert isinstance(result, TooltipBox)


def test_tooltip_modifier_wraps_anchor_with_interaction_region_for_hover(nuiitivet_clock) -> None:
    anchor = _FixedWidget(10, 10)
    content = _FixedWidget(20, 20)
    result = tooltip(content, show_delay=0.0).apply(anchor)

    assert isinstance(result, TooltipBox)
    assert isinstance(result._child, InteractionRegion)

    enter = PointerEvent(
        id=1,
        type=PointerEventType.ENTER,
        x=0.0,
        y=0.0,
        pointer_type=PointerType.MOUSE,
    )
    leave = PointerEvent(
        id=1,
        type=PointerEventType.LEAVE,
        x=0.0,
        y=0.0,
        pointer_type=PointerType.MOUSE,
    )

    result._child.on_pointer_event(enter)
    assert result._is_open.value is True

    result._child.on_pointer_event(leave)
    nuiitivet_clock.pump_immediate()
    assert result._is_open.value is False


def test_tooltip_modifier_binds_directly_to_interactive_anchor(nuiitivet_clock) -> None:
    anchor = Clickable(child=_FixedWidget(10, 10))
    content = _FixedWidget(20, 20)
    result = tooltip(content, show_delay=0.0).apply(anchor)

    assert isinstance(result, TooltipBox)
    # For interactive widgets, tooltip should attach to the anchor itself.
    assert result._child is anchor

    enter = PointerEvent(
        id=1,
        type=PointerEventType.ENTER,
        x=0.0,
        y=0.0,
        pointer_type=PointerType.MOUSE,
    )
    leave = PointerEvent(
        id=1,
        type=PointerEventType.LEAVE,
        x=0.0,
        y=0.0,
        pointer_type=PointerType.MOUSE,
    )

    anchor.on_pointer_event(enter)
    assert result._is_open.value is True

    anchor.on_pointer_event(leave)
    nuiitivet_clock.pump_immediate()
    assert result._is_open.value is False


def test_tooltip_modifier_stops_hearing_focus_after_unmount() -> None:
    heard: list[bool] = []
    anchor = Clickable(child=_FixedWidget(10, 10))
    focus_node = anchor.get_node(FocusNode)
    assert isinstance(focus_node, FocusNode)
    focus_node.add_focus_change_listener(lambda focused, _source: heard.append(focused))

    result = tooltip(_FixedWidget(20, 20)).apply(anchor)
    assert isinstance(result, TooltipBox)
    focus_node._set_focused(True, FocusSource.KEYBOARD)
    assert result._is_focused is True

    result.on_unmount()
    focus_node._set_focused(False)
    focus_node._set_focused(True, FocusSource.KEYBOARD)

    assert result._is_focused is False
    # The anchor's other listeners keep hearing the focus.
    assert heard == [True, False, True]


def test_tooltip_on_an_anchor_with_its_own_focus_handler_runs_both() -> None:
    owned: list[bool] = []

    class _Anchor(Clickable):
        def _create_focus_node(self) -> FocusNode:
            return FocusNode(on_focus_change=lambda focused, _source: owned.append(focused))

    anchor = _Anchor(child=_FixedWidget(10, 10))
    box = tooltip(_FixedWidget(20, 20)).apply(anchor)
    assert isinstance(box, TooltipBox)
    node = anchor.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    node._set_focused(True, FocusSource.KEYBOARD)

    assert owned == [True]
    assert box._is_focused is True


def test_tooltip_exported_from_modifiers() -> None:
    import nuiitivet.modifiers as m

    assert hasattr(m, "tooltip")
    assert "tooltip" in m.__all__


def test_tooltip_widgets_exported_from_material() -> None:
    import nuiitivet.material as m

    assert hasattr(m, "Tooltip")
    assert hasattr(m, "RichTooltip")
    assert "Tooltip" in m.__all__
    assert "RichTooltip" in m.__all__


def test_tooltip_does_not_suppress_existing_press_handler() -> None:
    """Applying tooltip() must not override existing on_press/on_release handlers."""
    press_calls: list[PointerEvent] = []
    release_calls: list[PointerEvent] = []

    anchor = Clickable(
        child=_FixedWidget(10, 10),
        on_press=lambda e: press_calls.append(e),
        on_release=lambda e: release_calls.append(e),
    )
    tooltip(_FixedWidget(20, 20), show_delay=0.0).apply(anchor)

    press = PointerEvent(id=1, type=PointerEventType.PRESS, x=5.0, y=5.0, pointer_type=PointerType.MOUSE)
    release = PointerEvent(id=1, type=PointerEventType.RELEASE, x=5.0, y=5.0, pointer_type=PointerType.MOUSE)

    anchor.on_pointer_event(press)
    anchor.on_pointer_event(release)

    assert len(press_calls) == 1
    assert len(release_calls) == 1


def test_tooltip_hover_listener_not_accumulated_across_mount_unmount() -> None:
    """Repeated mount/unmount must not cause duplicate hover callback executions."""
    anchor = Clickable(child=_FixedWidget(10, 10))
    content = _FixedWidget(20, 20)

    result1 = tooltip(content, show_delay=0.0).apply(anchor)
    assert isinstance(result1, TooltipBox)
    result1.on_unmount()

    result2 = tooltip(content, show_delay=0.0).apply(anchor)
    assert isinstance(result2, TooltipBox)

    # Trigger hover; only result2's callback should fire (result1 was unsubscribed)
    enter = PointerEvent(id=1, type=PointerEventType.ENTER, x=0.0, y=0.0, pointer_type=PointerType.MOUSE)
    anchor.on_pointer_event(enter)

    assert result1._is_open.value is False
    assert result2._is_open.value is True


def test_tooltip_uninstall_stops_hover_after_unmount() -> None:
    """After on_unmount, hover events must not trigger tooltip open."""
    anchor = Clickable(child=_FixedWidget(10, 10))
    result = tooltip(_FixedWidget(20, 20), show_delay=0.0).apply(anchor)
    assert isinstance(result, TooltipBox)

    result.on_unmount()

    enter = PointerEvent(id=1, type=PointerEventType.ENTER, x=0.0, y=0.0, pointer_type=PointerType.MOUSE)
    anchor.on_pointer_event(enter)

    assert result._is_open.value is False


def test_pointer_driven_focus_does_not_hold_the_tooltip(nuiitivet_clock) -> None:
    """A press on a Tab-focused anchor re-announces its focus as pointer-driven.

    Keyboard focus holds a tooltip open; that focus, once pointer-driven, must
    not, or the tooltip would outlive every pointer leave after the click.
    """
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.5)

    box._on_focus_change(True, FocusSource.KEYBOARD)
    box._on_focus_change(True, FocusSource.POINTER)
    box._on_hover_change(True)
    assert box._open_callback is not None

    box._on_hover_change(False)
    nuiitivet_clock.pump_immediate()

    assert box._open_callback is None
    assert box._is_open.value is False


def test_tooltip_esc_suppresses_reopen_while_hovered() -> None:
    """After ESC dismissal, pointer movement within the button must not reopen the tooltip.

    When the pointer crosses internal sub-widget boundaries the InteractionRegion
    emits a hover=False then hover=True pair within the same dispatch cycle.
    The tooltip must ignore the hover=True while _user_dismissed is set.

    This test sets state directly to avoid triggering _schedule_dismiss_reset,
    which uses a background timer that would introduce a threading race condition.
    The deferred-reset path is covered by test_tooltip_esc_suppression_clears_after_pointer_leaves.
    """
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.5)

    # Simulate: tooltip is open while the pointer hovers over the anchor widget.
    box._is_hovered = True
    box._is_open.value = True

    # ESC closes externally — mirrors what the box does as its entry ends.
    box._on_closed_externally()
    box._is_open.value = False
    assert box._user_dismissed is True

    # ENTER fires again (sub-widget crossing; deferred reset has not yet fired).
    box._on_hover_change(True)

    # No open should be scheduled while _user_dismissed is still set.
    assert box._open_callback is None
    assert box._is_open.value is False
    assert box._user_dismissed is True


def test_tooltip_esc_suppression_clears_after_pointer_leaves(nuiitivet_clock) -> None:
    """_user_dismissed resets once the pointer genuinely leaves the button.

    The reset is deferred to the next frame so that a sub-widget crossing does
    not clear the flag.  When the pointer truly leaves, the deferred callback
    fires and clears _user_dismissed so the next re-entry reopens normally.

    The harness clock holds every scheduled callback until pumped, so nothing
    races the assertions from a background thread; ``pump_immediate()`` plays
    the next-frame deferral on the test thread.
    """
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.0)

    # Simulate: ESC dismissed while hovered.
    box._is_hovered = True
    box._is_open.value = True
    box._on_closed_externally()
    box._is_open.value = False

    # Pointer leaves the button with no subsequent hover=True.
    box._on_hover_change(False)
    assert box._dismiss_reset_callback is not None

    # Fire the next-frame deferred reset on the test thread.
    nuiitivet_clock.pump_immediate()
    assert box._user_dismissed is False

    # Re-entering the button now opens the tooltip normally.
    box._on_hover_change(True)
    assert box._is_open.value is True


# ---------------------------------------------------------------------------
# RichTooltip default width should be auto (fit-to-content)
# ---------------------------------------------------------------------------


def test_rich_tooltip_build_box_has_auto_width_by_default() -> None:
    """Box returned by build() must have auto width_sizing when no explicit width is given."""
    from nuiitivet.rendering.sizing import Sizing

    widget = RichTooltip("Supporting text")
    box = widget.build()
    assert isinstance(box, Box)
    assert box.width_sizing == Sizing.auto()


def test_rich_tooltip_build_box_has_fixed_width_when_explicit() -> None:
    """Box returned by build() must have fixed width_sizing when an explicit width is given."""
    from nuiitivet.rendering.sizing import Sizing

    widget = RichTooltip("Supporting text", width=240)
    box = widget.build()
    assert isinstance(box, Box)
    assert box.width_sizing == Sizing.fixed(240)


def test_rich_tooltip_preferred_size_clamps_to_min_width() -> None:
    """preferred_size() must return at least min_width even for very short content."""
    style = RichTooltipStyle.standard().copy_with(min_width=500, max_width=1000)
    widget = RichTooltip("A", style=style)
    w, _h = widget.preferred_size()
    assert w >= 500


def test_rich_tooltip_preferred_size_respects_max_width_from_style() -> None:
    """preferred_size() must not exceed max_width from style."""
    style = RichTooltipStyle.standard().copy_with(min_width=0, max_width=50)
    widget = RichTooltip("A very long supporting text that would exceed the max width", style=style)
    w, _h = widget.preferred_size()
    assert w <= 50


def test_rich_tooltip_preferred_size_respects_parent_max_width_constraint() -> None:
    """preferred_size(max_width=...) must cap width at the given parent constraint."""
    style = RichTooltipStyle.standard().copy_with(min_width=0, max_width=1000)
    widget = RichTooltip("Some text", style=style)
    w, _h = widget.preferred_size(max_width=80)
    assert w <= 80


def test_rich_tooltip_explicit_width_bypasses_auto_clamp() -> None:
    """When explicit width is set, preferred_size() must reflect the fixed size (no min/max clamping)."""
    style = RichTooltipStyle.standard().copy_with(min_width=500, max_width=1000)
    widget = RichTooltip("A", width=200, style=style)
    w, _h = widget.preferred_size()
    # Fixed width = 200, which is below min_width=500, but clamping does not apply.
    assert w == 200


# ---------------------------------------------------------------------------
# tooltip() content type
# ---------------------------------------------------------------------------


def test_tooltip_rejects_a_string_at_the_call() -> None:
    import pytest

    with pytest.raises(TypeError):
        tooltip("Add item")  # type: ignore[arg-type]


def test_tooltip_widget_opens_on_keyboard_focus(nuiitivet_app) -> None:
    from nuiitivet.material.buttons import IconButton

    button = IconButton("add", on_click=lambda: None).modifier(tooltip(Tooltip("Add item"), show_delay=0.0))
    app = nuiitivet_app(button, size=(200, 200))

    app.key("tab")

    assert [type(o) for o in app.open_overlays] == [Tooltip]
    assert app.top_overlay.message == "Add item"


# ---------------------------------------------------------------------------
# Hiding on pointer leave and on press
# ---------------------------------------------------------------------------


def _messages(app) -> list[str]:
    return [o.message for o in app.open_overlays]


def _save_button() -> Widget:
    from nuiitivet.material.buttons import IconButton

    return IconButton("save", on_click=lambda: None, key="save").modifier(
        tooltip(Tooltip("Save (Ctrl+S)"), show_delay=0.0)
    )


async def test_a_click_hides_the_tooltip_until_the_pointer_comes_back(nuiitivet_app) -> None:
    from nuiitivet.layout.column import Column

    app = nuiitivet_app(Column([_save_button()], padding=40), size=(400, 300))

    app.hover(key="save")
    await app.idle()
    assert _messages(app) == ["Save (Ctrl+S)"]

    app.click(key="save")
    await app.idle()
    assert _messages(app) == []

    app.hover(key="save")
    await app.idle()
    assert _messages(app) == []

    app.hover(x=390, y=290)
    app.hover(key="save")
    await app.idle()
    assert _messages(app) == ["Save (Ctrl+S)"]


async def test_pointer_leave_hides_the_tooltip_at_once(nuiitivet_app) -> None:
    from nuiitivet.layout.column import Column

    app = nuiitivet_app(Column([_save_button()], padding=40), size=(400, 300))
    app.hover(key="save")
    await app.idle()
    assert _messages(app) == ["Save (Ctrl+S)"]

    app.hover(x=390, y=290)

    assert _messages(app) == []


async def test_a_click_on_a_tab_focused_anchor_lets_the_pointer_leave_hide_it(nuiitivet_app) -> None:
    from nuiitivet.layout.column import Column

    app = nuiitivet_app(Column([_save_button()], padding=40), size=(400, 300))
    app.key("tab")
    app.click(key="save")
    app.hover(x=390, y=290)
    app.hover(key="save")
    await app.idle()
    assert _messages(app) == ["Save (Ctrl+S)"]

    app.hover(x=390, y=290)

    assert _messages(app) == []


def test_unmount_forgets_what_the_old_mount_saw() -> None:
    box = TooltipBox(_FixedWidget(10, 10), _FixedWidget(20, 20), show_delay=0.0)
    box._on_focus_change(True, FocusSource.KEYBOARD)
    box._on_hover_change(True)
    assert box._is_open.value is True

    box.on_unmount()

    assert box._is_open.value is False
    assert (box._is_hovered, box._is_focused) == (False, False)


class _DummyApp:
    def invalidate(self, immediate: bool = False) -> None:
        del immediate


def test_a_remount_puts_the_listeners_back() -> None:
    anchor = Clickable(child=_FixedWidget(10, 10))
    box = tooltip(_FixedWidget(20, 20), show_delay=0.0).apply(anchor)
    assert isinstance(box, TooltipBox)
    app = _DummyApp()

    box.mount(app)
    box.unmount()
    box.mount(app)

    enter = PointerEvent(id=1, type=PointerEventType.ENTER, x=0.0, y=0.0, pointer_type=PointerType.MOUSE)
    anchor.on_pointer_event(enter)
    assert box._is_open.value is True
    box.unmount()


def test_a_remount_hears_the_focus_once() -> None:
    box = tooltip(_FixedWidget(20, 20)).apply(Clickable(child=_FixedWidget(10, 10)))
    assert isinstance(box, TooltipBox)
    anchor = box._child
    assert isinstance(anchor, Clickable)
    node = anchor.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    app = _DummyApp()

    box.mount(app)
    box.unmount()
    box.mount(app)

    assert node._focus_change_listeners == [box._on_focus_change]
    box.unmount()
