"""Retargetable animation value container."""

from __future__ import annotations

import threading
from typing import Any, Callable, Dict, Optional, TypeVar, cast

from nuiitivet.observable.computed import ComputedState
from nuiitivet.observable.protocols import CompareFunc, Disposable, StateBase
from nuiitivet.observable.value import _StateValue
from nuiitivet.observable import runtime

from .converter import FloatConverter, VectorConverter
from .motion import Motion, MotionState

T = TypeVar("T")
V = TypeVar("V")

_FRAME_INTERVAL = 1 / 60.0


class _FrameTicker:
    """One interval on one clock that steps every running ``Animatable``.

    A timer per animation makes pyglet's rescheduling of late timers quadratic
    in the number of animations.
    """

    def __init__(self, clock: runtime.Clock) -> None:
        self._clock = clock
        self._running: Dict["Animatable[Any]", None] = {}
        # The fallback clock fires on its own thread while the UI thread starts animations.
        self._lock = threading.RLock()
        # One bound object, so a clock that matches callbacks by identity can unschedule it.
        self._callback: runtime.ClockCallback = self._tick

    @property
    def clock(self) -> runtime.Clock:
        return self._clock

    def add(self, animatable: "Animatable[Any]") -> None:
        with self._lock:
            if not self._running:
                self._clock.schedule_interval(self._callback, _FRAME_INTERVAL)
            self._running[animatable] = None

    def remove(self, animatable: "Animatable[Any]") -> None:
        with self._lock:
            if animatable not in self._running:
                return
            del self._running[animatable]
            if self._running:
                return
            self._clock.unschedule(self._callback)
            current = runtime.clock
            if current is not self._clock:
                # The fallback clock hands its timers to the UI clock when the app starts.
                current.unschedule(self._callback)

    def _tick(self, dt: float) -> None:
        with self._lock:
            running = list(self._running)
        for animatable in running:
            # An earlier animation's subscriber may have stopped this one.
            if animatable in self._running:
                animatable._tick(dt)


_current_ticker: Optional[_FrameTicker] = None


def _ticker_for_current_clock() -> _FrameTicker:
    """The ticker of the installed clock; animations on a replaced clock stay with its ticker."""
    global _current_ticker
    clock = runtime.clock
    if _current_ticker is None or _current_ticker.clock is not clock:
        _current_ticker = _FrameTicker(clock)
    return _current_ticker


class Animatable(StateBase[T]):
    """Declarative, retargetable animation value.

    Assign to ``target`` to retarget motion without reversing.
    ``value`` is read-only and reflects the current animated value.
    When the motion ends, the last value published is exactly ``target``.
    It ticks only until its value rests at ``target``. While it ticks,
    the installed clock holds it and its subscribers; ``stop`` releases them.

    Subclasses :class:`StateBase` so it is recognised by the pure-C
    ``isinstance`` fast path used on the widget construction hot path;
    it also structurally satisfies :class:`ReadOnlyStateProtocol`.
    """

    def __init__(self: "Animatable[float]", initial_value: float, motion: Optional[Motion] = None) -> None:
        """Initialize float animatable value.

        Args:
            initial_value: Initial float value.
            motion: Optional motion model. If omitted, target assignment updates immediately.
        """
        value = float(initial_value)
        converter: VectorConverter[float] = FloatConverter()
        self._initialize(initial_value=value, converter=converter, motion=motion)

    @staticmethod
    def vector(
        initial_value: V,
        converter: VectorConverter[V],
        motion: Optional[Motion] = None,
    ) -> "Animatable[V]":
        """Initialize vector-converted animatable value.

        Args:
            initial_value: Initial value.
            converter: Value/vector converter.
            motion: Optional motion model. If omitted, target assignment updates immediately.
        """
        instance = cast("Animatable[V]", object.__new__(Animatable))
        instance._initialize(initial_value=initial_value, converter=converter, motion=motion)
        return instance

    def _initialize(self, initial_value: T, converter: VectorConverter[T], motion: Optional[Motion]) -> None:
        self._converter = converter
        self._value = _StateValue(initial_value)
        self._target = initial_value
        self._motion = motion
        self._state: Optional[MotionState] = None
        self._ticker: Optional[_FrameTicker] = None

        if self._motion is not None:
            initial_vector = self._converter.to_vector(initial_value)
            self._state = self._motion.create_state(initial_vector, initial_vector)

    @property
    def value(self) -> T:
        return self._value.value

    @property
    def target(self) -> T:
        """The value the motion ends at.

        Assigning it moves the value there from where it is now. Assigning
        the current value ends the motion with no further step, so no
        subscriber hears of the end; a spring still carrying speed goes on
        until it rests.
        """
        return self._target

    @target.setter
    def target(self, value: T) -> None:
        next_target = value
        self._target = next_target

        if self._motion is None:
            self._value.value = next_target
            return

        target_vector = self._converter.to_vector(next_target)

        if self._state is None:
            current_vector = self._converter.to_vector(self.value)
            self._state = self._motion.create_state(current_vector, target_vector)
        self._aim(self._motion, self._state, target_vector)

    def snap_to(self, value: T) -> None:
        """Immediately set both value and target without animating.

        Stops any active motion and resets the resolved value and target to
        ``value``. Useful for establishing an initial state before the first
        animated transition.

        Args:
            value: New current and target value.
        """
        self._stop_ticking()
        self._target = value
        self._value.value = value
        if self._motion is not None:
            vector = self._converter.to_vector(value)
            if self._state is None:
                self._state = self._motion.create_state(vector, vector)
            else:
                self._rest_at(self._state, vector)

    def set_motion(self, motion: Motion) -> None:
        """Replace the active motion model.

        Useful when the same animatable must switch motions depending on
        direction (e.g. distinct enter/exit timing). A running value goes on
        from where it is to the same ``target`` and takes the new motion's
        full duration; from one spring to another it keeps its speed. A value
        at rest stays at rest. The motion already in use changes nothing.

        Args:
            motion: New motion model for the running motion and later retargets.
        """
        if motion is self._motion:
            return
        self._motion = motion
        if self._state is None:
            current_vector = self._converter.to_vector(self.value)
            target_vector = self._converter.to_vector(self._target)
            self._state = motion.create_state(current_vector, target_vector)
        elif self._ticker is not None:
            self._aim(motion, self._state, self._state.target)

    def stop(self) -> None:
        """Stop any active motion and keep the current value."""
        self._stop_ticking()
        self._target = self.value
        if self._state is not None:
            self._rest_at(self._state, self._converter.to_vector(self.value))

    def _attach(self, cb: Callable[[T], None]) -> Disposable:
        return self._value._attach(cb)

    def map(self, transform: Callable[[T], Any], *, compare: Optional[CompareFunc[Any]] = None) -> ComputedState[Any]:
        """State of ``transform`` applied to the animated value, as ``State.map``."""
        return self._value.map(transform, compare=compare)

    def _aim(self, motion: Motion, state: MotionState, target: list[float]) -> None:
        """Move ``state`` to ``target`` under ``motion``, or end there when it is there at rest."""
        motion.retarget(state, target)
        if not any(state.velocity) and self._shown(state.value) == self._shown(state.target):
            self._land(state)
            return
        state.done = False
        self._start_ticking()

    def _shown(self, vector: list[float]) -> list[float]:
        # A converter may round: a colour part-way between two steps already shows one of them.
        return self._converter.to_vector(self._converter.from_vector(vector))

    def _land(self, state: MotionState) -> None:
        """End the motion at its target, and publish it."""
        self._rest_at(state, state.target)
        self._value.value = self._converter.from_vector(state.target)
        # A subscriber may have started the next motion from here.
        if state.done:
            self._stop_ticking()

    @staticmethod
    def _rest_at(state: MotionState, vector: list[float]) -> None:
        state.value = vector.copy()
        state.start = vector.copy()
        state.target = vector.copy()
        state.velocity = [0.0 for _ in vector]
        state.done = True

    def _start_ticking(self) -> None:
        if self._ticker is not None:
            return
        ticker = _ticker_for_current_clock()
        ticker.add(self)
        self._ticker = ticker

    def _stop_ticking(self) -> None:
        ticker = self._ticker
        if ticker is None:
            return
        self._ticker = None
        ticker.remove(self)

    def _tick(self, dt: float) -> None:
        if self._motion is None or self._state is None:
            self._stop_ticking()
            return

        if self._motion.step(self._state, dt):
            self._land(self._state)
        else:
            self._value.value = self._converter.from_vector(self._state.value)


__all__ = ["Animatable"]
