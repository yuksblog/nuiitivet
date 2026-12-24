"""Comment mode: the human marks widgets and areas on the running app, writes on each mark, and sends them.

Latched on ``Ctrl+Shift+C`` from the backend's real input handlers, which the
agent's synthesized actions bypass, so a comment is always the human's. While
latched every event but the wheel is consumed: a click or a drag marks, the
keys walk the candidate and edit a mark's newest line, the button at the
bottom-right or ``Ctrl+Enter`` sends the marks to the agent, and a file drop
goes nowhere. The wheel still scrolls the app. ``Esc`` leaves with every mark
in place, so the next session goes on from there. The marks and their
threads live in :mod:`.comments`; ``H`` held lists the keys.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional

from nuiitivet._interaction.perception import visible_rect

from .comments import Comments
from .gesture import (
    app_windows,
    child_toward,
    chord_held,
    ctrl_or_cmd_held,
    invalidate,
    parent_of,
    pick,
    sibling_of,
    travelled,
    weak,
)
from .hud import MARGIN, SEPARATOR, Placement, Splash
from .inline_field import InlineField, Slot
from .interaction import InteractionJournal

logger = logging.getLogger(__name__)


# The key that enters the mode. ``C`` for *comment*.
_ENTER_KEY = "c"
# Layout edit mode's key, let through while latched so the two modes switch directly.
_LAYOUT_KEY = "e"
#: The numbered badge at a mark's top-left corner. A press inside the disc clicks
#: it; no slack, since the widget under it may be no taller than the disc.
BADGE_RADIUS = 10.0
#: What an answered mark's badge grows to the right, for the answer's glyph.
ANSWER_WIDTH = 20.0
# Both, since a Mac keyboard has no Delete key.
_DELETE_KEYS = ("delete", "backspace")
# The lines at the window's centre on entering, on leaving, and on a send.
_SPLASH_ON = "COMMENT MODE" + SEPARATOR + "H help"
_SPLASH_OFF = "COMMENT MODE off"
_SPLASH_UNSENT = _SPLASH_OFF + SEPARATOR + "unsent comments"
_SPLASH_SENT = "comments sent"
_SPLASH_NOTHING = "nothing new to send"
#: The field's size with nothing typed; it grows with the text.
FIELD_LEAST = (180.0, 24.0)
#: Between a mark and the thread under it, and between the thread and the field.
UNDER_GAP = 6.0
#: The send button's size, at the window's bottom-right corner when raised.
SEND_SIZE = (82.0, 30.0)
#: How much of the button shows above the window's bottom edge while it hides.
SEND_PEEK = 8.0
#: The pointer this close to the button's sunk edge raises it; this far off the raised button sinks it again.
SEND_REACH = 12.0

Rect = tuple[float, float, float, float]
Point = tuple[float, float]


@dataclass
class Writing:
    """The field open over one mark, for the overlay to draw.

    Attributes:
        index: The mark's number.
        field: The text under edit.
        slot: Where the field hangs under the badge, fixed when it opened.
        new: Opened by the gesture that made the mark; ``Esc`` on it with
            nothing written removes the mark too.
    """

    index: int
    field: InlineField
    slot: Slot
    new: bool = False


class CommentMode:
    """Latched comment mode for one running app.

    Attached as ``app._comment_mode``. The backend calls the ``on_*`` hooks on
    the UI thread; ``True`` means the event was consumed and the app must not
    see it.
    """

    def __init__(
        self,
        comments: Comments,
        *,
        journal: Optional[InteractionJournal] = None,
    ) -> None:
        self._comments = comments
        self._journal = journal
        # Where the press landed, so release can tell a click from a drag.
        self._press: Optional[tuple[float, float]] = None
        # The node under the cursor. Weak.
        self._picked: Optional[Callable[[], Any]] = None
        # The widget `W` / `S` / `A` / `D` walked the candidate to, or ``None``. Weak.
        self._walked: Optional[Callable[[], Any]] = None
        # Where the pointer was when the walk began; a move past the drag
        # threshold from there ends the walk.
        self._walk_from: Optional[tuple[float, float]] = None
        # The badge under the cursor, whose whole thread the overlay shows.
        self._hovered_badge: Optional[int] = None
        # The rect a drag has swept so far, for the overlay's rubber band.
        self._band: Optional[tuple[float, float, float, float]] = None
        self._pointer: Optional[tuple[float, float]] = None
        self._placement = Placement()
        self._splash = Splash()
        # Whether ``H`` is held, showing the sheet that lists every gesture.
        self._help = False
        # The field open over a mark, or ``None``.
        self._writing: Optional[Writing] = None
        # Whether the pointer is within reach of the send button.
        self._near_send = False

    @property
    def comments(self) -> Comments:
        """The comment buffer this mode writes to."""
        return self._comments

    @property
    def writing(self) -> Optional[Writing]:
        """The field open over a mark, or ``None``."""
        return self._writing

    @property
    def active(self) -> bool:
        """Whether the mode is latched on."""
        return self._comments.active

    @property
    def hovered(self) -> Optional[Any]:
        """The candidate a click or ``Enter`` would mark, for the overlay to highlight.

        The widget under the cursor, or the widget a walk moved it to.
        """
        walked = self._walked() if self._walked is not None else None
        if walked is not None:
            return walked
        return self._picked() if self._picked is not None else None

    @property
    def walked(self) -> bool:
        """Whether a walk moved the candidate off the widget under the cursor."""
        return self._walked is not None and self._walked() is not None

    @property
    def hovered_badge(self) -> Optional[int]:
        """The number of the mark whose badge is under the cursor, or ``None``."""
        return self._hovered_badge

    @property
    def band(self) -> Optional[tuple[float, float, float, float]]:
        """The rect a drag has swept so far, or ``None`` when not dragging."""
        return self._band

    @property
    def pointer(self) -> Optional[tuple[float, float]]:
        """Where the pointer last was, for the badge to keep out of its way."""
        return self._pointer

    @property
    def placement(self) -> Placement:
        """Where the badge sits, kept across frames."""
        return self._placement

    @property
    def help(self) -> bool:
        """Whether the sheet listing every gesture is shown: while ``H`` is held."""
        return self._help

    @property
    def splash(self) -> Optional[str]:
        """The line at the window's centre just after entering, leaving or sending, or ``None``."""
        return self._splash.text

    @property
    def send_raised(self) -> bool:
        """Whether the send button stands up to be pressed, or hides but for its edge.

        Up while the pointer is near it, and while the splash shows, so
        entering the mode shows it once.
        """
        return self._near_send or self.splash is not None

    # --- keys -------------------------------------------------------------

    def on_key_press(self, app: Any, name: str, modifier_keys: int) -> bool:
        """Handle a key. ``True`` when consumed, which is every key while latched."""
        key = str(name).strip().lower()
        chord = chord_held(modifier_keys)

        if not self.active:
            if key == _ENTER_KEY and chord:
                self._enter(app)
                return True
            return False

        if key == _LAYOUT_KEY and chord and getattr(app, "_layout_edit_mode", None) is not None:
            return False
        if key == "enter" and ctrl_or_cmd_held(modifier_keys):
            # The send key of every chat box: from the field it keeps the text and sends in one press.
            self._write(app)
            self._send(app)
            return True
        if self._writing is not None:
            self._write_key(app, key, modifier_keys)
            return True
        if key == "h":
            if not self._help:
                self._help = True
                invalidate(app)
            return True
        if key == "escape":
            self._leave(app)
            self._splash.show(app, _SPLASH_UNSENT if self._comments.unsent else _SPLASH_OFF)
        elif key == "enter":
            if self.walked:
                self._mark(app, self.hovered)
        elif key == "z" and chord:
            self._stepped(app, self._comments.redo())
        elif key == "z" and ctrl_or_cmd_held(modifier_keys):
            self._stepped(app, self._comments.undo())
        elif key == "backspace" and ctrl_or_cmd_held(modifier_keys):
            self._comments.clear()
            self._changed(app)
        elif key in _DELETE_KEYS:
            self._remove_under_pointer(app)
        elif key == "w":
            self._walk_up(app)
        elif key == "s":
            self._walk_down(app)
        elif key == "a":
            self._walk_sideways(app, -1)
        elif key == "d":
            self._walk_sideways(app, 1)
        return True

    def _stepped(self, app: Any, moved: bool) -> None:
        if moved:
            self._changed(app)

    def on_text_motion(self, app: Any, motion: int, select: bool) -> bool:
        """Apply the motion half of an editing key to the open field. ``True`` when consumed.

        Every motion is consumed while latched: with no field open it edits
        nothing, and never a text field behind the overlay. A held key
        repeats here, not as a key press.
        """
        if not self.active:
            return False
        writing = self._writing
        if writing is not None:
            writing.field.motion(motion, select)
            invalidate(app)
        return True

    def on_key_release(self, app: Any, name: str, modifier_keys: int) -> bool:
        """Swallow the key-up half while latched. ``True`` when consumed.

        The press was consumed, and a widget must not receive a key-up with no press.
        Releasing ``H`` takes the help sheet away.
        """
        if not self.active:
            return False
        if self._help and str(name).strip().lower() == "h":
            self._help = False
            invalidate(app)
        return True

    def on_text(self, app: Any, text: str) -> bool:
        """Type into the open field. ``True`` when consumed; ``False`` with no field open."""
        writing = self._writing
        if not self.active or writing is None:
            return False
        writing.field.type(text)
        invalidate(app)
        return True

    def on_ime_composition(self, app: Any, text: str, start: int, length: int) -> bool:
        """Show the input method's uncommitted text at the caret. ``True`` when consumed."""
        writing = self._writing
        if not self.active or writing is None:
            return False
        writing.field.compose(text, start, length)
        invalidate(app)
        return True

    # --- the field --------------------------------------------------------

    def _open_field(self, app: Any, index: int, *, new: bool = False) -> None:
        """Open the field on mark ``index``: on the human's unanswered line, or empty after an answer."""
        rect = self._mark_rect(index)
        slot = Slot.under(rect or (0.0, 0.0, 0.0, 0.0), FIELD_LEAST, UNDER_GAP, _window(app))
        field = InlineField.open(self._comments.editable_line(index) or "", wrap=slot.wrap)
        self._close_field(app)
        self._writing = Writing(index, field, slot, new)
        field.hold_ime(app)
        invalidate(app)

    def _close_field(self, app: Any) -> Optional[Writing]:
        """Take the field down and return what it held, or ``None`` with none open."""
        writing, self._writing = self._writing, None
        if writing is not None:
            writing.field.release_ime(app)
        return writing

    def _open_newest(self, app: Any) -> None:
        """Open the field on the mark just made."""
        marks = self._comments.marks()
        if marks:
            self._open_field(app, marks[-1][0], new=True)

    def _mark_under_pointer(self) -> Optional[int]:
        """The number of the mark the pointer rests on, by its badge or by its widget, or ``None``."""
        if self._hovered_badge is not None:
            return self._hovered_badge
        return self._comments.number_of(self.hovered)

    def _remove_under_pointer(self, app: Any) -> None:
        index = self._mark_under_pointer()
        if index is not None and self._comments.remove(index):
            self._walked = None
            self._changed(app)

    def _mark_rect(self, index: int) -> Optional[Rect]:
        """The on-screen rect of mark ``index``, or ``None`` when it is off screen."""
        for number, kind, mark in self._comments.marks():
            if number == index:
                return mark if kind == "region" else visible_rect(mark)
        return None

    def _write_key(self, app: Any, key: str, modifier_keys: int) -> None:
        writing = self._writing
        assert writing is not None
        outcome = writing.field.key(key, modifier_keys)
        if outcome == "commit":
            self._write(app)
            return
        if outcome == "cancel":
            self._close_field(app)
            if writing.new and not self._comments.thread(writing.index):
                # A click taken back at once: the mark was made for the text that never came.
                self._comments.remove(writing.index)
                self._changed(app)
                return
        invalidate(app)

    def _write(self, app: Any) -> None:
        """Close the field, keeping its text as the human's newest line on the mark."""
        writing = self._close_field(app)
        if writing is None:
            return
        before = self._comments.thread(writing.index)
        self._comments.write(writing.index, writing.field.text)
        if self._comments.thread(writing.index) == before:
            # Nothing written: no journal marker for a field closed as it opened.
            invalidate(app)
            return
        self._changed(app)

    def _badge_at(self, app: Any, x: float, y: float) -> Optional[int]:
        """The number of the mark whose badge is under ``(x, y)``, or ``None``.

        A sent or answered mark's badge is the disc plus the glyph's extent to its right.
        """
        for index, kind, mark in reversed(self._comments.marks(app)):
            rect = mark if kind == "region" else visible_rect(mark)
            if rect is None:
                continue
            cx, cy = rect[0], rect[1]
            if (cx - x) ** 2 + (cy - y) ** 2 <= BADGE_RADIUS**2:
                return index
            wide = self._comments.outcome(index) is not None or self._comments.awaiting(index)
            if wide and cx <= x <= cx + BADGE_RADIUS + ANSWER_WIDTH:
                if abs(cy - y) <= BADGE_RADIUS:
                    return index
        return None

    def _enter(self, app: Any) -> None:
        for window in app_windows(app):
            other = getattr(window, "_layout_edit_mode", None)
            if other is not None and other.active:
                other.leave(window)
            # Every window paints the marks while the mode is latched.
            invalidate(window)
        self._comments.enter()
        self._drop(app)
        self._placement.reset()
        self._splash.show(app, _SPLASH_ON)
        self._help = False
        self._changed(app, note=False)

    def leave(self, app: Any) -> None:
        """Switch the mode off in every window with every mark in place. No-op when off.

        A field open in any window keeps its text, as a press elsewhere does.
        """
        if self.active:
            self._leave(app)

    def _leave(self, app: Any) -> None:
        modes = self._every_window(app)
        for window, mode in modes:
            mode._write(window)
        self._comments.leave()
        for window, mode in modes:
            mode._drop(window)
            invalidate(window)
        self._changed(app)

    def _every_window(self, app: Any) -> list[tuple[Any, "CommentMode"]]:
        """This mode on ``app``, then each other window with its comment mode."""
        found: list[tuple[Any, CommentMode]] = [(app, self)]
        for window in app_windows(app):
            mode = getattr(window, "_comment_mode", None)
            if isinstance(mode, CommentMode) and mode is not self:
                found.append((window, mode))
        return found

    def _drop(self, app: Any) -> None:
        """Forget this window's pointer, gesture in flight, candidate and open field."""
        self._pointer = None
        self._press = None
        self._picked = None
        self._walked = None
        self._hovered_badge = None
        self._band = None
        self._close_field(app)
        self._near_send = False

    # --- sending ----------------------------------------------------------

    def _send(self, app: Any) -> None:
        """Send the marks to the agent, as the button and ``Ctrl+Enter`` do, and say so at the centre.

        With nothing new since the last send, say that instead.
        """
        sent = self._comments.send()
        self._splash.show(app, _SPLASH_SENT if sent else _SPLASH_NOTHING)
        invalidate(app)

    def _send_at(self, x: float, y: float, app: Any) -> bool:
        """Whether ``(x, y)`` is on the send button, which counts only while it is raised."""
        if not self.send_raised:
            return False
        bx, by, bw, bh = send_button_rect(_window(app))
        return bx <= x <= bx + bw and by <= y <= by + bh

    # --- pointer ----------------------------------------------------------

    def on_mouse_press(self, app: Any, x: float, y: float, modifier_keys: int = 0) -> bool:
        """Record where a press landed. Returns ``True`` when the mode consumed it.

        A press while a field is open writes the field first, then starts the
        gesture as usual.
        """
        if not self.active:
            return False
        if self._writing is not None:
            self._write(app)
        self._press = (float(x), float(y))
        return True

    def on_mouse_release(self, app: Any, x: float, y: float, modifier_keys: int = 0) -> bool:
        """Resolve the gesture. ``True`` when consumed.

        A click on the send button sends; one on a badge opens that mark's
        field; any other click marks the candidate, or reopens the field on a
        widget already marked; a drag marks the area it swept. A new mark opens
        its field at once.
        """
        if not self.active:
            return False
        press, self._press = self._press, None
        self._band = None
        self._pointer = (float(x), float(y))
        if press is None:
            return True
        if travelled(press, x, y):
            if self._comments.add_region(_normalized(press, (float(x), float(y))), window=app):
                self._changed(app)
                self._open_newest(app)
            else:
                # A straight-line drag marks nothing; the band still has to go.
                invalidate(app)
            return True
        if self._send_at(press[0], press[1], app):
            self._send(app)
            return True
        badge = self._badge_at(app, press[0], press[1])
        if badge is not None:
            self._open_field(app, badge)
            return True

        if not self.walked:
            # The pointer is here, so the widget under it is the candidate from now on.
            self._picked = weak(pick(app, press[0], press[1]))
        self._mark(app, self.hovered)
        return True

    def _mark(self, app: Any, node: Any) -> None:
        """Mark ``node`` and open the new mark's field; on a marked ``node``, open its field again."""
        root = getattr(app, "root", None)
        if root is None or node is None:
            return
        self._walked = None
        index = self._comments.number_of(node)
        if index is not None:
            self._open_field(app, index)
            return
        if self._comments.add(node, root=root, window=app):
            self._changed(app)
            self._open_newest(app)

    def on_mouse_motion(self, app: Any, x: float, y: float, modifier_keys: int = 0) -> bool:
        """Track the pick candidate and the badge under the cursor, or the rubber band while a press is outstanding.

        ``True`` when consumed.
        """
        if not self.active:
            return False
        self._pointer = (float(x), float(y))
        if self._placement.crosses(self._pointer):
            invalidate(app)
        near = _near_send(self._pointer, _window(app), self._near_send)
        if near != self._near_send:
            self._near_send = near
            invalidate(app)
        if self._press is not None and self._writing is None:
            band = _normalized(self._press, (float(x), float(y)))
            if band != self._band:
                self._band = band
                invalidate(app)
            return True
        badge = self._badge_at(app, x, y)
        if badge != self._hovered_badge:
            self._hovered_badge = badge
            invalidate(app)
        before = self.hovered
        candidate = pick(app, x, y)
        self._picked = weak(candidate)
        if self._walked is not None and (self._walk_from is None or travelled(self._walk_from, x, y)):
            # A drift of a few pixels is the hand resting on the mouse; more is aiming again.
            self._walked = None
        if self.hovered is before:
            # No repaint for a move that keeps the candidate.
            return True
        invalidate(app)
        return True

    def on_file_drop(self, app: Any, x: float, y: float, paths: list[str]) -> bool:
        """Swallow a file drop while latched: no widget behind the overlay receives it. ``True`` when consumed."""
        return self.active

    # --- ancestor walk ----------------------------------------------------

    def _walk_up(self, app: Any) -> None:
        """Move the candidate onto its parent."""
        current = self.hovered
        parent = parent_of(current) if current is not None else None
        if parent is None:
            return
        self._choose(app, parent)

    def _walk_down(self, app: Any) -> None:
        """Move the candidate back toward the widget under the cursor."""
        picked = self._picked() if self._picked is not None else None
        child = child_toward(self.hovered, picked)
        if child is None:
            return
        self._choose(app, child)

    def _walk_sideways(self, app: Any, step: int) -> None:
        """Move the candidate onto the sibling before or after it."""
        sibling = sibling_of(self.hovered, step)
        if sibling is None:
            return
        self._choose(app, sibling)

    def _choose(self, app: Any, node: Any) -> None:
        """Make ``node`` the candidate, held until the pointer travels from where it is now."""
        picked = self._picked() if self._picked is not None else None
        self._walked = None if node is picked else weak(node)
        self._walk_from = self._pointer
        invalidate(app)

    # --- change notification ----------------------------------------------

    def _changed(self, app: Any, *, note: bool = True) -> None:
        """Repaint, re-read the badge under the pointer, and leave a journal marker."""
        if self._pointer is not None:
            self._hovered_badge = self._badge_at(app, *self._pointer)
        invalidate(app)
        if note and self._journal is not None:
            try:
                self._journal.record_comment()
            except Exception:
                logger.debug("comment: recording the comment marker failed", exc_info=True)


def _window(app: Any) -> tuple[float, float]:
    """The window's size, for placing the field and the send button; zero where the app has none."""
    return (float(getattr(app, "width", 0) or 0), float(getattr(app, "height", 0) or 0))


def send_button_rect(window: tuple[float, float]) -> Rect:
    """The send button's rect when raised: inside the margins at the window's bottom-right corner."""
    w, h = SEND_SIZE
    return (window[0] - MARGIN - w, window[1] - MARGIN - h, w, h)


def _near_send(pointer: Point, window: tuple[float, float], raised: bool) -> bool:
    """Whether ``pointer`` reaches the send button: its sunk edge, or, once ``raised``, the button itself.

    The sunk edge is the target, so a widget at the window's bottom-right
    stays markable; the raised button holds while the pointer climbs onto it.
    """
    x, y, w, _h = send_button_rect(window)
    px, py = pointer
    if not x - SEND_REACH <= px <= x + w + SEND_REACH:
        return False
    if raised and py >= y - SEND_REACH:
        return True
    return py >= window[1] - SEND_PEEK - SEND_REACH


def _normalized(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float, float, float]:
    """Return the rect two corners span, whichever direction the drag went."""
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    return (x0, y0, x1 - x0, y1 - y0)


__all__ = [
    "ANSWER_WIDTH",
    "BADGE_RADIUS",
    "FIELD_LEAST",
    "SEND_PEEK",
    "SEND_SIZE",
    "UNDER_GAP",
    "CommentMode",
    "Writing",
    "send_button_rect",
]
