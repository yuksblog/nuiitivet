"""An ``Animatable`` given a target or a motion: when it moves, from where, and when it stays still."""

from __future__ import annotations

from typing import Callable

import pytest

from nuiitivet.animation.animatable import Animatable
from nuiitivet.animation.converter import RgbaTupleConverter
from nuiitivet.animation.motion import BezierMotion, LinearMotion, Motion, MotionState, SpringMotion
from nuiitivet.testing.clock import HarnessClock

_FRAME = 1 / 60


def _ticks(clock: HarnessClock) -> bool:
    return any(pending.is_interval for pending in clock.pending())


def _step(clock: HarnessClock, dt: float = _FRAME, frames: int = 1) -> None:
    for _ in range(frames):
        for pending in clock.pending():
            if pending.is_interval:
                pending.fn(dt)


def _run(clock: HarnessClock, limit: int = 1000) -> int:
    """Step until nothing ticks; return the frames it took."""
    for frame in range(limit):
        if not _ticks(clock):
            return frame
        _step(clock)
    raise AssertionError("the animation did not end")


def _bezier(duration: float) -> Motion:
    return BezierMotion(0.2, 0.0, 0.0, 1.0, duration)


def _overshooting_spring() -> SpringMotion:
    return SpringMotion(stiffness=200.0, damping=5.0, mass=1.0)


_MOTIONS = [
    pytest.param(lambda: LinearMotion(0.6), id="linear"),
    pytest.param(lambda: _bezier(0.6), id="bezier"),
    pytest.param(lambda: LinearMotion(0.0), id="zero duration"),
    pytest.param(lambda: SpringMotion(300.0, 30.0, 1.0), id="spring"),
]

# --- A retarget to the current value ------------------------------------------------


@pytest.mark.parametrize("make", _MOTIONS)
def test_a_retarget_to_the_value_at_rest_starts_no_tick(
    nuiitivet_clock: HarnessClock, make: Callable[[], Motion]
) -> None:
    anim = Animatable(1.0, motion=make())
    anim.target = 1.0
    assert not _ticks(nuiitivet_clock)

    anim.target = 5.0
    _run(nuiitivet_clock)
    anim.target = 5.0
    assert not _ticks(nuiitivet_clock)
    assert anim.value == 5.0


def test_a_retarget_to_the_current_value_mid_flight_ends_the_motion(nuiitivet_clock: HarnessClock) -> None:
    anim = Animatable(0.0, motion=LinearMotion(1.0))
    anim.target = 10.0
    _step(nuiitivet_clock, 0.5)

    anim.target = 5.0

    assert not _ticks(nuiitivet_clock)
    assert anim.value == anim.target == 5.0
    anim.target = 10.0
    _step(nuiitivet_clock, 0.5)
    assert anim.value == 7.5


def test_a_spring_retargeted_to_the_value_it_passes_goes_on_until_it_rests(nuiitivet_clock: HarnessClock) -> None:
    anim = Animatable(0.0, motion=_overshooting_spring())
    anim.target = 100.0
    _step(nuiitivet_clock, frames=5)
    passed = anim.value

    anim.target = passed
    _step(nuiitivet_clock)
    assert anim.value > passed

    _run(nuiitivet_clock)
    assert anim.value == passed


def test_a_spring_at_rest_with_an_initial_velocity_still_moves(nuiitivet_clock: HarnessClock) -> None:
    anim = Animatable(0.0, motion=SpringMotion(200.0, 20.0, 1.0, initial_velocity=50.0))
    anim.target = 0.0
    _step(nuiitivet_clock)
    assert anim.value > 0.0


def test_a_color_retargeted_to_the_color_it_shows_starts_no_tick(nuiitivet_clock: HarnessClock) -> None:
    """Part-way the channels are fractions; the color shown is rounded."""
    anim = Animatable.vector((0, 0, 0, 255), RgbaTupleConverter(), motion=LinearMotion(1.0))
    anim.target = (255, 101, 7, 255)
    _step(nuiitivet_clock, 0.3)
    shown = anim.value
    assert shown != anim.target

    anim.target = shown

    assert not _ticks(nuiitivet_clock)
    assert anim.value == shown
    anim.target = (0, 0, 0, 255)
    _run(nuiitivet_clock)
    assert anim.value == (0, 0, 0, 255)


def test_a_vector_with_one_part_to_move_still_ticks(nuiitivet_clock: HarnessClock) -> None:
    anim = Animatable.vector((0, 0, 0, 255), RgbaTupleConverter(), motion=LinearMotion(1.0))
    anim.target = (0, 0, 0, 0)
    assert _ticks(nuiitivet_clock)


# --- A motion swapped mid-flight ----------------------------------------------------


@pytest.mark.parametrize("make_new", [LinearMotion, _bezier], ids=["linear", "bezier"])
@pytest.mark.parametrize("warm_up", [9, 60])
def test_a_motion_swapped_mid_flight_goes_on_from_the_value_for_its_full_duration(
    nuiitivet_clock: HarnessClock, warm_up: int, make_new: Callable[[float], Motion]
) -> None:
    anim = Animatable(0.0, motion=SpringMotion(20.0, 9.0, 1.0))
    anim.target = 100.0
    _step(nuiitivet_clock, frames=warm_up)
    swapped_at = anim.value

    anim.set_motion(make_new(0.5))
    assert anim.value == swapped_at
    seen: list[float] = []
    anim.subscribe(seen.append)
    frames = _run(nuiitivet_clock)

    assert seen[0] - swapped_at < (100.0 - swapped_at) * 0.1
    assert seen == sorted(seen)
    assert seen[-1] == anim.target == 100.0
    assert frames in (30, 31)  # 0.5 s, the last frame by float rounding


def test_a_shorter_motion_swapped_in_halfway_does_not_jump_to_the_target(nuiitivet_clock: HarnessClock) -> None:
    anim = Animatable(0.0, motion=LinearMotion(1.0))
    anim.target = 100.0
    _step(nuiitivet_clock, 0.5)

    anim.set_motion(LinearMotion(0.5))
    _step(nuiitivet_clock, 0.25)
    assert anim.value == 75.0
    _step(nuiitivet_clock, 0.25)
    assert anim.value == 100.0
    assert not _ticks(nuiitivet_clock)


def test_a_vector_goes_on_from_its_value_under_the_new_motion(nuiitivet_clock: HarnessClock) -> None:
    anim = Animatable.vector((0, 200, 0, 255), RgbaTupleConverter(), motion=LinearMotion(1.0))
    anim.target = (200, 0, 0, 255)
    _step(nuiitivet_clock, 0.5)

    anim.set_motion(LinearMotion(0.5))
    _step(nuiitivet_clock, 0.25)

    assert anim.value == (150, 50, 0, 255)


def test_a_spring_swapped_for_a_spring_keeps_its_speed(nuiitivet_clock: HarnessClock) -> None:
    anim = Animatable(0.0, motion=SpringMotion(200.0, 20.0, 1.0))
    anim.target = 100.0
    _step(nuiitivet_clock, frames=5)
    before = anim.value
    _step(nuiitivet_clock)
    last_move = anim.value - before

    anim.set_motion(SpringMotion(20.0, 9.0, 1.0))
    before = anim.value
    _step(nuiitivet_clock)

    assert anim.value - before == pytest.approx(last_move, rel=0.3)


def test_a_speed_a_spring_left_does_not_come_back_after_a_timed_motion(nuiitivet_clock: HarnessClock) -> None:
    spring = SpringMotion(200.0, 20.0, 1.0)
    anim = Animatable(0.0, motion=spring)
    anim.target = 100.0
    _step(nuiitivet_clock, frames=5)
    anim.set_motion(LinearMotion(1.0))
    _step(nuiitivet_clock)

    anim.set_motion(spring)
    turned_at = anim.value
    anim.target = 0.0
    _step(nuiitivet_clock)

    assert anim.value < turned_at


def test_a_timed_motion_retargeted_to_its_value_after_a_spring_starts_no_tick(nuiitivet_clock: HarnessClock) -> None:
    anim = Animatable(0.0, motion=SpringMotion(200.0, 20.0, 1.0))
    anim.target = 100.0
    _step(nuiitivet_clock, frames=5)
    anim.set_motion(LinearMotion(1.0))

    anim.target = anim.value

    assert not _ticks(nuiitivet_clock)


def test_a_motion_of_no_duration_swapped_in_ends_at_the_next_frame(nuiitivet_clock: HarnessClock) -> None:
    anim = Animatable(0.0, motion=LinearMotion(1.0))
    anim.target = 100.0
    _step(nuiitivet_clock, 0.5)
    anim.set_motion(LinearMotion(0.0))
    assert anim.value == 50.0
    _step(nuiitivet_clock)
    assert anim.value == 100.0
    assert not _ticks(nuiitivet_clock)


def test_the_motion_already_in_use_changes_nothing(nuiitivet_clock: HarnessClock) -> None:
    motion = LinearMotion(1.0)
    anim = Animatable(0.0, motion=motion)
    anim.target = 100.0
    _step(nuiitivet_clock, 0.5)
    anim.set_motion(motion)
    _step(nuiitivet_clock, 0.25)
    assert anim.value == 75.0


@pytest.mark.parametrize("make", _MOTIONS)
def test_a_motion_set_with_none_running_starts_no_tick(
    nuiitivet_clock: HarnessClock, make: Callable[[], Motion]
) -> None:
    never_moved = Animatable(1.0, motion=LinearMotion(0.5))
    no_motion = Animatable(0.0)
    no_motion.target = 1.0
    ended = Animatable(0.0, motion=LinearMotion(0.5))
    ended.target = 1.0
    _run(nuiitivet_clock)
    stopped = Animatable(0.0, motion=LinearMotion(0.5))
    stopped.target = 2.0
    _step(nuiitivet_clock, 0.25)
    stopped.stop()

    for anim in (never_moved, no_motion, ended, stopped):
        anim.set_motion(make())
        assert not _ticks(nuiitivet_clock)
        assert anim.value == anim.target == 1.0
        anim.target = 3.0
        _run(nuiitivet_clock)
        assert anim.value == 3.0


def test_a_motion_that_leaves_the_velocity_in_the_state_rests_once_it_ends(nuiitivet_clock: HarnessClock) -> None:
    """A ``Motion`` that leaves a spring's velocity in the state is at rest once it has ended."""

    class _KeepsVelocity(LinearMotion):
        def retarget(self, state: MotionState, target: list[float]) -> None:
            velocity = state.velocity
            super().retarget(state, target)
            state.velocity = velocity

    anim = Animatable(0.0, motion=SpringMotion(200.0, 20.0, 1.0))
    anim.target = 100.0
    _step(nuiitivet_clock, frames=5)
    anim.set_motion(_KeepsVelocity(0.5))
    _run(nuiitivet_clock)

    anim.target = 100.0

    assert not _ticks(nuiitivet_clock)


# --- A subscriber that acts on the end ----------------------------------------------


def test_a_subscriber_that_turns_the_value_back_at_its_end_sees_it_move_back(nuiitivet_clock: HarnessClock) -> None:
    anim = Animatable(0.0, motion=LinearMotion(1.0))
    seen: list[float] = []

    def turn(value: float) -> None:
        seen.append(value)
        if value == 1.0:
            anim.target = 0.0

    anim.subscribe(turn)
    anim.target = 1.0
    _step(nuiitivet_clock, 0.5, frames=4)

    assert seen == [0.5, 1.0, 0.5, 0.0]
    assert not _ticks(nuiitivet_clock)


def test_the_end_is_published_once_as_the_target(nuiitivet_clock: HarnessClock) -> None:
    """The last step computes 0.30000000000000004; only the target itself is published."""
    anim = Animatable(-0.1, motion=LinearMotion(1.0))
    seen: list[float] = []
    anim.subscribe(seen.append)
    anim.target = 0.3
    _step(nuiitivet_clock, 1.0)
    assert seen == [0.3]
