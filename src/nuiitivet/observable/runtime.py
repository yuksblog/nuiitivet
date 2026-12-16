from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, List, Optional, Protocol

from nuiitivet.common.call_probe import call_probe
from nuiitivet.common.contained import callback_owner, report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc


_logger = logging.getLogger(__name__)


ClockCallback = Callable[[float], None]


class Clock(Protocol):
    """Clock API compatible with ``pyglet.clock``.

    Install an implementation with :func:`set_clock` to control when scheduled
    callbacks run — a test that drives a cross-thread State write or a
    debounced State needs this, since the default fallback clock fires on
    a background thread at wall-clock time.

    Implementations must identify scheduled callbacks by **equality**, the rule
    ``pyglet.clock`` uses: ``unschedule(obj.method)`` has to cancel a timer
    armed with ``obj.method``, even though each attribute access produces a
    distinct bound-method object. Comparing by ``id()`` instead silently leaks
    timers.
    """

    def schedule_once(self, fn: ClockCallback, delay: float) -> None:  # pragma: no cover - protocol
        raise NotImplementedError

    def schedule_interval(self, fn: ClockCallback, interval: float) -> None:  # pragma: no cover - protocol
        raise NotImplementedError

    def unschedule(self, fn: ClockCallback) -> None:  # pragma: no cover - protocol
        raise NotImplementedError


def _same_callback(a: ClockCallback, b: ClockCallback) -> bool:
    """Compare scheduled callbacks the way ``pyglet.clock`` does.

    Equality, not identity: bound methods are equal but never identical, and
    callers routinely pass ``self._emit`` twice. Callables without ``__eq__``
    (``functools.partial``) fall back to Python's default identity comparison,
    which is the previous behaviour for them.
    """
    if a is b:
        return True
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - exotic __eq__
        exception_once(_logger, "thread_clock_callback_eq_exc", "Scheduled callback equality check raised")
        return False


class _Entry:
    """One armed callback on the fallback clock."""

    __slots__ = ("fn", "delay", "deadline", "is_interval", "generation")

    def __init__(self, fn: ClockCallback, delay: float, deadline: float, is_interval: bool, generation: int) -> None:
        self.fn = fn
        self.delay = delay
        self.deadline = deadline
        self.is_interval = is_interval
        # The clock's ``cancel_all()`` count when this entry was armed.
        self.generation = generation


class _ThreadClock:
    """Fallback clock used when no backend has installed a UI clock.

    **One** daemon thread services every armed callback, waking on a condition
    variable when the earliest deadline arrives or when a nearer one is armed.
    The earlier implementation spent a ``threading.Timer`` -- a thread -- per
    ``schedule_once`` and another per interval, which a ``State`` write
    from a worker reaches on every tick now that dispatch is the default.

    Callbacks still fire on that servicing thread, not on any UI thread: with
    no backend running there is no UI thread to marshal to. Tests get
    determinism from :class:`~nuiitivet.testing.clock.HarnessClock` instead.

    Entries live in a scanned list rather than a heap: callbacks are matched by
    **equality** (see :func:`_same_callback`), so an entry can be cancelled by a
    value that is merely equal to the one that armed it, and lazy deletion off a
    heap would have to scan anyway. The list stays short -- one entry per armed
    callback -- and this mirrors ``HarnessClock``, which scans for the same
    reason.
    """

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._entries: List[_Entry] = []
        self._worker: Optional[threading.Thread] = None
        self._generation = 0

    # -- Clock protocol ----------------------------------------------------

    def schedule_once(self, fn: ClockCallback, delay: float) -> None:
        self._arm(fn, float(delay), is_interval=False)

    def schedule_interval(self, fn: ClockCallback, interval: float) -> None:
        self._arm(fn, float(interval), is_interval=True)

    def unschedule(self, fn: ClockCallback) -> None:
        with self._cond:
            self._entries = [e for e in self._entries if not _same_callback(e.fn, fn)]
            self._cond.notify()

    def _arm(self, fn: ClockCallback, delay: float, *, is_interval: bool) -> None:
        """Replace anything armed for ``fn`` with a fresh entry, and wake the worker.

        Replacing rather than appending is what the previous implementation did
        for one-shots, and what callers depend on: ``DebouncedState``
        re-arms on every keystroke and expects one pending emit, not five.
        """
        with self._cond:
            self._entries = [e for e in self._entries if not _same_callback(e.fn, fn)]
            self._entries.append(_Entry(fn, delay, time.monotonic() + delay, is_interval, self._generation))
            self._ensure_worker()
            self._cond.notify()

    # -- servicing ---------------------------------------------------------

    def _ensure_worker(self) -> None:
        """Start the servicing thread on first use. Caller holds the condition."""
        if self._worker is not None:
            return
        self._worker = threading.Thread(target=self._run, name="nuiitivet-clock", daemon=True)
        self._worker.start()

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._entries:
                    self._cond.wait()
                now = time.monotonic()
                entry = min(self._entries, key=lambda e: e.deadline)
                if entry.deadline > now:
                    self._cond.wait(entry.deadline - now)
                    # Re-scan rather than fire: the wait may have ended because
                    # something nearer was armed, or this entry unscheduled.
                    continue
                if entry.is_interval:
                    # Advance from the deadline so cadence does not drift, but
                    # never into a backlog: a callback slower than its period
                    # skips the missed ticks instead of firing a catch-up burst.
                    entry.deadline = max(now, entry.deadline + entry.delay)
                else:
                    self._entries.remove(entry)
            try:
                entry.fn(entry.delay)
            except Exception as exc:
                exception_once_per_exc(_logger, "thread_clock_callback_exc", "Scheduled callback failed")
                # Under the lock, so no cancel_all() lands between the check and the report.
                with self._cond:
                    # An entry armed before the last cancel_all() belongs to a test that has ended.
                    if entry.generation == self._generation:
                        report_contained(exc, owner=callback_owner(entry.fn), site="clock callback")

    # -- teardown ----------------------------------------------------------

    def cancel_all(self) -> None:
        """Drop every armed callback, one-shot and interval alike.

        Callbacks scheduled on this fallback clock run on the servicing thread,
        so anything still pending fires later at an arbitrary moment — long
        after whoever scheduled it is gone. Callbacks that touch the widget
        tree then trip :func:`assert_ui_thread` off the UI thread, and the
        resulting error surfaces in unrelated code. This drops the whole
        schedule in one call, for teardown paths that must leave no timer
        behind. A callback already running when this is called reports
        no failure to a test's harness.
        """
        with self._cond:
            self._entries.clear()
            self._generation += 1
            self._cond.notify()

    def pending_count(self) -> int:
        """How many callbacks are armed. For tests and teardown diagnostics."""
        with self._cond:
            return len(self._entries)

    # -- handover ----------------------------------------------------------

    def migrate_to(self, target: Clock) -> None:
        """Re-arm every pending callback on ``target`` and drop it from here.

        A widget mounted while the ``App`` is still being *constructed* runs its
        ``on_mount`` before the backend installs a UI clock, so anything it arms
        lands here and keeps firing on the servicing thread for the life of the
        process — :func:`set_clock` alone only rebinds the module global. The
        callback then touches the widget tree off the UI thread and trips
        :func:`~nuiitivet.runtime.threading.assert_ui_thread`, half-mounting
        whatever it was building. Handing the schedule over closes that window
        for every such widget rather than one at a time.

        One-shots keep their remaining time; intervals keep their period, which
        restarts the current one. Both are better than firing on the wrong
        thread.
        """
        with self._cond:
            entries = self._entries
            self._entries = []
            self._cond.notify()

        now = time.monotonic()
        for entry in entries:
            try:
                if entry.is_interval:
                    target.schedule_interval(entry.fn, entry.delay)
                else:
                    target.schedule_once(entry.fn, max(0.0, entry.deadline - now))
            except Exception:
                exception_once(_logger, "thread_clock_migrate_exc", "Handing a scheduled callback over failed")


class _ProbedCallback:
    """A scheduled callback that runs through the call probe.

    Equal to the callback it wraps and to another that wraps an equal one, so
    ``unschedule`` finds what ``schedule_once`` armed, on this clock and on
    the wrapped one.
    """

    __slots__ = ("fn",)

    def __init__(self, fn: ClockCallback) -> None:
        self.fn = fn

    def __call__(self, dt: float) -> None:
        probe = call_probe()
        if probe is None:
            self.fn(dt)
        else:
            probe.call("clock callback", self.fn, dt)

    def __eq__(self, other: object) -> bool:
        wrapped = other.fn if isinstance(other, _ProbedCallback) else other
        return callable(wrapped) and _same_callback(self.fn, wrapped)

    def __hash__(self) -> int:
        return hash(self.fn)


class _ProbedClock:
    """A clock whose callbacks run through the call probe; everything else is the wrapped clock's."""

    def __init__(self, inner: Clock) -> None:
        self._inner = inner

    @property
    def inner(self) -> Clock:
        """The wrapped clock."""
        return self._inner

    def schedule_once(self, fn: ClockCallback, delay: float) -> None:
        self._inner.schedule_once(_probed(fn), delay)

    def schedule_interval(self, fn: ClockCallback, interval: float) -> None:
        self._inner.schedule_interval(_probed(fn), interval)

    def unschedule(self, fn: ClockCallback) -> None:
        self._inner.unschedule(_probed(fn))

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def _probed(fn: ClockCallback) -> _ProbedCallback:
    """``fn`` wrapped once: a callback handed over from another probed clock is already wrapped."""
    return fn if isinstance(fn, _ProbedCallback) else _ProbedCallback(fn)


clock: Clock = _ThreadClock()


def get_clock() -> Clock:
    """Return the clock currently installed.

    Read this instead of importing the ``clock`` module attribute:
    ``from ... import clock`` binds whatever was installed at *import* time,
    which is the fallback clock, since the backend installs its own during
    ``App.run()``. Save and restore around a test with this.
    """
    return clock


def set_clock(new_clock: Clock) -> None:
    """Install ``new_clock`` as the clock every deferred notification runs on.

    Callbacks already armed on the *fallback* clock are handed over to
    ``new_clock``: they were armed before a UI clock existed, and leaving them
    behind would fire their notifications on the fallback clock's servicing
    thread instead of the UI thread. Handing over from any other clock
    is not possible -- the :class:`Clock` protocol cannot enumerate a schedule --
    and not needed, since those callbacks already run on the UI thread.

    With a call probe installed, :func:`get_clock` returns a wrapper around
    ``new_clock`` that runs each callback through the probe.
    """
    global clock
    if call_probe() is not None and not isinstance(new_clock, _ProbedClock):
        new_clock = _ProbedClock(new_clock)
    previous = clock
    clock = new_clock
    if new_clock is previous:
        return
    fallback = previous.inner if isinstance(previous, _ProbedClock) else previous
    if isinstance(fallback, _ThreadClock):
        fallback.migrate_to(new_clock)


def probe_clock() -> None:
    """Wrap the installed clock so that each of its callbacks runs through the call probe."""
    global clock
    if not isinstance(clock, _ProbedClock):
        clock = _ProbedClock(clock)


def unprobe_clock() -> None:
    """Put the clock :func:`probe_clock` wrapped back in place."""
    global clock
    if isinstance(clock, _ProbedClock):
        clock = clock.inner
