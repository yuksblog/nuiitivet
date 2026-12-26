"""Custom pyglet event loop tuned for low-latency event handling."""

from __future__ import annotations

import logging
import os
import sys
import time
from typing import Callable, Optional

import pyglet

from nuiitivet.common.logging_once import exception_once
from nuiitivet.runtime.gc_pacing import GcPacer
from nuiitivet.runtime.renderer import RendererError
from nuiitivet.widgeting.frame_clock import DEFAULT_FRAME_INTERVAL, begin_frame, end_frame, set_frame_interval
from nuiitivet.widgeting.idle_work import run_idle_work

logger = logging.getLogger(__name__)

# Idle work per loop iteration: a slice of a frame, so a frame that becomes
# pending meanwhile is never far away.
IDLE_BUDGET_SECONDS = 0.008


def _display_refresh_interval() -> float:
    """The default screen's refresh period; a 60 Hz frame when pyglet does not report one."""
    try:
        rate = pyglet.display.get_display().get_default_screen().get_mode().rate
    except Exception:
        return DEFAULT_FRAME_INTERVAL
    if not rate or rate <= 0:
        return DEFAULT_FRAME_INTERVAL
    return 1.0 / float(rate)


class ResponsiveEventLoop(pyglet.app.EventLoop):
    """Event loop that dispatches queued events immediately and manages draw cadence.

    Window-agnostic: the draw callback is expected to render every open
    window, and event dispatch iterates ``pyglet.app.windows``.
    """

    def __init__(
        self,
        draw_callback: Callable[[float], None],
        draw_fps: Optional[float] = 30.0,
        *,
        keep_running_without_windows: Optional[Callable[[], bool]] = None,
        on_start: Optional[Callable[[], None]] = None,
    ) -> None:
        """Initialize the loop.

        Args:
            draw_callback: Renders every open window; called with the frame's ``dt``.
            draw_fps: The upper bound of the frame rate; ``None`` draws on demand only.
            keep_running_without_windows: Whether the loop goes on with no window open.
            on_start: Called once as the loop starts, inside the asyncio loop
                when there is one, before the first event is dispatched.
        """
        super().__init__()
        self._keep_running_without_windows = keep_running_without_windows
        self._on_start = on_start
        self._draw_callback = draw_callback
        self._draw_interval = self._normalise_interval(draw_fps)
        self._next_draw_deadline: Optional[float] = None
        self._draw_pending = True
        self._in_idle_draw: bool = False
        self._gc_pacer = GcPacer()

    def set_draw_fps(self, draw_fps: Optional[float]) -> None:
        """Update draw interval at runtime."""
        self._draw_interval = self._normalise_interval(draw_fps)
        self._publish_frame_interval()
        if self._draw_interval is None:
            self._next_draw_deadline = None
        else:
            now = time.perf_counter()
            self._next_draw_deadline = now
            self._draw_pending = True

    def request_draw(self, immediate: bool = False) -> None:
        """Request the next loop iteration to trigger a draw."""
        self._draw_pending = True
        if immediate and self._draw_interval is not None:
            self._next_draw_deadline = time.perf_counter()

    def idle(self) -> Optional[float]:
        """Tick the clock, draw through the main loop's gate, and run what comes before a wait.

        Returns the seconds until the next wake, or ``None`` when nothing is
        pending or scheduled.
        """
        # pyglet calls this from inside the OS-owned drag loop, where the main
        # loop is blocked: the only point that can serve a frame mid-drag.
        dt = self.clock.update_time()
        self.clock.call_scheduled_functions(dt)
        if not self._in_idle_draw and not self.has_exit:
            self._in_idle_draw = True
            try:
                now = time.perf_counter()
                if self._should_draw(now):
                    self._perform_draw(dt, now)
            finally:
                self._in_idle_draw = False
        return self._before_wait(time.perf_counter())

    def _blocking_timer(self) -> None:
        # pyglet's version presents through ``window.draw()``, outside the
        # draw gate. ``None`` leaves the timer off, as pyglet's ``set_timer`` does.
        timeout = self.idle()
        pyglet.app.platform_event_loop.set_timer(self._blocking_timer, timeout)

    def run(self) -> None:
        """Run the event loop.

        Defaults to the asyncio-driven loop. To force the synchronous loop (e.g. for debugging),
        set `NUIITIVET_PYGLET_SYNC=1`.

        Under the synchronous loop no async handler runs: the async work it
        spawns is dropped, with a log line per owner.
        """
        raw = os.environ.get("NUIITIVET_PYGLET_SYNC", "").strip().lower()
        use_sync = raw in {"1", "true", "yes", "on", "enable", "enabled"}

        if use_sync:
            self._run_sync()
            return

        import asyncio

        try:
            asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(self.run_async())
            return
        logger.warning(
            "Async event loop is already running. "
            "Falling back to synchronous loop. "
            "Consider calling `await app.run_async()` instead."
        )
        self._run_sync()

    def _start(self) -> None:
        on_start, self._on_start = self._on_start, None
        if on_start is not None:
            on_start()

    def _run_sync(self) -> None:
        from pyglet.window import Window

        self._start()
        self._draw_pending = True
        self._next_draw_deadline = time.perf_counter() if self._draw_interval is not None else None

        self.has_exit = False

        Window._enable_event_queue = False
        for window in pyglet.app.windows:
            window.switch_to()
            window.dispatch_pending_events()

        platform_loop = pyglet.app.platform_event_loop
        platform_loop.start()
        pyglet.app.event_loop = self
        self.dispatch_event("on_enter")
        self.is_running = True
        self._gc_pacer.install()
        self._publish_frame_interval()

        try:
            while not self.has_exit:
                dt = self.clock.tick(poll=False)
                self._drain_events(platform_loop)

                if not pyglet.app.windows and not self._keep_alive_without_windows():
                    self.exit()
                    break

                now = time.perf_counter()
                if self._should_draw(now):
                    self._perform_draw(dt, now)

                timeout = self._before_wait(now)
                try:
                    max_step = float(os.environ.get("NUIITIVET_PYGLET_MAX_STEP", "0.05"))
                except Exception:
                    max_step = 0.05
                if max_step <= 0.0:
                    max_step = 0.05

                if timeout is None:
                    timeout = max_step
                else:
                    timeout = min(float(timeout), max_step)

                if timeout <= 0.0:
                    continue

                # On macOS, Cocoa's nextEventMatchingMask may effectively ignore
                # untilDate while the run loop is in a tracking mode (e.g.
                # window move/resize), causing long blocking even with a
                # nominal timeout. Sleep in Python and then poll events
                # non-blocking to keep the loop responsive.
                if sys.platform == "darwin":
                    deadline = time.perf_counter() + float(timeout)
                    # Keep pumping the platform loop during the wait.
                    # Sleeping for the full timeout in one go can make the
                    # app feel unresponsive while Cocoa is in tracking modes.
                    sleep_slice = 0.005
                    while not self.has_exit:
                        platform_loop.step(0.0)
                        remaining = deadline - time.perf_counter()
                        if remaining <= 0.0:
                            break
                        time.sleep(min(float(remaining), sleep_slice))
                else:
                    platform_loop.step(timeout)
        finally:
            self.is_running = False
            self._gc_pacer.uninstall()
            try:
                self.dispatch_event("on_exit")
            finally:
                platform_loop.stop()

    async def run_async(self) -> None:
        """Run the event loop asynchronously."""
        import asyncio
        from pyglet.window import Window

        # First, so the trees on_start mounts can start async work on this loop.
        self._start()
        self._draw_pending = True
        self._next_draw_deadline = time.perf_counter() if self._draw_interval is not None else None

        self.has_exit = False

        Window._enable_event_queue = False
        for window in pyglet.app.windows:
            window.switch_to()
            window.dispatch_pending_events()

        platform_loop = pyglet.app.platform_event_loop
        platform_loop.start()
        pyglet.app.event_loop = self
        self.dispatch_event("on_enter")
        self.is_running = True
        self._gc_pacer.install()
        self._publish_frame_interval()

        try:
            while not self.has_exit:
                dt = self.clock.tick(poll=False)
                self._drain_events(platform_loop)

                if not pyglet.app.windows and not self._keep_alive_without_windows():
                    self.exit()
                    break

                now = time.perf_counter()
                if self._should_draw(now):
                    self._perform_draw(dt, now)

                timeout = self._before_wait(now)
                if timeout is None:
                    # No timeout: wait indefinitely for an event
                    # But we must yield to asyncio loop
                    await asyncio.sleep(0.001)
                    platform_loop.step(0.0)
                elif timeout <= 0.0:
                    # Immediate timeout
                    await asyncio.sleep(0)
                    continue
                else:
                    # Wait for timeout or event
                    # We use a small slice to allow asyncio tasks to run
                    # TODO: This is a busy loop if timeout is large.
                    # Ideally we should wait on a file descriptor or similar.
                    # For now, we cap the sleep to a small value to keep UI responsive
                    # and allow other tasks to run.
                    sleep_time = min(timeout, 0.016)  # Max 16ms sleep
                    await asyncio.sleep(sleep_time)
                    platform_loop.step(0.0)

        finally:
            self.is_running = False
            self._gc_pacer.uninstall()
            try:
                self.dispatch_event("on_exit")
            finally:
                platform_loop.stop()

    def _normalise_interval(self, draw_fps: Optional[float]) -> Optional[float]:
        if draw_fps is None:
            return None
        fps_value = float(draw_fps)
        if fps_value <= 0:
            return None
        return 1.0 / fps_value

    def _publish_frame_interval(self) -> None:
        """Tell the frame clock the time one frame has: the display's refresh period, or the cadence when longer."""
        interval = _display_refresh_interval()
        if self._draw_interval is not None:
            interval = max(interval, self._draw_interval)
        set_frame_interval(interval)

    def _keep_alive_without_windows(self) -> bool:
        """Whether the loop should keep running with zero open windows.

        ``ExitPolicy.EXPLICIT`` apps keep running until ``app.exit()``; every
        other policy exits when the last window is gone.
        """
        probe = self._keep_running_without_windows
        if probe is None:
            return False
        try:
            return bool(probe())
        except Exception:
            exception_once(logger, "pyglet_keep_alive_probe_exc", "keep_running_without_windows probe raised")
            return False

    def on_window_close(self, window: pyglet.window.BaseWindow) -> None:
        """Exit once the last OS window has closed, unless the loop goes on without windows."""
        # pyglet's handler exits at the last window whatever the exit policy.
        if not self._keep_alive_without_windows():
            super().on_window_close(window)

    def _dispatch_window_events(self) -> None:
        # A window mid-close (``has_exit``) is left alone here: closing removes
        # it from ``pyglet.app.windows``, and whether the *app* exits is the
        # App's exit policy, not this loop's call.
        for window in list(pyglet.app.windows):
            window.dispatch_events()

    def _drain_events(self, platform_loop) -> None:
        platform_loop.dispatch_posted_events()
        self._dispatch_window_events()

        # Avoid starving rendering when events arrive continuously.
        # If we drain indefinitely (e.g., rapid clicks/motion), the UI can
        # appear frozen because draw never runs.
        start = time.perf_counter()
        max_spins = 500
        spins = 0
        while not self.has_exit:
            timed_out = platform_loop.step(0.0)
            platform_loop.dispatch_posted_events()
            self._dispatch_window_events()
            if timed_out:
                break
            spins += 1
            if spins >= max_spins or (time.perf_counter() - start) >= 0.005:
                break

    def _should_draw(self, now: float) -> bool:
        # A frame is only produced when something has invalidated. Without a
        # pending request the tree is clean, so there is nothing to draw and no
        # buffer to flip — the front buffer keeps showing the last frame.
        if not self._draw_pending:
            return False

        # No cadence: draw as soon as a request arrives.
        if self._draw_interval is None or self._next_draw_deadline is None:
            return True

        # With a cadence, the deadline *throttles* rather than triggers: draw
        # only once enough time has elapsed since the last frame. `draw_fps` is
        # therefore an upper bound on frame rate, not a mandate to draw.
        return now >= self._next_draw_deadline

    def _perform_draw(self, dt: float, now: float) -> None:
        self._draw_pending = False
        begin_frame(now)
        self._gc_pacer.before_frame()
        try:
            self._draw_callback(dt)
        except RendererError:
            raise
        except Exception:
            exception_once(logger, "pyglet_event_loop_draw_callback_exc", "Draw callback raised")
        finally:
            end_frame()
            self._gc_pacer.after_frame(time.perf_counter())
            if self._draw_interval is not None:
                self._next_draw_deadline = now + self._draw_interval

    def _before_wait(self, now: float) -> Optional[float]:
        """The sleep timeout, idle work and the collector having run first when there is a wait ahead.

        A frame or a clock callback due now leaves both for a later wait. Idle
        work left over makes the timeout zero, so the loop comes straight back
        for it.
        """
        timeout = self._compute_sleep_timeout(now)
        if timeout is not None and timeout <= 0.0:
            return timeout
        budget = IDLE_BUDGET_SECONDS if timeout is None else min(timeout, IDLE_BUDGET_SECONDS)
        if run_idle_work(budget):
            timeout = 0.0
        self._gc_pacer.idle(time.perf_counter())
        return timeout

    def _compute_sleep_timeout(self, now: float) -> Optional[float]:
        clock_timeout = self.clock.get_sleep_time(True)
        if clock_timeout is not None and clock_timeout < 0:
            clock_timeout = 0.0

        # A draw is only produced when something is pending. When nothing is
        # pending the tree is clean, so there is no reason to wake for a draw at
        # all — regardless of any configured cadence. Waking on the cadence
        # deadline here would spin the loop at `draw_fps` doing nothing, which is
        # exactly the idle CPU cost on-demand drawing is meant to avoid.
        if self._draw_pending:
            if self._draw_interval is not None and self._next_draw_deadline is not None:
                # Cadence configured: wake when the throttle deadline is reached.
                remaining = self._next_draw_deadline - now
                draw_timeout = 0.0 if remaining <= 0 else remaining
            else:
                # No cadence: draw as soon as possible.
                draw_timeout = 0.0
            if clock_timeout is None:
                return draw_timeout
            return min(clock_timeout, draw_timeout)

        return clock_timeout
