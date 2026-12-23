"""A control disabled while it holds the focus: where the focus goes."""

from __future__ import annotations

from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.material.button_group import GroupButton, StandardButtonGroup
from nuiitivet.material.buttons import Button
from nuiitivet.material.lists import ListGroup, ListItem
from nuiitivet.material.menu import Menu, MenuItem
from nuiitivet.material.text import Text
from nuiitivet.modifiers.popup import popup
from nuiitivet.observable import State
from nuiitivet.widgets.interaction import FocusNode


def _focus_node(widget) -> FocusNode:
    node = widget.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    return node


def _open_popup_menu(nuiitivet_app, items: list[MenuItem], dismissed: list[str]):
    is_open: State[bool] = State(False)
    menu = Menu(items=list(items), on_dismiss=lambda: dismissed.append("menu"))
    anchor = Container(width=120, height=40, child=Text("Open")).modifier(popup(menu, is_open=is_open))
    app = nuiitivet_app(Container(padding=16, child=anchor), size=(600, 400))
    is_open.value = True
    app.settle()
    return app, menu


def test_a_menu_item_disabled_while_focused_hands_the_focus_to_the_next_item(nuiitivet_app) -> None:
    items = [MenuItem("New"), MenuItem("Open"), MenuItem("Save"), MenuItem("Exit")]
    dismissed: list[str] = []
    app, menu = _open_popup_menu(nuiitivet_app, items, dismissed)
    app.key("down")
    assert app.window._focused_node is _focus_node(items[1])

    items[1].disabled = True
    app.settle()

    assert app.window._focused_node is _focus_node(items[2])
    assert items[2].should_show_focus_ring
    app.key("down")
    assert app.window._focused_node is _focus_node(items[3])
    assert dismissed == []


def test_the_last_menu_item_disabled_while_focused_hands_the_focus_back(nuiitivet_app) -> None:
    # The move is no Tab past the end: the popup menu stays open.
    items = [MenuItem("New"), MenuItem("Open"), MenuItem("Exit")]
    dismissed: list[str] = []
    app, menu = _open_popup_menu(nuiitivet_app, items, dismissed)
    app.key("up")
    assert app.window._focused_node is _focus_node(items[2])

    items[2].disabled = True
    app.settle()

    assert app.window._focused_node is _focus_node(items[1])
    assert dismissed == []
    assert app.query(label="New") is not None
    app.key("up")
    assert app.window._focused_node is _focus_node(items[0])


def test_the_only_enabled_menu_item_disabled_while_focused_leaves_no_focus(nuiitivet_app) -> None:
    items = [MenuItem("New"), MenuItem("Open", disabled=True)]
    app, menu = _open_popup_menu(nuiitivet_app, items, [])
    app.key("down")
    assert app.window._focused_node is _focus_node(items[0])

    items[0].disabled = True
    app.settle()

    assert app.window._focused_node is None


def test_a_button_in_a_dialog_disabled_while_focused_leaves_no_focus(nuiitivet_app) -> None:
    enabled = State(True)
    first = Button("Cancel", key="cancel")
    second = Button("Delete", disabled=enabled.map(lambda e: not e), key="delete")
    app = nuiitivet_app(Container(padding=16, child=Text("Page")), size=(600, 400))
    app.window.overlay.show(Column([first, second]), backdrop=True)
    app.settle()
    app.key("tab")
    assert app.window._focused_node is _focus_node(second)

    enabled.value = False
    app.settle()

    assert app.window._focused_node is None
    assert not first.state.focused


def test_a_button_group_item_disabled_while_focused_hands_the_focus_on(nuiitivet_app) -> None:
    items = [GroupButton(label="One"), GroupButton(label="Two"), GroupButton(label="Three")]
    app = nuiitivet_app(Column([StandardButtonGroup(items=items)], padding=16), size=(600, 200))
    app.key("tab")
    assert app.window._focused_node is _focus_node(items[0])

    items[0].disabled = True
    app.settle()

    assert app.window._focused_node is _focus_node(items[1])
    assert items[1].should_show_focus_ring
    app.key("right")
    assert app.window._focused_node is _focus_node(items[2])


def test_members_disabled_together_give_the_focus_to_none_of_them(nuiitivet_app, monkeypatch) -> None:
    # Each member disabled in turn must not take the focus for a moment on its way out.
    disabled = State(False)
    items = [GroupButton(label=label, disabled=disabled) for label in ("One", "Two", "Three")]
    app = nuiitivet_app(Column([StandardButtonGroup(items=items)], padding=16), size=(600, 200))
    app.key("tab")
    assert app.window._focused_node is _focus_node(items[0])
    focused: list[object] = []
    request_focus = app.window.request_focus

    def recording_request_focus(node, *args, **kwargs) -> None:
        focused.append(node)
        request_focus(node, *args, **kwargs)

    monkeypatch.setattr(app.window, "request_focus", recording_request_focus)

    disabled.value = True
    app.settle()

    assert app.window._focused_node is None
    assert all(node is None for node in focused)


def test_a_pointer_focus_moves_on_as_a_pointer_focus(nuiitivet_app) -> None:
    # A clicked item showed no focus ring, so the member that takes its focus shows none.
    items = [GroupButton(label="One"), GroupButton(label="Two")]
    app = nuiitivet_app(Column([StandardButtonGroup(items=items)], padding=16), size=(600, 200))
    app.click(label="One")
    assert app.window._focused_node is _focus_node(items[0])
    assert not items[0].should_show_focus_ring

    items[0].disabled = True
    app.settle()

    assert app.window._focused_node is _focus_node(items[1])
    assert not items[1].should_show_focus_ring


def test_a_list_item_disabled_while_focused_hands_the_focus_to_the_next_item(nuiitivet_app) -> None:
    items = [ListItem("Inbox", on_click=lambda: None), ListItem("Sent", on_click=lambda: None)]
    app = nuiitivet_app(Column([ListGroup(items)], padding=16), size=(600, 400))
    app.key("tab")
    assert app.window._focused_node is _focus_node(items[0])

    items[0].disabled = True
    app.settle()

    assert app.window._focused_node is _focus_node(items[1])


def test_a_disabled_text_field_is_skipped_by_tab_and_ignores_typing(nuiitivet_app) -> None:
    from nuiitivet.material.text_fields import TextField
    from nuiitivet.observable import State

    disabled: State[bool] = State(True)
    value: State[str] = State("locked")
    field = TextField(value=value, disabled=disabled)
    after = Button("After")
    app = nuiitivet_app(Column([field, after]), size=(500, 300))
    app.settle()

    app.key("tab")
    app.settle()
    assert app.window._focused_node is _focus_node(after)

    app.type("x", require_handled=False)
    app.settle()
    assert value.value == "locked"

    disabled.value = False
    app.settle()
    app.key("tab", ["shift"])
    app.settle()
    assert app.window._focused_node is not _focus_node(after)
    app.type("!")
    app.settle()
    assert value.value == "locked!"
