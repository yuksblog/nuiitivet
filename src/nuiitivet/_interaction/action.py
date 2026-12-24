"""Action primitives: drive a running app.

Where :mod:`nuiitivet._interaction.perception` lets a driver *see* the running
app, this module lets it *act* on it -- the second half of the perception-action
loop. Each verb synthesizes the same input the real backend delivers:

* :func:`click` resolves a stable target (``key`` / ``label``) to the point it
  occupies *on screen* (``perception.global_visual_rect``) and fires a
  press/release through the app's own pointer dispatch
  (``runtime/app_events.py``). Targeting by identifier, not raw pixels, survives
  layout changes.
* :func:`hover` moves the pointer to a target or a point, with no button held.
  Only the test harness drives it; the bridge has no hover tool.
* :func:`scroll` synthesizes a wheel event over a scroll *region* -- named as
  itself, never via a row inside it -- reporting where it ended up.
* :func:`scroll_into_view` moves a target's region(s) until it is reachable --
  the answer to the :class:`TargetNotVisibleError` the others raise for a
  target scrolled out of view.
* :func:`type_text` injects text into the focused widget.
* :func:`press_key` injects a key press/release (with modifiers -> shortcuts), and
  the text motion an editing key carries, so a focused text field can be edited.

Every pointer verb *verifies* its resolved point reaches the target before
dispatching. A target that is scrolled out of its region, covered by an
overlay, or on a page that is not shown is a :class:`TargetNotVisibleError`,
never a silent event delivered to whatever happened to be at those coordinates.

Every verb runs on the UI thread -- getting there is the driver's job -- and
calls :func:`settle` afterwards so the tree is laid out before the next
``describe_tree`` / ``screenshot`` observes it. A verb is otherwise silent: what
it did is reported to the caller's optional :class:`ActionObserver`, which is
how the dev bridge draws its on-screen markers without a test harness paying for
them.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional, Protocol, Sequence

from .perception import ancestors, find_obstruction, find_target, find_targets, global_visual_rect
from nuiitivet.input.codes import (
    MOD_ACCEL,
    MOD_ALT,
    MOD_CTRL,
    MOD_META,
    MOD_SHIFT,
    text_motion_for_key,
)
from nuiitivet.input.codes import resolve_modifiers as _resolve_accel
from nuiitivet.input.shortcut import normalize_key_name

logger = logging.getLogger(__name__)

# Names accepted for ``press_key`` / the ``key`` CLI so callers need not know the
# raw bit masks. ``accel`` is the platform-correct Ctrl/Cmd (see ``input.codes``).
_MODIFIER_NAMES: dict[str, int] = {
    "shift": MOD_SHIFT,
    "ctrl": MOD_CTRL,
    "control": MOD_CTRL,
    "alt": MOD_ALT,
    "option": MOD_ALT,
    "meta": MOD_META,
    "cmd": MOD_META,
    "command": MOD_META,
    "super": MOD_META,
    "win": MOD_META,
    "accel": MOD_ACCEL,
}


class TargetNotFoundError(LookupError):
    """No widget matched the requested ``key`` / ``label``."""


class TargetNotVisibleError(TargetNotFoundError):
    """The target matched, but the point it resolves to cannot reach it.

    Scrolled out of its region, covered by something on top, or not on screen:
    on a ``Deck`` page that is not selected, under a covered route, under
    ``visible(False)`` or in a closed ``Collapsible``. A subclass of
    :class:`TargetNotFoundError` so it rides the bridge's existing 404 branch:
    either way the agent cannot act on the target as things stand, and the
    message says which it is.
    """


class LayoutNotConvergedError(RuntimeError):
    """A strict :func:`settle` ran out of passes with the tree still changing.

    A size callback that resizes what it measures never settles. Raising says so
    at the action that triggered it, rather than letting the caller assert
    against whichever half-laid-out frame the last pass happened to leave.
    """


class ActionObserver(Protocol):
    """What a driver implements to be told what each verb just did.

    One protocol for all five verbs, so a driver registers a single object: a
    point for the pointer verbs, wheel notches for the scroll ones, the keystroke
    for :func:`press_key`. ``target`` is the resolved widget's ``key``, or
    ``None`` when the verb was aimed at raw coordinates or an unkeyed widget.

    Called *after* the input is dispatched and before :func:`settle`, on the UI
    thread. :func:`scroll_into_view` calls ``on_scroll`` after its settle: only
    the settled tree has the revealed target's rect. A raising hook
    propagates -- containing that is the driver's business, since only it
    knows whether its side effect is worth failing an action over.
    """

    def on_click(self, app: Any, x: float, y: float, *, target: Optional[str]) -> None:
        """A press+release was dispatched at root-space ``(x, y)``."""
        ...

    def on_scroll(
        self,
        app: Any,
        x: float,
        y: float,
        *,
        dx: float,
        dy: float,
        target: Optional[str],
        verb: str,
    ) -> None:
        """A region at ``(x, y)`` was scrolled by ``dx`` / ``dy`` wheel notches.

        ``verb`` names which primitive moved it (``"scroll"`` or
        ``"scroll into view"``), since the two look identical on screen.
        """
        ...

    def on_type(self, app: Any) -> None:
        """Text was injected into the focused widget.

        The text itself is deliberately not passed: an observer that draws or
        logs it would leak field content into a screenshot or a journal.
        """
        ...

    def on_key(self, app: Any, key: str, modifiers: int) -> None:
        """A key press+release was dispatched with the given modifier mask."""
        ...


def resolve_modifiers(modifiers: Any) -> int:
    """Coerce a modifier spec to the physical int mask a backend would send.

    Accepts an int mask, or an iterable of names (``["ctrl", "shift"]``)
    resolved via :data:`_MODIFIER_NAMES`. ``MOD_ACCEL`` in either form becomes
    the platform's accelerator, Cmd on macOS and Ctrl elsewhere.

    Raises:
        ValueError: If a name is not a recognized modifier.
    """
    if modifiers is None:
        return 0
    if isinstance(modifiers, int):
        mask = modifiers
    else:
        mask = 0
        for name in modifiers:
            try:
                mask |= _MODIFIER_NAMES[str(name).strip().lower()]
            except KeyError as exc:
                known = ", ".join(sorted(_MODIFIER_NAMES))
                raise ValueError(f"unknown modifier {name!r}; expected one of: {known}") from exc
    # Synthesized input stands in for a backend, and backends never emit the
    # logical ``MOD_ACCEL`` bit: unresolved, no ``Shortcut`` would match it.
    return _resolve_accel(mask)


def _target_point(app: Any, node: Any, *, verb: str) -> tuple[float, float]:
    """Return the on-screen point to dispatch ``verb`` at for ``node``.

    The centre of the node's rect *as painted* (:func:`global_visual_rect`, not
    ``global_layout_rect`` -- inside a scrolled region the two differ by the
    scroll offset), verified to actually reach it before anything is
    synthesized. Without that check a resolution defect returns a cheerful
    ``{"clicked": …}`` for an event that landed somewhere else entirely.

    Raises:
        TargetNotFoundError: If the node has no rect yet (never laid out).
        TargetNotVisibleError: If the point cannot reach it (scrolled out of
            view, or covered).
    """
    rect = global_visual_rect(node)
    if rect is None:
        raise TargetNotFoundError(
            f"{type(node).__name__} has no layout rect yet (not laid out); cannot {verb} it"
        )
    x, y, w, h = rect
    px, py = x + w / 2.0, y + h / 2.0

    obstruction = find_obstruction(getattr(app, "root", None), node, px, py)
    if obstruction is not None:
        raise TargetNotVisibleError(
            f"{type(node).__name__} resolves to ({px:.0f}, {py:.0f}) but is {obstruction}; "
            "'scroll_into_view' it first, or check for an overlay"
        )
    return (px, py)


def _resolve_point(
    app: Any,
    *,
    key: Optional[str],
    label: Optional[str],
    x: Optional[float],
    y: Optional[float],
    verb: str,
    require: Optional[Callable[[Any], None]] = None,
) -> tuple[float, float, dict[str, Any]]:
    """Resolve a target spec to a dispatch point plus the identity to echo back.

    Shared by every pointer verb: a stable identifier (``key`` / ``label``) is
    resolved and verified, raw ``x`` / ``y`` root coordinates are taken as given
    (the caller asked for a pixel, and there is no target to verify against).

    ``require`` is an optional check a verb imposes on the *kind* of widget it
    accepts -- ``scroll`` only acts on a scroll region -- run before the
    geometric checks, since "you named the wrong sort of thing" explains a
    mistake that "it is off screen" would only describe.

    Raises:
        ValueError: If neither an identifier nor explicit coordinates are given.
        TargetNotFoundError: If the identifier matched nothing.
        TargetNotVisibleError: If it matched only widgets on a page that is
            not shown, or the point cannot reach the target.
    """
    if key is not None or label is not None:
        node = _find_on_screen(app, key=key, label=label, verb=verb)
        if require is not None:
            require(node)
        px, py = _target_point(app, node, verb=verb)
        return (px, py, _describe_target(node))
    if x is not None and y is not None:
        return (float(x), float(y), {})
    raise ValueError(f"{verb} requires a 'key', a 'label', or explicit 'x' and 'y'")


# Logical pixels kept around a scoped screenshot's target. Shadows, focus rings
# and outlines paint outside a widget's rect, and a tight crop hides them.
DEFAULT_CAPTURE_PADDING = 8.0


def resolve_capture_rect(
    app: Any,
    *,
    key: Optional[str] = None,
    label: Optional[str] = None,
    rect: Optional[Sequence[float]] = None,
    padding: float = DEFAULT_CAPTURE_PADDING,
) -> tuple[tuple[float, float, float, float], dict[str, Any]]:
    """Resolve a screenshot target to the ``(x, y, w, h)`` region to render.

    A stable identifier (``key`` / ``label``) is resolved to the widget's rect
    *as painted*, padded by ``padding`` on every side; a raw ``rect`` in root
    coordinates is taken as given, and never padded. Either way the result is
    clamped to the window, so a target half off screen yields its visible
    half. Returns the region plus the identity to echo back.

    Raises:
        ValueError: If neither an identifier nor a ``rect`` is given, or the
            ``rect`` is malformed or lies wholly outside the window.
        TargetNotFoundError: If the identifier matched nothing (or it has no
            rect yet).
        TargetNotVisibleError: If the target is scrolled wholly out of view,
            or on a page that is not shown.
    """
    settle(app)
    if key is not None or label is not None:
        node = _find_on_screen(app, key=key, label=label, verb="capture")
        node_rect = global_visual_rect(node)
        if node_rect is None:
            raise TargetNotFoundError(
                f"{type(node).__name__} has no layout rect yet (not laid out); cannot capture it"
            )
        pad = max(0.0, float(padding))
        x, y, w, h = node_rect
        wanted = (x - pad, y - pad, w + 2 * pad, h + 2 * pad)
        clipped = _clamp_to_window(app, wanted)
        if clipped is None:
            raise TargetNotVisibleError(
                f"{type(node).__name__} lies at {tuple(round(v) for v in node_rect)}, "
                "outside the window; 'scroll_into_view' it first"
            )
        return (clipped, _describe_target(node))
    if rect is not None:
        if len(rect) != 4:
            raise ValueError("rect must be [x, y, w, h]")
        x, y, w, h = (float(v) for v in rect)
        if w <= 0 or h <= 0:
            raise ValueError("rect width and height must be positive")
        clipped = _clamp_to_window(app, (x, y, w, h))
        if clipped is None:
            raise ValueError(f"rect {tuple(rect)} lies outside the {app.width}x{app.height} window")
        return (clipped, {})
    raise ValueError("screenshot requires a 'key', a 'label', or a 'rect' to scope it")


def _clamp_to_window(
    app: Any, rect: tuple[float, float, float, float]
) -> Optional[tuple[float, float, float, float]]:
    """Intersect ``rect`` with the window bounds; ``None`` when nothing is left."""
    x, y, w, h = rect
    left, top = max(0.0, x), max(0.0, y)
    right, bottom = min(float(app.width), x + w), min(float(app.height), y + h)
    if right <= left or bottom <= top:
        return None
    return (left, top, right - left, bottom - top)


def _is_scroll_region(node: Any) -> bool:
    """Whether ``node`` is a widget a wheel event can actually move.

    Probed by the ``scroll_metrics`` hook a scroll region exposes, so this stays
    independent of :mod:`nuiitivet.layout`.
    """
    return callable(getattr(node, "scroll_metrics", None))


def _enclosing_scroll_region(node: Any) -> Optional[Any]:
    """Return the scroll region ``node`` sits in, or ``None``.

    A region is layered -- an app-authored ``VerticalScrollable`` wrapping the
    ``ScrollViewport`` that does the clipping -- so this returns the *outermost*
    of the contiguous run nearest to ``node``: the one the app actually
    constructed, and therefore the one a ``key=`` can be given to.
    """
    region: Optional[Any] = None
    for ancestor in ancestors(node):
        if _is_scroll_region(ancestor):
            region = ancestor
        elif region is not None:
            break
    return region


def _require_scroll_region(node: Any) -> None:
    """Reject a ``scroll`` target that is not itself a scroll region.

    Naming a *row* rather than the list is the tempting mistake, because a row
    is what carries an identity in ``describe_tree`` while the region often
    carries none. It is also self-defeating: the wheel would move the row off
    screen, invalidating the very target that aimed it, so the next call in a
    scroll loop fails. Refusing it -- and naming the region plus the coordinates
    that reach it -- turns that dead end into one legible error.

    Raises:
        ValueError: If ``node`` cannot be scrolled.
    """
    if _is_scroll_region(node):
        return

    what = f"{type(node).__name__} is not a scrollable region"
    region = _enclosing_scroll_region(node)
    if region is None:
        raise ValueError(f"{what}, and it is not inside one -- there is nothing here to scroll")

    where = ""
    rect = global_visual_rect(region)
    if rect is not None:
        cx, cy = rect[0] + rect[2] / 2.0, rect[1] + rect[3] / 2.0
        where = f" at {tuple(round(v) for v in rect)}"
    raise ValueError(
        f"{what}. It sits inside a {type(region).__name__}{where}: target that region "
        "instead -- give it a stable key with key=..., or pass "
        + (f"x={cx:.0f} y={cy:.0f}" if rect is not None else "explicit 'x' and 'y'")
        + ". To bring this widget on screen instead, use 'scroll_into_view'."
    )


def _describe_target(node: Any) -> dict[str, Any]:
    """A compact identity for a resolved target, echoed back to the caller."""
    info: dict[str, Any] = {"type": type(node).__name__}
    key = getattr(node, "key", None)
    if isinstance(key, str) and key:
        info["key"] = key
    return info


def _require_not_modal_blocked(app: Any, *, verb: str) -> None:
    """Refuse an action on a window blocked by an open modal child.

    The window would swallow the synthesized input (framework modal), so the
    verb must fail loudly instead of reporting success on an event that never
    reached a widget.
    """
    probe = getattr(app, "_modal_blocked", None)
    if callable(probe) and probe():
        blocker = None
        child = getattr(app, "_modal_child", None)
        if callable(child):
            blocker = child()
        name = f'window {getattr(blocker, "id", "?")} ("{getattr(blocker, "title", None)}")'
        raise ValueError(
            f"{verb}: this window is blocked by modal {name}; "
            f"act on that window (window={getattr(blocker, 'id', '?')}) or close it first."
        )


def settle(
    app: Any,
    *,
    strict: bool = False,
    max_passes: int = 3,
    before_pass: Optional[Callable[[], object]] = None,
) -> None:
    """Flush pending reactive work and re-lay-out the tree after an action.

    An action mutates States; the visible effect (and any layout change)
    lands on the *next* frame. To make the immediately-following ``describe_tree``
    / ``screenshot`` observe the settled state, run what a frame runs before its
    paint: the frame-start queues, a layout pass so ``global_layout_rect`` is
    current, then the window's focus upkeep. Runs on the UI thread; never paints
    (perception needs geometry, not pixels).

    Args:
        app: The running app.
        strict: Let a failing flush or layout reach the caller, run passes until
            the tree stops changing rather than a fixed two, and skip
            ``app.invalidate()``. Default off, because a long-lived session must
            survive a bad frame and re-settles on the next call; a test must fail
            on one, or it asserts against a stale tree and passes.
        max_passes: Cap on the strict passes, so a size callback that resizes
            what it measures, or a focus that keeps moving, raises instead of
            looping forever. The rounds of size callbacks and the passes a
            focus move forces each have this cap. Ignored when ``strict`` is
            off.
        before_pass: Called in every pass, before the builds. The
            hook a driver needs to advance whatever *it* owns between passes --
            the test harness pumps its clock's zero-delay queue here, so a
            cross-thread marshal produced by one pass is applied in the
            next. Not a policy this module has: the bridge runs against a real
            clock that drains itself, and passes nothing. A raising hook
            propagates, in both modes -- it is the caller's own code.

    Raises:
        LayoutNotConvergedError: If ``strict`` and the tree is still changing
            after ``max_passes``.
    """
    if strict:
        _settle_strict(app, max_passes=max_passes, before_pass=before_pass)
        return

    from nuiitivet.layout.layout_utils import layout_frame
    from nuiitivet.widgeting.frame_start import run_frame_queues

    def _layout(root: Any) -> bool:
        try:
            layout_frame(root, int(app.width), int(app.height), root_pass=True)
        except Exception:
            logger.debug("settle: layout pass failed", exc_info=True)
        try:
            return _finish_layout(app, strict=False)
        except Exception:
            logger.debug("settle: focus upkeep failed", exc_info=True)
            return False

    # Each pass stands in for the start of a frame.
    run_frame_queues(before=before_pass)

    root = getattr(app, "root", None)
    if root is None:
        return
    _layout(root)

    # A size callback fires only after layout has measured its widget, so the
    # state it drives is one pass behind. Run that pass here too, otherwise the
    # following describe_tree observes the pre-callback tree.
    run_frame_queues(before=before_pass)
    root = getattr(app, "root", None)
    if root is not None and _layout(root):
        run_frame_queues(before=before_pass)
        _layout(root)

    # Request a real repaint so the on-screen frame reflects the action too.
    try:
        app.invalidate()
    except Exception:
        logger.debug("settle: invalidate failed", exc_info=True)


def _finish_layout(app: Any, *, strict: bool) -> bool:
    """Run the window's focus upkeep, where a frame runs it: after the layout, before the paint.

    Returns whether it moved the focus. What shows the focus then changes after
    the layout, so the settle runs one more pass, as the next frame would.
    """
    finish = getattr(app, "_finish_layout", None)
    if not callable(finish):
        return False
    before = getattr(app, "_focused_node", None)
    finish(strict=strict)
    return getattr(app, "_focused_node", None) is not before


def _settle_strict(
    app: Any, *, max_passes: int, before_pass: Optional[Callable[[], object]] = None
) -> None:
    """Settle with nothing swallowed, looping until the tree stops changing.

    Mirrors :meth:`nuiitivet.runtime.window.Window._settle_pending_size_changes`, the
    framework's settle for a one-shot render, which is the caller of the same
    kind: it must be *correct* rather than merely survive. No ``invalidate`` --
    there is no frame to request, and a caller counting repaints must not count
    settle's own.
    """
    from nuiitivet.layout.layout_utils import layout_frame
    from nuiitivet.widgeting.frame_start import run_frame_queues

    refocused = False

    def run_pass(root: Any, *, only_if_resized: bool) -> bool:
        nonlocal refocused
        # ``before_pass`` runs before the builds, not after: a hook that mutates
        # States (the harness pumping a cross-thread marshal) needs the same
        # pass to turn that into an updated tree, or the value lands one pass
        # late and the final pass never lands it at all.
        resized = run_frame_queues(before=before_pass, strict=True, only_if_resized=only_if_resized)
        if only_if_resized and not resized:
            return False
        layout_frame(root, int(app.width), int(app.height), root_pass=True)
        refocused = _finish_layout(app, strict=True)
        return True

    root = getattr(app, "root", None)
    if root is None:
        return
    run_pass(root, only_if_resized=False)
    # A pass the focus upkeep forces is no round of size callbacks: each kind has its own cap.
    resize_passes = focus_passes = 0
    while True:
        if refocused:
            if focus_passes >= max_passes:
                raise LayoutNotConvergedError(
                    f"tree still changing after {max_passes} settle passes: the focus keeps moving"
                )
            focus_passes += 1
            run_pass(root, only_if_resized=False)
            continue
        if resize_passes >= max_passes:
            raise LayoutNotConvergedError(
                f"tree still changing after {max_passes} settle passes: a size callback keeps "
                "resizing what it measures"
            )
        resize_passes += 1
        if not run_pass(root, only_if_resized=True):
            return


def check_condition(
    app: Any,
    *,
    key: Optional[str] = None,
    label: Optional[str] = None,
    text: Optional[str] = None,
    present: bool = True,
) -> bool:
    """Settle the app, then evaluate a ``wait_for`` condition once (one poll).

    This is a *single* poll meant to run on the UI thread. Settling first flushes
    the synchronous reactive work an in-flight async update may have just
    produced, so the condition sees the freshest tree; the caller (the bridge's
    ``/wait_for`` loop) re-invokes this across the worker thread, sleeping between
    polls so the UI thread is free to advance asynchronous work between them.

    Raises:
        ValueError: If none of ``key`` / ``label`` / ``text`` is given.
    """
    from .perception import match_condition

    settle(app)
    return match_condition(app.root, key=key, label=label, text=text, present=present)


def click(
    app: Any,
    *,
    key: Optional[str] = None,
    label: Optional[str] = None,
    x: Optional[float] = None,
    y: Optional[float] = None,
    button: Optional[int] = None,
    on_action: Optional[ActionObserver] = None,
) -> dict[str, Any]:
    """Synthesize a primary press+release at a resolved target.

    Provide a stable identifier (``key`` or ``label``) -- resolved to the center
    of its layout rect -- or raw ``x`` / ``y`` root coordinates as a fallback.

    Raises:
        ValueError: If neither an identifier nor explicit coordinates are given,
            or a modal window blocks this one.
        TargetNotFoundError: If the identifier matched nothing (or it has no rect).
        TargetNotVisibleError: If the target is scrolled out of view, covered,
            or on a page that is not shown.
    """
    _require_not_modal_blocked(app, verb="click")
    px, py, target_info = _resolve_point(app, key=key, label=label, x=x, y=y, verb="click")

    ix, iy = int(round(px)), int(round(py))
    app._dispatch_mouse_press(ix, iy, button=button)
    app._dispatch_mouse_release(ix, iy, button=button)
    if on_action is not None:
        on_action.on_click(app, px, py, target=target_info.get("key"))
    settle(app)
    return {"clicked": target_info, "x": ix, "y": iy}


def hover(
    app: Any,
    *,
    key: Optional[str] = None,
    label: Optional[str] = None,
    x: Optional[float] = None,
    y: Optional[float] = None,
) -> dict[str, Any]:
    """Synthesize a pointer move, with no button held, to a resolved target.

    Targets as :func:`click` does. The widget the pointer arrives on gets an
    enter, the one it left gets a leave. A move to a point off a widget is how
    the pointer leaves it.

    Raises:
        ValueError: If neither an identifier nor explicit coordinates are given,
            or a modal window blocks this one.
        TargetNotFoundError: If the identifier matched nothing (or it has no rect).
        TargetNotVisibleError: If the target is scrolled out of view, covered,
            or on a page that is not shown.
    """
    _require_not_modal_blocked(app, verb="hover")
    px, py, target_info = _resolve_point(app, key=key, label=label, x=x, y=y, verb="hover")

    ix, iy = int(round(px)), int(round(py))
    app._dispatch_mouse_motion(ix, iy)
    settle(app)
    return {"hovered": target_info, "x": ix, "y": iy}


def scroll(
    app: Any,
    *,
    key: Optional[str] = None,
    label: Optional[str] = None,
    x: Optional[float] = None,
    y: Optional[float] = None,
    dx: float = 0.0,
    dy: float = 0.0,
    modifiers: Any = 0,
    on_action: Optional[ActionObserver] = None,
) -> dict[str, Any]:
    """Synthesize a mouse wheel event over a scroll region.

    ``key`` / ``label`` mean the same thing they mean everywhere -- *this*
    widget -- so the one named here must be the scroll region itself, not
    something inside it. A row is refused (see :func:`_require_scroll_region`):
    it would work once and then be scrolled out of reach by its own wheel event.
    ``x`` / ``y`` remain available for a region that carries no identity.

    ``dx`` / ``dy`` are **wheel
    notches**, not pixels: the region multiplies them by its
    ``scroll_multiplier``, 20 px per notch by default -- so ``dy=5`` moves a
    default region 100 px. Positive is toward the content's end (down / right),
    the framework's internal convention that the backend normalizes real wheel
    input into, so a synthesized event and a real one behave identically. A
    delta the region rounds away (``abs < 0.01``) is discarded by the handler.
    Scrolling is linear with no inertia, so one ``dy=10`` equals ten ``dy=1``;
    prefer the single call.

    ``modifiers`` is an int mask or an iterable of names (``["ctrl"]``), and the
    wheel event carries it as its ``modifier_keys``. A scroll region passes a
    wheel with Ctrl held up to its ancestors, so the region does not move, and
    ``handled`` is ``True`` only when an ancestor's handler took the event.

    The result reports what actually happened -- ``handled`` plus the region's
    resulting ``offset`` / ``max_extent`` / ``at_start`` / ``at_end`` -- because
    unlike a click, "already at the end" and "nothing consumed it" are otherwise
    indistinguishable from success, leaving the caller no stop condition.

    Raises:
        ValueError: If both deltas are zero, no target is given, the named
            target is not a scroll region, a modifier name is unknown, or a
            modal window blocks this one.
        TargetNotFoundError: If the identifier matched nothing.
        TargetNotVisibleError: If the region is scrolled out of view, covered,
            or on a page that is not shown.
    """
    _require_not_modal_blocked(app, verb="scroll")
    ddx, ddy = float(dx), float(dy)
    if ddx == 0.0 and ddy == 0.0:
        raise ValueError("scroll needs a non-zero 'dx' or 'dy' (in wheel notches)")
    mask = resolve_modifiers(modifiers)

    px, py, target_info = _resolve_point(
        app, key=key, label=label, x=x, y=y, verb="scroll", require=_require_scroll_region
    )
    ix, iy = int(round(px)), int(round(py))

    handler = app._dispatch_mouse_scroll(ix, iy, ddx, ddy, modifier_keys=mask)
    result: dict[str, Any] = {
        "scrolled": target_info,
        "x": ix,
        "y": iy,
        "dx": ddx,
        "dy": ddy,
        "modifiers": mask,
        "handled": handler is not None,
    }
    if handler is not None:
        result["handled_by"] = _describe_target(handler)
        result.update(_scroll_metrics(handler))

    if on_action is not None:
        on_action.on_scroll(
            app, px, py, dx=ddx, dy=ddy, target=target_info.get("key"), verb="scroll"
        )
    settle(app)
    return result


def scroll_into_view(
    app: Any,
    *,
    key: Optional[str] = None,
    label: Optional[str] = None,
    align: str = "nearest",
    on_action: Optional[ActionObserver] = None,
) -> dict[str, Any]:
    """Scroll the target's region(s) until the target is reachable.

    What :func:`scroll` cannot express: it is wheel-shaped ("send N notches
    here"), so "make this widget clickable" becomes a poll loop in 20 px steps.
    This computes the offset directly and applies it in one shot, guaranteeing
    the postcondition -- the answer to the :class:`TargetNotVisibleError` a
    ``click`` on a target scrolled out of view raises.

    Deliberately not routed through the wheel path: :func:`scroll` earns its
    keep by being real input that exercises the app's own handlers, while this
    one is exact and single-shot. Nested regions are resolved outermost-inward.

    Args:
        app: The running app.
        key: Target the widget whose ``key`` matches.
        label: Target the widget whose visible label/text/title matches.
        align: Where to land the target: ``"nearest"`` (default, move as little
            as possible), ``"start"``, ``"center"`` or ``"end"``. Under
            ``"nearest"``, a target longer than its region lands on its start
            edge.

    Raises:
        ValueError: If no identifier is given, ``align`` is unknown, or the
            target sits in no scrollable region at all (nothing to scroll --
            reported rather than passed off as success).
        TargetNotFoundError: If the identifier matched nothing.
        TargetNotVisibleError: If the target is on a page that is not shown.
    """
    if key is None and label is None:
        raise ValueError("scroll_into_view requires a 'key' or a 'label'")
    node = _find_on_screen(app, key=key, label=label, verb="scroll into view")

    regions = _scrollable_ancestors(node)
    if not regions:
        raise ValueError(
            f"{type(node).__name__} is not inside a scrollable region; nothing to scroll "
            "(it is already wherever the layout put it)"
        )

    # Outermost first, each revealing the next region inward -- so an inner
    # region is itself on screen before it is asked to reveal the target.
    moved = 0.0
    innermost_delta = 0.0
    for index, region in enumerate(regions):
        reveal = regions[index + 1] if index + 1 < len(regions) else node
        local = _local_rect(reveal, region)
        if local is None:
            continue
        innermost_delta = region.scroll_rect_into_view(local, align=align)
        moved += abs(innermost_delta)

    settle(app)

    metrics = _scroll_metrics(regions[-1])
    result: dict[str, Any] = {
        "scrolled_into_view": _describe_target(node),
        "already_visible": moved == 0.0,
    }
    result.update(metrics)

    rect = global_visual_rect(node)
    if on_action is not None and rect is not None and moved:
        # A positive offset delta moves the content toward its end, i.e. the
        # same direction a positive wheel delta would have sent it.
        step = 1.0 if innermost_delta > 0 else -1.0
        horizontal = metrics.get("axis") == "horizontal"
        on_action.on_scroll(
            app,
            rect[0] + rect[2] / 2.0,
            rect[1] + rect[3] / 2.0,
            dx=step if horizontal else 0.0,
            dy=0.0 if horizontal else step,
            target=result["scrolled_into_view"].get("key"),
            verb="scroll into view",
        )
    return result


def _scrollable_ancestors(node: Any) -> list[Any]:
    """Return the scrollable regions containing ``node``, outermost first.

    A region is anything exposing ``scroll_rect_into_view`` (``ScrollViewport``
    today), probed by name so this module needs no import from
    :mod:`nuiitivet.layout`.
    """
    regions = [a for a in ancestors(node) if callable(getattr(a, "scroll_rect_into_view", None))]
    regions.reverse()
    return regions


def _local_rect(node: Any, container: Any) -> Optional[tuple[float, float, float, float]]:
    """Return ``node``'s rect in ``container``'s local (content) coordinates.

    Both rects come from ``global_layout_rect``, which accumulates layout
    offsets only -- so their difference is scroll-independent, which is exactly
    the space a viewport's own scroll math works in.
    """
    inner = getattr(node, "global_layout_rect", None)
    outer = getattr(container, "global_layout_rect", None)
    if inner is None or outer is None:
        return None
    return (float(inner[0] - outer[0]), float(inner[1] - outer[1]), float(inner[2]), float(inner[3]))


def _scroll_metrics(widget: Any) -> dict[str, Any]:
    """Read a scrollable widget's reported position, or ``{}`` if it reports none."""
    probe = getattr(widget, "scroll_metrics", None)
    if not callable(probe):
        return {}
    try:
        metrics = probe()
    except Exception:
        logger.debug("scroll: reading scroll metrics failed", exc_info=True)
        return {}
    return dict(metrics) if isinstance(metrics, dict) else {}


def type_text(
    app: Any, text: str, *, on_action: Optional[ActionObserver] = None
) -> dict[str, Any]:
    """Inject ``text`` into the currently focused widget.

    A widget must be focused first (e.g. ``click`` a text field); with nothing
    focused the app has nowhere to route the text and ``handled`` is ``False``.

    Raises:
        ValueError: If a modal window blocks this one.
    """
    _require_not_modal_blocked(app, verb="type")
    handled = bool(app._dispatch_text(str(text)))
    if on_action is not None:
        on_action.on_type(app)
    settle(app)
    return {"typed": str(text), "handled": handled}


def press_key(
    app: Any, key: str, modifiers: Any = 0, *, on_action: Optional[ActionObserver] = None
) -> dict[str, Any]:
    """Synthesize a key press+release (e.g. ``enter``, ``tab``, ``a``).

    ``modifiers`` is an int mask or an iterable of names (``["accel", "shift"]``);
    it drives shortcut and focus-traversal behavior just like a real key event.

    Editing keys (``backspace``, ``delete``, ``left``, ``right``, ``home``,
    ``end``) additionally travel the text-motion route a focused text field
    listens on -- a backend delivers them along *both* routes, and only the
    motion one edits text. Holding ``shift`` makes the motion extend the
    selection, as it does under real input.

    Raises:
        ValueError: If a modifier name is unknown, or a modal window blocks this one.
    """
    _require_not_modal_blocked(app, verb="key")
    mask = resolve_modifiers(modifiers)
    name = str(key)
    handled = bool(app._dispatch_key_press(name, mask))
    handled = _dispatch_text_motion_for(app, name, mask) or handled
    try:
        app._dispatch_key_release(name, mask)
    except Exception:
        logger.debug("press_key: key release dispatch failed", exc_info=True)
    if on_action is not None:
        on_action.on_key(app, name, mask)
    settle(app)
    return {"key": name, "modifiers": mask, "handled": handled}


def _dispatch_text_motion_for(app: Any, key: str, mask: int) -> bool:
    """Deliver ``key``'s text motion, if it has one. Returns True if consumed.

    Dispatched *after* the key press rather than instead of it: the arrow keys
    steer a slider, a menu, or a segmented button through the key-press route
    while editing a text field through this one, so routing them exclusively
    would take one of the two away. Nothing handles both, so the pair cannot
    act twice on one call.
    """
    motion = text_motion_for_key(normalize_key_name(key))
    if motion is None:
        return False
    try:
        return bool(app._dispatch_text_motion(motion, select=bool(mask & MOD_SHIFT)))
    except Exception:
        logger.debug("press_key: text motion dispatch failed", exc_info=True)
        return False


def _find_on_screen(app: Any, *, key: Optional[str], label: Optional[str], verb: str) -> Any:
    """Resolve a target spec to the on-screen widget it names.

    Raises:
        TargetNotVisibleError: If it names only widgets that are not on screen:
            on a ``Deck`` page that is not selected, under a covered route,
            under ``visible(False)`` or in a closed ``Collapsible``.
        TargetNotFoundError: If it names no mounted widget at all.
    """
    node = find_target(app.root, key=key, label=label)
    if node is not None:
        return node
    if find_targets(app.root, key=key, label=label, include_hidden=True):
        raise TargetNotVisibleError(
            f"{_describe_spec(key, label)} matches only widgets that are not on screen "
            f"(on a Deck page that is not selected, under a covered route, under visible(False) "
            f"or in a closed Collapsible); show it before you {verb} it"
        )
    raise TargetNotFoundError(_no_match_message(key, label))


def _describe_spec(key: Optional[str], label: Optional[str]) -> str:
    if key is not None and label is not None:
        return f"key={key!r} / label={label!r}"
    if key is not None:
        return f"key={key!r}"
    return f"label={label!r}"


def _no_match_message(key: Optional[str], label: Optional[str]) -> str:
    return f"no widget matched {_describe_spec(key, label)}; run 'describe-tree' to see available targets"
