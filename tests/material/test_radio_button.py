from typing import Any, cast

import pytest

from nuiitivet.input.pointer import PointerEventType
from nuiitivet.layout.column import Column
from nuiitivet.layout.row import Row
from nuiitivet.material.selection_controls import RadioButton
from nuiitivet.observable import State
from nuiitivet.testing import mount
from nuiitivet.widgets.box import Box
from tests.helpers.pointer import send_pointer_event_for_test


def _click(widget) -> None:
    assert send_pointer_event_for_test(widget, PointerEventType.PRESS) is True
    assert send_pointer_event_for_test(widget, PointerEventType.RELEASE) is True


def test_a_radio_button_needs_a_state_for_its_group() -> None:
    radio_ctor = cast(Any, RadioButton)

    with pytest.raises(TypeError):
        radio_ctor("a")
    with pytest.raises(TypeError):
        radio_ctor("a", group="a")


def test_a_click_selects_the_radio_and_calls_on_select() -> None:
    size = State("small")
    selected: list[object] = []
    small = RadioButton("small", group=size, on_select=selected.append)
    large = RadioButton(option="large", group=size, on_select=selected.append)
    assert (large.option, large.value) == ("large", False)

    _click(large)

    assert size.value == "large"
    assert selected == ["large"]

    _click(large)
    assert selected == ["large"], "a click on the selected radio is no new selection"
    assert small is not None


def test_radios_sharing_a_state_form_a_group_with_no_ancestor(nuiitivet_app: Any) -> None:
    size = State("small")
    small = RadioButton("small", group=size)
    large = RadioButton("large", group=size, key="large")
    app = nuiitivet_app(
        Column([Row([small, Box(width=10, height=10)]), Box(child=Row([large]))]),
        size=(200, 200),
    )
    assert (small.value, large.value) == (True, False)

    app.click(key="large")
    assert (small.value, large.value) == (False, True)

    size.value = "small"
    assert (small.value, large.value) == (True, False)


def test_a_radio_selected_when_it_mounts_shows_its_dot_at_once(nuiitivet_app: Any) -> None:
    group = State("a")
    radios = [RadioButton("a", group=group), RadioButton("b", group=group)]
    nuiitivet_app(Column(radios), size=(200, 200))

    assert radios[0]._get_selection_progress() == 1.0
    assert radios[1]._get_selection_progress() == 0.0


def test_an_arrow_key_on_a_radio_alone_in_its_group_is_left_to_the_ancestors(nuiitivet_app: Any) -> None:
    radio = RadioButton("a", group=State("a"))
    nuiitivet_app(Column([radio]), size=(200, 200))

    assert radio.on_key_event("down") is False


def test_an_arrow_key_under_a_host_with_no_window_moves_nothing() -> None:
    group = State("a")
    radios = [RadioButton("a", group=group), RadioButton("b", group=group)]
    with mount(Column(radios)) as host:
        host.layout(200, 200)

        assert radios[0].on_key_event("down") is False
        assert group.value == "a"


def test_on_select_takes_a_callback_typed_by_the_option() -> None:
    size = State("small")
    picked: list[str] = []

    def pick(value: str) -> None:
        picked.append(value)

    large = RadioButton("large", group=size, on_select=pick)
    _click(large)

    assert picked == ["large"]


def test_a_remounted_radio_follows_its_group_again() -> None:
    group = State("a")
    radio = RadioButton("b", group=group)
    with mount(radio) as host:
        host.layout(100, 100)
    group.value = "b"
    with mount(radio) as host:
        host.layout(100, 100)
        assert radio.value is True  # picked up while it was detached
        group.value = "a"
        assert radio.value is False
