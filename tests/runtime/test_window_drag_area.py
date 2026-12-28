"""A custom header's drag keeps measuring the pointer's own travel while the window moves."""

from nuiitivet.input.codes import BUTTON_LEFT
from nuiitivet.input.pointer import PointerEvent, PointerEventType
from nuiitivet.layout.container import Container
from nuiitivet.runtime.app import App
from nuiitivet.runtime.chrome import CustomChrome
from nuiitivet.runtime.title_bar import WindowDragArea
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.interaction import DraggableNode


def _event(event_type: PointerEventType, x: float, y: float) -> PointerEvent:
    return PointerEvent.mouse_event(1, event_type, x, y, button=BUTTON_LEFT)


def test_a_window_move_is_left_out_of_the_next_delta() -> None:
    deltas: list[tuple[float, float]] = []
    area = WindowDragArea(child=Widget(), on_drag=lambda dx, dy: deltas.append((dx, dy)))
    node = area.get_node(DraggableNode)
    assert isinstance(node, DraggableNode)

    node.activate(_event(PointerEventType.PRESS, 10.0, 10.0))
    node.handle_pointer_event(_event(PointerEventType.MOVE, 15.0, 13.0))
    # The window followed the drag by (5, 3), so the pointer is back at (10, 10)
    # relative to it; it then travels by (2, 1).
    area.notify_window_moved(5.0, 3.0)
    node.handle_pointer_event(_event(PointerEventType.MOVE, 12.0, 11.0))

    assert deltas == [(5.0, 3.0), (2.0, 1.0)]


def test_shift_drag_origin_does_nothing_without_a_drag() -> None:
    deltas: list[tuple[float, float]] = []
    node = DraggableNode(on_drag_update=lambda event, dx, dy: deltas.append((dx, dy)))

    node.shift_drag_origin(4.0, 4.0)
    node.activate(_event(PointerEventType.PRESS, 0.0, 0.0))
    node.handle_pointer_event(_event(PointerEventType.MOVE, 1.0, 1.0))

    assert deltas == [(1.0, 1.0)]


def test_a_header_that_would_fill_the_window_takes_the_height_of_its_content() -> None:
    header = Container(Container(width=20, height=32), width="wt", height="wt")
    app = App(Window(content=Container(), width=300, height=300, chrome=CustomChrome(header=header)))
    app._build_windows()
    app.windows[0].root.layout(300, 300)

    assert header.layout_rect == (0, 0, 300, 32)
