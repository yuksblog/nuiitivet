"""The dev profiler's count of the State updates delivered to each widget."""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from nuiitivet.common.logging_once import exception_once

_logger = logging.getLogger(__name__)

# Receives the widget each time a State update is delivered to it. The value a
# subscription applies when it is made is not an update. ``None`` outside a
# profiling session.
_binding_probe: Optional[Callable[[Any], None]] = None


def set_binding_probe(probe: Optional[Callable[[Any], None]]) -> None:
    """Install or clear the binding-update probe (dev profiling only)."""
    global _binding_probe
    _binding_probe = probe


def notify_binding_probe(widget: Any) -> None:
    """Report one State update delivered to *widget* (no-op when idle).

    A subscription the widget holds reports itself. A callback the widget
    subscribed with another callable calls this to be counted.
    """
    probe = _binding_probe
    if probe is None:
        return
    try:
        probe(widget)
    except Exception:
        exception_once(
            _logger,
            "widget_binding_probe_exc",
            "Binding-update probe raised",
        )


__all__ = ["notify_binding_probe", "set_binding_probe"]
