"""Post-layout dispatch of what the layout pass measured.

A ``State`` write from inside ``layout()`` propagates synchronously and
tears the frame for consumers measured earlier in the same pass, so layout only
*queues* here; a frame start flushes the queue, before its build flush.
Size-change callbacks (arbitrary user code, and ``Geometry``'s publish of its
size) and deferred publishes (framework state such as the scroll metrics, and
``RasterSurface`` renders) both ride the queue, keyed by owner and coalesced to
the latest entry. Size-change entries hold a weak reference, so a widget dropped
before the flush is skipped. So is a widget unmounted before the flush.
"""

from __future__ import annotations

import logging
import weakref
from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any, Callable, Dict, Optional, Tuple, TypeAlias, Union

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc
from nuiitivet.rendering.size import Size

from .callbacks import invoke_event_handler

if TYPE_CHECKING:
    # ``widget_kernel`` imports this module.
    from .widget_kernel import WidgetKernel

_logger = logging.getLogger(__name__)

#: Single :class:`Size` argument callback (e.g. ``on_size_changed``).
SizeCallback = Union[Callable[[Size], None], Callable[[Size], Awaitable[None]]]

_WidgetRef: TypeAlias = "weakref.ReferenceType[WidgetKernel]"
_PendingEntry = Tuple[_WidgetRef, Size]
_pending_size_changes: Dict[int, _PendingEntry] = {}
# The publish, and whether it can change the layout.
_pending_publishes: Dict[int, Tuple[Callable[[], None], bool]] = {}


def _make_finalizer(key: int) -> Callable[[_WidgetRef], None]:
    def _cleanup(_ref: _WidgetRef) -> None:
        _pending_size_changes.pop(key, None)

    return _cleanup


def _request_flush_frame(widget: WidgetKernel) -> None:
    """Request the frame whose start flushes the queues (an idle app has none)."""
    try:
        widget.invalidate()
    except Exception as exc:
        exception_once_per_exc(
            _logger,
            f"widget_size_change_invalidate_exc:{type(widget).__name__}",
            "Exception in invalidate() after a size change for widget=%s",
            type(widget).__name__,
        )
        report_contained(
            exc,
            owner=type(widget).__name__,
            site="invalidate() after a size change",
        )


def queue_size_change(widget: WidgetKernel, size: Size) -> None:
    """Queue *widget*'s new measured *size* for dispatch after layout.

    Requests a frame on the first queued entry. A measurement equal to the last
    reported size queues nothing, so a clean relayout schedules no extra frame.
    """
    key = id(widget)
    first_insert = key not in _pending_size_changes
    if first_insert:
        if size == widget.reported_size:
            return
        _pending_size_changes[key] = (weakref.ref(widget, _make_finalizer(key)), size)
        _request_flush_frame(widget)
    else:
        _pending_size_changes[key] = (_pending_size_changes[key][0], size)


def queue_deferred_publish(
    key: Any, publish: Callable[[], None], *, affects_layout: bool, widget: Optional[WidgetKernel] = None
) -> None:
    """Queue *publish* to run at the next flush.

    Keyed by *key*, latest entry wins — *publish* should read the owner's
    current state rather than close over values. *affects_layout* is true for
    a State write that can change the layout, such as the scroll metrics, and
    false for work that cannot, such as a ``RasterSurface`` render. Both run
    at the flush; only a layout-affecting one counts as a change there.
    *widget*, when given, has a frame requested on the first queued entry.
    """
    first_insert = id(key) not in _pending_publishes
    _pending_publishes[id(key)] = (publish, affects_layout)
    if first_insert and widget is not None:
        _request_flush_frame(widget)


def flush_deferred_renders() -> None:
    """Run the queued publishes that cannot change the layout, for the widgets a build of this frame made shown."""
    renders = [(key, publish) for key, (publish, affects_layout) in _pending_publishes.items() if not affects_layout]
    for key, _publish in renders:
        del _pending_publishes[key]
    for _key, publish in renders:
        _run_publish(publish)


def _run_publish(publish: Callable[[], None]) -> None:
    try:
        publish()
    except Exception:
        exception_once(
            _logger,
            "widget_size_change_publish_exc",
            "Exception in a deferred layout-result publish",
        )


def flush_size_change_callbacks() -> bool:
    """Run queued deferred publishes, then dispatch queued size changes.

    In the framework it runs only inside ``run_frame_queues()``, before the
    build flush, so a write lands in that frame's recomposition; publishes run
    first so callbacks read fresh framework state. Safe to call from tests.
    Returns whether a size callback or a layout-affecting publish ran, or a
    publish was queued during the flush: how a settle knows it needs another
    pass.
    """
    dispatched = False
    if _pending_publishes:
        publishes = list(_pending_publishes.values())
        _pending_publishes.clear()
        for publish, affects_layout in publishes:
            _run_publish(publish)
            if affects_layout:
                dispatched = True
    pending = list(_pending_size_changes.values())
    _pending_size_changes.clear()
    for ref, size in pending:
        widget = ref()
        if widget is not None and widget.dispatch_size_change(size):
            dispatched = True
    # A publish queued during this flush runs only at the next one.
    return dispatched or bool(_pending_publishes)


def invoke_size_callback(callback: SizeCallback, size: Size, *, owner_name: str) -> None:
    """Invoke a size callback, containing exceptions and awaiting nothing.

    An async callback is scheduled as a task, like every other event handler.
    """
    invoke_event_handler(
        callback,
        size,
        error_key="widget_size_change_callback",
        error_msg="Exception in size change callback",
        owner_name=owner_name,
        kind="size-change callback",
    )


__all__ = [
    "SizeCallback",
    "flush_size_change_callbacks",
    "invoke_size_callback",
    "queue_deferred_publish",
    "queue_size_change",
]
