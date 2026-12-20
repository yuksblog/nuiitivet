"""Where a widget was constructed: the user frames that were executing when it was built.

Recorded by a wrap on ``Widget.__init__`` that the dev runner installs; with no
dev session nothing is recorded. A site is the innermost user frames, under
the project root, outside the package and outside any install directory, each
with the span of the call that was executing. Sites are captured at
construction, so a reload rebuilds them with the tree.
"""

from __future__ import annotations

import logging
import os
import sys
import weakref
from pathlib import Path
from typing import Any, Callable, NamedTuple, Optional, Tuple

import nuiitivet
from nuiitivet.widgeting.widget import Widget

logger = logging.getLogger(__name__)

# Frames climbed before giving up, so a pathological stack cannot turn a
# per-construction path into an unbounded walk. A Material widget built during
# layout sits over forty frames below the ``build()`` that asked for it.
_MAX_DEPTH = 150

# User frames kept: a widget built in a helper, called from another helper,
# called from ``build()``. More would cost payload on every mark.
_MAX_FRAMES = 3

_PACKAGE_ROOT = os.path.dirname(os.path.abspath(nuiitivet.__file__)) + os.sep


class Frame(NamedTuple):
    """One user frame of a construction site.

    ``column`` through ``end_column`` are the span of the call expression that
    was executing -- the ``Call`` node an editor of the file would find -- as
    ``ast`` reports them: 1-based lines, 0-based UTF-8 byte columns. They are
    ``None`` when the interpreter carries no position table (``-X
    no_debug_ranges``), in which case only the line is known.

    ``direct`` is whether that call constructed the widget itself: nothing but
    the widget's own constructors ran between it and ``Widget.__init__``. A
    label a button builds for itself -- in its constructor, or later during
    layout -- has no user call of its own, and no frame of its site is
    ``direct``.

    ``scope`` is the line the frame's function starts on. With ``file`` and
    ``function`` it names the function, where two ``build`` methods or two
    lambdas share a file.

    ``chained`` is whether the frame called the one before it in the site
    directly. It is ``False`` for a frame the framework ran the inner one from:
    the function an event loop runs inside, the caller of a builder.
    """

    file: str
    line: int
    column: Optional[int]
    end_line: Optional[int]
    end_column: Optional[int]
    function: str
    direct: bool = True
    scope: int = 0
    chained: bool = True


#: A widget's construction site: user frames, innermost first.
Site = Tuple[Frame, ...]

# Position tables, one per code object, so a construction pays for decoding
# the table once per function rather than once per widget. Weak: a hot reload
# replaces every user code object, and the old ones must not be kept alive.
_positions: "weakref.WeakKeyDictionary[Any, tuple[tuple[Any, ...], ...]]" = weakref.WeakKeyDictionary()


def _span(frame: Any) -> tuple[int, Optional[int], Optional[int], Optional[int]]:
    """The ``(line, column, end_line, end_column)`` of ``frame``'s current call."""
    code = frame.f_code
    table = _positions.get(code)
    if table is None:
        table = tuple(code.co_positions())
        _positions[code] = table
    index = frame.f_lasti // 2
    if 0 <= index < len(table):
        line, end_line, column, end_column = table[index]
        if line is not None:
            return (int(line), column, end_line, end_column)
    return (int(frame.f_lineno), None, None, None)


# Whether a file is the user's, per filename. A dependency's frame is outside
# the package too, and after a hot reload it is the outer frame of every site:
# the tree is rebuilt from pyglet's clock callback, with no user ``main()`` on
# the stack. A debugger's launcher is outside every install directory, so only
# the project root tells it apart. Cached because the path test resolves the
# path on disk, and this runs on every construction.
_user_files: dict[str, bool] = {}

# The project root :func:`install` was given; ``None`` while not installed.
_root: Optional[Path] = None


def _is_user_file(filename: str) -> bool:
    """Whether a frame from ``filename`` is one the human can edit."""
    known = _user_files.get(filename)
    if known is None:
        from .source_edit import is_project_file

        # ``<string>``, ``<frozen ...>``: no file at all.
        known = (
            _root is not None
            and not filename.startswith("<")
            and not filename.startswith(_PACKAGE_ROOT)
            and is_project_file(filename, _root)
        )
        _user_files[filename] = known
    return known


# Interned: one helper builds many widgets, which would otherwise each carry a copy of one site.
_interned: dict[Site, Site] = {}

_original: Optional[Callable[..., None]] = None


def _capture(widget: Any) -> Site:
    """Walk out of the framework and keep the first few user frames.

    Frames are collected wherever they occur rather than as one contiguous run:
    a widget built inside a user helper, invoked through a framework callback,
    from another user frame is an ordinary shape (a root factory, a ``ForEach``
    builder), and the far frame is often the more useful of the two. A
    dependency's frame on the way is skipped like the framework's, so a site
    is shorter, never padded, when the user's outer frames are off the stack.
    """
    try:
        # Skip this function and the __init__ wrapper that called it.
        frame: Any = sys._getframe(2)
    except ValueError:  # pragma: no cover - no caller frame
        return ()
    frames: list[Frame] = []
    # Still inside the widget's own constructor chain, so the next user frame
    # is the call that built it. Another widget's ``__init__`` on the way out
    # -- a button building its label -- ends that: the user call built the
    # button, not the label. A classmethod of the widget's own class
    # (``Column.builder(...)``) is part of the chain: the call naming the
    # factory is the one that built it.
    constructing = True
    # No frame outside the user's files since the last one kept.
    chained = True
    for _ in range(_MAX_DEPTH):
        if frame is None:
            break
        code = frame.f_code
        if _is_user_file(code.co_filename):
            span = _span(frame)
            frames.append(Frame(code.co_filename, *span, code.co_name, constructing, code.co_firstlineno, chained))
            if len(frames) >= _MAX_FRAMES:
                break
            chained = True
        elif frames:
            chained = False
        own = (code.co_name == "__init__" and frame.f_locals.get("self") is widget) or _own_classmethod(frame, widget)
        constructing = constructing and own
        frame = frame.f_back
    site: Site = tuple(frames)
    return _interned.setdefault(site, site)


def _own_classmethod(frame: Any, widget: Any) -> bool:
    """Whether ``frame`` runs a classmethod of ``widget``'s own class, such as ``Column.builder``."""
    code = frame.f_code
    if not code.co_varnames or code.co_varnames[0] != "cls" or frame.f_locals.get("cls") is not type(widget):
        return False
    method = getattr(type(widget), code.co_name, None)
    return getattr(method, "__code__", None) is code


def site_of(node: Any) -> Site:
    """Return ``node``'s construction site, or ``()`` when it has none.

    Empty for every widget when capture was never installed, and for anything
    built with no user frame within :data:`_MAX_DEPTH`.
    """
    site = getattr(node, "_source_site", None)
    return site if isinstance(site, tuple) else ()


def install(root: Path) -> None:
    """Start recording construction sites. Idempotent; a second call only changes the root.

    Must run **before the user's entry point builds anything** -- the site is
    only knowable while the constructing frame is still on the stack, so a widget
    built before this lands carries no site and never will.

    Args:
        root: The project root. A site keeps only frames from files under it.
    """
    global _original, _root
    _root = root.resolve()
    _user_files.clear()
    if _original is not None:
        return
    original = Widget.__init__
    _original = original

    def __init__(self: Any, *args: Any, **kwargs: Any) -> None:
        # Recorded before delegating so that a subclass __init__ raising partway
        # through still leaves a site on whatever the debugger is holding.
        self._source_site = _capture(self)
        original(self, *args, **kwargs)

    Widget.__init__ = __init__  # type: ignore[method-assign]
    logger.debug("dev: widget construction sites are being recorded")


def uninstall() -> None:
    """Stop recording and restore the original ``__init__``. Idempotent."""
    global _original, _root
    if _original is None:
        return
    Widget.__init__ = _original  # type: ignore[method-assign]
    _original = None
    _root = None
    _user_files.clear()


def is_installed() -> bool:
    """Whether capture is currently recording."""
    return _original is not None


def payload(node: Any) -> Optional[list[dict[str, Any]]]:
    """``node``'s construction site as JSON, innermost first, or ``None``.

    The innermost frame is flagged ``target``: where the widget is constructed,
    the one place an editor can open. Paths are relative to the working
    directory when they sit under it.
    """
    site = site_of(node)
    if not site:
        return None
    out: list[dict[str, Any]] = []
    for index, frame in enumerate(site):
        entry: dict[str, Any] = {
            "file": _relative(frame.file),
            "line": frame.line,
            "function": frame.function,
        }
        if index == 0:
            entry["target"] = True
        out.append(entry)
    return out


def construction_frame(node: Any) -> Optional[Frame]:
    """The call an edit of ``node``'s arguments targets, or ``None``.

    The innermost user frame that constructed the widget directly, outside any
    ``__init__``: inside a constructor the executing call is a
    ``super().__init__(...)``, and the call that names the widget's type -- the
    one a human recognises as building it -- is the frame that called it.
    ``None`` for a widget no user call built -- one its parent made for itself.
    """
    outward = _from_the_call(site_of(node))
    return outward[0] if outward else None


def _from_the_call(site: Site) -> Site:
    """``site`` from the call that built the widget outward; empty when no user call built it."""
    for index, frame in enumerate(site):
        if not frame.direct:
            return ()
        if frame.function != "__init__":
            return site[index:]
    return ()


def site_owner(node: Any) -> Any:
    """The widget an edit reaches when the pointer is on ``node``.

    ``node`` itself when a user call built it. Otherwise -- a label or icon a
    widget builds for itself, a container a ``build()`` made -- the nearest
    ancestor a user call did build, since an edit to that call is the only
    edit that can reach the pointed-at widget. ``node`` when nothing above it
    has a call either.
    """
    from nuiitivet._interaction.perception import ancestors

    if construction_frame(node) is not None:
        return node
    for ancestor in ancestors(node):
        if construction_frame(ancestor) is not None:
            return ancestor
    return node


def same_call(a: Frame, b: Frame) -> bool:
    """Whether two frames name the same call: same file, line and start column.

    The end is left out on purpose: an edit to the call's own arguments moves
    its end, and the widgets rebuilt from it afterwards must still match.
    """
    return (a.file, a.line, a.column) == (b.file, b.line, b.column)


def widgets_built_at(root: Any, frame: Frame, type_name: Optional[str] = None) -> list[Any]:
    """Every widget in ``root``'s tree whose :func:`construction_frame` is ``frame``.

    One helper builds many widgets, and an edit to its source changes them all;
    this is how an edit finds everything it is about to change. ``type_name``
    narrows the match to widgets of that class, since two chained calls share
    a start. By name, since a reload replaces every class object.
    """
    from nuiitivet._interaction.tree import iter_child_widgets

    found: list[Any] = []
    seen: set[int] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        own = construction_frame(node)
        if own is not None and same_call(own, frame) and (type_name is None or type(node).__name__ == type_name):
            found.append(node)
        stack.extend(reversed(list(iter_child_widgets(node))))
    return found


class Target(NamedTuple):
    """One place a jump from a widget can open.

    ``file`` is absolute, unlike :func:`payload`'s: an editor is launched from
    the dev process and must not depend on where that process was started.
    ``widget`` is the widget the call at ``line`` built: the picked widget, or
    the ancestor the target comes from.
    """

    file: str
    line: int
    function: str
    widget: Any


def jump_targets(node: Any) -> list[Target]:
    """The places a jump from ``node`` can open, innermost first.

    The frames of ``node``'s own site come first. Then come the ancestors a
    user call built, nearest first, each from that call outward. A site counts
    as far as its frames called one another directly: the function an event
    loop runs inside is on the stack of every widget built later, and built
    none of them. That function is no place for a widget its owner built at
    mount either, where it is the only user frame on the stack. A function
    appears once, at the line met first. Empty when neither ``node`` nor an
    ancestor has such a frame. The source jump's open list and the caption
    beside a widget both show these places, in this order.
    """
    from nuiitivet._interaction.perception import ancestors

    chain = (node, *ancestors(node))
    # The functions the framework ran a build from, as some site on the way up recorded them.
    ran_the_framework = {
        (frame.file, frame.function, frame.scope) for widget in chain for frame in site_of(widget) if not frame.chained
    }
    targets: list[Target] = []
    seen: set[tuple[str, str, int]] = set()
    for widget in chain:
        for frame in site_of(widget) if widget is node else _from_the_call(site_of(widget)):
            if not (frame.direct or frame.chained):
                break
            function = (frame.file, frame.function, frame.scope)
            if widget is node and not frame.direct and function in ran_the_framework:
                break
            if function in seen:
                continue
            seen.add(function)
            targets.append(Target(frame.file, frame.line, frame.function, widget))
    return targets


def _relative(filename: str) -> str:
    try:
        relative = os.path.relpath(filename, os.getcwd())
    except (OSError, ValueError):  # pragma: no cover - different drive on Windows
        return filename
    return filename if relative.startswith(os.pardir) else relative
