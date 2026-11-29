"""A slider whose min_value and max_value are States."""

from unittest.mock import MagicMock

import pytest

from nuiitivet.input.pointer import PointerEventType
from nuiitivet.material.slider import (
    HorizontalCenteredSlider,
    HorizontalRangeSlider,
    HorizontalSlider,
    VerticalCenteredSlider,
    VerticalRangeSlider,
    VerticalSlider,
)
from nuiitivet.observable.value import State
from tests.helpers.pointer import send_pointer_event_for_test


def _mounted(slider):
    slider.set_layout_rect(0, 0, 300, 48)
    slider.mount(MagicMock())
    return slider


def _handle_ratio(slider) -> float:
    """Where the first handle is drawn, as a fraction of the handle's travel."""
    track = slider._input_geometry()
    cx, _cy = slider._handle_centers(track)[0]
    return (cx - track.handle_start) / (track.handle_end - track.handle_start)


def test_the_issue_example_moves_the_handle_and_drags_to_the_new_maximum() -> None:
    value = State(50.0)
    maximum = State(100.0)
    slider = _mounted(HorizontalSlider(value, min_value=0.0, max_value=maximum, width=300))

    maximum.set(1000.0)

    assert _handle_ratio(slider) == pytest.approx(0.05)
    send_pointer_event_for_test(slider, PointerEventType.PRESS, x=299.0, y=24.0)
    assert value.value == pytest.approx(1000.0)


def test_a_range_change_writes_nothing_and_calls_no_on_change() -> None:
    value = State(50.0)
    writes: list[float] = []
    value.subscribe(writes.append)
    called: list[float] = []
    minimum, maximum = State(0.0), State(100.0)
    slider = _mounted(
        HorizontalSlider(value, on_change=called.append, min_value=minimum, max_value=maximum, width=300)
    )

    maximum.set(20.0)
    minimum.set(-500.0)
    maximum.set(1000.0)

    assert value.value == 50.0
    assert writes == []
    assert called == []
    assert slider.value == 50.0


def test_a_shrunk_range_clamps_only_what_is_drawn() -> None:
    value = State(50.0)
    maximum = State(100.0)
    slider = _mounted(HorizontalSlider(value, min_value=0.0, max_value=maximum, width=300))

    maximum.set(20.0)

    assert _handle_ratio(slider) == pytest.approx(1.0)
    assert slider._semantics().numeric_value == 20.0
    assert value.value == 50.0


def test_a_plain_value_stays_as_it_was_after_the_range_shrinks() -> None:
    maximum = State(100.0)
    slider = _mounted(HorizontalSlider(50.0, min_value=0.0, max_value=maximum, width=300))

    maximum.set(20.0)
    maximum.set(100.0)

    assert slider.value == 50.0
    assert _handle_ratio(slider) == pytest.approx(0.5)


def test_keyboard_steps_follow_the_new_range() -> None:
    value = State(50.0)
    maximum = State(100.0)
    slider = _mounted(HorizontalSlider(value, min_value=0.0, max_value=maximum, width=300))

    maximum.set(1000.0)
    slider.handle_key_event("right")

    assert value.value == pytest.approx(60.0)


def test_a_key_step_starts_from_where_the_handle_is_drawn() -> None:
    value = State(50.0)
    maximum = State(100.0)
    slider = _mounted(HorizontalSlider(value, min_value=0.0, max_value=maximum, width=300))

    maximum.set(20.0)
    slider.handle_key_event("left")

    assert value.value == pytest.approx(19.8)


def test_a_deferred_key_step_commits_from_where_the_handle_is_drawn() -> None:
    source = State(50.0)
    maximum = State(100.0)
    commits: list[float] = []
    slider = _mounted(
        HorizontalSlider.deferred(
            source.map(float), on_commit=commits.append, min_value=0.0, max_value=maximum, width=300
        )
    )

    maximum.set(20.0)
    slider.handle_key_event("left")

    assert commits == [pytest.approx(19.8)]
    assert source.value == 50.0


def test_a_range_change_calls_no_on_commit_on_a_deferred_slider() -> None:
    source = State(50.0)
    maximum = State(100.0)
    calls: list[float] = []
    slider = _mounted(
        HorizontalSlider.deferred(
            source, on_commit=calls.append, on_change_end=calls.append, min_value=0.0, max_value=maximum, width=300
        )
    )

    maximum.set(20.0)

    assert calls == []
    assert _handle_ratio(slider) == pytest.approx(1.0)


def test_stops_follow_the_new_range() -> None:
    value = State(0.0)
    maximum = State(10.0)
    slider = _mounted(HorizontalSlider(value, min_value=0.0, max_value=maximum, stops=11, width=300))

    maximum.set(100.0)
    slider.handle_key_event("right")
    assert value.value == pytest.approx(10.0)

    send_pointer_event_for_test(slider, PointerEventType.PRESS, x=150.0, y=24.0)
    assert value.value == pytest.approx(50.0)


def test_the_semantics_range_follows_the_states() -> None:
    minimum, maximum = State(0.0), State(100.0)
    slider = _mounted(HorizontalSlider(50.0, min_value=minimum, max_value=maximum, width=300))

    minimum.set(10.0)
    maximum.set(1000.0)

    said = slider._semantics()
    assert (said.min_value, said.max_value, said.numeric_value) == (10.0, 1000.0, 50.0)


def test_a_range_slider_reports_each_handle_inside_the_new_range() -> None:
    start, end = State(20.0), State(80.0)
    maximum = State(100.0)
    slider = _mounted(HorizontalRangeSlider(start, end, min_value=0.0, max_value=maximum, width=300))

    maximum.set(50.0)

    start_part, end_part = slider._semantics_parts()
    assert (start_part.numeric_value, start_part.max_value) == (20.0, 50.0)
    assert (end_part.min_value, end_part.numeric_value, end_part.max_value) == (20.0, 50.0, 50.0)
    assert (start.value, end.value) == (20.0, 80.0)


def test_a_range_handle_moves_inside_a_range_that_shrank_past_both_handles() -> None:
    start, end = State(80.0), State(90.0)
    maximum = State(100.0)
    slider = _mounted(HorizontalRangeSlider(start, end, min_value=0.0, max_value=maximum, width=300))
    maximum.set(50.0)

    slider._set_active_handle_index(1)
    slider.handle_key_event("left")
    assert end.value == pytest.approx(50.0)

    slider._set_active_handle_index(0)
    slider.handle_key_event("left")
    assert start.value == pytest.approx(49.5)


def test_a_range_handle_moves_inside_a_range_that_rose_past_both_handles() -> None:
    start, end = State(10.0), State(20.0)
    minimum = State(0.0)
    slider = _mounted(HorizontalRangeSlider(start, end, min_value=minimum, max_value=100.0, width=300))
    minimum.set(50.0)

    slider.handle_key_event("right")

    assert start.value == pytest.approx(50.0)


def test_an_empty_or_inverted_range_draws_the_handle_at_the_start() -> None:
    minimum, maximum = State(0.0), State(100.0)
    slider = _mounted(HorizontalSlider(50.0, min_value=minimum, max_value=maximum, width=300))

    minimum.set(100.0)
    assert _handle_ratio(slider) == pytest.approx(0.0)

    minimum.set(200.0)
    assert _handle_ratio(slider) == pytest.approx(0.0)
    assert slider.value == 50.0


def test_a_drag_in_progress_continues_through_the_new_range() -> None:
    value = State(0.0)
    called: list[float] = []
    maximum = State(100.0)
    slider = _mounted(HorizontalSlider(value, on_change=called.append, min_value=0.0, max_value=maximum, width=300))
    send_pointer_event_for_test(slider, PointerEventType.PRESS, x=150.0, y=24.0)
    pressed_at = value.value
    calls_before = len(called)

    maximum.set(1000.0)
    assert value.value == pressed_at
    assert len(called) == calls_before

    send_pointer_event_for_test(slider, PointerEventType.MOVE, x=151.0, y=24.0)
    assert value.value == pytest.approx(10.0 * pressed_at, rel=0.02)


@pytest.mark.parametrize(
    "cls",
    [HorizontalSlider, VerticalSlider, HorizontalCenteredSlider, VerticalCenteredSlider],
)
def test_every_single_handle_slider_takes_a_state_for_both_ends(cls) -> None:
    minimum, maximum = State(-1.0), State(1.0)
    slider = cls(0.0, min_value=minimum, max_value=maximum)
    slider.mount(MagicMock())

    minimum.set(-10.0)
    maximum.set(10.0)

    said = slider._semantics()
    assert (said.min_value, said.max_value) == (-10.0, 10.0)


@pytest.mark.parametrize("cls", [HorizontalRangeSlider, VerticalRangeSlider])
def test_every_range_slider_takes_a_state_for_both_ends(cls) -> None:
    minimum, maximum = State(0.0), State(1.0)
    slider = cls(0.25, 0.75, min_value=minimum, max_value=maximum)
    slider.mount(MagicMock())

    minimum.set(-10.0)
    maximum.set(10.0)

    start_part, end_part = slider._semantics_parts()
    assert (start_part.min_value, end_part.max_value) == (-10.0, 10.0)
