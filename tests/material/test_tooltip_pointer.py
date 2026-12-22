"""What the pointer and a touch do to a tooltip through the window, on enabled and disabled anchors."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from nuiitivet.input.cursor import MouseCursor
from nuiitivet.input.pointer import PointerEvent, PointerEventType, PointerType
from nuiitivet.layout.column import Column
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.material.buttons import Button, IconButton
from nuiitivet.material.selection_controls import Checkbox, Switch
from nuiitivet.material.text import Text
from nuiitivet.material.text_fields import TextField
from nuiitivet.material.tooltip_widgets import Tooltip
from nuiitivet.modifiers.focus import focusable
from nuiitivet.modifiers.tooltip import TooltipBox, tooltip
from nuiitivet.observable import State
from nuiitivet.runtime.app_events import _deliver_pointer_event, resolve_mouse_cursor
from nuiitivet.testing.clock import HarnessClock
from nuiitivet.testing.harness import AppHarness
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.clickable import Clickable
from nuiitivet.widgets.interaction import FocusNode, InteractionHostMixin

AppFactory = Callable[..., AppHarness]
Point = tuple[int, int]

AWAY: Point = (395, 295)


def _anchored(anchor: Widget, *, content: str = "tip", show_delay: float = 0.0) -> TooltipBox:
    box = anchor.modifier(tooltip(Tooltip(content), show_delay=show_delay))
    assert isinstance(box, TooltipBox)
    return box


def _screen(*children: Widget) -> Column:
    return Column(list(children), padding=40, gap=20)


def _center(app: AppHarness, key: str) -> Point:
    rect = app.get(key=key).rect
    assert rect is not None
    x, y, width, height = rect
    return int(x + width / 2), int(y + height / 2)


def _move(app: AppHarness, point: Point, clock: HarnessClock) -> None:
    app.window._dispatch_mouse_motion(*point)
    clock.pump_immediate()


def _click(app: AppHarness, point: Point, clock: HarnessClock) -> None:
    app.window._dispatch_mouse_press(*point)
    app.window._dispatch_mouse_release(*point)
    clock.pump_immediate()


def _elapse(clock: HarnessClock, seconds: float) -> None:
    """Fire the one-shots armed for ``seconds`` or less, as if that much time had passed."""
    for pending in clock.pending():
        if not pending.is_interval and pending.delay <= seconds:
            clock.unschedule(pending.fn)
            pending.fn(pending.delay)


def _outer_focus_node(box: TooltipBox) -> FocusNode:
    host = box._child
    assert isinstance(host, InteractionHostMixin)
    node = host.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    return node


def _host(app: AppHarness, key: str) -> InteractionHostMixin:
    widget = app.get(key=key).widget
    assert isinstance(widget, InteractionHostMixin)
    return widget


# ---------------------------------------------------------------------------
# A disabled anchor
# ---------------------------------------------------------------------------

_DISABLED_ANCHORS: dict[str, Callable[[], Widget]] = {
    "icon button": lambda: IconButton("save", on_click=lambda: None, disabled=True, key="anchor"),
    "button": lambda: Button("Save", on_click=lambda: None, disabled=True, key="anchor"),
    "checkbox": lambda: Checkbox(False, disabled=True, key="anchor"),
    "switch": lambda: Switch(False, disabled=True, key="anchor"),
    "text field": lambda: TextField(disabled=True, key="anchor"),
    "text field with an icon": lambda: TextField(leading_icon="search", disabled=True, key="anchor"),
}


@pytest.mark.parametrize("kind", _DISABLED_ANCHORS)
def test_the_pointer_opens_and_closes_the_tooltip_of_a_disabled_anchor(
    kind: str, nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    box = _anchored(_DISABLED_ANCHORS[kind]())
    app = nuiitivet_app(_screen(box), size=(400, 300))

    _move(app, _center(app, "anchor"), nuiitivet_clock)
    assert box.is_open.value is True

    _move(app, AWAY, nuiitivet_clock)
    assert box.is_open.value is False


def test_the_tooltip_opens_over_the_icon_of_a_disabled_text_field(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    box = _anchored(TextField(leading_icon="search", disabled=True, key="anchor"))
    app = nuiitivet_app(_screen(box), size=(400, 300))
    _x, y = _center(app, "anchor")
    rect = app.get(key="anchor").rect
    assert rect is not None

    _move(app, (int(rect[0] + 20), y), nuiitivet_clock)

    assert box.is_open.value is True


def test_the_pointer_rests_for_show_delay_on_a_disabled_anchor(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    box = _anchored(IconButton("save", disabled=True, key="anchor"), show_delay=0.5)
    app = nuiitivet_app(_screen(box), size=(400, 300))
    _move(app, _center(app, "anchor"), nuiitivet_clock)

    _elapse(nuiitivet_clock, 0.4)
    assert box.is_open.value is False

    _elapse(nuiitivet_clock, 0.5)
    assert box.is_open.value is True


def test_a_press_on_a_disabled_anchor_hides_the_tooltip_until_the_pointer_comes_back(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    box = _anchored(IconButton("save", disabled=True, key="anchor"))
    app = nuiitivet_app(_screen(box), size=(400, 300))
    x, y = _center(app, "anchor")
    _move(app, (x, y), nuiitivet_clock)

    _click(app, (x, y), nuiitivet_clock)
    _move(app, (x + 1, y), nuiitivet_clock)
    assert box.is_open.value is False

    _move(app, AWAY, nuiitivet_clock)
    _move(app, (x, y), nuiitivet_clock)
    assert box.is_open.value is True


def test_a_disabled_button_with_a_tooltip_takes_no_hover_click_or_focus(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    clicks: list[str] = []
    save = IconButton("save", on_click=lambda: clicks.append("save"), disabled=True, key="save")
    box = _anchored(save)
    after = Button("After", on_click=lambda: clicks.append("after"), key="after")
    app = nuiitivet_app(_screen(box, after), size=(400, 300))

    _move(app, _center(app, "save"), nuiitivet_clock)
    assert box.is_open.value is True
    assert _host(app, "save").state.hovered is False

    app.window._dispatch_mouse_press(*_center(app, "save"))
    assert _host(app, "save").state.pressed is False
    app.window._dispatch_mouse_release(*_center(app, "save"))
    assert clicks == []

    app.key("tab")
    assert _host(app, "after").state.focused is True
    app.key("tab")
    assert _host(app, "save").state.focused is False


def test_a_disabled_anchor_lets_its_parent_take_the_hover_and_the_click(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    clicks: list[str] = []
    box = _anchored(IconButton("save", disabled=True, key="save"))
    card = Clickable(child=Column([box], padding=20), on_click=lambda: clicks.append("card"), key="card")
    app = nuiitivet_app(_screen(card), size=(400, 300))

    _move(app, _center(app, "save"), nuiitivet_clock)
    assert box.is_open.value is True
    assert _host(app, "card").state.hovered is True

    _click(app, _center(app, "save"), nuiitivet_clock)
    assert clicks == ["card"]


# ---------------------------------------------------------------------------
# An anchor that turns disabled or enabled: the tooltip follows the pointer
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("disabled", [False, True])
def test_a_switch_of_disabled_under_the_pointer_keeps_the_tooltip_open_until_the_pointer_leaves(
    disabled: bool, nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    state = State(disabled)
    box = _anchored(IconButton("save", disabled=state, key="anchor"))
    app = nuiitivet_app(_screen(box), size=(400, 300))
    x, y = _center(app, "anchor")
    _move(app, (x, y), nuiitivet_clock)
    assert box.is_open.value is True

    state.value = not disabled
    app.settle()
    _move(app, (x + 1, y), nuiitivet_clock)
    assert box.is_open.value is True

    _move(app, AWAY, nuiitivet_clock)
    assert box.is_open.value is False

    state.value = disabled
    app.settle()
    nuiitivet_clock.pump_immediate()
    assert box.is_open.value is False


@pytest.mark.parametrize("disabled", [False, True])
def test_a_switch_of_disabled_during_show_delay_does_not_stop_the_tooltip(
    disabled: bool, nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    state = State(disabled)
    box = _anchored(IconButton("save", disabled=state, key="anchor"), show_delay=0.5)
    app = nuiitivet_app(_screen(box), size=(400, 300))
    _move(app, _center(app, "anchor"), nuiitivet_clock)

    state.value = not disabled
    app.settle()
    assert box.is_open.value is False

    _elapse(nuiitivet_clock, 0.5)
    assert box.is_open.value is True


def test_a_click_that_disables_its_button_leaves_the_tooltip_hidden_until_the_pointer_comes_back(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    saving = State(False)

    def save() -> None:
        saving.value = True

    box = _anchored(IconButton("save", on_click=save, disabled=saving, key="anchor"))
    app = nuiitivet_app(_screen(box), size=(400, 300))
    x, y = _center(app, "anchor")
    _move(app, (x, y), nuiitivet_clock)

    _click(app, (x, y), nuiitivet_clock)
    assert saving.value is True
    _move(app, (x + 1, y), nuiitivet_clock)
    assert box.is_open.value is False

    _move(app, AWAY, nuiitivet_clock)
    _move(app, (x, y), nuiitivet_clock)
    assert box.is_open.value is True


# ---------------------------------------------------------------------------
# The tooltip takes nothing from its anchor or a parent
# ---------------------------------------------------------------------------


def test_a_clickable_parent_keeps_its_hover_press_and_click_over_a_text_with_a_tooltip(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    clicks: list[str] = []
    box = _anchored(Text("Quarterly report", key="text"))
    card = Clickable(child=Column([box], padding=20), on_click=lambda: clicks.append("card"), key="card")
    app = nuiitivet_app(_screen(card), size=(400, 300))
    point = _center(app, "text")

    _move(app, point, nuiitivet_clock)
    assert box.is_open.value is True
    assert _host(app, "card").state.hovered is True

    app.window._dispatch_mouse_press(*point)
    assert _host(app, "card").state.pressed is True
    app.window._dispatch_mouse_release(*point)
    nuiitivet_clock.pump_immediate()
    assert clicks == ["card"]
    assert box.is_open.value is False

    _move(app, AWAY, nuiitivet_clock)
    assert _host(app, "card").state.hovered is False


def test_a_press_on_a_text_with_a_tooltip_reaches_the_scroll_view_around_it(nuiitivet_app: AppFactory) -> None:
    rows = Column([_anchored(Text(f"row {index}", key=f"row-{index}")) for index in range(40)])
    view = VerticalScrollable(rows, width=200, height=200, key="view")
    app = nuiitivet_app(view, size=(400, 300))
    x, y = _center(app, "row-4")

    app.window._dispatch_mouse_press(x, y)
    app.window._dispatch_mouse_motion(x, y - 30, buttons=1)

    assert view._controller.get_offset(view.direction) == 30


def test_a_tooltip_does_not_make_its_widget_clickable_or_focused_by_a_press(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    app = nuiitivet_app(_screen(_anchored(Clickable(child=Text("Plain"), key="anchor"))), size=(400, 300))
    point = _center(app, "anchor")
    _move(app, point, nuiitivet_clock)
    assert resolve_mouse_cursor(app.window.root.hit_test(*point)) is MouseCursor.DEFAULT

    _click(app, point, nuiitivet_clock)

    assert app.window._focused_node is None


@pytest.mark.parametrize("disabled", [False, True])
def test_of_two_nested_tooltips_only_the_inner_one_opens(
    disabled: bool, nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    inner = _anchored(IconButton("save", disabled=disabled, key="inner"), content="inner")
    text = _anchored(Text("Title", key="text"), content="text")
    card = Clickable(child=Column([inner, text], padding=30), on_click=lambda: None, key="card")
    outer = _anchored(card, content="outer")
    app = nuiitivet_app(_screen(outer), size=(400, 300))
    card_rect = app.get(key="card").rect
    assert card_rect is not None
    x, y, _width, _height = card_rect
    edge = (int(x + 5), int(y + 5))

    _move(app, edge, nuiitivet_clock)
    assert (outer.is_open.value, inner.is_open.value, text.is_open.value) == (True, False, False)

    _move(app, _center(app, "inner"), nuiitivet_clock)
    assert (outer.is_open.value, inner.is_open.value, text.is_open.value) == (False, True, False)

    _move(app, _center(app, "text"), nuiitivet_clock)
    assert (outer.is_open.value, inner.is_open.value, text.is_open.value) == (False, False, True)

    _move(app, edge, nuiitivet_clock)
    assert (outer.is_open.value, inner.is_open.value, text.is_open.value) == (True, False, False)


def test_a_drag_from_an_inner_tooltip_does_not_open_the_enclosing_one(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    text = _anchored(Text("Title", key="text"), content="text")
    card = Clickable(child=Column([text], padding=30), on_click=lambda: None, key="card")
    outer = _anchored(card, content="outer")
    app = nuiitivet_app(_screen(outer), size=(400, 300))
    x, y = _center(app, "text")
    _move(app, (x, y), nuiitivet_clock)

    # The card takes the press, so the moves of the drag go to it and not to the text.
    app.window._dispatch_mouse_press(x, y)
    _move(app, (x + 1, y), nuiitivet_clock)
    assert outer.is_open.value is False
    app.window._dispatch_mouse_release(x + 1, y)
    _move(app, (x, y), nuiitivet_clock)
    assert outer.is_open.value is False

    _move(app, AWAY, nuiitivet_clock)
    assert outer.is_open.value is False

    card_rect = app.get(key="card").rect
    assert card_rect is not None
    _move(app, (int(card_rect[0] + 5), int(card_rect[1] + 5)), nuiitivet_clock)
    assert outer.is_open.value is True


@pytest.mark.parametrize(
    "anchor", [lambda: Text("Title", key="anchor").modifier(focusable()), lambda: Button("Save", key="anchor")]
)
def test_a_click_ends_the_hold_of_keyboard_focus_on_the_tooltip(
    anchor: Callable[[], Widget], nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    box = _anchored(anchor())
    app = nuiitivet_app(_screen(box), size=(400, 300))
    point = _center(app, "anchor")
    app.key("tab")
    assert box.is_open.value is True

    _move(app, point, nuiitivet_clock)
    _click(app, point, nuiitivet_clock)
    assert box.is_open.value is False

    _move(app, AWAY, nuiitivet_clock)
    _move(app, point, nuiitivet_clock)
    assert box.is_open.value is True
    _move(app, AWAY, nuiitivet_clock)
    assert box.is_open.value is False


@pytest.mark.parametrize("clickable", [False, True])
def test_a_click_on_an_inner_tooltip_hides_the_one_keyboard_focus_opened_around_it(
    clickable: bool, nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    content = Column([_anchored(Text("Title", key="text"), content="text")], padding=30)
    host = Clickable(child=content, on_click=lambda: None) if clickable else content.modifier(focusable())
    outer = _anchored(host, content="outer")
    app = nuiitivet_app(_screen(outer), size=(400, 300))
    app.window.request_focus(_outer_focus_node(outer))
    assert outer.is_open.value is True

    _move(app, _center(app, "text"), nuiitivet_clock)
    _click(app, _center(app, "text"), nuiitivet_clock)
    _move(app, AWAY, nuiitivet_clock)

    assert outer.is_open.value is False


# ---------------------------------------------------------------------------
# The keyboard: the tooltip adds no Tab stop
# ---------------------------------------------------------------------------


def _tab_stops(app: AppHarness, count: int) -> list[str]:
    """The type of the widget each Tab focuses, ``count`` times from the start."""
    stops: list[str] = []
    for _ in range(count):
        app.key("tab", require_handled=False)
        node = app.window._focused_node
        stops.append(type(node.owner).__name__ if node is not None and node.owner is not None else "-")
    return stops


def test_a_tooltip_adds_no_tab_stop_to_a_plain_text(nuiitivet_app: AppFactory) -> None:
    app = nuiitivet_app(_screen(_anchored(Text("Plain")), Button("After", on_click=lambda: None)), size=(400, 300))

    assert _tab_stops(app, 2) == ["Button", "Button"]


def test_a_text_field_with_a_tooltip_is_one_tab_stop_and_opens_it_for_the_pointer_only(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    box = _anchored(TextField(key="anchor"))
    app = nuiitivet_app(_screen(box, Button("After", on_click=lambda: None)), size=(400, 300))

    assert _tab_stops(app, 3) == ["EditableText", "Button", "EditableText"]
    nuiitivet_clock.pump_immediate()
    assert box.is_open.value is False

    _move(app, _center(app, "anchor"), nuiitivet_clock)
    assert box.is_open.value is True


def test_tab_opens_the_tooltip_of_an_enabled_button_and_moving_on_hides_it(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    box = _anchored(IconButton("save", on_click=lambda: None, key="anchor"))
    app = nuiitivet_app(_screen(box, Button("After", on_click=lambda: None)), size=(400, 300))

    assert _tab_stops(app, 1) == ["IconButton"]
    assert box.is_open.value is True

    _tab_stops(app, 1)
    nuiitivet_clock.pump_immediate()
    assert box.is_open.value is False


def test_a_button_built_disabled_takes_tab_space_enter_and_its_tooltip_once_enabled(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    clicks: list[str] = []
    disabled = State(True)
    box = _anchored(IconButton("save", on_click=lambda: clicks.append("save"), disabled=disabled, key="anchor"))
    app = nuiitivet_app(_screen(box), size=(400, 300))
    button = app.get(key="anchor").widget
    assert isinstance(button, IconButton)
    assert _tab_stops(app, 1) == ["-"]

    disabled.value = False
    app.settle()
    assert _tab_stops(app, 1) == ["IconButton"]
    assert box.is_open.value is True
    app.key("space")
    app.key("enter")
    assert clicks == ["save", "save"]

    app.window.request_focus(None)
    nuiitivet_clock.pump_immediate()
    _click(app, _center(app, "anchor"), nuiitivet_clock)
    assert button.state.focused is True
    assert button.should_show_focus_ring is False


# ---------------------------------------------------------------------------
# Mounts
# ---------------------------------------------------------------------------


def test_a_remounted_disabled_anchor_starts_closed_and_opens_for_the_pointer(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    button = IconButton("save", disabled=True, key="anchor")
    box = _anchored(button)
    screen = _screen(box)
    app = nuiitivet_app(screen, size=(400, 300))
    nodes = len(button._nodes)
    point = _center(app, "anchor")

    for _ in range(3):
        _move(app, point, nuiitivet_clock)
        assert box.is_open.value is True

        screen.remove_child(box)
        app.settle()
        assert box.is_open.value is False
        assert len(button._nodes) == nodes - 1

        screen.add_child(box)
        app.settle()
        assert box.is_open.value is False
        assert len(button._nodes) == nodes
        _move(app, AWAY, nuiitivet_clock)


# ---------------------------------------------------------------------------
# Touch
# ---------------------------------------------------------------------------


def _touch(app: AppHarness, kind: PointerEventType, point: Point) -> None:
    """Deliver a finger's event as the window does a mouse's: to its owner or the widget under it, and up."""
    window = app.window
    event = PointerEvent(
        id=window._primary_pointer_id,
        type=kind,
        x=float(point[0]),
        y=float(point[1]),
        pointer_type=PointerType.TOUCH,
    )
    manager = window._pointer_capture_manager
    receiver = manager.owner_of(event.id) or window.root.hit_test(*point)
    handler = _deliver_pointer_event(window, receiver, event)
    if kind is PointerEventType.PRESS and handler is not None:
        manager.capture(handler, event)


def _touch_anchor(disabled: bool) -> TooltipBox:
    button = IconButton("save", on_click=lambda: None, disabled=disabled, key="anchor")
    box = button.modifier(tooltip(Tooltip("Save"), touch_show_delay=0.5, touch_hide_delay=1.5))
    assert isinstance(box, TooltipBox)
    return box


def _assert_hides_after_the_lift(box: TooltipBox, clock: HarnessClock) -> None:
    clock.pump_immediate()
    assert box.is_open.value is True
    _elapse(clock, 1.4)
    assert box.is_open.value is True
    _elapse(clock, 1.5)
    assert box.is_open.value is False


@pytest.mark.parametrize("disabled", [False, True])
def test_a_held_touch_opens_the_tooltip_and_its_lift_on_the_anchor_hides_it(
    disabled: bool, nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    box = _touch_anchor(disabled)
    app = nuiitivet_app(_screen(box), size=(400, 300))
    x, y = _center(app, "anchor")

    _touch(app, PointerEventType.PRESS, (x, y))
    _elapse(nuiitivet_clock, 0.4)
    assert box.is_open.value is False
    _elapse(nuiitivet_clock, 0.5)
    assert box.is_open.value is True

    # A finger held still reports small moves; none of them is a hover.
    _touch(app, PointerEventType.MOVE, (x + 1, y))
    app.window._dispatch_mouse_release(x + 1, y)

    _assert_hides_after_the_lift(box, nuiitivet_clock)


def test_a_cancelled_touch_hides_the_tooltip(nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock) -> None:
    box = _touch_anchor(False)
    app = nuiitivet_app(_screen(box), size=(400, 300))
    _touch(app, PointerEventType.PRESS, _center(app, "anchor"))
    _elapse(nuiitivet_clock, 0.5)
    assert box.is_open.value is True

    app.window._pointer_capture_manager.cancel(app.window._primary_pointer_id)

    _assert_hides_after_the_lift(box, nuiitivet_clock)


def test_a_press_handler_that_unmounts_its_anchor_opens_no_tooltip(
    nuiitivet_app: AppFactory, nuiitivet_clock: HarnessClock
) -> None:
    screen = _screen()
    anchor = Clickable(child=Text("Remove"), on_press=lambda _event: screen.clear_children(), key="anchor")
    box = _anchored(anchor)
    screen.add_child(box)
    app = nuiitivet_app(screen, size=(400, 300))

    _touch(app, PointerEventType.PRESS, _center(app, "anchor"))
    _elapse(nuiitivet_clock, 0.5)

    assert box.is_open.value is False
