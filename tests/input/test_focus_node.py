from typing import Callable, Optional

from nuiitivet.layout.column import Column
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.widget import Widget
from nuiitivet.modifiers.focus import focusable
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.interaction import FocusNode, InteractionHostMixin, InteractionRegion


class TestWidget(Widget):
    __test__ = False

    def paint(self, canvas, x, y, w, h):
        pass


def test_focus_node_creation():
    w = TestWidget().modifier(focusable())
    assert isinstance(w, InteractionRegion)
    node = w.get_node(FocusNode)
    assert isinstance(node, FocusNode)


def test_focus_request_and_state():
    root = Box(width=100, height=100)
    child = TestWidget().modifier(focusable())
    root.add_child(child)

    app = App(Window(content=root)).main_window
    # Mount the App root to ensure focus traversal sees the full tree.
    app.root.mount(app)

    node = child.get_node(FocusNode)
    assert not node.state.focused

    node.request_focus()
    assert node.state.focused
    assert app._focused_node is node

    app.root.unmount()


def test_focus_traversal():
    child1 = TestWidget().modifier(focusable())
    child2 = TestWidget().modifier(focusable())
    root = Box()
    root.add_child(child1)
    root.add_child(child2)

    app = App(Window(content=root)).main_window
    app.root.mount(app)

    node1 = child1.get_node(FocusNode)
    node2 = child2.get_node(FocusNode)

    # Initial state
    assert not node1.state.focused
    assert not node2.state.focused

    # Tab -> Focus first
    app._dispatch_key_press("tab")
    assert node1.state.focused
    assert not node2.state.focused

    # Tab -> Focus second
    app._dispatch_key_press("tab")
    assert not node1.state.focused
    assert node2.state.focused

    # Tab -> Wrap around to first
    app._dispatch_key_press("tab")
    assert node1.state.focused
    assert not node2.state.focused

    app.root.unmount()


def test_key_event_routing():
    received_keys = []

    def on_key(key, modifier_keys):
        received_keys.append(key)
        return True

    child = TestWidget().modifier(focusable(on_key=on_key))
    root = Box()
    root.add_child(child)

    app = App(Window(content=root)).main_window
    app.root.mount(app)

    node = child.get_node(FocusNode)
    node.request_focus()

    app._dispatch_key_press("a")
    assert received_keys == ["a"]

    app.root.unmount()


def test_key_event_bubbling():
    child_keys = []
    parent_keys = []

    def on_child_key(key, modifier_keys):
        child_keys.append(key)
        return False  # Bubble up

    def on_parent_key(key, modifier_keys):
        parent_keys.append(key)
        return True  # Handle it

    # Structure: Parent(Focusable) -> Child(Focusable)
    # Note: InteractionRegion wraps the widget.
    # To test bubbling, we need nested InteractionRegions.

    child = TestWidget().modifier(focusable(on_key=on_child_key))
    parent = Box().modifier(focusable(on_key=on_parent_key))
    parent.add_child(child)

    app = App(Window(content=parent)).main_window
    app.root.mount(app)

    child_node = child.get_node(FocusNode)
    parent.get_node(FocusNode)

    # Focus child
    child_node.request_focus()
    assert child_node.state.focused

    # Dispatch key
    app._dispatch_key_press("b")

    assert child_keys == ["b"]
    assert parent_keys == ["b"]

    app.root.unmount()


class _Group(InteractionHostMixin, Column):
    """A column whose focus node, no Tab stop, records where the focus is when it hears it arrive or leave."""

    def __init__(self, children, heard: list, on_leave: Optional[Callable[[], None]] = None) -> None:
        super().__init__(children)
        self._heard = heard
        self._on_leave = on_leave
        self.add_node(FocusNode(traversable=False, on_focus_within_change=self._within))

    def _within(self, within: bool) -> None:
        window = self._app
        self._heard.append((within, window._focused_node.owner if window._focused_node else None))
        if not within and self._on_leave is not None:
            self._on_leave()


def test_a_node_hears_the_focus_enter_and_leave_its_subtree_after_the_move():
    heard: list = []
    inside_a = TestWidget().modifier(focusable())
    inside_b = TestWidget().modifier(focusable())
    outside = TestWidget().modifier(focusable())
    group = _Group([inside_a, inside_b], heard)
    root = Column([group, outside])

    app = App(Window(content=root)).main_window
    app.root.mount(app)

    inside_a.get_node(FocusNode).request_focus()
    assert heard == [(True, inside_a)]

    # A move inside the subtree is neither an arrival nor a departure.
    inside_b.get_node(FocusNode).request_focus()
    assert heard == [(True, inside_a)]

    # The handler reads the node the focus went to.
    outside.get_node(FocusNode).request_focus()
    assert heard == [(True, inside_a), (False, outside)]

    app.request_focus(None)
    assert heard == [(True, inside_a), (False, outside)]

    app.root.unmount()


def test_a_released_focus_is_heard_leaving_the_subtree():
    heard: list = []
    inside = TestWidget().modifier(focusable())
    group = _Group([inside], heard)

    app = App(Window(content=Column([group]))).main_window
    app.root.mount(app)

    node = inside.get_node(FocusNode)
    node.request_focus()
    node.release_focus()

    assert app._focused_node is None
    assert heard == [(True, inside), (False, None)]

    app.root.unmount()


def test_a_handler_that_moves_the_focus_on_ends_the_announcement():
    outer_heard: list = []
    inner_heard: list = []
    inside_inner = TestWidget().modifier(focusable())
    beside_inner = TestWidget().modifier(focusable())
    outside = TestWidget().modifier(focusable())

    def refocus_beside() -> None:
        beside_inner.get_node(FocusNode).request_focus()

    inner = _Group([inside_inner], inner_heard, on_leave=refocus_beside)
    outer = _Group([inner, beside_inner], outer_heard)
    root = Column([outer, outside])

    app = App(Window(content=root)).main_window
    app.root.mount(app)

    inside_inner.get_node(FocusNode).request_focus()
    outer_heard.clear()

    # The inner group sends the focus back into the outer group as it leaves:
    # the outer group never hears that the focus left it.
    outside.get_node(FocusNode).request_focus()
    assert app._focused_node is beside_inner.get_node(FocusNode)
    assert inner_heard[-1] == (False, outside)
    assert all(within for within, _ in outer_heard)

    app.root.unmount()
