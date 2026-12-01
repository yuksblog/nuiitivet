"""Running animatables share one interval on the clock.

A timer per animation made pyglet's clock quadratic in the number of late
timers, so every running ``Animatable`` is stepped from one interval armed on
the clock it started on.
"""

from __future__ import annotations

import threading

from nuiitivet.animation.animatable import Animatable
from nuiitivet.animation.motion import LinearMotion
from nuiitivet.observable import runtime
from nuiitivet.observable.runtime import _ThreadClock
from nuiitivet.testing.clock import HarnessClock


def _intervals(clock: HarnessClock) -> list:
    return [pending for pending in clock.pending() if pending.is_interval]


def _step(clock: HarnessClock, dt: float) -> None:
    for pending in _intervals(clock):
        pending.fn(dt)


def test_many_running_animatables_arm_one_interval(nuiitivet_clock: HarnessClock) -> None:
    animatables = [Animatable(0.0, motion=LinearMotion(1.0)) for _ in range(500)]
    for animatable in animatables:
        animatable.target = 10.0

    assert len(_intervals(nuiitivet_clock)) == 1

    _step(nuiitivet_clock, 0.5)
    assert all(animatable.value == 5.0 for animatable in animatables)

    _step(nuiitivet_clock, 0.5)
    assert all(animatable.value == 10.0 for animatable in animatables)
    assert _intervals(nuiitivet_clock) == []


def test_the_interval_stays_while_any_animation_runs(nuiitivet_clock: HarnessClock) -> None:
    short = Animatable(0.0, motion=LinearMotion(0.5))
    long = Animatable(0.0, motion=LinearMotion(1.0))
    short.target = 1.0
    long.target = 1.0

    _step(nuiitivet_clock, 0.5)
    assert short.value == 1.0
    assert len(_intervals(nuiitivet_clock)) == 1

    long.stop()
    assert _intervals(nuiitivet_clock) == []


def test_an_animation_started_during_a_tick_steps_from_the_next_one(nuiitivet_clock: HarnessClock) -> None:
    leader = Animatable(0.0, motion=LinearMotion(1.0))
    follower = Animatable(0.0, motion=LinearMotion(1.0))
    leader.subscribe(lambda _value: setattr(follower, "target", 1.0))
    leader.target = 1.0

    _step(nuiitivet_clock, 0.25)
    assert follower.value == 0.0

    _step(nuiitivet_clock, 0.25)
    assert follower.value == 0.25


def test_an_animation_started_while_the_last_one_stops_on_another_thread_still_ticks(
    nuiitivet_clock: HarnessClock,
) -> None:
    finishing = Animatable(0.0, motion=LinearMotion(1.0))
    finishing.target = 1.0
    starting = Animatable(0.0, motion=LinearMotion(1.0))
    ticker = finishing._ticker
    assert ticker is not None
    workers: list[threading.Thread] = []

    class _StopsOnAnotherThreadAfterTheCheck(dict):
        """Runs the fallback clock's worker between ``add``'s emptiness check and its insert."""

        def __len__(self) -> int:
            length = super().__len__()
            if not workers:
                worker = threading.Thread(target=finishing.stop)
                workers.append(worker)
                worker.start()
                worker.join(timeout=0.2)
            return length

    ticker._running = _StopsOnAnotherThreadAfterTheCheck(ticker._running)
    starting.target = 1.0
    workers[0].join()

    assert len(_intervals(nuiitivet_clock)) == 1
    _step(nuiitivet_clock, 0.5)
    assert starting.value == 0.5
    starting.stop()


def test_animations_stay_on_the_clock_they_started_on(nuiitivet_clock: HarnessClock) -> None:
    before = Animatable(0.0, motion=LinearMotion(1.0))
    before.target = 1.0

    replacement = HarnessClock()
    runtime.set_clock(replacement)
    try:
        after = Animatable(0.0, motion=LinearMotion(1.0))
        after.target = 1.0
        assert len(_intervals(replacement)) == 1

        _step(replacement, 0.5)
        assert after.value == 0.5
        assert before.value == 0.0
    finally:
        runtime.set_clock(nuiitivet_clock)
        replacement.cancel_all()

    _step(nuiitivet_clock, 0.5)
    assert before.value == 0.5


def test_an_interval_handed_over_at_startup_is_disarmed_by_the_last_animation(
    nuiitivet_clock: HarnessClock,
) -> None:
    fallback = _ThreadClock()
    runtime.set_clock(fallback)
    animatable = Animatable(0.0, motion=LinearMotion(60.0))
    animatable.target = 1.0
    runtime.set_clock(nuiitivet_clock)
    assert len(_intervals(nuiitivet_clock)) == 1

    animatable.stop()
    assert _intervals(nuiitivet_clock) == []
