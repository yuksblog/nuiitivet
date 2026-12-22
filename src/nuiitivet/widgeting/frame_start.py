"""The start of a frame: the app code queued since the last frame runs, before the layout."""

from __future__ import annotations

import logging
from typing import Callable, Optional, TypeVar

from nuiitivet.common.call_probe import run_frame_start
from nuiitivet.common.logging_once import exception_once

from .shown import flush_shown_changes, shown_changes_waiting
from .view_model import stops_at_exit
from .widget_binding import flush_binding_invalidations
from .widget_builder import flush_queued_rebuilds, flush_scope_recompositions
from .widget_size_change import flush_deferred_renders, flush_size_change_callbacks

_logger = logging.getLogger(__name__)

T = TypeVar("T")


def run_frame_queues(
    *,
    before: Optional[Callable[[], object]] = None,
    strict: bool = False,
    only_if_resized: bool = False,
    widget: Optional[object] = None,
) -> bool:
    """Run what is queued for the start of a frame, told to a dev session's probe as one frame start.

    A frame, and each pass a settle or a one-shot render runs in place of one,
    runs the queues here and nowhere else. The widgets that become shown hear
    of it first, and those a size callback or a build makes shown after the
    builds, so what they ask for runs in this frame. The size callbacks
    the last layout queued run next, so the States they write land in this
    frame's builds.
    The ViewModel stops run last, after a build has mounted again what it
    unmounted, also when a step raises.

    Args:
        before: Called after the size callbacks, before the builds: the test
            harness pumps its clock here. An exception from it propagates.
        strict: Let an exception from a queue reach the caller. Off, each one
            is logged once and the next queue still runs.
        only_if_resized: Stop after the size callbacks when none of them ran:
            the pass a settle runs after a layout that changed nothing.
        widget: A widget with no app, which no frame will come to: run only
            the builds queued on it, and the stops they queue. The size
            callbacks and ``before`` do not run.

    Returns:
        Whether a size callback or a layout-affecting publish ran, so a layout
        after this one can measure something new.
    """
    resized = False

    def run() -> None:
        nonlocal resized
        with stops_at_exit(earlier=widget is None):
            if widget is None:
                _run(flush_shown_changes, strict, None)
                resized = _run(flush_size_change_callbacks, strict, False)
                if only_if_resized and not resized:
                    return
                if before is not None:
                    before()
            # Twice: a recomposition can queue a binding invalidation.
            for _ in range(2):
                _run(flush_queued_rebuilds, strict, None, widget)
                _run(flush_binding_invalidations, strict, None, widget)
                _run(flush_scope_recompositions, strict, None, widget)
            if widget is None and shown_changes_waiting():
                _run(flush_shown_changes, strict, None)
                _run(flush_deferred_renders, strict, None)

    run_frame_start(run)
    return resized


def _run(step: Callable[..., T], strict: bool, failed: T, *args: object) -> T:
    if strict:
        return step(*args)
    try:
        return step(*args)
    except Exception:
        exception_once(_logger, f"frame_start_exc:{step.__name__}", "%s raised at the start of a frame", step.__name__)
        return failed


__all__ = ["run_frame_queues"]
