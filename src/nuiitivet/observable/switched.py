"""``switch_map``: :meth:`map` for a function that takes time to answer.

``map`` declares "the value here is ``fn`` of the source". ``switch_map``
declares the same thing for an ``fn`` that cannot answer immediately, and adds
the one rule that difference forces: if the source changes again before an
answer arrives, that answer is **discarded** rather than raced against the newer
one. Everything the operator can and cannot express follows from being ``map``:

- a run starts only because the source's value changed,
- a run is discarded only because the source's value changed again, or the
  State is disposed,
- a run produces exactly one value.

Work that does not fit those three -- started by a button rather than a value,
reporting progress as it goes, stopped by an explicit Cancel -- is not a
mapping, and stays a hand-written worker (see
``samples/state-management/background_work.py``). Note that "how many pieces of
data come back" is not one of the three: a run that answers with items *and* a
total *and* a facet list still answers once, and returns them as one value.

``fn`` is either a plain function, run on a thread of its own, or a coroutine
function, run as a task on the UI thread's event loop. A ``@worker`` or
``@server`` function is the second kind, and the only kind that runs in a
browser, which has no thread to give the first.

**Failure is a value, not a channel.** ``fn`` runs where no caller is on the
stack, so an exception has nowhere to go. Rather than grow a second read
surface on the returned State -- which would not survive ``.map()``, and
would need its own supersede and clearing rules -- ``fn`` is expected to catch
what it can handle and *return* it, in whatever type the app already uses for
the result::

    def search(query: str, cancel: CancelToken) -> SearchOutcome:
        try:
            return SearchOutcome(items=search_api(query))
        except RequestError as exc:
            return SearchOutcome(error=str(exc))

An exception that escapes ``fn`` is therefore a bug, and is treated as one:
logged, reported to a test harness and delivered to no subscriber, exactly as
a raising ``map`` function is.
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import logging
import threading
from typing import Any, Awaitable, Callable, Optional, Sequence, TypeVar, Union

from nuiitivet.common.contained import boundary, listening, report_contained
from nuiitivet.common.logging_once import exception_once_per_exc
from nuiitivet.common.target import is_web

from ._sentinel import UNSET, _Unset
from .protocols import ReadOnlyStateProtocol
from .wrapper import SourceSubscribingState
from . import runtime

TIn = TypeVar("TIn")
TOut = TypeVar("TOut")


logger = logging.getLogger(__name__)


def _raised_message(name: str) -> str:
    """The log line for a run whose ``fn`` raised, naming the fix."""
    return (
        f"switch_map function {name!r} raised; no value was published. Catch what "
        "the screen should show and return it as a value"
    )


def _takes_value_and_token(fn: Callable[..., Any]) -> bool:
    """Whether ``fn`` accepts two positional arguments; ``True`` when its signature cannot be read."""
    try:
        signature = inspect.signature(fn)
    except (TypeError, ValueError):
        return True
    try:
        signature.bind(None, None)
    except TypeError:
        return False
    return True


class CancelToken:
    """Tells a run whether its result is still wanted.

    One token per run, created and set by whoever starts the run: ``switch_map``
    for its plain runs, and the worker and server functions for their calls.
    The function it is handed to only reads it. That is the whole difference
    from the hand-rolled ``threading.Event`` this replaces: there is no
    ``clear()`` to misuse and no way to mistake another run's flag for your
    own.

    Checking is **optional and cooperative** -- a superseded run's result is
    discarded whether or not it ever looks. Python cannot interrupt a thread
    from outside, so this only helps work with a seam to check at::

        def load(query: str, cancel: CancelToken) -> list[Row]:
            rows: list[Row] = []
            for page in range(PAGE_COUNT):
                if cancel.superseded:
                    return []          # stop paying for an answer nobody wants
                rows += fetch(query, page)
            return rows

    A single blocking call has no such seam, and gains nothing from the token.
    """

    __slots__ = ("_flag",)

    def __init__(self) -> None:
        # An Event rather than a bool: set on the UI thread, read on the worker.
        self._flag = threading.Event()

    @property
    def superseded(self) -> bool:
        """Whether a newer run has started, making this run's result unwanted."""
        return self._flag.is_set()

    @property
    def cancelled(self) -> bool:
        """Whether the caller of a server function stopped waiting for it."""
        return self._flag.is_set()

    def supersede(self) -> None:
        """Mark the run's result as unwanted, for good.

        Superseding and cancelling set the same flag: both ``superseded`` and
        ``cancelled`` read ``True`` afterwards. ``superseded`` is the name for
        a run a newer run replaced, ``cancelled`` for a call its caller
        stopped waiting for. Safe to call from any thread, and more than once.
        """
        self._flag.set()


class SwitchMappedState(SourceSubscribingState[TIn, TOut]):
    """State of the newest run's result, superseding runs still in flight.

    ``value`` is ``initial`` until the first run lands, then the most recent
    landed result::

        results = query.debounce(0.3).switch_map(search, initial=SearchOutcome())

    A run's result never lands once a newer source value has arrived, whether
    the run answered before it or after.

    ``initial`` is required and keyword-only for the same reason as
    ``filter``'s: this State has no value derivable from its
    source, so the caller states what the UI shows meanwhile. Unlike ``filter``,
    **no run starts at construction** -- building a ViewModel should not fire
    I/O, and the source's construction-time value is usually the empty one -- so
    ``initial`` here means "no run has landed yet".

    A plain ``fn`` takes ``(value, CancelToken)`` and never runs on the UI
    thread. It may read States, but must not touch widgets or anything
    else the UI thread owns, the same constraint a compute function
    keeps. Results are marshalled back before they are published, so
    subscribers and bindings still run on the UI thread. A plain ``fn`` that
    cannot take the token raises ``TypeError`` at construction, and so does any
    plain ``fn`` in a browser, which has one thread.

    A coroutine ``fn`` takes ``(value)`` and runs as a task on the event loop;
    a superseded run is a cancelled task. This is how a ``@server`` function
    is passed::

        results = query.debounce(0.3).switch_map(search_products, initial=SearchOutcome())

    Lifetime follows the contract in :mod:`~nuiitivet.observable.wrapper`: hold
    this object, or the ``Disposable`` from :meth:`subscribe`, for as long as the
    results are wanted. :meth:`dispose` supersedes whatever is in flight.
    """

    def __init__(
        self,
        source: ReadOnlyStateProtocol[TIn],
        fn: Union[Callable[[TIn, CancelToken], TOut], Callable[[TIn], Awaitable[TOut]]],
        *,
        initial: TOut,
    ):
        # Either shape is called by the run that matches it.
        self._fn: Callable[..., Any] = fn
        # An object with an async __call__ is a coroutine function too.
        self._is_coroutine = inspect.iscoroutinefunction(fn) or inspect.iscoroutinefunction(
            getattr(fn, "__call__", None)
        )
        if not self._is_coroutine and is_web():
            # Raised here rather than at the first run, where the thread's
            # RuntimeError would surface in a subscriber far from this line.
            raise TypeError(
                f"switch_map cannot run the plain function {self._fn_name()!r} in a browser, "
                "which has one thread. Mark a module-level function @nv.worker, or "
                "@nv.server when it needs a server, and pass that."
            )
        if not self._is_coroutine and not _takes_value_and_token(fn):
            # Raised here rather than at the first run, where the call's TypeError
            # would be logged as a broken function on a worker thread.
            raise TypeError(
                f"switch_map calls the plain function {self._fn_name()!r} with the value and a "
                "CancelToken: add a cancel: nv.CancelToken parameter, or make it an async def, "
                "which is called with the value alone."
            )
        self._initial = initial
        self._lock = threading.Lock()
        self._current_token: Optional[CancelToken] = None
        self._current_task: Optional["asyncio.Task[Any]"] = None
        self._pending_result: TOut | _Unset = UNSET
        super().__init__(source)

    def _seed(self, source: ReadOnlyStateProtocol[TIn]) -> TOut:
        # The source is deliberately not read: its value has no bearing on what
        # a run would return, and no run has been started to find out.
        return self._initial

    def _clock_callbacks(self) -> Sequence[Callable[[float], None]]:
        return (self._flush,)

    # -- running -----------------------------------------------------------

    def _on_source_changed(self, value: TIn) -> None:
        token = CancelToken()
        with self._lock:
            if self._disposed:
                return
            if self._current_token is not None:
                self._current_token.supersede()
            self._current_token = token
            # Anything staged by the run just superseded is now unwanted, and
            # dropping it here means a flush already scheduled finds nothing.
            self._pending_result = UNSET
            task, self._current_task = self._current_task, None
        if task is not None:
            task.cancel()

        if self._is_coroutine:
            from nuiitivet.widgeting.callbacks import spawn_task

            spawned = spawn_task(self._run_task(value, token), owner_name=f"switch_map:{self._fn_name()}")
            with self._lock:
                # A dispose or a newer run since the check above found no task to cancel.
                current = not self._disposed and token is self._current_token
                if current:
                    self._current_task = spawned
            if not current and spawned is not None:
                spawned.cancel()
            return

        thread = threading.Thread(
            target=self._run,
            args=(value, token, runtime.clock, boundary()),
            name=f"switch_map:{self._fn_name()}",
            daemon=True,
        )
        thread.start()

    def _fn_name(self) -> str:
        return getattr(self._fn, "__qualname__", None) or type(self._fn).__name__

    def _run(self, value: TIn, token: CancelToken, started_under: runtime.Clock, since: int) -> None:
        """The body of one run, on its own thread."""
        try:
            result = self._fn(value, token)
        except Exception as exc:
            # A failure the UI should render is a value ``fn`` returns, so
            # reaching here means ``fn`` itself is broken: a bug to log, not a
            # result to publish. Keyed by the function so two different
            # switch_maps cannot de-duplicate each other's bug into silence.
            exception_once_per_exc(
                logger,
                f"switch_map_fn_raised:{self._fn_name()}",
                _raised_message(self._fn_name()),
            )
            # On the clock the run started under, and only to the test it started in.
            if listening():
                started_under.schedule_once(functools.partial(self._report_on_clock, exc, since), 0)
            return
        self._deliver(result, token)

    def _report(self, exc: BaseException, since: Optional[int] = None) -> None:
        report_contained(exc, owner=self._fn_name(), site="switch_map function", since=since)

    def _report_on_clock(self, exc: BaseException, since: int, _dt: float) -> None:
        self._report(exc, since)

    async def _run_task(self, value: TIn, token: CancelToken) -> None:
        """The body of one run, as a task on the event loop."""
        try:
            result = await self._fn(value)
        except Exception as exc:
            exception_once_per_exc(
                logger,
                f"switch_map_fn_raised:{self._fn_name()}",
                _raised_message(self._fn_name()),
            )
            self._report(exc)
            return
        self._deliver(result, token)

    def _deliver(self, result: TOut, token: CancelToken) -> None:
        """Stage ``result`` for publication, if this run is still the current one.

        The staging is what makes a superseded result unable to land from any
        path -- including ``fn``'s own ``except`` and ``finally`` -- because the
        test is on identity with the live token rather than on a flag the run
        might have read a moment too early.
        """
        with self._lock:
            if self._disposed or token is not self._current_token:
                return
            self._pending_result = result

        # Always through the clock, never straight to subscribers: a plain run
        # delivers from its worker, and a coroutine run takes the same one-tick
        # path so that both kinds land alike.
        runtime.clock.schedule_once(self._flush, 0)

    def _flush(self, dt: float) -> None:
        """Publish the staged result on the UI thread."""
        with self._lock:
            pending = self._pending_result
            if pending is UNSET or self._disposed:
                return
            self._pending_result = UNSET

        # Outside the lock: subscribers run arbitrary app code, and a binding
        # that reads back through this State would deadlock on a re-entrant
        # acquire.
        self._emit_to_subscribers(pending)

    # -- lifetime ----------------------------------------------------------

    def _release(self) -> None:
        # Base first: it sets ``_disposed`` and drops the source subscription,
        # so no further run can start while this is finishing.
        super()._release()
        with self._lock:
            token = self._current_token
            self._current_token = None
            self._pending_result = UNSET
            task, self._current_task = self._current_task, None
        if token is not None:
            token.supersede()
        if task is not None:
            task.cancel()
