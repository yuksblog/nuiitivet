"""The human's comments: the marked widgets and areas, each with its thread, for the agent to pull and answer.

A mark is a widget or a region and carries a thread: the human's lines and
the agent's answers in order; a bare number is a whole comment. A mark's
number is given when it is made and never changes or passes to another mark.
The human sends the marks to the agent; a send ends the undo session and
wakes whoever waits on the buffer. Widgets are held weakly, matched on object
identity, and re-resolved in their own window's rebuilt tree after a hot
reload. A member whose widget is gone stays, at the widget's last visible
rect. A region stores its rect and its window; what it covers is derived on
every read. Written on the UI thread and read on HTTP worker threads, so the
buffer takes a lock.
"""

from __future__ import annotations

import logging
import threading
import time
import weakref
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Mapping, Optional

from nuiitivet._interaction.perception import (
    ancestors,
    describe_state,
    describe_tree,
    enclosing_container,
    intersecting_subtree,
    visible_children,
    visible_rect,
)

from .interaction import own_identity, resolve_target
from .source import payload as source_payload
from .snapshot import Path, widgets_by_path

logger = logging.getLogger(__name__)

Rect = tuple[float, float, float, float]

#: What an agent's answer can say about a comment.
OUTCOMES = ("done", "refused", "question")


def _weak_ref(obj: Any) -> Optional[Callable[[], Any]]:
    """Return a weak reference to ``obj``, or ``None`` if it cannot take one."""
    try:
        return weakref.ref(obj)
    except TypeError:
        return None


@dataclass(frozen=True)
class Line:
    """One line of a mark's thread.

    Attributes:
        by: ``"human"`` or ``"agent"``.
        text: The line itself.
        outcome: On an agent's line, one of :data:`OUTCOMES`; ``None`` on the human's.
    """

    by: str
    text: str
    outcome: Optional[str] = None

    def payload(self) -> dict[str, Any]:
        """The line as ``see_comments`` serves it."""
        info: dict[str, Any] = {"by": self.by}
        if self.outcome is not None:
            info["outcome"] = self.outcome
        info["text"] = self.text
        return info


Thread = tuple[Line, ...]


def _gone() -> None:
    """The reference a member holds once its widget did not come back from a reload."""
    return None


@dataclass
class _Member:
    """One marked widget."""

    number: int
    #: Weak, so a mark never keeps a detached subtree alive. ``None`` once the widget is gone.
    ref: Callable[[], Any]
    #: Structural path, for finding the member again after a reload.
    path: Optional[Path]
    #: The end of ``path`` from a keyed segment on, which no other widget's path ended in; ``None`` without one.
    tail: Optional[Path] = None
    #: Weak reference to the window ``path`` was taken in; ``None`` for a tree no window owns.
    window: Optional[Callable[[], Any]] = None
    #: The widget's own identity and type path, to name it once it is gone.
    was: dict[str, Any] = field(default_factory=dict)
    #: The widget's last visible rect, where the mark stays once the widget is gone.
    rect: Optional[Rect] = None
    #: Empty when the number is the whole comment.
    thread: Thread = ()
    #: Sent, and no answer yet.
    awaiting: bool = False

    def widget(self) -> Optional[Any]:
        return self.ref()

    def note(self, widget: Any) -> None:
        """Record where ``widget`` is on screen, unless it is nowhere."""
        rect = visible_rect(widget)
        if rect is not None:
            self.rect = rect


@dataclass
class _Region:
    """One marked area: the rect the human drew."""

    number: int
    #: In the coordinates of ``window``.
    rect: Rect
    #: Weak reference to the window the area was drawn in; ``None`` when none was named.
    window: Optional[Callable[[], Any]] = None
    thread: Thread = ()
    awaiting: bool = False


def _outcome(mark: Any) -> Optional[str]:
    """The outcome of the agent's answer that ends the thread, or ``None`` while the human's turn stands."""
    if mark.thread and mark.thread[-1].by == "agent":
        return mark.thread[-1].outcome
    return None


def _was(widget: Any) -> dict[str, Any]:
    """``widget``'s own identity and its type path, as a gone member's payload names it."""
    info = own_identity(widget)
    info["path"] = _type_path(widget)
    return info


@dataclass
class Comments:
    """The comment buffer for one running app.

    The marks in order, whether comment mode is on, a ``seq`` that bumps on
    every change so a poll of ``status`` notices one, and ``sent``, the ``seq``
    the human last sent to the agent.
    """

    _marks: list[Any] = field(default_factory=list)
    #: The number the next mark takes. An undo or a clear keeps it, so an old answer finds no new mark.
    _next: int = 1
    #: Snapshots behind and ahead of the marks, for undo and redo. Cleared by a send.
    _history: list[list[Any]] = field(default_factory=list)
    _future: list[list[Any]] = field(default_factory=list)
    _seq: int = 0
    #: ``seq`` at the last change to the marks, and at the last send.
    _changed_seq: int = 0
    _sent_seq: int = 0
    _active: bool = False
    #: ``True`` once the app is going down, so a wait returns instead of holding its thread.
    _closed: bool = False
    _lock: threading.RLock = field(default_factory=threading.RLock)
    _sent: threading.Condition = field(init=False)

    def __post_init__(self) -> None:
        self._sent = threading.Condition(self._lock)

    # --- mode -------------------------------------------------------------

    @property
    def active(self) -> bool:
        """Whether comment mode is on, so the marks may still change."""
        with self._lock:
            return self._active

    def enter(self) -> None:
        """Latch comment mode on. The marks, and what can be undone, are as they were left."""
        with self._lock:
            if self._active:
                return
            self._active = True
            self._seq += 1

    def leave(self) -> None:
        """Latch comment mode off. Every mark stays, sent or not, for the next session to go on from."""
        with self._lock:
            if not self._active:
                return
            self._active = False
            self._seq += 1

    def send(self) -> bool:
        """Send the marks to the agent: wake every :meth:`wait` and end the undo session.

        Every mark without an answer is ``awaiting`` one from here on.
        ``False``, and nothing done, when nothing changed since the last send.
        """
        with self._lock:
            if not self.unsent:
                return False
            self._marks = [replace(mark, awaiting=True) if _outcome(mark) is None else mark for mark in self._marks]
            self._sent_seq = self._seq
            self._history, self._future = [], []
            self._sent.notify_all()
            return True

    @property
    def unsent(self) -> bool:
        """Whether the marks changed since the last send."""
        with self._lock:
            return self._changed_seq > self._sent_seq

    def wait(self, since: int, timeout: float) -> bool:
        """Block until a send leaves ``sent`` above ``since``, or ``timeout`` seconds pass.

        ``True`` on a send, ``False`` on the timeout or once the buffer is
        closed. Call off the UI thread: the send comes from it.
        """
        deadline = time.monotonic() + max(0.0, timeout)
        with self._sent:
            while self._sent_seq <= since and not self._closed:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._sent.wait(remaining)
            return self._sent_seq > since

    def close(self) -> None:
        """Release every :meth:`wait`, as the app goes down."""
        with self._sent:
            self._closed = True
            self._sent.notify_all()

    def undo(self) -> bool:
        """Step the marks back one change, no further than the last send. ``False`` when there is none to undo."""
        return self._step(self._history, self._future)

    def redo(self) -> bool:
        """Reapply the change the last undo stepped over. ``False`` when there is none."""
        return self._step(self._future, self._history)

    @property
    def undoable(self) -> bool:
        """Whether there is a change since the last send to undo."""
        with self._lock:
            return bool(self._history)

    @property
    def redoable(self) -> bool:
        """Whether an undo can be reapplied."""
        with self._lock:
            return bool(self._future)

    def _step(self, source: list[list[Any]], sink: list[list[Any]]) -> bool:
        with self._lock:
            if not self._active or not source:
                return False
            sink.append(self._marks)
            self._marks = source.pop()
            self._seq += 1
            self._changed_seq = self._seq
            return True

    # --- marking ----------------------------------------------------------

    def add(self, node: Any, *, root: Any = None, window: Any = None) -> bool:
        """Mark ``node`` with the next number. Returns ``True`` if it was added; ``False`` when it was marked already.

        Matched on object identity. ``root`` is the root of ``window``'s tree;
        a reload matches the member against that window's rebuilt root only.
        Without ``root`` the member has no structural path, and its widget is
        gone after the next reload.
        """
        if node is None:
            return False
        with self._lock:
            if self.number_of(node) is not None:
                return False
            added = self._make_member(node, root, window)
            if added is None:
                return False
            self._checkpoint()
            self._marks.append(added)
            self._bump()
            return True

    def remove(self, number: int) -> bool:
        """Drop the mark numbered ``number``. Returns ``True`` if there was one."""
        with self._lock:
            mark = self._find(number)
            if mark is None:
                return False
            self._checkpoint()
            self._marks.remove(mark)
            self._bump()
            return True

    def number_of(self, node: Any) -> Optional[int]:
        """The number of the mark on ``node``, or ``None`` when it carries none."""
        with self._lock:
            for mark in self._marks:
                if isinstance(mark, _Member) and mark.widget() is node:
                    return int(mark.number)
            return None

    def add_region(self, rect: Rect, *, window: Any = None) -> bool:
        """Mark an area of ``window`` with the next number. ``False``, and nothing marked, for a zero-area rect.

        Without ``window`` the region shows in every window.
        """
        x, y, width, height = (float(value) for value in rect)
        if width <= 0 or height <= 0:
            return False
        owner = _weak_ref(window) if window is not None else None
        with self._lock:
            self._checkpoint()
            self._marks.append(_Region(number=self._take_number(), rect=(x, y, width, height), window=owner))
            self._bump()
            return True

    def clear(self) -> None:
        """Drop every mark."""
        with self._lock:
            if not self._marks:
                return
            self._checkpoint()
            self._marks = []
            self._bump()

    def write(self, number: int, text: str) -> bool:
        """Write ``text`` as the human's newest line on the mark numbered ``number``.

        A human line ending the thread is replaced, and blank text removes it;
        after an agent's answer the text is a new line, and blank text changes
        nothing. Returns ``False`` when no mark has that number.
        """
        line = text.strip()
        with self._lock:
            mark = self._find(number)
            if mark is None:
                return False
            thread = mark.thread[:-1] if self.editable_line(number) is not None else mark.thread
            if line:
                thread = thread + (Line("human", line),)
            if thread != mark.thread:
                self._checkpoint()
                self._marks[self._marks.index(mark)] = replace(mark, thread=thread, awaiting=False)
                self._bump()
            return True

    def editable_line(self, number: int) -> Optional[str]:
        """The human's line ending the thread on mark ``number``, which the field opens with, or ``None``."""
        with self._lock:
            thread = self.thread(number)
            if thread and thread[-1].by == "human":
                return thread[-1].text
            return None

    def thread(self, number: int) -> Thread:
        """The lines on the mark numbered ``number``, oldest first; empty for a bare mark or no such mark."""
        with self._lock:
            mark = self._find(number)
            return () if mark is None else mark.thread

    def awaiting(self, number: int) -> bool:
        """Whether mark ``number`` was sent and has no answer yet; ``False`` too when no mark has that number."""
        with self._lock:
            mark = self._find(number)
            return mark is not None and bool(mark.awaiting)

    def outcome(self, number: int) -> Optional[str]:
        """The outcome of the agent's answer that ends the thread on mark ``number``.

        ``"done"``, ``"refused"`` or ``"question"``; ``None`` while the human's
        turn stands, or when no mark has that number.
        """
        with self._lock:
            mark = self._find(number)
            return None if mark is None else _outcome(mark)

    def has(self, number: int) -> bool:
        """Whether a mark is numbered ``number``, on screen or not."""
        with self._lock:
            return self._find(number) is not None

    def was(self, number: int) -> Optional[dict[str, Any]]:
        """The identity and type path of the widget mark ``number`` was on, once that widget is gone.

        ``None`` for a mark on a live widget, a region, or no such mark.
        """
        with self._lock:
            mark = self._find(number)
            if isinstance(mark, _Member) and mark.widget() is None:
                return dict(mark.was)
            return None

    # --- answering --------------------------------------------------------

    def answer(self, number: int, outcome: str, text: str) -> bool:
        """Append the agent's answer to the thread on mark ``number``. ``False`` when there is no such mark.

        ``seq`` does not bump, since the agent wrote it, and the answer is not
        the human's to undo: the undo history carries it too.
        """
        if outcome not in OUTCOMES:
            raise ValueError(f"outcome must be one of {', '.join(OUTCOMES)}, not {outcome!r}")
        line = Line("agent", text.strip(), outcome)
        with self._lock:
            if self._find(number) is None:
                return False
            self._marks = _answered(self._marks, number, line)
            self._history = [_answered(marks, number, line) for marks in self._history]
            self._future = [_answered(marks, number, line) for marks in self._future]
            return True

    def _find(self, number: int) -> Optional[Any]:
        """The mark numbered ``number``, its widget gone or not, or ``None``.

        A member whose widget died before it was ever on screen has no place to show, and is not found.
        """
        for mark in self._marks:
            if mark.number == number and _shown(mark):
                return mark
        return None

    def _take_number(self) -> int:
        number = self._next
        self._next += 1
        return number

    def _checkpoint(self) -> None:
        """Snapshot the marks ahead of a change, for undo."""
        self._history.append(list(self._marks))
        self._future = []

    def _bump(self) -> None:
        self._seq += 1
        self._changed_seq = self._seq

    def _make_member(self, node: Any, root: Any, window: Any) -> Optional[_Member]:
        ref = _weak_ref(node)
        if ref is None:
            logger.debug("comments: %s cannot be weakly referenced", type(node).__name__)
            return None
        path: Optional[Path] = None
        tail: Optional[Path] = None
        if root is not None:
            try:
                by_path = widgets_by_path(root)
                path = next((candidate for candidate, widget in by_path.items() if widget is node), None)
                tail = _unique_tail(path, by_path)
            except Exception:
                logger.debug("comments: capturing a structural path failed", exc_info=True)
        owner = _weak_ref(window) if window is not None else None
        member = _Member(number=self._take_number(), ref=ref, path=path, tail=tail, window=owner, was=_was(node))
        member.note(node)
        return member

    # --- reading ----------------------------------------------------------

    def marks(self, window: Any = None) -> list[tuple[int, str, Any]]:
        """Return ``(number, kind, mark)`` for every mark on screen, in order, and note each widget's visible rect.

        ``kind`` is ``"node"`` (``mark`` is the widget) or ``"region"`` (its rect);
        ``number`` is the number on the badge. A member whose widget is gone is
        a ``"region"`` at the widget's last visible rect, and is left out when
        the widget was never on screen. Call on the UI thread.

        Args:
            window: When given, the marks made in another window are left
                out. A mark that named no window is always in.
        """
        return [
            (mark.number, "node", widget) if widget is not None else (mark.number, "region", mark.rect)
            for mark, widget, _closed in self._read_marks(window)
        ]

    def _read_marks(
        self, window: Any = None, *, open_windows: Optional[tuple[Any, ...]] = None, note: bool = True
    ) -> list[tuple[Any, Any, bool]]:
        """Pair each mark with its live widget, if any, and whether its window closed."""
        with self._lock:
            out: list[tuple[Any, Any, bool]] = []
            for mark in self._marks:
                owner = _owner(mark)
                if window is not None and mark.window is not None and owner is not window:
                    continue
                closed = mark.window is not None and (
                    owner is None or (open_windows is not None and owner not in open_windows)
                )
                # A closed window can still hold its unmounted tree alive.
                widget = mark.widget() if isinstance(mark, _Member) and not closed else None
                if widget is None and mark.rect is None:
                    continue
                if note and widget is not None:
                    mark.note(widget)
                out.append((mark, widget, closed))
            return out

    def window_of(self, number: int) -> Optional[Any]:
        """The window mark ``number`` was made in; ``None`` when it named none, or for no such mark."""
        with self._lock:
            mark = self._find(number)
            return None if mark is None else _owner(mark)

    def members(self) -> list[Any]:
        """Return the marked widgets still alive, in order."""
        return [mark for _number, kind, mark in self.marks() if kind == "node"]

    def regions(self) -> list[Rect]:
        """Return the marked areas, in order, a gone member's last rect included."""
        return [mark for _number, kind, mark in self.marks() if kind == "region"]

    def summary(self, *, open_windows: Optional[tuple[Any, ...]] = None) -> dict[str, Any]:
        """Return the roll-up ``status`` carries.

        ``seq``, ``sent``, the ``seq`` the human last sent, and separate counts
        of nodes, regions and marks with text. A member whose widget is gone
        counts as a region, as does one whose window is missing from ``open_windows``.
        """
        with self._lock:
            shown = self._read_marks(open_windows=open_windows, note=False)
            nodes = sum(1 for _, widget, _ in shown if widget is not None)
            return {
                "seq": self._seq,
                "sent": self._sent_seq,
                "nodes": nodes,
                "regions": len(shown) - nodes,
                "instructions": sum(1 for mark, _, _ in shown if any(line.by == "human" for line in mark.thread)),
            }

    # --- hot reload -------------------------------------------------------

    def note_widgets(self) -> None:
        """Record each live member's visible rect and identity, for the mark to stay at if a rebuild drops the widget.

        Call on the UI thread, before the rebuild.
        """
        with self._lock:
            for mark in self._marks:
                widget = mark.widget() if isinstance(mark, _Member) else None
                if widget is not None:
                    mark.note(widget)
                    mark.was = _was(widget)

    def restore(self, roots: Mapping[Any, Any]) -> int:
        """Re-resolve every marked widget in the rebuilt tree of its own window; return how many were found.

        ``roots`` maps each window to its rebuilt root; the key ``None`` stands
        for a tree no window owns. A member is found at its structural path,
        else at the one path ending as its own did from a keyed segment on,
        when no other widget's path ended so at marking. A keyless member
        matches only a widget of its type and label, and follows its parent's
        one such child when a sibling moved it. A member not found keeps its
        number and thread without a widget.
        Members of a window missing from ``roots``, or whose tree cannot be
        walked, are untouched, and so are regions.
        """
        with self._lock:
            if not any(isinstance(mark, _Member) for mark in self._marks):
                return 0
            by_window: dict[Any, dict[Path, Any]] = {}
            for window, root in roots.items():
                try:
                    by_window[window] = widgets_by_path(root)
                except Exception:
                    logger.debug("comments: walking the rebuilt tree failed", exc_info=True)

            kept, restored = _remap(self._marks, by_window)
            self._marks = kept
            # The snapshots hold the old objects too; unmapped, an undo after a
            # reload would bring back members that are gone.
            self._history = [_remap(marks, by_window)[0] for marks in self._history]
            self._future = [_remap(marks, by_window)[0] for marks in self._future]
            self._seq += 1
            return restored


def _remap(marks: list[Any], by_window: dict[Any, dict[Path, Any]]) -> tuple[list[Any], int]:
    """Re-resolve the members in ``marks``; return the marks and how many members were found."""
    kept: list[Any] = []
    restored = 0
    for mark in marks:
        by_path = _tree_of(mark, by_window) if isinstance(mark, _Member) else None
        if by_path is None:
            kept.append(mark)
            continue
        found = _resolve(mark, by_path)
        ref = _weak_ref(found[1]) if found is not None else None
        if found is None or ref is None:
            kept.append(replace(mark, ref=_gone))
            continue
        kept.append(replace(mark, ref=ref, path=found[0], tail=_unique_tail(found[0], by_path)))
        restored += 1
    return (kept, restored)


def _resolve(member: _Member, by_path: dict[Path, Any]) -> Optional[tuple[Path, Any]]:
    """The path and widget ``member`` is in a rebuilt tree, or ``None``.

    The structural path first. A keyless member not there tries its parent's
    one child of its type and label. Last, the one widget whose path ends in
    the member's ``tail``.
    """
    if member.path is None:
        return None
    widget = by_path.get(member.path)
    if widget is not None and _same_widget(member, widget):
        return (member.path, widget)
    if member.path and not member.path[-1].startswith("@"):
        parent = member.path[:-1]
        siblings = [
            (path, node)
            for path, node in by_path.items()
            if path and path[:-1] == parent and _same_widget(member, node)
        ]
        if len(siblings) == 1:
            return siblings[0]
    if member.tail is None:
        return None
    found = _ending_in(member.tail, by_path)
    if len(found) != 1 or not _same_widget(member, found[0][1]):
        return None
    return found[0]


def _same_widget(member: _Member, widget: Any) -> bool:
    """Whether ``widget`` can be the widget ``member`` was on.

    A keyed one is, by its key. A keyless one must keep its type and label:
    its path names a position, and a removed sibling moves the next one into it.
    """
    if member.path and member.path[-1].startswith("@"):
        return True
    own = own_identity(widget)
    return (own.get("type"), own.get("label")) == (member.was.get("type"), member.was.get("label"))


def _unique_tail(path: Optional[Path], by_path: dict[Path, Any]) -> Optional[Path]:
    """The shortest end of ``path`` from a keyed segment on that only ``path`` ends in, or ``None``.

    A key is unique among siblings only; a tail two widgets share would match
    the wrong one once the marked widget is gone.
    """
    if path is None:
        return None
    for start in reversed(range(len(path))):
        if path[start].startswith("@") and len(_ending_in(path[start:], by_path)) == 1:
            return path[start:]
    return None


def _ending_in(tail: Path, by_path: dict[Path, Any]) -> list[tuple[Path, Any]]:
    return [(path, widget) for path, widget in by_path.items() if path[-len(tail) :] == tail]


def _shown(mark: Any) -> bool:
    """Whether ``mark`` has a place on screen: a live widget, or a rect."""
    return not isinstance(mark, _Member) or mark.widget() is not None or mark.rect is not None


def _owner(mark: Any) -> Optional[Any]:
    """The window ``mark`` was made in, or ``None`` when it named none."""
    return None if mark.window is None else mark.window()


def _tree_of(member: _Member, by_window: dict[Any, dict[Path, Any]]) -> Optional[dict[Path, Any]]:
    """The rebuilt tree of the window ``member`` was marked in, or ``None`` when it was not walked."""
    if member.window is None:
        return by_window.get(None)
    window = member.window()
    return None if window is None else by_window.get(window)


def _answered(marks: list[Any], number: int, line: Line) -> list[Any]:
    """``marks`` with ``line`` appended to the thread of mark ``number``, which awaits no more."""
    return [
        replace(entry, thread=entry.thread + (line,), awaiting=False) if entry.number == number else entry
        for entry in marks
    ]


def _type_path(node: Any) -> list[str]:
    """Return the root -> node chain of type names, for locating the node in ``describe_tree``."""
    chain = [type(ancestor).__name__ for ancestor in ancestors(node)]
    chain.reverse()
    chain.append(type(node).__name__)
    return chain


def _rect_payload(node: Any) -> Optional[list[float]]:
    # Visible, not layout: a clipped node must not report an area it is not painted in.
    rect = visible_rect(node)
    return None if rect is None else [round(value, 2) for value in rect]


def _brief(node: Any, *, relation: Optional[str] = None) -> dict[str, Any]:
    """Identity and rect of a node named as context.

    ``relation`` is ``None`` for a node that is only on the path to a match.
    """
    info = own_identity(node)
    rect = _rect_payload(node)
    if rect is not None:
        info["rect"] = rect
    if relation is not None:
        info["relation"] = relation
    return info


def _node_payload(index: int, widget: Any, thread: Thread, awaiting: bool) -> dict[str, Any]:
    # The thread first: the human's own words, and what was answered already.
    info: dict[str, Any] = {"index": index, "awaiting": awaiting, "thread": [line.payload() for line in thread]}
    own = own_identity(widget)
    info.update(own)
    # The ``window=`` selector for follow-up calls; absent for a tree no Window owns.
    from nuiitivet.widgeting.context_lookup import find_window

    owner = find_window(widget)
    if owner is not None:
        info["window"] = getattr(owner, "id", None)
    info["path"] = _type_path(widget)
    rect = _rect_payload(widget)
    if rect is not None:
        info["rect"] = rect
    # Absent when sites are not recorded, or no user frame built the widget.
    source = source_payload(widget)
    if source is not None:
        info["source"] = source
    info["tree"] = describe_tree(widget)
    info["state"] = describe_state(widget)
    # How to drive the node, when that differs from what it is: a Text inside a keyed Button.
    target = resolve_target(widget)
    if target != own:
        info["target"] = target
    return info


def _contents_payload(entry: tuple[Any, Optional[str], list[Any]]) -> dict[str, Any]:
    """Render one node of the intersection subtree, recursively."""
    node, relation, children = entry
    info = _brief(node, relation=relation)
    if children:
        info["children"] = [_contents_payload(child) for child in children]
    return info


def _region_payload(
    index: int, root: Any, rect: Rect, thread: Thread, awaiting: bool, was: Optional[dict[str, Any]]
) -> dict[str, Any]:
    """Describe an area from the tree as it is now.

    ``was`` names the gone widget a member's mark was on. ``container`` is the
    innermost node enclosing the region, with its immediate children;
    ``contents`` is the pruned subtree the box crosses, each node tagged
    ``contained`` or ``clipped``.
    """
    info: dict[str, Any] = {"index": index, "awaiting": awaiting, "thread": [line.payload() for line in thread]}
    if was is not None:
        info["was"] = was
    info["rect"] = [round(value, 2) for value in rect]
    container = enclosing_container(root, rect)
    if container is None:
        info["contents"] = []
        return info
    described = _brief(container)
    described["path"] = _type_path(container)
    described["children"] = [
        _brief(child) for child in visible_children(container) if child is not None
    ]
    info["container"] = described
    info["contents"] = [
        _contents_payload(entry) for entry in intersecting_subtree(container, rect)
    ]
    return info


def see_comments(
    root: Any, comments: Optional[Comments], *, open_windows: Optional[tuple[Any, ...]] = None
) -> dict[str, Any]:
    """Return the payload the ``see_comments`` tool serves.

    ``nodes`` and ``regions`` are independent lists. Each mark's ``index`` is
    the number on its badge, kept for the mark's life and never given to
    another. Each carries its ``thread``, the human's lines and the agent's
    answers in order, empty for a bare mark, and ``awaiting``, whether it was
    sent and has no answer yet. Each node carries ``describe_tree`` /
    ``describe_state`` scoped to it. Each region is derived from the current
    tree of the window it was made in, else of ``root``. When ``open_windows``
    is given, a closed window's regions retain their threads without a tree.
    A mark whose widget is gone is a region at the widget's last rect, with
    ``was`` naming the widget. ``sent`` is what a wait for the next send starts
    from. Call on the UI thread.
    """
    if comments is None:
        return {"seq": 0, "sent": 0, "nodes": [], "regions": []}

    summary = comments.summary(open_windows=open_windows)
    nodes: list[dict[str, Any]] = []
    regions: list[dict[str, Any]] = []
    for mark, widget, closed in comments._read_marks(open_windows=open_windows):
        if widget is not None:
            nodes.append(_node_payload(mark.number, widget, mark.thread, mark.awaiting))
            continue
        # A region's rect is in the coordinates of the window it was made in.
        owner = _owner(mark)
        tree = None if closed else getattr(owner, "root", None) or root
        was = dict(mark.was) if isinstance(mark, _Member) else None
        region = _region_payload(mark.number, tree, mark.rect, mark.thread, mark.awaiting, was)
        owner_id = getattr(owner, "id", None)
        if owner_id is not None:
            region["window"] = owner_id
        regions.append(region)

    return {
        "seq": summary["seq"],
        "sent": summary["sent"],
        "nodes": nodes,
        "regions": regions,
    }


__all__ = ["OUTCOMES", "Comments", "Line", "see_comments"]
