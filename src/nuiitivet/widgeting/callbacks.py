from __future__ import annotations

import asyncio
import contextlib
import inspect
import logging
import types
from collections.abc import Awaitable, Coroutine, Generator, Iterator
from typing import Any, Callable, Optional, Set, TypeVar, Union, cast

from nuiitivet.common.call_probe import CallKind, call_probe, probed_steps
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once_per_exc, warning_once
from nuiitivet.observable import batch, detach_batch

logger = logging.getLogger(__name__)

#: Observers notified of every task :func:`spawn_task` creates. A *set*: one test
#: may drive more than one harness, and each keeps its own registry.
_task_observers: Set[Callable[["asyncio.Task[Any]"], None]] = set()

# ``None`` in a plain run; a dev session sets it to tell an event handler's writes from other code's.
_handler_task_listener: Optional[Callable[["asyncio.Task[Any]", CallKind, Callable[..., Any]], None]] = None


def set_handler_task_listener(
    listener: Optional[Callable[["asyncio.Task[Any]", CallKind, Callable[..., Any]], None]],
) -> Optional[Callable[["asyncio.Task[Any]", CallKind, Callable[..., Any]], None]]:
    """Install the function told of each task an async handler runs in, or clear it with ``None``.

    The listener receives the task, what the framework calls the handler, and
    the app's function.

    Args:
        listener: Called on the UI thread, before the task's first step.

    Returns:
        The listener that was installed.
    """
    global _handler_task_listener
    previous = _handler_task_listener
    _handler_task_listener = listener
    return previous


class UnschedulableAsyncWork(BaseException):
    """Async work was requested with no event loop to run it on.

    Raised only while a test harness is observing (see :data:`_task_observers`).
    In production the same work is closed and logged once per owner. A test
    that carries on would be asserting
    against a handler that never ran, which is the failure this exists to remove.

    **A BaseException on purpose.** Containment does not live at one layer: an
    event handler is invoked inside ``PointerInputNode._invoke_callback``, which
    runs inside a dispatch that ``runtime.app_events`` wraps in its own
    ``except Exception`` -- and there are dozens more such sites. Raising an
    ordinary exception here reaches none of them; it becomes one log line, once
    per process, which is the silence this is meant to break. Like
    ``KeyboardInterrupt`` and ``asyncio.CancelledError``, this is a signal to the
    runner rather than an error the app can handle, so it declines to be caught.
    ``pytest.raises`` accepts it unchanged.
    """


def spawn_task(coro: "Coroutine[Any, Any, Any]", *, owner_name: str = "<unknown>") -> "asyncio.Task[Any] | None":
    """Schedule framework-owned async work on the running event loop.

    Args:
        coro: The coroutine to run. Always consumed: scheduled, or closed.
        owner_name: Who asked, for the diagnostic when the work is dropped.

    Returns:
        The scheduled task. ``None`` when no event loop is running, as in
        ``render_to_png()`` or after ``run()`` has returned: the work is
        closed, never to run, and logged once per owner. Callers that need to
        cancel the work later (e.g. on unmount) should keep the task.

    Raises:
        UnschedulableAsyncWork: No running loop, *and* a test harness is
            observing.
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        # Closed, or it is collected unawaited and Python blames framework
        # code for a warning the caller cannot see.
        coro.close()
        if _task_observers:
            raise UnschedulableAsyncWork(
                f"async work from {owner_name} could not be scheduled: no event loop "
                "is running, so it never ran and never will. The test would be "
                "asserting on a handler that did nothing. Make the test 'async def' "
                "and 'await app.idle()' after the action -- the harness runs it on a "
                "real loop, exactly as production does."
            )
        warning_once(
            logger,
            f"unschedulable_async_work:{owner_name}",
            "Async work from %s was dropped: no event loop is running.",
            owner_name,
        )
        return None
    task = loop.create_task(coro)
    for observe in tuple(_task_observers):
        observe(task)
    return task


# ---------------------------------------------------------------------------
# Shared type aliases for user-facing event handler parameters.
# Each alias accepts both a synchronous and an async callable so that
# users can write either ``def on_click(): ...`` or
# ``async def on_click(): ...`` without mypy errors.
# ---------------------------------------------------------------------------

#: No-arg, fire-and-forget callback (e.g. on_click).
VoidCallback = Union[Callable[[], None], Callable[[], Awaitable[None]]]
#: Single ``bool`` argument callback (e.g. on_hover).
BoolCallback = Union[Callable[[bool], None], Callable[[bool], Awaitable[None]]]
#: Optional ``bool`` argument callback (e.g. on_change for tristate toggles).
OptionalBoolCallback = Union[
    Callable[[Optional[bool]], None],
    Callable[[Optional[bool]], Awaitable[None]],
]
#: Single ``str`` argument callback (e.g. on_change for text inputs).
StrCallback = Union[Callable[[str], None], Callable[[str], Awaitable[None]]]
_T = TypeVar("_T")
#: Single-value callback of any type, as ``ValueCallback[float]`` (e.g. on_change for a slider).
ValueCallback = Union[Callable[[_T], None], Callable[[_T], Awaitable[None]]]


def invoke_event_handler(
    cb: Callable[..., Any],
    *args: Any,
    error_key: str,
    error_msg: str,
    owner_name: str = "<unknown>",
    kind: CallKind = "event handler",
) -> "asyncio.Task[None] | None":
    """Invoke an event handler, scheduling it as a task if it is async.

    An exception the handler raises never reaches the caller. It is logged once
    per distinct failure and handed to :func:`report_contained`. An async
    handler runs as a task, outside the caller's batch: each step from one
    ``await`` to the next runs in a batch of its own. Its exception is logged
    in its task. While a test harness observes, it also ends the task.

    Args:
        cb: The handler.
        *args: Its arguments.
        error_key: The log key of a failure, and the site a test harness is told.
        error_msg: The log message of a failure.
        owner_name: Who owns the handler, for the log.
        kind: What a dev session calls the handler when it reports it as slow.

    Returns:
        The scheduled task when *cb* is async and an event loop is running,
        otherwise ``None``. Callers that need to cancel the handler later (e.g.
        on unmount) should keep it.

    Raises:
        UnschedulableAsyncWork: *cb* is async, no event loop is running, and a
            test harness is observing. Never in production.
    """
    # Only the synchronous call is contained here. Scheduling is deliberately
    # outside: UnschedulableAsyncWork is the harness's own signal, and catching
    # it below would turn it into a single log line -- once per process, since
    # exception_once_per_exc de-duplicates -- which is exactly the silence it
    # exists to break.
    probe = call_probe()
    try:
        result = cb(*args) if probe is None else probe.call(kind, cb, *args)
    except Exception as exc:
        exception_once_per_exc(
            logger,
            f"{error_key}_exc:{owner_name}",
            f"{error_msg} (owner=%s)",
            owner_name,
        )
        # The synchronous mirror of _run_handler's re-raise below. That one can
        # re-raise because the task is the harness's to await; this one is on
        # the frame's own call stack, where unwinding would abandon the rest of
        # the dispatch. So it is reported and the frame continues.
        report_contained(exc, owner=owner_name, site=error_key)
        return None

    if not inspect.isawaitable(result):
        return None
    return schedule_handler(
        cb, result, error_key=error_key, error_msg=error_msg, owner_name=owner_name, kind=kind
    )


@contextlib.contextmanager
def handler_batch(*, error_key: str, owner_name: str) -> Iterator[None]:
    """Run the body in one batch, as the window runs an input event's handlers.

    For a caller the OS calls outside the window's input dispatch, such as a
    native menu or the tray. A failure of the batch's flush, a derivation in
    a feedback loop, is logged and reported like a handler's, not raised into
    the OS's callback. An exception from the body itself passes through.

    Args:
        error_key: The log key of a flush failure, and the site a test harness is told.
        owner_name: Who owns the handlers, for the log.
    """
    body_done = False
    try:
        with batch():
            yield
            body_done = True
    except Exception as exc:
        if not body_done:
            raise
        _report_flush_failure(exc, error_key=error_key, owner_name=owner_name)


def _report_flush_failure(exc: Exception, *, error_key: str, owner_name: str) -> None:
    exception_once_per_exc(logger, f"{error_key}_flush_exc:{owner_name}", "A batch flush raised (owner=%s)", owner_name)
    report_contained(exc, owner=owner_name, site=error_key)


def schedule_handler(
    cb: Callable[..., Any],
    awaitable: Awaitable[Any],
    *,
    error_key: str,
    error_msg: str,
    owner_name: str = "<unknown>",
    kind: CallKind = "event handler",
) -> "asyncio.Task[None] | None":
    """Schedule what an async handler returned, as :func:`invoke_event_handler` does.

    Each step from one ``await`` to the next runs in a batch of its own. A
    failure of that batch's flush is logged, and the handler goes on.

    Args:
        cb: The handler that returned *awaitable*.
        awaitable: What the handler returned.
        error_key: The log key of a failure, and the site a test harness is told.
        error_msg: The log message of a failure.
        owner_name: Who owns the handler, for the log.
        kind: What a dev session calls the handler when it reports it as slow.

    Returns:
        The scheduled task, or ``None`` when no event loop is running and the
        work was dropped (see :func:`spawn_task`).

    Raises:
        UnschedulableAsyncWork: No event loop is running, and a test harness is
            observing. Never in production.
    """
    wrapper = _run_handler(
        probed_steps(kind, cb, awaitable), error_key=error_key, error_msg=error_msg, owner_name=owner_name
    )
    try:
        task = spawn_task(wrapper, owner_name=owner_name)
    except BaseException:
        # spawn_task closed the wrapper; the handler's own coroutine is nested
        # inside it and never started, so it needs closing on its own.
        _close_unstarted(awaitable)
        raise
    if task is None:
        # Same nesting: the closed wrapper leaves the handler's coroutine unstarted.
        _close_unstarted(awaitable)
        return None
    listener = _handler_task_listener
    if listener is not None:
        try:
            listener(task, kind, cb)
        except Exception:
            logger.debug("handler task listener raised", exc_info=True)
    return task


async def _run_handler(
    awaitable: Awaitable[Any],
    *,
    error_key: str,
    error_msg: str,
    owner_name: str,
) -> None:
    # Async tasks should not inherit the synchronous batch context because the
    # batch will likely exit before the task completes.
    detach_batch()
    try:
        await cast("Awaitable[Any]", _batched_steps(awaitable, error_key=error_key, owner_name=owner_name))
    except asyncio.CancelledError:
        raise
    except Exception:
        exception_once_per_exc(
            logger,
            f"async_{error_key}_exc:{owner_name}",
            f"Async {error_msg} (owner=%s)",
            owner_name,
        )
        # Contained in production -- one broken handler must not kill the frame.
        # Under a test harness the containment is the bug: the task would
        # complete successfully and a handler that raised on line one would read
        # as a handler that worked. The harness retrieves it from the task.
        if _task_observers:
            raise


@types.coroutine
def _batched_steps(awaitable: Awaitable[Any], *, error_key: str, owner_name: str) -> Generator[Any, Any, Any]:
    """Run *awaitable* one step at a time, each step in a batch that closes before it suspends.

    *awaitable* is anything ``await`` takes: a coroutine, a Future, an object
    with ``__await__``, or a generator-based coroutine, as ``probed_steps``
    returns in a dev session. Each step is driven as ``yield from`` drives it.
    A failure of a step's flush is logged and reported, and the handler goes on.
    """
    steps: Iterator[Any]
    if isinstance(awaitable, types.GeneratorType):
        steps = awaitable
    else:
        steps = awaitable.__await__()
    value: Any = None
    error: BaseException | None = None
    while True:
        stepped = False
        try:
            with batch():
                yielded = _step(steps, value, error)
                stepped = True
        except StopIteration as stop:
            return stop.value
        except Exception as exc:
            if not stepped:
                raise  # the step's own exception: *steps* is done
            # The flush raised after the step suspended: a derivation in a
            # feedback loop. Reported as a handler's failure; the handler goes on.
            _report_flush_failure(exc, error_key=f"async_{error_key}", owner_name=owner_name)
        except BaseException:
            _close(steps)
            raise
        value, error = None, None
        try:
            value = yield yielded
        except GeneratorExit:
            _close(steps)
            raise
        except BaseException as exc:
            error = exc


def _close(steps: Iterator[Any]) -> None:
    close = getattr(steps, "close", None)
    if close is not None:
        close()


def _step(steps: Iterator[Any], value: Any, error: BaseException | None) -> Any:
    """Resume *steps* once, as ``yield from`` does: throw *error*, else send *value*."""
    if error is not None:
        throw = getattr(steps, "throw", None)
        if throw is None:
            raise error
        return throw(error)
    if value is None:
        return next(steps)
    return cast(Generator[Any, Any, Any], steps).send(value)


def _close_unstarted(awaitable: Awaitable[Any]) -> None:
    """Close *awaitable* if it is a coroutine that will now never run.

    Guarded, because ``inspect.isawaitable`` is also true for a ``Future`` and
    for anything with ``__await__``, neither of which has ``close()``.
    """
    if inspect.iscoroutine(awaitable):
        awaitable.close()
