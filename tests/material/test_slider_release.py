"""The end of a slider gesture: ``on_change_end``, the ``deferred`` factory, a read-only State."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, Union

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.material.slider import (
    HorizontalCenteredSlider,
    HorizontalRangeSlider,
    HorizontalSlider,
    VerticalCenteredSlider,
    VerticalSlider,
    _SliderBase,
)
from nuiitivet.observable import State
from nuiitivet.testing import AppHarness

SIZE = (400, 200)

_SingleValue = Union[
    type[HorizontalSlider], type[VerticalSlider], type[HorizontalCenteredSlider], type[VerticalCenteredSlider]
]


class _Hands:
    """Drives one slider through the window's own pointer dispatch."""

    def __init__(self, app: AppHarness, slider: _SliderBase) -> None:
        self._app = app
        self._slider = slider

    def _point(self, ratio: float) -> tuple[int, int]:
        x, y = self._slider._point_on_track(self._slider._input_geometry(), ratio)
        return int(round(x)), int(round(y))

    def press(self, ratio: float) -> None:
        self._app.window._dispatch_mouse_press(*self._point(ratio), button=1)

    def move(self, ratio: float) -> None:
        self._app.window._dispatch_mouse_motion(*self._point(ratio), buttons=1)

    def release(self, ratio: float) -> None:
        self._app.window._dispatch_mouse_release(*self._point(ratio), button=1)
        self._app.settle()

    def drag(self, *ratios: float) -> None:
        self.press(ratios[0])
        for ratio in ratios[1:]:
            self.move(ratio)
        self.release(ratios[-1])


@contextmanager
def _open(slider: _SliderBase) -> Iterator[tuple[AppHarness, _Hands]]:
    with AppHarness(Column([slider], padding=16), size=SIZE) as app:
        yield app, _Hands(app, slider)


# --- on_change_end on every slider class -------------------------------------------


class TestOnChangeEnd:
    def test_fires_once_on_release_with_the_released_value(self) -> None:
        source = State(0.0)
        moves: list[float] = []
        ends: list[float] = []
        slider = HorizontalSlider(
            source, on_change=moves.append, on_change_end=ends.append, min_value=0.0, max_value=100.0, width=300
        )
        with _open(slider) as (_app, hands):
            hands.press(0.2)
            hands.move(0.4)
            hands.move(0.6)
            assert ends == []

            hands.release(0.6)

        assert len(moves) >= 2
        assert ends == [pytest.approx(60.0, abs=1.0)]
        assert source.value == pytest.approx(ends[0])

    def test_fires_on_a_release_that_changed_nothing(self) -> None:
        ends: list[float] = []
        slider = HorizontalSlider(50.0, on_change_end=ends.append, min_value=0.0, max_value=100.0, width=300)
        with _open(slider) as (_app, hands):
            hands.drag(0.5)

        assert ends == [pytest.approx(50.0, abs=1.0)]

    @pytest.mark.parametrize(
        "cls",
        [HorizontalSlider, VerticalSlider, HorizontalCenteredSlider, VerticalCenteredSlider],
    )
    def test_fires_once_per_keyboard_step_and_adjustment(self, cls: _SingleValue) -> None:
        ends: list[float] = []
        slider = cls(0.5, on_change_end=ends.append, min_value=0.0, max_value=1.0)

        slider.handle_key_event("right")
        slider.handle_key_event("right")
        slider._semantics_adjust(-1, -1)

        assert ends == [pytest.approx(0.51), pytest.approx(0.52), pytest.approx(0.51)]

    def test_range_slider_fires_on_release_and_per_step(self) -> None:
        ends: list[tuple[float, float]] = []
        slider = HorizontalRangeSlider(
            20.0, 80.0, on_change_end=ends.append, min_value=0.0, max_value=100.0, width=300
        )
        with _open(slider) as (_app, hands):
            hands.drag(0.2, 0.3, 0.4)
            assert len(ends) == 1
            assert ends[0][0] == pytest.approx(40.0, abs=1.0)

            slider.handle_key_event("right")
            slider._semantics_adjust(1, 1)

        assert len(ends) == 3
        assert ends[2][1] == pytest.approx(81.0)

    def test_plain_slider_still_writes_every_move(self) -> None:
        source = State(0.0)
        seen: list[float] = []
        source.subscribe(seen.append)
        slider = HorizontalSlider(source, min_value=0.0, max_value=100.0, width=300)
        with _open(slider) as (_app, hands):
            hands.press(0.2)
            hands.move(0.4)
            assert source.value == pytest.approx(40.0, abs=1.0)
            hands.release(0.4)

        assert seen == [pytest.approx(20.0, abs=1.0), pytest.approx(40.0, abs=1.0)]


# --- A plain slider bound to a read-only State --------------------------------------


class TestReadOnlyState:
    def test_a_drag_calls_on_change_and_writes_nothing(self) -> None:
        source = State(50.0)
        moves: list[float] = []
        ends: list[float] = []
        slider = HorizontalSlider(
            source.map(float),
            on_change=moves.append,
            on_change_end=ends.append,
            min_value=0.0,
            max_value=100.0,
            width=300,
        )
        with _open(slider) as (_app, hands):
            hands.drag(0.5, 0.7)
            assert slider.value == 50.0

        assert moves == [pytest.approx(70.0, abs=1.0)]
        assert ends == [pytest.approx(70.0, abs=1.0)]
        assert source.value == 50.0

    def test_a_press_and_a_move_to_the_same_place_call_on_change_once(self) -> None:
        moves: list[float] = []
        slider = HorizontalSlider(
            State(50.0).map(float), on_change=moves.append, min_value=0.0, max_value=100.0, width=300
        )
        with _open(slider) as (_app, hands):
            hands.press(0.8)
            hands.move(0.8)
            hands.move(0.8)
            hands.release(0.8)

        assert moves == [pytest.approx(80.0, abs=1.0)]

    def test_the_handle_follows_the_owner(self) -> None:
        source = State(50.0)
        slider = HorizontalSlider(
            source.map(float),
            on_change=lambda v: setattr(source, "value", round(v / 10) * 10),
            min_value=0.0,
            max_value=100.0,
            width=300,
        )
        with _open(slider) as (_app, hands):
            hands.drag(0.5, 0.73)

            assert slider.value == 70.0

    def test_a_key_step_calls_on_change_with_the_stepped_value(self) -> None:
        source = State(0.5)
        moves: list[float] = []
        slider = HorizontalSlider(source.map(float), on_change=moves.append, min_value=0.0, max_value=1.0)

        slider.handle_key_event("right")

        assert moves == [pytest.approx(0.51)]
        assert source.value == 0.5

    def test_assigning_value_raises(self) -> None:
        slider = HorizontalSlider(State(0.5).map(float), min_value=0.0, max_value=1.0)

        with pytest.raises(AttributeError):
            slider.value = 0.2


# --- deferred ---------------------------------------------------------------------


class _Device:
    def __init__(self, value: float) -> None:
        self.value = State(value)
        self.commits: list[float] = []

    def apply(self, v: float) -> None:
        self.commits.append(v)
        self.value.value = round(v / 10) * 10


class TestDeferred:
    def test_a_drag_on_a_read_only_state_writes_nothing_until_release(self) -> None:
        device = _Device(50.0)
        drafts: list[float] = []
        slider = HorizontalSlider.deferred(
            device.value.map(float),
            on_commit=device.apply,
            on_change=drafts.append,
            min_value=0.0,
            max_value=100.0,
            width=300,
        )
        with _open(slider) as (_app, hands):
            hands.press(0.5)
            hands.move(0.6)
            hands.move(0.73)
            assert slider.value == pytest.approx(73.0, abs=1.0)
            assert device.value.value == 50.0
            assert device.commits == []

            hands.release(0.73)

            assert device.commits == [pytest.approx(73.0, abs=1.0)]
            assert slider.value == 70.0

        assert drafts == [pytest.approx(60.0, abs=1.0), pytest.approx(73.0, abs=1.0)]

    def test_a_writable_state_is_not_written_either(self) -> None:
        source = State(50.0)
        commits: list[float] = []
        slider = HorizontalSlider.deferred(source, on_commit=commits.append, min_value=0.0, max_value=100.0, width=300)
        with _open(slider) as (_app, hands):
            hands.drag(0.5, 0.8)

        assert commits == [pytest.approx(80.0, abs=1.0)]
        assert source.value == 50.0

    def test_a_change_of_value_during_a_drag_does_not_move_the_handle(self) -> None:
        source = State(50.0)
        slider = HorizontalSlider.deferred(
            source.map(float), on_commit=lambda _v: None, min_value=0.0, max_value=100.0, width=300
        )
        with _open(slider) as (app, hands):
            hands.press(0.5)
            hands.move(0.6)
            source.value = 20.0
            app.settle()
            assert slider.value == pytest.approx(60.0, abs=1.0)

            hands.release(0.6)

            assert slider.value == 20.0

    def test_release_shows_value_until_a_slow_owner_answers(self) -> None:
        source = State(50.0)
        commits: list[float] = []
        slider = HorizontalSlider.deferred(source, on_commit=commits.append, min_value=0.0, max_value=100.0, width=300)
        with _open(slider) as (app, hands):
            hands.drag(0.5, 0.8)
            assert slider.value == 50.0

            source.value = commits[0]
            app.settle()
            assert slider.value == pytest.approx(80.0, abs=1.0)

    def test_release_on_the_start_value_ends_without_a_commit(self) -> None:
        commits: list[float] = []
        ends: list[float] = []
        slider = HorizontalSlider.deferred(
            State(50.0),
            on_commit=commits.append,
            on_change_end=ends.append,
            min_value=0.0,
            max_value=100.0,
            stops=11,
            width=300,
        )
        with _open(slider) as (_app, hands):
            hands.drag(0.5, 0.7, 0.5)

        assert commits == []
        assert ends == [50.0]

    def test_a_key_step_commits_value_plus_one_step(self) -> None:
        device = _Device(50.0)
        moves: list[float] = []
        ends: list[float] = []
        slider = HorizontalSlider.deferred(
            device.value.map(float),
            on_commit=device.apply,
            on_change=moves.append,
            on_change_end=ends.append,
            min_value=0.0,
            max_value=100.0,
            stops=11,
        )

        slider.handle_key_event("right")
        slider._semantics_adjust(-1, 1)

        assert device.commits == [60.0, 70.0]
        assert ends == [60.0, 70.0]
        assert moves == []

    def test_a_key_step_at_the_end_of_the_range_does_not_commit(self) -> None:
        commits: list[float] = []
        ends: list[float] = []
        slider = HorizontalSlider.deferred(
            1.0, on_commit=commits.append, on_change_end=ends.append, min_value=0.0, max_value=1.0
        )

        slider.handle_key_event("right")

        assert commits == []
        assert ends == [1.0]

    def test_a_drag_open_when_the_slider_leaves_the_tree_is_dropped(self) -> None:
        commits: list[float] = []
        ends: list[float] = []
        slider = HorizontalSlider.deferred(
            State(50.0), on_commit=commits.append, on_change_end=ends.append, min_value=0.0, max_value=100.0, width=300
        )
        column = Column([slider], padding=16)
        with AppHarness(column, size=SIZE) as app:
            hands = _Hands(app, slider)
            hands.press(0.5)
            hands.move(0.8)

            column.remove_child(slider)
            app.settle()

            assert slider._mounted is False
            assert slider.value == 50.0

        assert commits == []
        assert ends == []

    def test_a_drag_open_when_the_slider_is_disabled_is_dropped(self) -> None:
        source = State(50.0)
        disabled = State(False)
        commits: list[float] = []
        slider = HorizontalSlider.deferred(
            source, on_commit=commits.append, disabled=disabled, min_value=0.0, max_value=100.0, width=300
        )
        with _open(slider) as (app, hands):
            hands.press(0.5)
            hands.move(0.8)
            disabled.value = True
            app.settle()
            hands.release(0.8)
            disabled.value = False
            source.value = 10.0
            app.settle()

            assert slider.value == 10.0

        assert commits == []

    def test_a_key_step_during_a_drag_steps_from_value(self) -> None:
        commits: list[float] = []
        slider = HorizontalSlider.deferred(
            State(50.0), on_commit=commits.append, min_value=0.0, max_value=100.0, stops=11, width=300
        )
        with _open(slider) as (_app, hands):
            hands.press(0.5)
            hands.move(0.8)
            slider.handle_key_event("right")

            assert commits == [60.0]

    def test_assigning_value_raises(self) -> None:
        slider = HorizontalSlider.deferred(State(0.5), on_commit=lambda _v: None)

        with pytest.raises(AttributeError):
            slider.value = 0.2

    @pytest.mark.parametrize(
        "cls",
        [HorizontalSlider, VerticalSlider, HorizontalCenteredSlider, VerticalCenteredSlider],
    )
    def test_every_single_value_slider_has_it(self, cls: _SingleValue) -> None:
        source = State(0.5)
        commits: list[float] = []
        slider = cls.deferred(source.map(float), on_commit=commits.append, min_value=0.0, max_value=1.0)

        slider.handle_key_event("right")

        assert isinstance(slider, cls)
        assert commits == [pytest.approx(0.51)]
        assert source.value == 0.5
