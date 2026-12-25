from __future__ import annotations

import functools
import heapq
import itertools
import logging
import threading
from typing import TYPE_CHECKING, Any, Dict, Iterable, List, Optional, Set, Tuple

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once_per_exc
from nuiitivet.runtime.threading import is_ui_thread

from .contexts import _batch_context
from . import runtime

if TYPE_CHECKING:
    from .computed import ComputedState
    from .value import _StateValue

_MAX_RUNS_PER_FLUSH = 100

logger = logging.getLogger(__name__)

# Per dispatching State written off the UI thread: its latest write in the batch and that write's number.
_DeferredWrites = Dict["_StateValue[Any]", Tuple[Any, int]]


class BatchContext:
    def __init__(self):
        self._depth = 0
        self._flushing = False
        self._pending_computeds: Set[Any] = set()
        # ``None`` once the flush took them: a later write is queued on its own.
        self._deferred: Optional[_DeferredWrites] = {}
        self._deferred_lock = threading.Lock()
        # Set on the batch that lands a worker's batch: every derivation runs where it runs.
        self._lands_deferred = False

    def __enter__(self):
        if self._depth == 0:
            with self._deferred_lock:
                self._deferred = {}
        self._depth += 1
        _batch_context.set(self)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self._depth -= 1
        if self._depth == 0:
            self._flushing = True
            try:
                if exc_type is None:
                    self._flush()
                else:
                    self._flush_past(exc_val)
            finally:
                self._flushing = False
                _batch_context.set(None)
                self._pending_computeds.clear()

    def _flush_past(self, exc: BaseException) -> None:
        """Flush while ``exc`` leaves the batch; a failure of the flush is contained so that ``exc`` goes on."""
        try:
            self._flush()
        except Exception as flush_exc:
            exception_once_per_exc(
                logger,
                "batch_flush_raised",
                "A batch flush raised while %s left the batch",
                type(exc).__name__,
            )
            report_contained(flush_exc, owner="batch", site="batch flush")

    @property
    def is_open(self) -> bool:
        """Whether a write here is deferred: from the outermost enter until its flush returns.

        A task or callback scheduled inside the batch copies the context that
        points here. Its writes after the exit notify at once.
        """
        return self._depth > 0 or self._flushing

    def nested(self):
        """Return a context manager that increments/decrements depth without creating a new context."""
        return self

    def record_deferred(self, state: _StateValue[Any], value: Any, number: int) -> bool:
        """Hold the write of ``value`` to ``state`` until this batch lands on the UI thread.

        A dispatching State written off the UI thread calls this with the
        write's number. False once the flush took the batch's writes: the
        State queues that write on its own.
        """
        with self._deferred_lock:
            if self._deferred is None:
                return False
            self._deferred[state] = (value, number)
            return True

    def record_computed(self, computed: Any) -> None:
        if len(self._pending_computeds) > 1000:
            raise RuntimeError(
                "Batch computed queue size limit exceeded (>1000). "
                "Possible infinite loop in ComputedState dependencies."
            )
        self._pending_computeds.add(computed)

    def _flush(self) -> None:
        first = list(self._pending_computeds)
        self._pending_computeds.clear()

        # A dispatching derivation's subscribers may touch widgets: off the UI thread it waits for it.
        held: Optional[List[ComputedState[Any]]] = None if self._lands_deferred or is_ui_thread() else []
        try:
            self._recompute_in_depth_order(first, held)
        finally:
            with self._deferred_lock:
                deferred, self._deferred = self._deferred or {}, None
            if deferred or held:
                runtime.clock.schedule_once(functools.partial(_land, deferred, held or []), 0)

    def _recompute_in_depth_order(
        self, first: List[ComputedState[Any]], held: Optional[List[ComputedState[Any]]]
    ) -> None:
        """Recompute the queued derivations, the shallowest first.

        A derivation notified after its run read an old value, so it runs again.
        With ``held`` given, a dispatching derivation is added to it instead of
        run, and so is one fed, at any distance, by a held derivation or a
        State whose write this batch defers.

        Raises:
            RuntimeError: A derivation ran more than ``_MAX_RUNS_PER_FLUSH``
                times: a subscriber keeps writing a State the derivation reads.
        """
        heap: List[Tuple[int, int, ComputedState[Any]]] = []
        queued: Set[ComputedState[Any]] = set()
        runs: Dict[ComputedState[Any], int] = {}
        arrival = itertools.count()

        def push(computeds: Iterable[ComputedState[Any]]) -> None:
            for computed in computeds:
                if computed not in queued:
                    queued.add(computed)
                    heapq.heappush(heap, (computed._flush_depth(), next(arrival), computed))

        push(first)
        while heap:
            _, _, computed = heapq.heappop(heap)
            queued.discard(computed)
            if held is not None and (computed._dispatch_to_ui or self._reads_held(computed, held)):
                held.append(computed)
                continue
            runs[computed] = runs.get(computed, 0) + 1
            if runs[computed] > _MAX_RUNS_PER_FLUSH:
                raise RuntimeError(
                    f"A derivation recomputed more than {_MAX_RUNS_PER_FLUSH} times in one batch flush. "
                    "Possible feedback loop: a subscriber writes a State the derivation reads."
                )
            computed._recompute_and_notify()

            notified = list(self._pending_computeds)
            self._pending_computeds.clear()
            push(notified)

    def _reads_held(self, computed: ComputedState[Any], held: List[ComputedState[Any]]) -> bool:
        """Whether what ``computed``'s last run read is fed, at any distance, by what lands on the UI thread."""
        seen: Set[int] = set()
        stack: List[Any] = _read_deps(computed)
        while stack:
            node = stack.pop()
            if id(node) in seen:
                continue
            seen.add(id(node))
            if node in held or self._defers(node):
                return True
            source = getattr(node, "_source", None)
            if source is not None:
                stack.append(source)
            stack.extend(_read_deps(node))
        return False

    def _defers(self, state: Any) -> bool:
        with self._deferred_lock:
            return self._deferred is not None and state in self._deferred


def _read_deps(node: Any) -> List[Any]:
    """What a derivation's last run read; nothing for any other node."""
    if getattr(node, "_deps", None) is None:
        return []
    # A run on another thread adds to the set under this lock.
    with node._lock:
        return list(node._deps)


def _land(writes: _DeferredWrites, computeds: List[ComputedState[Any]], _dt: float) -> None:
    """Apply a worker batch's deferred writes and run its held derivations, in one batch."""
    ctx = batch()
    if not ctx.is_open:
        ctx._lands_deferred = True
    with ctx:
        for state, (value, number) in writes.items():
            # Each write on its own: one that raises leaves the others to land.
            try:
                state._land_queued(value, number)
            except Exception as exc:
                exception_once_per_exc(logger, "batch_land_raised", "A deferred write raised as its batch landed")
                report_contained(exc, owner="batch", site="batch landing")
        for computed in computeds:
            ctx.record_computed(computed)


def batch() -> BatchContext:
    """Context manager that holds back the derivations the State writes inside it reach.

    A write notifies the State's own subscribers at once. A derivation it
    reaches recomputes when the outermost batch exits, also when an exception
    exits it; a failure of that recompute is then logged and the exception
    goes on. Until then, reading the derivation gives its value from before
    the writes.

    Exited off the UI thread, the batch leaves to the UI thread the writes
    of the dispatching States, the dispatching derivations and every
    derivation they feed. These land there together at the clock's next tick,
    in one batch: a derivation over two of them recomputes once. The other
    derivations, made with ``dispatch=False``, recompute on the exiting
    thread.

    Inside an open batch it returns that batch.
    """
    current: Optional[Any] = _batch_context.get()
    if current is not None and current.is_open:
        return current
    return BatchContext()


def detach_batch() -> None:
    """Detach the current execution context from any active batch.

    This is useful for async tasks spawned from within a batch that should
    not inherit the batch context (as they will outlive the batch scope).
    """
    _batch_context.set(None)
