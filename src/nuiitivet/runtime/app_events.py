"""The window's pointer dispatch: the widget each pointer event and file drop goes to, and the cursor over it."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional, Sequence, cast

from .pointer import PointerCaptureManager
from nuiitivet.input.codes import is_primary_button
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.input.events import FileDropEvent
from nuiitivet.input.pointer import PointerEvent, PointerEventType
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import exception_once, exception_once_per_exc
from nuiitivet.widgeting.shown import takes_input
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgeting.widget_builder import BuilderHostMixin
from nuiitivet.widgeting.widget_input import InputHubMixin
from nuiitivet.widgets.interaction import InteractionHostMixin

logger = logging.getLogger(__name__)


def _pointer_manager(app: Any) -> Optional[PointerCaptureManager]:
    manager = getattr(app, "_pointer_capture_manager", None)
    if isinstance(manager, PointerCaptureManager):
        return manager
    return None


def _primary_pointer_id(app: Any) -> int:
    return getattr(app, "_primary_pointer_id", 1)


def _refusing_hosts(target: Any) -> frozenset[int]:
    """The ids of the hosts an event at ``target`` passes over: each a modifier's region whose widget is hidden.

    The hit test never picks one, but it stands around what a wrapper inside it
    still paints, such as a background or a badge, and an event bubbles up from
    there.
    """
    refusing: set[int] = set()
    current = target
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        if isinstance(current, InteractionHostMixin) and not takes_input(cast(Widget, current)):
            refusing.add(id(current))
        current = getattr(current, "_parent", None)
    return frozenset(refusing)


def _bubble_pointer_event(target: Any, event: PointerEvent, refusing: frozenset[int]) -> Optional[Any]:
    current = target
    visited = set()
    while current is not None and current not in visited:
        visited.add(current)
        handled = False
        dispatcher = None if id(current) in refusing else getattr(current, "dispatch_pointer_event", None)
        if callable(dispatcher):
            try:
                handled = bool(dispatcher(event))
            except Exception as exc:
                owner = type(current).__name__
                exception_once_per_exc(
                    logger,
                    f"app_events_dispatch_pointer_event_exc:{owner}",
                    "dispatch_pointer_event raised (target=%s)",
                    owner,
                )
                report_contained(exc, owner=owner, site="pointer event")
                handled = False
        if handled:
            return current
        try:
            current = getattr(current, "_parent", None)
        except Exception:
            exception_once(
                logger,
                "app_events_get_parent_exc",
                "Failed to access _parent during pointer event bubbling (current=%s)",
                type(current).__name__,
            )
            current = None
    return None


def _deliver_pointer_event(
    app: Any, target: Any, event: PointerEvent, refusing: Optional[frozenset[int]] = None
) -> Optional[Any]:
    """Offer ``event`` to ``target`` and up its parents, past ``refusing``: by default, the hosts that refuse now."""
    if target is None:
        return None
    if refusing is None:
        refusing = _refusing_hosts(target)
    handler = _bubble_pointer_event(target, event, refusing)
    if handler is not None:
        # The handler may have changed what it draws without invalidating itself.
        mark = getattr(handler, "_mark_replay_dirty", None)
        if callable(mark):
            mark()
        # Request redraw for handled events. Scroll should bypass FPS throttle.
        try:
            if event.type is PointerEventType.SCROLL:
                try:
                    app.invalidate(immediate=True)
                except TypeError:
                    app.invalidate()
            else:
                app.invalidate()
        except Exception:
            exception_once(logger, "app_events_invalidate_exc", "app.invalidate raised")
    return handler


def _track_pointer_pos(app: Any, x: int, y: int, buttons: int) -> None:
    """Record the latest pointer position / held-button mask on the app.

    Used to synthesize the event delivered on a modifier-key mask change so
    ``pointer_input`` handlers can react while the pointer is stationary.
    """
    try:
        app._last_pointer_pos = (float(x), float(y))
        app._last_pointer_buttons = int(buttons)
    except Exception:
        exception_once(logger, "app_events_track_pointer_pos_exc", "Failed to record pointer position")


def _is_around(wrapper: Any, host: Any) -> bool:
    """Whether ``wrapper`` is ``host`` with modifiers on it, or on a component that builds it."""
    current = wrapper
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        if current is host:
            return True
        visited.add(id(current))
        inner = getattr(current, "_wrapped_widget", None)
        if inner is None and isinstance(current, BuilderHostMixin):
            inner = current.built_child
        current = inner
    return False


def resolve_mouse_cursor(target: Any) -> MouseCursor:
    """The cursor to show over ``target``: its own answer, else the nearest ancestor's, else the arrow.

    An answer a host gives from its role gives way to a cursor set on a
    wrapper around that same host, as ``cursor()`` on a button sets it. A host
    above ``target`` that takes no input for its hidden widget answers nothing.
    """
    host: Optional[InteractionHostMixin] = None
    answer = MouseCursor.DEFAULT
    current = target
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        is_host = isinstance(current, InteractionHostMixin)
        if is_host and current is not target and not takes_input(current):
            current = current._parent
            continue
        if host is None:
            own = getattr(current, "mouse_cursor", None)
            if isinstance(own, MouseCursor):
                if not is_host or current.is_mouse_cursor_set:
                    return own
                host, answer = current, own
        elif is_host and current.is_mouse_cursor_set and _is_around(current, host):
            return current.mouse_cursor or answer
        current = getattr(current, "_parent", None)
    return answer


def _show_mouse_cursor_for(app: Any, target: Any) -> None:
    apply = getattr(app, "_apply_mouse_cursor", None)
    if callable(apply):
        apply(resolve_mouse_cursor(target))


def sync_mouse_cursor(app: Any) -> None:
    """Show the cursor of the widget the pointer is on: the capture owner during a drag, else the hover target."""
    manager = _pointer_manager(app)
    target = manager.owner_of(_primary_pointer_id(app)) if manager is not None else None
    if target is None:
        target = getattr(app, "_last_hover_target", None)
    _show_mouse_cursor_for(app, target)


def _hit_target(app: Any, x: int, y: int) -> Any:
    root = getattr(app, "root", None)
    if root is None:
        return None
    try:
        return root.hit_test(x, y)
    except Exception as exc:
        owner = type(root).__name__
        exception_once_per_exc(logger, f"app_events_hit_test_exc:{owner}", "hit_test raised (root=%s)", owner)
        report_contained(exc, owner=owner, site="hit_test()")
        return None


def dispatch_mouse_motion(app: Any, x: int, y: int, *, buttons: int = 0, modifier_keys: int = 0):
    """Deliver a move to the pointer's owner, or as a hover, an enter and a leave while it has none."""
    _dispatch_mouse_motion(app, x, y, buttons=buttons, modifier_keys=modifier_keys)
    sync_mouse_cursor(app)


def _dispatch_mouse_motion(app: Any, x: int, y: int, *, buttons: int = 0, modifier_keys: int = 0):
    _track_pointer_pos(app, x, y, buttons)
    manager = _pointer_manager(app)
    pointer_id = _primary_pointer_id(app)
    owner = manager.owner_of(pointer_id) if manager is not None else None

    if owner is not None:
        # Drag: carry the held-button mask so a consumer can distinguish a
        # right-drag from a left-drag.
        event = PointerEvent.mouse_event(
            pointer_id, PointerEventType.MOVE, x, y, buttons=buttons, modifier_keys=modifier_keys
        )
        # A press goes on to its release, also when the widget was hidden since.
        _deliver_pointer_event(app, owner, event, _refusing_hosts(owner) - {id(owner)})
        if manager is not None:
            manager.update_event(event)
        return

    app._last_hover_pos = (x, y)
    prev = getattr(app, "_last_hover_target", None)
    cur = _hit_target(app, x, y)
    # A leave goes to the hosts that heard the enter; one that begins or ceases to refuse ends the hover for all.
    prev_refusing: frozenset[int] = getattr(app, "_last_hover_refusing", frozenset())
    refusing = _refusing_hosts(cur)

    if prev is cur and refusing == prev_refusing:
        if cur is not None:
            hover_event = PointerEvent.mouse_event(
                pointer_id, PointerEventType.HOVER, x, y, buttons=buttons, modifier_keys=modifier_keys
            )
            _deliver_pointer_event(app, cur, hover_event, refusing)
    else:
        _change_hover(app, cur, refusing, x, y, modifier_keys)
        if cur is not None:
            hover_event = PointerEvent.mouse_event(
                pointer_id, PointerEventType.HOVER, x, y, buttons=buttons, modifier_keys=modifier_keys
            )
            _deliver_pointer_event(app, cur, hover_event, refusing)


def _change_hover(app: Any, target: Any, refusing: frozenset[int], x: int, y: int, modifier_keys: int) -> None:
    """End the hover for the hosts that heard its enter, and begin one on ``target`` past ``refusing``."""
    pointer_id = _primary_pointer_id(app)
    prev = getattr(app, "_last_hover_target", None)
    if prev is not None:
        leave_event = PointerEvent.mouse_event(pointer_id, PointerEventType.LEAVE, x, y, modifier_keys=modifier_keys)
        _deliver_pointer_event(app, prev, leave_event, getattr(app, "_last_hover_refusing", frozenset()))
    if target is not None:
        enter_event = PointerEvent.mouse_event(pointer_id, PointerEventType.ENTER, x, y, modifier_keys=modifier_keys)
        _deliver_pointer_event(app, target, enter_event, refusing)
    try:
        app._last_hover_target = target
        app._last_hover_refusing = refusing
    except Exception:
        exception_once(logger, "app_events_set_last_hover_target_exc", "Failed to set app._last_hover_target")


def _press_target_contains_focused_node(target: Any, focused_node: Any) -> bool:
    """Return True if ``target`` is the focused widget itself or one of its
    descendants.

    Used for the "click landed on the focused widget" case. The reverse
    direction (focused widget being a descendant of ``target``) is
    intentionally NOT covered here — see ``_handler_hosts_focused_node``
    which restricts that direction to actual press handlers so arbitrary
    layout ancestors do not spuriously keep focus.
    """
    if focused_node is None or target is None:
        return False
    focused_owner = getattr(focused_node, "owner", None)
    if focused_owner is None:
        return False

    current = target
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        if current is focused_owner:
            return True
        current = getattr(current, "_parent", None)
    return False


def _handler_hosts_focused_node(handler: Any, focused_node: Any) -> bool:
    """Return True if ``handler`` is the focused widget's host.

    The press ``handler`` is the widget that actually consumed the event
    (typically a Clickable). When the focused widget is a descendant of
    that handler, the click belongs to the same "focus group" — for
    example, clicking a leading/trailing icon inside a TextField whose
    inner EditableText is focused must not blur the editable.

    This is restricted to the actual handler (rather than the deepest
    hit-test target or any ancestor) so that clicks on unrelated layout
    ancestors (Column, Container, etc.) still blur correctly.
    """
    if handler is None or focused_node is None:
        return False
    focused_owner = getattr(focused_node, "owner", None)
    if focused_owner is None:
        return False

    current = focused_owner
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        if current is handler:
            return True
        current = getattr(current, "_parent", None)
    return False


def _press_keeps_focus(target: Any) -> bool:
    """Return True if ``target`` or an ancestor keeps the focus on a press inside it."""
    current = target
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        if isinstance(current, InputHubMixin) and current.keeps_focus_on_press():
            return True
        current = getattr(current, "_parent", None)
    return False


def dispatch_mouse_press(app: Any, x: int, y: int, *, button: Optional[int] = None, modifier_keys: int = 0):
    """Deliver a press to the widget under the pointer, then up its parents until one takes it.

    The widget that takes the press owns the pointer: the moves and the release go to it.
    """
    _dispatch_mouse_press(app, x, y, button=button, modifier_keys=modifier_keys)
    sync_mouse_cursor(app)


def _dispatch_mouse_press(app: Any, x: int, y: int, *, button: Optional[int] = None, modifier_keys: int = 0):
    held = getattr(app, "_last_pointer_buttons", 0) | (button or 0)
    _track_pointer_pos(app, x, y, held)
    if app.root is None:
        return

    # Only a primary (left / synthetic) press activates and moves focus. A
    # secondary button (right / middle) must not blur a focused node or
    # activate a widget.
    primary = is_primary_button(button)

    target = _hit_target(app, x, y)

    # Capture focus state before dispatch so we can decide whether to blur.
    focused_before = getattr(app, "_focused_node", None)

    if target is None:
        # Click on empty area: blur any currently-focused node (primary only).
        if primary and focused_before is not None:
            try:
                app.request_focus(None)
            except Exception:
                exception_once(
                    logger,
                    "app_events_blur_focus_no_target_exc",
                    "app.request_focus(None) raised (no hit target)",
                )
        return

    # A widget shown under a still pointer has heard no enter. It gets one before the press: the moves of a
    # drag hover it, and only a host that heard an enter hears the leave.
    if (x, y) == getattr(app, "_last_hover_pos", None):
        refusing = _refusing_hosts(target)
        same = target is getattr(app, "_last_hover_target", None)
        if not same or refusing != getattr(app, "_last_hover_refusing", frozenset()):
            _change_hover(app, target, refusing, x, y, modifier_keys)

    pointer_id = _primary_pointer_id(app)
    press_event = PointerEvent.mouse_event(
        pointer_id, PointerEventType.PRESS, x, y, button=button, modifier_keys=modifier_keys
    )
    handler = _deliver_pointer_event(app, target, press_event)
    manager = _pointer_manager(app)
    # The press handler may have unmounted its own widget.
    if handler is not None and manager is not None and not getattr(handler, "_unmounted", False):
        manager.capture(handler, press_event)

    # If the press did not transfer focus to a node within the press target
    # (e.g. click landed on a non-interactive area), blur the previously
    # focused node so that text fields lose focus when clicking outside.
    focused_after = getattr(app, "_focused_node", None)
    # Two complementary in-group checks:
    # - target check: the press hit the focused widget itself or a descendant.
    # - handler check: the consuming press handler is the focused widget's
    #   host (e.g. TextField containing a focused EditableText). Restricted
    #   to ``handler`` so unrelated layout ancestors do not preserve focus.
    if (
        primary
        and focused_before is not None
        and focused_after is focused_before
        and not _press_target_contains_focused_node(target, focused_before)
        and not _handler_hosts_focused_node(handler, focused_before)
        and not _press_keeps_focus(target)
    ):
        try:
            app.request_focus(None)
        except Exception:
            exception_once(
                logger,
                "app_events_blur_focus_outside_exc",
                "app.request_focus(None) raised (click outside focus group)",
            )


def dispatch_mouse_release(app: Any, x: int, y: int, *, button: Optional[int] = None, modifier_keys: int = 0):
    """Deliver a release to the pointer's owner, else to the widget under the pointer and up its parents.

    The owner's capture ends with the release.
    """
    manager = _pointer_manager(app)
    dragged = manager is not None and manager.owner_of(_primary_pointer_id(app)) is not None
    _dispatch_mouse_release(app, x, y, button=button, modifier_keys=modifier_keys)
    if dragged:
        # The hover target was frozen for the drag; the widget under the release point decides now.
        _show_mouse_cursor_for(app, _hit_target(app, x, y))
    else:
        sync_mouse_cursor(app)


def _dispatch_mouse_release(app: Any, x: int, y: int, *, button: Optional[int] = None, modifier_keys: int = 0):
    held = getattr(app, "_last_pointer_buttons", 0) & ~(button or 0)
    _track_pointer_pos(app, x, y, held)
    pointer_id = _primary_pointer_id(app)
    manager = _pointer_manager(app)
    owner = manager.owner_of(pointer_id) if manager is not None else None

    target = owner if owner is not None else _hit_target(app, x, y)

    if target is None:
        if manager is not None:
            manager.release(pointer_id)
        return

    release_event = PointerEvent.mouse_event(
        pointer_id, PointerEventType.RELEASE, x, y, button=button, modifier_keys=modifier_keys
    )
    refusing = _refusing_hosts(target) - {id(owner)}
    handler = _deliver_pointer_event(app, target, release_event, refusing)
    if manager is not None:
        if owner is not None:
            manager.release(pointer_id, owner)
        elif handler is not None:
            manager.release(pointer_id, handler)


def dispatch_mouse_scroll(
    app: Any, x: int, y: int, scroll_x: float, scroll_y: float, *, modifier_keys: int = 0
) -> Optional[Any]:
    """Dispatch a mouse scroll (wheel) event to the widget under the cursor.

    Returns the widget that consumed the event (it may be an ancestor of the
    one under the cursor -- scroll bubbles), or ``None`` if nothing did. The
    real backend ignores the result; the dev bridge's synthesized ``scroll``
    uses it to report *what* moved and how far.
    """
    if app.root is None:
        return None

    target = _hit_target(app, x, y)
    if target is None:
        return None

    pointer_id = _primary_pointer_id(app)
    scroll_event = PointerEvent.scroll_event(pointer_id, x, y, scroll_x, scroll_y, modifier_keys=modifier_keys)
    return _deliver_pointer_event(app, target, scroll_event)


def dispatch_file_drop(app: Any, x: int, y: int, paths: Sequence[str]) -> Optional[Any]:
    """Dispatch an OS file drop to the widget under the drop point.

    Hit-tests the drop point and bubbles from the innermost target toward the
    root, delivering to the first widget that consumes the drop (a widget with
    the ``drop_target`` modifier). Returns the consuming widget, or ``None``
    when nothing under the point accepts drops -- the drop is then discarded.
    """
    if app.root is None:
        return None

    target = _hit_target(app, x, y)
    if target is None:
        return None

    event = FileDropEvent(paths=tuple(Path(p) for p in paths), x=float(x), y=float(y))

    refusing = _refusing_hosts(target)
    current = target
    visited = set()
    while current is not None and current not in visited:
        visited.add(current)
        handled = False
        dispatcher = None if id(current) in refusing else getattr(current, "dispatch_file_drop_event", None)
        if callable(dispatcher):
            try:
                handled = bool(dispatcher(event))
            except Exception as exc:
                owner = type(current).__name__
                exception_once_per_exc(
                    logger,
                    f"app_events_dispatch_file_drop_exc:{owner}",
                    "dispatch_file_drop_event raised (target=%s)",
                    owner,
                )
                report_contained(exc, owner=owner, site="file drop")
        if handled:
            # As for a pointer event: the handler may have changed what it draws.
            mark = getattr(current, "_mark_replay_dirty", None)
            if callable(mark):
                mark()
            try:
                app.invalidate()
            except Exception:
                exception_once(logger, "app_events_invalidate_exc", "app.invalidate raised")
            return current
        try:
            current = getattr(current, "_parent", None)
        except Exception:
            exception_once(
                logger,
                "app_events_get_parent_exc",
                "Failed to access _parent during file drop bubbling (current=%s)",
                type(current).__name__,
            )
            current = None
    return None
