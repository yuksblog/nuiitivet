"""The report of an exception the framework caught from app code and carried on past."""

from __future__ import annotations

import dataclasses
import logging
import threading
from typing import Callable, Optional, Set

from nuiitivet.common.logging_once import exception_once_per_exc

logger = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True, eq=False)
class ContainedError:
    """An exception the framework caught from user code and carried on past.

    Compared by identity, not by value: one containment produces one record,
    handed to every listening sink, and two harnesses in one test have to agree
    on whether *this* failure has been reported yet. Two separate failures that
    happen to look alike are two failures.

    Attributes:
        exc: The original exception, traceback intact.
        owner: Who raised it -- the widget's type name, or the handler's
            ``owner_name``.
        site: Which containment reported it, so a test's message can say what
            the framework was doing rather than only what failed.
    """

    exc: BaseException
    owner: str
    site: str


#: Sinks notified of every exception the framework contains on behalf of user
#: code. A *set*: one test may drive more than one harness, and each keeps its own.
_error_sinks: Set[Callable[[ContainedError], None]] = set()

# How many tests have started. Held while a report checks it and reaches the
# sinks, so a test that starts meanwhile cannot receive a report of the last one.
_boundary_lock = threading.RLock()
_boundary = 0


def boundary() -> int:
    """How many tests have started: the value to pass as ``since`` for work that can outlive its test."""
    return _boundary


def listening() -> bool:
    """Whether a harness listens: work that would defer a report arms nothing when none does."""
    return bool(_error_sinks)


def mark_boundary() -> None:
    """Plugin-only: a test starts, so a report of work started before it is dropped."""
    global _boundary
    with _boundary_lock:
        _boundary += 1


def report_contained(exc: BaseException, *, owner: str, site: str, since: Optional[int] = None) -> None:
    """Tell any listening harness that user code raised and was contained.

    Called from *inside* the ``except`` blocks that already log and swallow, and
    it changes none of them: the exception stays caught, stays logged, and the
    frame still survives. Containment is correct in production -- one broken
    callback must not kill the frame -- and wrong in a test, where it lets an
    ``on_click`` that raised read as an ``on_click`` that worked. Production
    pays one iteration over an empty set.

    Work that can outlive the test that started it, such as a thread the
    framework starts or a callback on the fallback clock's thread, passes the
    :func:`boundary` it started under as ``since``. A report whose test has
    ended is dropped, so it cannot fail a later test. A thread the framework
    starts also reports through the clock it started under, which the next
    test does not pump.

    A sink must not raise. One that does is logged once, and its report is
    dropped.
    """
    if not _error_sinks:
        return
    contained = ContainedError(exc, owner, site)
    with _boundary_lock:
        if since is not None and since != _boundary:
            return
        for sink in tuple(_error_sinks):
            try:
                sink(contained)
            except Exception:
                exception_once_per_exc(
                    logger,
                    f"contained_error_sink_exc:{site}",
                    "A contained-error sink raised; the report was dropped (site=%s)",
                    site,
                )


def callback_owner(callback: Callable[..., object]) -> str:
    """The ``owner`` to report for ``callback``: a bound method's object type, else the callback's own name."""
    owner = getattr(callback, "__self__", None)
    if owner is not None:
        return type(owner).__name__
    return getattr(callback, "__qualname__", None) or type(callback).__name__


__all__ = ["ContainedError", "boundary", "callback_owner", "listening", "mark_boundary", "report_contained"]
