"""Tests for the focusable() modifier on widgets that already hold a FocusNode."""

from __future__ import annotations

from nuiitivet.layout.column import Column
from nuiitivet.modifiers.focus import focusable
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.clickable import Clickable
from nuiitivet.widgets.interaction import FocusNode, FocusSource, InteractionRegion, KeyHandler


class _Leaf(Widget):
    def paint(self, canvas, x, y, w, h):  # pragma: no cover - never painted
        pass


class _DummyApp:
    def invalidate(self, immediate: bool = False) -> None:
        del immediate


class _SpaceClickable(Clickable):
    """A Clickable whose own key handler consumes Space."""

    def __init__(self, sink: list[str]) -> None:
        self._sink = sink
        super().__init__(child=_Leaf())

    def _create_focus_node(self) -> FocusNode:
        return FocusNode(traversable=self._traversable, on_key=self._own_key)

    def _own_key(self, key: str, modifier_keys: int) -> bool:
        self._sink.append(f"own:{key}")
        return key == "space"


def _node(widget: Widget) -> FocusNode:
    assert isinstance(widget, (Clickable, InteractionRegion))
    node = widget.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    return node


def _keys(sink: list[str], label: str, result: bool) -> KeyHandler:
    """A key handler that appends ``label:key`` to ``sink`` and returns ``result``."""

    def handler(key: str, _modifier_keys: int) -> bool:
        sink.append(f"{label}:{key}")
        return result

    return handler


def _mounted(root: Widget) -> Window:
    window = App(Window(content=root)).main_window
    window.root.mount(window)
    return window


def test_on_key_on_a_clickable_hears_a_pressed_key() -> None:
    heard: list[str] = []
    clickable = Clickable(child=_Leaf())
    result = clickable.modifier(focusable(on_key=_keys(heard, "app", True)))
    window = _mounted(Column([result]))

    _node(clickable).request_focus()
    window._dispatch_key_press("a")

    assert heard == ["app:a"]
    window.root.unmount()


def test_focusable_on_a_clickable_keeps_one_tab_stop() -> None:
    clickable = Clickable(child=_Leaf())
    result = clickable.modifier(focusable(on_key=lambda _key, _mods: False))
    window = _mounted(Column([result]))

    assert result is clickable
    assert window._collect_focus_nodes() == [_node(clickable)]
    window.root.unmount()


def test_a_host_built_without_focus_is_wrapped_and_left_without_a_node() -> None:
    clickable = Clickable(child=_Leaf(), focusable=False, traversable=False)

    result = clickable.modifier(focusable(on_key=lambda _key, _mods: False))

    assert isinstance(result, InteractionRegion)
    assert result is not clickable
    assert clickable.get_node(FocusNode) is None
    assert isinstance(result.get_node(FocusNode), FocusNode)


def test_the_widgets_own_key_handling_runs_first() -> None:
    calls: list[str] = []
    widget = _SpaceClickable(calls)
    widget.modifier(focusable(on_key=_keys(calls, "app", False)))
    node = _node(widget)

    node.handle_key_event("space", 0)
    node.handle_key_event("a", 0)

    assert calls == ["own:space", "own:a", "app:a"]


def test_focus_change_and_key_up_on_a_clickable_are_heard() -> None:
    focus: list[bool] = []
    released: list[str] = []
    clickable = Clickable(child=_Leaf())
    clickable.modifier(
        focusable(
            on_focus_change=lambda focused, _source: focus.append(focused),
            on_key_up=_keys(released, "up", True),
        )
    )
    node = _node(clickable)

    node._set_focused(True, FocusSource.KEYBOARD)
    node.handle_key_release_event("a", 0)

    assert focus == [True]
    assert released == ["up:a"]


def test_applying_it_again_replaces_a_handler_of_the_same_kind() -> None:
    calls: list[str] = []
    clickable = Clickable(child=_Leaf())
    clickable.modifier(focusable(on_key=_keys(calls, "first", False)))
    clickable.modifier(focusable(on_key=_keys(calls, "second", False)))

    _node(clickable).handle_key_event("a", 0)

    assert calls == ["second:a"]


def test_applying_it_again_keeps_the_handlers_of_kinds_not_given() -> None:
    calls: list[str] = []
    region = _Leaf().modifier(
        focusable(on_focus_change=lambda focused, _source: calls.append(f"focus:{focused}"))
        | focusable(on_key=_keys(calls, "key", False))
    )
    node = _node(region)

    node._set_focused(True, FocusSource.KEYBOARD)
    node.handle_key_event("a", 0)

    assert calls == ["focus:True", "key:a"]


def test_an_unmount_takes_the_handlers_off_and_a_mount_puts_them_back() -> None:
    calls: list[str] = []
    clickable = Clickable(child=_Leaf())
    clickable.modifier(
        focusable(
            on_focus_change=lambda focused, _source: calls.append(f"focus:{focused}"),
            on_key=_keys(calls, "key", False),
            on_key_up=_keys(calls, "up", False),
        )
    )
    node = _node(clickable)
    app = _DummyApp()

    clickable.mount(app)
    clickable.unmount()
    node.handle_key_event("a", 0)
    node.handle_key_release_event("a", 0)
    node._set_focused(True, FocusSource.KEYBOARD)
    node._set_focused(False)
    assert calls == []

    clickable.mount(app)
    node.handle_key_event("b", 0)
    node.handle_key_release_event("b", 0)
    node._set_focused(True, FocusSource.KEYBOARD)
    assert calls == ["key:b", "up:b", "focus:True"]
    clickable.unmount()


def test_a_widget_unmounted_while_focused_still_reports_the_focus_leaving() -> None:
    calls: list[str] = []
    clickable = Clickable(child=_Leaf())
    clickable.modifier(
        focusable(
            on_focus_change=lambda focused, _source: calls.append(f"focus:{focused}"),
            on_key=_keys(calls, "key", False),
        )
    )
    node = _node(clickable)
    clickable.mount(_DummyApp())
    node._set_focused(True, FocusSource.KEYBOARD)

    clickable.unmount()
    node.handle_key_event("a", 0)
    node._set_focused(False)
    node._set_focused(True, FocusSource.KEYBOARD)

    assert calls == ["focus:True", "focus:False"]


def test_a_window_dropping_the_focus_of_a_removed_widget_reports_it() -> None:
    calls: list[bool] = []
    clickable = Clickable(child=_Leaf())
    result = clickable.modifier(focusable(on_focus_change=lambda focused, _source: calls.append(focused)))
    column = Column([result])
    window = _mounted(column)
    _node(clickable).request_focus()

    column.remove_child(result)
    window._release_focus_if_blocked()

    assert calls == [True, False]
    window.root.unmount()


def test_focusable_on_text_field_reuses_editable_focus_node():
    """Issue #1364: focusable() on a TextField attaches to EditableText with one Tab stop."""
    from nuiitivet.material.text_fields import TextField
    from nuiitivet.widgets.interaction import FocusNode, FocusSource

    events: list[tuple[bool, FocusSource]] = []
    field = TextField(label="Name")
    result = field.modifier(focusable(on_focus_change=lambda f, s: events.append((f, s))))

    assert result is field
    assert field.get_node(FocusNode) is None
    editable_node = field._editable.get_node(FocusNode)
    assert isinstance(editable_node, FocusNode)

    editable_node._set_focused(True, source=FocusSource.KEYBOARD)
    assert events == [(True, FocusSource.KEYBOARD)]


def test_tooltip_on_text_field_reuses_editable_focus_node():
    """Issue #1364: tooltip() on a TextField does not add a second FocusNode."""
    from nuiitivet.material.text_fields import TextField
    from nuiitivet.material.text import Text
    from nuiitivet.modifiers.tooltip import tooltip
    from nuiitivet.widgets.interaction import FocusNode, FocusSource

    field = TextField(label="Email")
    wrapped = field.modifier(tooltip(Text("Enter your email"), show_delay=0.0))

    assert field.get_node(FocusNode) is None
    editable_node = field._editable.get_node(FocusNode)
    assert isinstance(editable_node, FocusNode)

    editable_node._set_focused(True, source=FocusSource.KEYBOARD)
    assert wrapped._is_focused is True
    editable_node._set_focused(False, source=FocusSource.KEYBOARD)
    assert wrapped._is_focused is False
    wrapped.on_unmount()
