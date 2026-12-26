import logging
from typing import Any, Iterator, cast

import pytest

from nuiitivet.common.logging_once import _clear_log_once_keys_for_tests

from nuiitivet.input.pointer import PointerEventType
from nuiitivet.layout.column import Column
from nuiitivet.layout.for_each import ForEach
from nuiitivet.layout.row import Row
from nuiitivet.material.lists import ListGroup, ListItem, SingleSelection
from nuiitivet.material.selection_controls import RadioButton
from nuiitivet.modifiers.semantics import semantics
from nuiitivet.observable import State
from nuiitivet.testing import mount
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.semantics import SemanticsRole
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


# --- the warning for radios no radio group holds -------------------------------


@pytest.fixture
def warnings(caplog: pytest.LogCaptureFixture) -> Iterator[Any]:
    """Return the messages logged so far about radios without a radio group."""
    _clear_log_once_keys_for_tests()
    with caplog.at_level(logging.WARNING):
        yield lambda: [r.getMessage() for r in caplog.records if "radio group" in r.getMessage()]
    _clear_log_once_keys_for_tests()


class _SizeScreen(ComposableWidget):
    def __init__(self, group: State[str], options: tuple[str, ...]) -> None:
        super().__init__()
        self._group = group
        self._options = options

    def build(self) -> Widget:
        return Column([Row([RadioButton(option, group=self._group)]) for option in self._options])


def test_radios_no_radio_group_holds_are_warned_of_once_with_the_fix(nuiitivet_app: Any, warnings: Any) -> None:
    nuiitivet_app(_SizeScreen(State("small"), ("small", "medium", "large")), size=(200, 200))

    (message,) = warnings()
    assert message.startswith("RadioButton('small') and RadioButton('medium') in _SizeScreen share a group")
    assert ".modifier(nv.semantics(role=nv.SemanticsRole.RADIO_GROUP))" in message


class _OneRadio(ComposableWidget):
    def __init__(self, group: State[str], option: str) -> None:
        super().__init__()
        self._group = group
        self._option = option

    def build(self) -> Widget:
        return Row([RadioButton(self._option, group=self._group)])


class _RowScreen(ComposableWidget):
    def build(self) -> Widget:
        group = State("a")
        return Column([_OneRadio(group, "a"), _OneRadio(group, "b")])


class _ForEachScreen(ComposableWidget):
    def build(self) -> Widget:
        group = State("a")
        return Column([ForEach(["a", "b"], lambda option, _index: RadioButton(option, group=group))])


def test_the_warning_names_the_composable_that_holds_both_radios(nuiitivet_app: Any, warnings: Any) -> None:
    nuiitivet_app(Column([_RowScreen(), _ForEachScreen()]), size=(200, 200))

    # Not the row that holds one radio, nor a composable of the framework.
    assert [message.split(" share")[0].split(" in ")[1] for message in warnings()] == ["_RowScreen", "_ForEachScreen"]


def test_radios_a_radio_group_holds_are_not_warned_of(nuiitivet_app: Any, warnings: Any) -> None:
    screen = _SizeScreen(State("small"), ("small", "large"))
    nuiitivet_app(Column([screen.modifier(semantics(role=SemanticsRole.RADIO_GROUP))]), size=(200, 200))

    assert warnings() == []


def test_the_rows_of_a_single_selection_list_are_not_warned_of(nuiitivet_app: Any, warnings: Any) -> None:
    rows = [ListItem("Chime", value="chime"), ListItem("Bell", value="bell")]
    nuiitivet_app(ListGroup(rows, selection=SingleSelection(State("chime"))), size=(200, 200))

    assert warnings() == []


def test_a_radio_alone_in_its_group_is_not_warned_of(nuiitivet_app: Any, warnings: Any) -> None:
    nuiitivet_app(
        Column([RadioButton("a", group=State("a")), RadioButton("b", group=State("a"))]),
        size=(200, 200),
    )

    assert warnings() == []


def test_a_radio_that_replaces_itself_is_not_warned_of(nuiitivet_app: Any, warnings: Any) -> None:
    group = State("a")
    nuiitivet_app(Column([RadioButton("a", group=group), RadioButton("a", group=group)]), size=(200, 200))

    assert warnings() == []


def test_a_radio_that_left_the_screen_is_not_counted(nuiitivet_app: Any, warnings: Any) -> None:
    group = State("a")
    first, second = RadioButton("a", group=group), RadioButton("b", group=group)
    column = Column([first])
    nuiitivet_app(column, size=(200, 200))
    column.remove_child(first)
    column.add_child(second)

    assert second.parent is column
    assert warnings() == []


def test_a_browser_is_not_warned_of_radios_it_never_reads(
    nuiitivet_app: Any, warnings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("nuiitivet.material.selection_controls.is_web", lambda: True)
    nuiitivet_app(_SizeScreen(State("small"), ("small", "large")), size=(200, 200))

    assert warnings() == []
