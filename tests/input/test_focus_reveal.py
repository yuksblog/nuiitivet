"""A keyboard focus scrolls the focused widget on screen; a pointer focus does not."""

from __future__ import annotations

from typing import Any

from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.material.selection_controls import Checkbox, RadioButton
from nuiitivet.material.text_fields import TextField
from nuiitivet.observable import State
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.interaction import FocusNode, InteractionHostMixin

VIEWPORT = 100
COUNT = 10
# Room around the content for the first and last widget's focus ring.
PAD = 20


def _checkboxes() -> list[Checkbox]:
    return [Checkbox(key=f"cb-{i}") for i in range(COUNT)]


def _scroller(child: Widget) -> VerticalScrollable:
    return VerticalScrollable(child, width=VIEWPORT, height=VIEWPORT)


def _rect(widget: Widget) -> tuple[float, float, float, float]:
    rect = widget.global_visual_rect
    assert rect is not None
    x, y, w, h = rect
    return (float(x), float(y), float(w), float(h))


def _painted_rect(widget: Widget) -> tuple[float, float, float, float]:
    """The widget's rect widened by its paint outsets: what it draws, its focus ring included."""
    x, y, w, h = _rect(widget)
    left, top, right, bottom = widget.paint_outsets()
    return (x - left, y - top, w + left + right, h + top + bottom)


def _inside(widget: Widget, region: Widget) -> bool:
    x, y, w, h = _rect(widget)
    rx, ry, rw, rh = _rect(region)
    return rx <= x and x + w <= rx + rw and ry <= y and y + h <= ry + rh


def _painted_inside_vertically(widget: Widget, region: Widget) -> bool:
    _x, y, _w, h = _painted_rect(widget)
    _rx, ry, _rw, rh = _rect(region)
    return ry <= y and y + h <= ry + rh


def _focus(widget: InteractionHostMixin) -> FocusNode:
    node = widget.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    return node


def _offset(scroller: VerticalScrollable) -> float:
    return float(scroller.scroll_metrics()["offset"])


def test_tab_onto_a_widget_below_the_view_scrolls_it_in_by_the_least_distance(nuiitivet_app: Any) -> None:
    boxes = _checkboxes()
    scroller = _scroller(Column(boxes))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))
    first_hidden = next(box for box in boxes if not _inside(box, scroller))

    for _ in range(boxes.index(first_hidden) + 1):
        app.key("tab")

    assert first_hidden.state.focused
    assert _inside(first_hidden, scroller)
    # The least distance: the bottom edge of what the widget paints lands on the viewport's.
    painted = _painted_rect(first_hidden)
    assert painted[1] + painted[3] == _rect(scroller)[1] + VIEWPORT


def test_tab_onto_a_widget_below_the_view_keeps_its_focus_ring_in_view(nuiitivet_app: Any) -> None:
    boxes = _checkboxes()
    scroller = _scroller(Column(boxes, padding=PAD))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))
    first_hidden = next(box for box in boxes if not _inside(box, scroller))
    assert first_hidden.paint_outsets()[3] > 0

    for _ in range(boxes.index(first_hidden) + 1):
        app.key("tab")

    assert first_hidden.should_show_focus_ring
    assert _painted_inside_vertically(first_hidden, scroller)


def test_shift_tab_onto_a_widget_above_the_view_keeps_its_focus_ring_in_view(nuiitivet_app: Any) -> None:
    boxes = _checkboxes()
    scroller = _scroller(Column(boxes, padding=PAD))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))
    app.key("tab")
    app.key("tab")
    scroller.scroll_to_end()
    app.settle()
    assert not _inside(boxes[0], scroller)
    assert boxes[0].paint_outsets()[1] > 0

    app.key("tab", ["shift"])

    assert boxes[0].should_show_focus_ring
    assert _painted_inside_vertically(boxes[0], scroller)


def test_tab_onto_a_visible_widget_moves_nothing(nuiitivet_app: Any) -> None:
    boxes = _checkboxes()
    scroller = _scroller(Column(boxes))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))

    app.key("tab")

    assert boxes[0].state.focused
    assert _offset(scroller) == 0.0


def test_request_focus_from_app_code_scrolls_the_same_way(nuiitivet_app: Any) -> None:
    boxes = _checkboxes()
    scroller = _scroller(Column(boxes))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))

    _focus(boxes[-1]).request_focus()
    app.settle()

    assert _inside(boxes[-1], scroller)


def test_request_focus_on_the_focused_widget_scrolled_away_brings_it_back(nuiitivet_app: Any) -> None:
    boxes = _checkboxes()
    scroller = _scroller(Column(boxes))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))
    app.key("tab")
    scroller.scroll_to_end()
    app.settle()
    assert not _inside(boxes[0], scroller)

    _focus(boxes[0]).request_focus()
    app.settle()

    assert _inside(boxes[0], scroller)


def test_a_pointer_focus_on_a_partly_visible_widget_does_not_scroll(nuiitivet_app: Any) -> None:
    boxes = _checkboxes()
    scroller = _scroller(Column(boxes))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))
    partial = next(box for box in boxes if not _inside(box, scroller))
    x, y, w, _h = _rect(partial)

    app.click(x=x + w / 2, y=y + 2)

    assert partial.state.focused
    assert _offset(scroller) == 0.0


def test_a_keyboard_focus_waiting_for_a_frame_is_dropped_by_a_pointer_focus(nuiitivet_app: Any) -> None:
    boxes = _checkboxes()
    scroller = _scroller(Column(boxes))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))

    _focus(boxes[-1]).request_focus()
    boxes[0].request_focus_from_pointer()
    app.settle()

    assert boxes[0].state.focused
    assert _offset(scroller) == 0.0


def test_nested_viewports_both_scroll_to_show_the_widget(nuiitivet_app: Any) -> None:
    boxes = _checkboxes()
    inner = _scroller(Column(boxes))
    outer = _scroller(Column([Container(width=VIEWPORT, height=2 * VIEWPORT), inner]))
    app = nuiitivet_app(outer, size=(VIEWPORT, VIEWPORT))

    _focus(boxes[-1]).request_focus()
    app.settle()

    assert _inside(inner, outer)
    assert _inside(boxes[-1], inner)


class _FocusOnMount(Checkbox):
    """A checkbox that takes the keyboard focus as soon as it is mounted, before any layout."""

    def on_mount(self) -> None:
        super().on_mount()
        assert self.layout_rect is None
        _focus(self).request_focus()


def test_a_widget_focused_before_its_first_layout_is_revealed_after_it(nuiitivet_app: Any) -> None:
    boxes: list[Checkbox] = [*_checkboxes(), _FocusOnMount(key="late")]
    scroller = _scroller(Column(boxes))
    nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))

    assert boxes[-1].state.focused
    assert _inside(boxes[-1], scroller)


def test_holding_an_arrow_key_in_a_roving_group_keeps_the_member_on_screen(nuiitivet_app: Any) -> None:
    selected = State(0)
    radios = [RadioButton(i, group=selected, key=f"radio-{i}") for i in range(COUNT)]
    scroller = _scroller(Column(radios))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))
    app.key("tab")

    for index in range(1, COUNT):
        app.key("down")
        assert radios[index].state.focused
        assert _inside(radios[index], scroller), f"radio {index} left the viewport"


def test_a_widget_longer_than_the_viewport_shows_its_start_edge(nuiitivet_app: Any) -> None:
    tall = Checkbox(key="tall", padding=(0, VIEWPORT))
    scroller = _scroller(Column([Container(width=VIEWPORT, height=2 * VIEWPORT), tall]))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))
    assert _rect(tall)[3] > VIEWPORT

    _focus(tall).request_focus()
    app.settle()

    assert _painted_rect(tall)[1] == _rect(scroller)[1]


def test_a_widget_that_fits_but_whose_focus_ring_does_not_stays_whole(nuiitivet_app: Any) -> None:
    near = Checkbox(key="near", padding=(0, 28))
    scroller = _scroller(Column([Container(width=VIEWPORT, height=VIEWPORT), near]))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))
    _x, _y, _w, height = _rect(near)
    _x, _y, _w, painted_height = _painted_rect(near)
    assert height <= VIEWPORT < painted_height

    _focus(near).request_focus()
    app.settle()

    assert _inside(near, scroller)


async def test_a_press_on_a_text_field_beside_its_text_is_a_pointer_focus(nuiitivet_app: Any) -> None:
    field = TextField(value="x", width=VIEWPORT)
    scroller = _scroller(Column([Container(width=VIEWPORT, height=VIEWPORT - 20), field]))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))
    x, y, _w, _h = _rect(field)
    text_x, _y, _w, _h = _rect(field._editable)
    assert x + 4 < text_x

    app.click(x=x + 4, y=y + 4)
    await app.idle()

    assert field._editable.state.focused
    assert field._editable.is_focus_from_pointer
    assert _offset(scroller) == 0.0


def test_a_widget_that_already_covers_the_viewport_moves_nothing(nuiitivet_app: Any) -> None:
    tall = Checkbox(key="tall", padding=(0, VIEWPORT))
    scroller = _scroller(Column([tall, Container(width=VIEWPORT, height=VIEWPORT)]))
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))
    scroller.scroll_to(VIEWPORT / 2)
    app.settle()

    _focus(tall).request_focus()
    app.settle()

    assert _offset(scroller) == VIEWPORT / 2


def test_an_inner_viewport_taller_than_the_outer_one_still_shows_the_widget(nuiitivet_app: Any) -> None:
    boxes = _checkboxes()
    inner = VerticalScrollable(Column(boxes), width=VIEWPORT, height=3 * VIEWPORT)
    outer = _scroller(Column([Container(width=VIEWPORT, height=VIEWPORT), inner]))
    app = nuiitivet_app(outer, size=(VIEWPORT, VIEWPORT))

    _focus(boxes[-1]).request_focus()
    app.settle()

    assert _inside(boxes[-1], outer)
