from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.widget import Widget
from nuiitivet.modifiers.focus import focusable
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.interaction import FocusNode, FocusSource, InteractionRegion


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

    app = App(Window(content=root))._main_window
    app.app._build_windows()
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

    app = App(Window(content=root))._main_window
    app.app._build_windows()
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

    app = App(Window(content=root))._main_window
    app.app._build_windows()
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

    app = App(Window(content=parent))._main_window
    app.app._build_windows()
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


# --- handlers added to an existing node ----------------------------------------


def _record(sink, name, result):
    def handler(key, modifier_keys):
        sink.append((name, key))
        return result

    return handler


def test_added_key_handlers_run_after_the_nodes_own_in_the_order_added():
    calls = []
    node = FocusNode(on_key=_record(calls, "own", False))
    node.add_key_handler(_record(calls, "first", False))
    node.add_key_handler(_record(calls, "second", False))

    assert node.handle_key_event("a", 0) is False
    assert calls == [("own", "a"), ("first", "a"), ("second", "a")]


def test_an_added_key_handler_that_consumes_stops_the_ones_after_it_and_the_parent():
    calls = []
    parent_keys = []
    child = TestWidget().modifier(focusable())
    parent = Box().modifier(focusable(on_key=_record(parent_keys, "parent", True)))
    parent.add_child(child)
    node = child.get_node(FocusNode)
    node.add_key_handler(_record(calls, "first", True))
    node.add_key_handler(_record(calls, "second", True))

    assert node.handle_key_event("a", 0) is True
    assert calls == [("first", "a")]
    assert parent_keys == []


def test_a_key_the_nodes_own_handler_consumes_reaches_no_added_handler():
    calls = []
    node = FocusNode(on_key=_record(calls, "own", True))
    node.add_key_handler(_record(calls, "added", True))

    assert node.handle_key_event("space", 0) is True
    assert calls == [("own", "space")]


def test_added_key_up_handlers_run_after_the_nodes_own_and_stop_on_consume():
    calls = []
    node = FocusNode(on_key_up=_record(calls, "own", False))
    node.add_key_up_handler(_record(calls, "first", True))
    node.add_key_up_handler(_record(calls, "second", True))

    assert node.handle_key_release_event("a", 0) is True
    assert calls == [("own", "a"), ("first", "a")]


def test_added_focus_change_listeners_run_after_the_nodes_own():
    calls = []
    node = FocusNode(on_focus_change=lambda focused, source: calls.append(("own", focused)))
    node.add_focus_change_listener(lambda focused, source: calls.append(("added", focused)))
    host = InteractionRegion(TestWidget())
    host.add_node(node)

    node._set_focused(True, FocusSource.KEYBOARD)
    node.notify_focus_source(FocusSource.POINTER)
    node._set_focused(False)

    assert calls == [
        ("own", True),
        ("added", True),
        ("own", True),
        ("added", True),
        ("own", False),
        ("added", False),
    ]


def test_a_removed_handler_is_not_called_and_adding_twice_keeps_one():
    calls = []
    node = FocusNode()
    host = InteractionRegion(TestWidget())
    host.add_node(node)
    key = _record(calls, "key", False)
    key_up = _record(calls, "key_up", False)

    def focus(focused, source):
        calls.append(("focus", focused))

    for _ in range(2):
        node.add_key_handler(key)
        node.add_key_up_handler(key_up)
        node.add_focus_change_listener(focus)
    node.handle_key_event("a", 0)
    node.handle_key_release_event("a", 0)
    node._set_focused(True)
    assert calls == [("key", "a"), ("key_up", "a"), ("focus", True)]

    calls.clear()
    node.remove_key_handler(key)
    node.remove_key_up_handler(key_up)
    node.remove_focus_change_listener(focus)
    node.remove_key_handler(key)  # absent: does nothing
    node.handle_key_event("a", 0)
    node.handle_key_release_event("a", 0)
    node._set_focused(False)
    assert calls == []
