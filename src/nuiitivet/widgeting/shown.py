"""Whether a widget is shown and takes input, asked by any code; being shown is told to the widgets that follow it."""

from __future__ import annotations

import logging
import weakref
from typing import Any, Iterator, cast

from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once_per_exc

from .widget import Widget

_logger = logging.getLogger(__name__)

# The mounted ones, of every window. Only they are asked about, so a change costs an ordinary widget nothing.
_followers: "weakref.WeakSet[WorksWhileShown]" = weakref.WeakSet()
# Whether an answer may have changed since the followers were last told.
_stale = False


class WorksWhileShown(Widget):
    """Base of a widget that acts on being shown or hidden, such as a looping indicator or a popup's anchor.

    It hears when it becomes shown and when it stops being shown. A mounted
    widget is not shown until it hears so: it hears in the first frame after
    the mount, before that frame's paint. It may have no rect yet. An
    unmounted one is not shown.
    """

    _shown: bool = False
    _staying: bool = False
    _tell_again: bool = False

    def _on_shown_changed(self, shown: bool) -> None:
        """Start the work, or stop it and leave nothing on the clock. A subclass overrides this."""

    def _on_staying_changed(self, staying: bool) -> None:
        """Hear that ``stays_shown()`` changed, for work that ends as an exit transition starts.

        ``False`` comes before the ``_on_shown_changed(False)`` of the same
        change, and ``True`` after the ``_on_shown_changed(True)``. An unmount
        does not call this: ``on_unmount()`` still reads the last answer in
        ``_staying``, and the next mount starts from ``False``.
        """

    def _ask_to_be_told(self) -> None:
        """Have the next frame call ``_on_staying_changed``, though the answer may be as before.

        For work refused because ``stays_shown()`` was ``False``: a widget
        shown again before that frame hears of no change.
        """
        self._tell_again = True
        shown_children_changed()

    # Here and not in ``on_mount``: a subclass whose override misses ``super()`` still hears.
    def mount(self, app: Any) -> None:
        super().mount(app)
        if self._mounted:
            _followers.add(self)
            shown_children_changed()

    def unmount(self) -> None:
        _followers.discard(self)
        self._tell_again = False
        self._safe_call(_tell, self, False, self._staying)
        super().unmount()
        self._staying = False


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
    what is scrolled out of view is shown. Input asks ``takes_input()``, which
    turns ``False`` as an exit transition starts.
    """
    return _look(widget)[0]


def stays_shown(widget: Widget) -> bool:
    """Whether ``widget`` is shown, and no container above it has started to hide it.

    It turns ``False`` as an exit transition starts, where ``is_shown()`` waits
    for its end. A container has started once it stops input, by
    ``_stops_input()``, or leaves the child out of
    ``focus_traversal_children()``.
    """
    return _look(widget)[1]


def _look(widget: Widget) -> tuple[bool, bool]:
    """What ``is_shown()`` and ``stays_shown()`` answer, in one walk."""
    staying = True
    for parent, path in _climb(widget):
        shown = parent._shown_children()
        if shown is not None and not _names(shown, path):
            return False, False
        staying = staying and _keeps(parent, path)
    return True, staying


def _climb(widget: Widget) -> Iterator[tuple[Widget, set[int]]]:
    """Each widget above ``widget``, with the ids of the widgets on the path below it."""
    # Up from the innermost: a visible() applied before the modifier is inside its wrapper.
    inner = _innermost(widget)
    path = {id(inner)}
    parent: Any = inner._parent
    while parent is not None:
        yield parent, path
        path.add(id(parent))
        parent = parent._parent


def _innermost(widget: Widget) -> Widget:
    """The widget the modifiers were applied to, given a wrapper of any of them."""
    while widget._wrapped_widget is not None:
        widget = cast(Widget, widget._wrapped_widget)
    return widget


def _names(children: list[Widget], path: set[int]) -> bool:
    """Whether ``children`` has a widget of ``path``.

    Any of them will do: a Deck names the page a ForEach built, not the ForEach it holds.
    """
    return any(id(child) in path for child in children)


def _keeps(parent: Widget, path: set[int]) -> bool:
    """Whether ``parent``, which shows the child on ``path``, has not started to hide it."""
    if parent._stops_input():
        return False
    if type(parent).focus_traversal_children is Widget.focus_traversal_children:
        # It names every child, and there may be many.
        return True
    # A child ``build()`` returned stands in neither list, and is not left out.
    return _names(parent.focus_traversal_children(), path) or not _names(parent.children_snapshot(), path)


def takes_input(wrapper: Widget) -> bool:
    """Whether ``wrapper`` may take the pointer and Tab for the widget its modifier was applied to.

    ``False`` while a ``visible()`` applied before the modifier hides that
    widget, from the moment its condition turns ``False``: an exit transition
    still shows the widget. What hides ``wrapper`` itself is not asked: the hit
    test and the Tab walk do not come this far then. A wrapper that takes no
    input may still hold a widget that does, such as the badge of ``stick()``.
    A widget that is no modifier's wrapper takes input.
    """
    current: Any = _innermost(wrapper)
    while current is not None and current is not wrapper:
        if current._stops_input():
            return False
        current = current._parent
    return True


def flush_shown_changes() -> None:
    """Tell each follower whose answer changed since the last flush; one that raises does not stop the next."""
    global _stale
    if not _stale:
        return
    _stale = False
    for follower in list(_followers):
        try:
            _tell(follower, *_look(follower))
        except Exception as exc:
            owner = type(follower).__name__
            exception_once_per_exc(
                _logger, f"shown_change_exc:{owner}", "A widget could not follow being shown (widget=%s)", owner
            )
            report_contained(exc, owner=owner, site="being shown or hidden")


def _tell(follower: WorksWhileShown, shown: bool, staying: bool) -> None:
    again, follower._tell_again = follower._tell_again, False
    if (follower._staying or again) and not staying:
        follower._staying = False
        follower._on_staying_changed(False)
    if follower._shown != shown:
        follower._shown = shown
        follower._on_shown_changed(shown)
    if staying and (again or not follower._staying):
        follower._staying = True
        follower._on_staying_changed(True)


__all__ = [
    "WorksWhileShown",
    "flush_shown_changes",
    "is_shown",
    "shown_changes_waiting",
    "shown_children_changed",
    "stays_shown",
    "takes_input",
]
