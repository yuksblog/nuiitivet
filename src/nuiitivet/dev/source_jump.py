"""Source jump: ``Ctrl+Shift+Click`` opens the code that built a widget.

Modeless, unlike :mod:`.comment_mode`. A mode earns its latch by carrying state
from one gesture to the next -- comment mode's marks -- and a jump carries at
most one open list, gone at the next click. Making it a mode would put a mode
entry in front of every look at the code and confine it to one mode, when
"where is this built?" comes up in every state the app can be in. So it sits on
the real input handlers *ahead of* the modes, and the chord means the same
thing outside a mode and inside one.

The chord is the dev runner's prefix plus a click. ``Ctrl+Shift`` (``Cmd+Shift``
on macOS) is what every chord the runner claims starts with, and a
double-modified click is one applications almost never bind -- which is what
makes a modeless accelerator safe from a click the human meant for the app.

A widget built inside a helper has several places a jump could mean: the
helper's body, and the call on the page that used the helper. A click on such a
widget lists them where the click landed, and a click on a row opens it. The
list stays until a click off it, so one place after another can be opened. The
list's geometry lives here so that the hit-testing and the overlay's painting
read the same rects.
"""

from __future__ import annotations

import linecache
import logging
import os
from dataclasses import dataclass
from typing import Any, Callable, Optional

from .editor import open_at
from .gesture import chord_held, invalidate, pick, travelled, weak, window_of
from nuiitivet.input.codes import TEXT_MOTION_DOWN, TEXT_MOTION_UP

from .hud import PAD, fit_inside
from .inline_field import measure
from .source import Target, jump_targets
from .toolbar import ROW_H

logger = logging.getLogger(__name__)

Rect = tuple[float, float, float, float]
Size = tuple[float, float]

# Between a row's file and line and its code.
_GUTTER = 16.0
# A row's code is cut here, so a long call does not make the list wider than a small window.
_CODE_MAX = 56
# The keys that drive an open list.
_LIST_KEYS = ("escape", "up", "down", "enter")


@dataclass(frozen=True)
class Place:
    """One row of the open list.

    Attributes:
        file: The absolute path the row opens.
        line: The line the row opens.
        where: The file's name and the line, as shown.
        code: The source line, stripped and cut short; the function's name when the line cannot be read.
        widget: A weak reference to the widget the call built, or ``None``.
    """

    file: str
    line: int
    where: str
    code: str
    widget: Optional[Callable[[], Any]]


@dataclass(frozen=True)
class Menu:
    """The list a click opened.

    Attributes:
        places: The rows, innermost first.
        anchor: Where the click landed.
        highlighted: The row under the pointer, or ``None`` off the list.
    """

    places: tuple[Place, ...]
    anchor: tuple[float, float]
    highlighted: Optional[int] = None


def code_offset(menu: Menu, measure: Callable[[str], float]) -> float:
    """How far a row's code starts from the row's left edge."""
    return PAD + max(measure(place.where) for place in menu.places) + _GUTTER


def row_rects(menu: Menu, measure: Callable[[str], float], window: Size) -> list[Rect]:
    """Each row's rect, top to bottom, inside the window.

    The first row sits under the click, so a second click in place opens the
    innermost place.
    """
    width = code_offset(menu, measure) + max(measure(place.code) for place in menu.places) + PAD
    height = ROW_H * len(menu.places)
    x, y = menu.anchor[0] - PAD, menu.anchor[1] - ROW_H / 2.0
    if window[0] > 0 and window[1] > 0:
        x, y = fit_inside((x, y), (width, height), window)
    return [(x, y + index * ROW_H, width, ROW_H) for index in range(len(menu.places))]


def _place(target: Target) -> Place:
    # The file may have been edited since the line was last read.
    linecache.checkcache(target.file)
    code = linecache.getline(target.file, target.line).strip()
    if len(code) > _CODE_MAX:
        code = code[: _CODE_MAX - 1] + "…"
    where = f"{os.path.basename(target.file)}:{target.line}"
    return Place(target.file, target.line, where, code or target.function, weak(target.widget))


def _held(app: Any) -> int:
    """The modifier keys the window holds, for an event that carries none."""
    return int(getattr(app, "modifier_keys", 0) or 0)


class SourceJump:
    """The source-jump accelerator for one window.

    Attach to the window as ``app._source_jump``; the backend's real input
    handlers offer every pointer and key event to it before any mode, and honour
    a ``True`` return as "consumed". With no list open, only a chorded press and
    its release are consumed. While a list is open every press, release, move
    and scroll of the pointer is consumed, and so are a file drop, ``Esc``,
    ``Up``, ``Down`` and ``Enter``.

    All hooks run on the UI thread.
    """

    def __init__(self) -> None:
        # Where a consumed press landed, so release can tell a click from a drag.
        self._press: Optional[tuple[float, float]] = None
        # Whether that press carried the chord: off an open list, only a chorded click jumps.
        self._chorded = False
        # Where the pointer last was, so a chord pressed while it is stationary
        # can still light up the widget it is over.
        self._pointer: Optional[tuple[float, float]] = None
        # The widget a chorded click would open, for the overlay. Weak: the
        # affordance must never keep a detached subtree alive.
        self._hover: Optional[Callable[[], Any]] = None
        # What the last jump did, shown in place of the hover caption and cleared
        # on the next pointer move, so it never lingers.
        self._notice: Optional[str] = None
        self._menu: Optional[Menu] = None
        # The keys whose press the list took: their release and their text are the list's too.
        self._taken: set[str] = set()

    @property
    def hovered(self) -> Optional[Any]:
        """The widget for the overlay to bracket.

        The widget the highlighted row's call built, while the pointer or the
        arrows are on a row of the open list. Otherwise the widget the chord
        is held over.
        """
        menu = self._menu
        if menu is None or menu.highlighted is None:
            return self._hover() if self._hover is not None else None
        widget = menu.places[menu.highlighted].widget
        return widget() if widget is not None else None

    @property
    def notice(self) -> Optional[str]:
        """What the last jump did, or why it did not happen. Transient."""
        return self._notice

    @property
    def menu(self) -> Optional[Menu]:
        """The open list, or ``None``."""
        return self._menu

    # --- keys -------------------------------------------------------------

    def on_key_press(self, app: Any, name: str, modifier_keys: int) -> bool:
        """Drive the open list, or refresh the affordance as the chord goes down.

        Returns ``True`` when consumed: ``Esc``, ``Up``, ``Down`` and ``Enter``
        while a list is open.
        """
        menu = self._menu
        key = str(name).strip().lower()
        # A release that went to another window never arrives: a new press ends the wait for it.
        self._taken.clear()
        if menu is None or key not in _LIST_KEYS:
            self._sync_hover(app, modifier_keys)
            return False
        self._taken.add(key)
        if key == "escape":
            self._close(app)
        elif key == "enter":
            if menu.highlighted is not None:
                self._open(app, menu.places[menu.highlighted])
        else:
            step = -1 if key == "up" else 1
            current = menu.highlighted if menu.highlighted is not None else (len(menu.places) if step < 0 else -1)
            self._highlight(app, min(len(menu.places) - 1, max(0, current + step)))
        return True

    def on_key_release(self, app: Any, name: str, modifier_keys: int) -> bool:
        """Refresh the affordance as the chord comes up. Returns ``True`` for a key whose press the list took."""
        self._sync_hover(app, modifier_keys)
        key = str(name).strip().lower()
        if key not in self._taken:
            return False
        self._taken.discard(key)
        return True

    def on_text(self, app: Any, text: str) -> bool:
        """Take the control character of a key the list took, such as the ``Enter`` that opened a row."""
        return bool(self._taken) and not any(char.isprintable() for char in text)

    def on_text_motion(self, app: Any, motion: int, select: bool) -> bool:
        """Keep an arrow key that steps the open list from moving a caret behind it."""
        return self._menu is not None and motion in (TEXT_MOTION_UP, TEXT_MOTION_DOWN)

    # --- pointer ----------------------------------------------------------

    def on_mouse_press(self, app: Any, x: float, y: float, modifier_keys: int = 0) -> bool:
        """Take a chorded press, or any press while a list is open. Returns ``True`` when consumed.

        Decided on press, not release: the press has to be kept from the app
        here or the button under the cursor fires before the jump can happen.
        """
        self._chorded = chord_held(modifier_keys)
        if self._menu is None and not self._chorded:
            return False
        self._press = (float(x), float(y))
        return True

    def on_mouse_release(self, app: Any, x: float, y: float, modifier_keys: int = 0) -> bool:
        """Resolve a consumed press. Returns ``True`` when consumed.

        A click on a widget with one place opens it. A click on a widget with
        several opens the list. A click on a row of the list opens the row and
        leaves the list open. A click off the list closes it, and with the
        chord is then a click on the widget under it. A drag does none of
        these, and is consumed all the same, since the app never saw the press
        it would be releasing.
        """
        press, self._press = self._press, None
        if press is None:
            return False
        if travelled(press, x, y):
            return True
        menu = self._menu
        if menu is not None:
            row = self._row_at(app, menu, press)
            if row is not None:
                # No move need precede the click: the one that brought the window back, for one.
                self._highlight(app, row)
                self._open(app, menu.places[row])
                return True
            self._close(app)
        # A press taken for the list alone jumps nowhere, whatever closed the list since.
        if not self._chorded:
            return True
        node = pick(app, press[0], press[1])
        if node is not None:
            self._jump(app, node, press)
        return True

    def on_mouse_motion(self, app: Any, x: float, y: float, modifier_keys: Optional[int] = None) -> bool:
        """Track the pointer: the highlighted row of an open list, and the affordance while the chord is held.

        Consumes while a press is outstanding or a list is open. A plain move
        carries no modifiers from the backend, so the window's own mask stands
        in for them.
        """
        self._pointer = (float(x), float(y))
        if self._notice is not None:
            self._notice = None
            invalidate(app)
        if self._press is not None:
            return True
        menu = self._menu
        if menu is not None:
            self._highlight(app, self._row_at(app, menu, self._pointer))
        if modifier_keys is None:
            modifier_keys = _held(app)
        self._sync_hover(app, modifier_keys)
        return menu is not None

    def on_mouse_scroll(self, app: Any, x: float, y: float, scroll_x: float, scroll_y: float) -> bool:
        """Keep the wheel from moving the app under an open list. Returns ``True`` when consumed."""
        return self._menu is not None

    def on_file_drop(self, app: Any, x: float, y: float, paths: list[str]) -> bool:
        """Keep a file drop from reaching the app under an open list. Returns ``True`` when consumed."""
        return self._menu is not None

    def on_reload(self, app: Any) -> None:
        """Close the open list as the tree is rebuilt: its rows name lines and widgets of the old one."""
        if self._menu is None:
            return
        self._menu = None
        self._press = None
        invalidate(app)

    def _sync_hover(self, app: Any, modifier_keys: int) -> None:
        """Point the affordance at the widget a chorded click would act on: none over a row of the open list."""
        candidate = None
        pointer = self._pointer
        menu = self._menu
        over_row = menu is not None and pointer is not None and self._row_at(app, menu, pointer) is not None
        if chord_held(modifier_keys) and pointer is not None and not over_row:
            candidate = pick(app, pointer[0], pointer[1])
        current = self._hover() if self._hover is not None else None
        if candidate is current:
            return
        self._hover = weak(candidate)
        invalidate(app)

    # --- the list ---------------------------------------------------------

    def _row_at(self, app: Any, menu: Menu, point: tuple[float, float]) -> Optional[int]:
        for index, (x, y, w, h) in enumerate(row_rects(menu, measure, window_of(app))):
            if x <= point[0] <= x + w and y <= point[1] <= y + h:
                return index
        return None

    def _highlight(self, app: Any, row: Optional[int]) -> None:
        menu = self._menu
        if menu is None or menu.highlighted == row:
            return
        self._menu = Menu(menu.places, menu.anchor, row)
        invalidate(app)

    def _close(self, app: Any) -> None:
        self._menu = None
        invalidate(app)
        # The pointer may be where a row was: the affordance is due there again.
        self._sync_hover(app, _held(app))

    # --- the jump ---------------------------------------------------------

    def _jump(self, app: Any, node: Any, at: tuple[float, float]) -> None:
        """Open the one place ``node`` has, or list its places at ``at``."""
        targets = jump_targets(node)
        if not targets:
            self._notice = "no source recorded for this widget"
            invalidate(app)
        elif len(targets) == 1:
            self._open(app, _place(targets[0]))
        else:
            menu = Menu(tuple(_place(target) for target in targets), at)
            self._menu = Menu(menu.places, at, self._row_at(app, menu, at))
            invalidate(app)

    def _open(self, app: Any, place: Place) -> None:
        """Take the human to ``place``, and say what happened."""
        # Success is announced too, not just failure. The URL is
        # fire-and-forget: an opener succeeds whether or not anything is
        # registered for the scheme, so a jump that goes nowhere leaves no
        # trace at all. Naming the file is the only evidence the click was
        # received, which is what makes "nothing happened" readable as an
        # editor problem.
        reason = open_at(place.file, place.line)
        self._notice = reason or f"opening {place.where}"
        invalidate(app)


__all__ = ["Menu", "Place", "SourceJump", "code_offset", "row_rects"]
