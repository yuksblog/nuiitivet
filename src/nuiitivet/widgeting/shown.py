"""Whether a mounted widget is shown, asked by any code and told to the widgets that work by themselves."""

from __future__ import annotations

import logging
import weakref
from typing import Any, cast

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once_per_exc

from .widget import Widget

_logger = logging.getLogger(__name__)

# The mounted ones, of every window. Only they are asked about, so a change costs an ordinary widget nothing.
_followers: "weakref.WeakSet[WorksWhileShown]" = weakref.WeakSet()
# Whether an answer may have changed since the followers were last told.
_stale = False


class WorksWhileShown(Widget):
    """Base of a widget that works with no user action, such as a looping indicator.

    It hears when it becomes shown and when it stops being shown. A mounted
    widget is not shown until it hears so: it hears after the first layout
    that follows the mount, before the paint. An unmounted one is not shown.
    """

    _shown: bool = False

    def _on_shown_changed(self, shown: bool) -> None:
        """Start the work, or stop it and leave nothing on the clock. A subclass overrides this."""

    # Here and not in ``on_mount``: a subclass whose override misses ``super()`` still hears.
    def mount(self, app: Any) -> None:
        super().mount(app)
        if self._mounted:
            _followers.add(self)
            shown_children_changed()

    def unmount(self) -> None:
        _followers.discard(self)
        self._safe_call(_tell, self, False)
        super().unmount()


def shown_children_changed() -> None:
    """Say that a container may show other children than before; the followers hear of it at the next frame.

    The container asks for that frame itself.
    """
    global _stale
    _stale = True


def shown_changes_waiting() -> bool:
    """Whether a follower may still have to hear of a change."""
    return _stale


def is_shown(widget: Widget) -> bool:
    """Whether every container above ``widget`` shows the child it is under.

    A modifier's wrapper is shown when the widget the modifier was applied to
    is, whether ``visible()`` comes before the modifier or after it. A wrapper
    that is not shown may still show a widget of its own, such as the badge of
    ``stick()``. What an overlay entry covers, what is fully transparent and
    what is scrolled out of view is shown.
    """
    # Up from the innermost: a visible() applied before the modifier is inside its wrapper.
    while widget._wrapped_widget is not None:
        widget = cast(Widget, widget._wrapped_widget)
    path = {id(widget)}
    parent: Any = widget._parent
    while parent is not None:
        shown = parent._shown_children()
        # Any widget on the path will do: a Deck names the page a ForEach built, not the ForEach it holds.
        if shown is not None and not any(id(child) in path for child in shown):
            return False
        path.add(id(parent))
        parent = parent._parent
    return True


def flush_shown_changes() -> None:
    """Tell each follower whose answer changed since the last flush; one that raises does not stop the next."""
    global _stale
    if not _stale:
        return
    _stale = False
    for follower in list(_followers):
        try:
            _tell(follower, is_shown(follower))
        except Exception as exc:
            owner = type(follower).__name__
            exception_once_per_exc(
                _logger, f"shown_change_exc:{owner}", "A widget could not follow being shown (widget=%s)", owner
            )
            report_contained(exc, owner=owner, site="being shown or hidden")


def _tell(follower: WorksWhileShown, shown: bool) -> None:
    if follower._shown == shown:
        return
    follower._shown = shown
    follower._on_shown_changed(shown)


__all__ = ["WorksWhileShown", "flush_shown_changes", "is_shown", "shown_changes_waiting", "shown_children_changed"]
