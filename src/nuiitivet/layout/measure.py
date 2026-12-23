from __future__ import annotations

import logging
from typing import Any, List, Optional, Tuple

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once_per_exc

from ..rendering.sizing import Sizing
from ..widgeting.widget_kernel import WidgetKernel

logger = logging.getLogger(__name__)

# One remembered measurement: (max_width, max_height, width, height).
_CacheEntry = Tuple[Optional[int], Optional[int], int, int]

# A widget is typically measured under only a handful of distinct constraints
# per pass (its parent's measure and arrange constraints); a short list keeps
# lookup cheap while covering them all.
_MAX_CACHE_ENTRIES = 8


def _axis_reusable(cached: Optional[int], requested: Optional[int], result: int) -> bool:
    """Whether a measurement cached under ``cached`` answers ``requested``.

    Beyond an exact constraint match, a measurement may be reused when the
    constraint *shrinks* but the measured result still fits: greedy layout
    (text wrapping, min/max clamping) produces the same result for any
    constraint in ``[result, cached]``. A *growing* constraint may unlock a
    larger layout (e.g. wrapped text un-wraps), so it always re-measures.
    ``None`` means unconstrained and matches only ``None``: a filling layout
    (``UniformFlow`` with ``columns``) reports its intrinsic width unconstrained
    and the whole width under any finite constraint.
    """
    if cached == requested:
        return True
    if requested is None or cached is None:
        return False
    return requested <= cached and result <= requested


def _cache_lookup(
    entries: List[_CacheEntry],
    max_width: Optional[int],
    max_height: Optional[int],
) -> Optional[Tuple[int, int]]:
    for mw, mh, w, h in entries:
        if _axis_reusable(mw, max_width, w) and _axis_reusable(mh, max_height, h):
            return (w, h)
    return None


def _cache_store(
    widget: WidgetKernel,
    max_width: Optional[int],
    max_height: Optional[int],
    size: Tuple[int, int],
) -> None:
    try:
        w, h = size
    except Exception:
        return
    if not isinstance(w, (int, float)) or not isinstance(h, (int, float)):
        return
    entries = widget._measure_cache
    if entries is None:
        entries = []
        widget._measure_cache = entries
    entry: _CacheEntry = (max_width, max_height, w, h)
    for i, existing in enumerate(entries):
        if existing[0] == max_width and existing[1] == max_height:
            entries[i] = entry
            if i:
                entries.insert(0, entries.pop(i))
            return
    entries.insert(0, entry)
    del entries[_MAX_CACHE_ENTRIES:]


def preferred_size(
    widget,
    *,
    max_width: Optional[int] = None,
    max_height: Optional[int] = None,
    default: Tuple[int, int] = (0, 0),
) -> Tuple[int, int]:
    """Return widget's preferred size, optionally within constraints.

    Results are memoized per widget, keyed on the constraints; the cache is
    dropped by ``mark_needs_layout()``, so any change that routes through the
    normal layout-invalidation path re-measures. This makes re-measuring an
    unchanged subtree under unchanged (or compatibly shrunk — see
    ``_axis_reusable``) constraints O(1) instead of a full subtree walk.

    This function tolerates legacy implementations that still define
    preferred_size(self) with no constraint parameters.

    A measure that raises returns ``default``; the exception fails a test
    under the test harness.
    """

    fn = getattr(widget, "preferred_size", None)
    if fn is None:
        return default

    # Only WidgetKernel subclasses clear ``_measure_cache`` from
    # ``mark_needs_layout``; caching on anything else could never invalidate.
    cacheable = isinstance(widget, WidgetKernel)
    if cacheable:
        entries = widget._measure_cache
        if entries:
            hit = _cache_lookup(entries, max_width, max_height)
            if hit is not None:
                return hit

    try:
        result = fn(max_width=max_width, max_height=max_height)
    except TypeError as e:
        if "unexpected keyword argument" not in str(e):
            _contain(e, widget)
            return default
        try:
            result = fn()
        except Exception as exc:
            _contain(exc, widget)
            return default
        if cacheable:
            # A constraint-blind measure is by definition unconstrained.
            _cache_store(widget, None, None, result)
        return result
    except Exception as exc:
        _contain(exc, widget)
        return default

    if cacheable:
        _cache_store(widget, max_width, max_height, result)
    return result


def _contain(exc: Exception, widget: Any) -> None:
    owner = type(widget).__name__
    exception_once_per_exc(logger, f"measure_preferred_size_exc:{owner}", "preferred_size raised (widget=%s)", owner)
    report_contained(exc, owner=owner, site="preferred_size()")


def intrinsic_size(
    widget: WidgetKernel,
    *,
    max_width: Optional[int] = None,
    max_height: Optional[int] = None,
) -> Tuple[int, int]:
    """Return the size ``widget`` measures to as ``"auto"`` on both axes.

    A widget's own measurement honours a fixed sizing, so the declared sizes
    are set aside for this one measurement and put back. No layout is marked:
    nothing has changed. The measure cache is dropped on both sides, so
    neither reading leaks into the other.
    """
    saved = (widget._width_sizing, widget._height_sizing)
    widget._width_sizing = Sizing.auto()
    widget._height_sizing = Sizing.auto()
    widget._measure_cache = None
    try:
        width, height = preferred_size(widget, max_width=max_width, max_height=max_height)
        return (int(width), int(height))
    finally:
        widget._width_sizing, widget._height_sizing = saved
        widget._measure_cache = None
