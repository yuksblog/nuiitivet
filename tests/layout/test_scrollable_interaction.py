"""Interaction tests for Scrollable + Scrollbar.

These tests exercise mixed interactions such as dragging the scrollbar thumb
and then performing other pointer actions (e.g., pressing the content /
swiping) to reproduce and assert correct state transitions.

Note: These tests intentionally assert the *desired* behavior: pressing the
content while the scrollbar is actively dragging should not leave the
scrollbar in a dragging state or start a concurrent content drag. If the
current implementation exhibits the buggy behavior, the test will fail and
help locate the regression.
"""

from nuiitivet.scrolling import ScrollController, ScrollDirection
from nuiitivet.input.pointer import PointerEventType
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.scrolling import ScrollableStyle, ScrollbarBehavior, ScrollbarStyle
from nuiitivet.widgeting.widget import Widget
from tests.helpers.pointer import send_pointer_event_for_test_via_app_routing


class _Tall(Widget):
    """Content 500 px tall, sized without fonts."""

    def preferred_size(self, max_width=None, max_height=None):
        return (200, 500)

    def paint(self, canvas, x, y, width, height):
        pass


def _make_basic_scroller():
    """A 200x200 scroller laid out and never painted; the thumb spans y 60..140."""
    controller = ScrollController(initial_offsets={ScrollDirection.VERTICAL: 150.0})
    scroller = VerticalScrollable(
        child=_Tall(),
        controller=controller,
        scrollbar_behavior=ScrollbarBehavior(auto_hide=False),
        scrollbar_style=ScrollbarStyle(thickness=20),
        style=ScrollableStyle(scrollbar_padding=0),
    )
    scroller.layout(200, 200)
    return (scroller, controller)


def test_press_scrollbar_then_press_content_should_cancel_scrollbar_drag():
    """Pressing the content while the scrollbar is dragging should cancel
    the scrollbar drag and not start a concurrent content drag.

    This test asserts the expected behavior. If the implementation leaves
    both scrollbar._dragging and scroller._is_dragging True, the test will
    fail and point to the interaction bug described by the user.
    """
    scroller, controller = _make_basic_scroller()
    scrollbar = scroller._scrollbar
    assert scrollbar is not None
    pressed_on_thumb = send_pointer_event_for_test_via_app_routing(
        scroller, PointerEventType.PRESS, 185, 90, pointer_id=1
    )
    assert pressed_on_thumb is True
    assert getattr(scrollbar, "_dragging", False) is True
    pressed_on_content = send_pointer_event_for_test_via_app_routing(
        scroller, PointerEventType.PRESS, 50, 50, pointer_id=2
    )
    assert pressed_on_content is True
    assert getattr(scrollbar, "_dragging", False) is False, "Scrollbar should stop dragging when content is pressed"
    assert scroller._is_dragging is True


def test_a_cancelled_thumb_drag_ignores_its_pointer():
    """The first pointer's moves over the bar scroll nothing once the content press cancelled its drag."""
    scroller, controller = _make_basic_scroller()
    assert send_pointer_event_for_test_via_app_routing(scroller, PointerEventType.PRESS, 185, 90, pointer_id=1)
    assert send_pointer_event_for_test_via_app_routing(scroller, PointerEventType.PRESS, 50, 50, pointer_id=2)
    before = controller.get_offset()

    send_pointer_event_for_test_via_app_routing(scroller, PointerEventType.MOVE, 185, 130, pointer_id=1)

    assert controller.get_offset() == before


def test_a_thumb_press_hits_without_a_paint():
    """The bar and thumb are where the layout put them; no paint has to record them first."""
    scroller, controller = _make_basic_scroller()
    scrollbar = scroller._scrollbar
    assert scrollbar.last_rect is None

    assert send_pointer_event_for_test_via_app_routing(scroller, PointerEventType.PRESS, 190, 100, pointer_id=1)
    assert scrollbar._dragging is True
    assert send_pointer_event_for_test_via_app_routing(scroller, PointerEventType.MOVE, 190, 120, pointer_id=1)

    assert controller.get_offset() == 200.0
