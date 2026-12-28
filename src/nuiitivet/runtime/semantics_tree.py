"""The semantics tree a window assembles from what its widgets say."""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Mapping, Optional

from nuiitivet.common.logging_once import exception_once
from nuiitivet.widgeting.shown import is_shown, takes_input
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.interaction import (
    FocusNode,
    FocusScope,
    FocusSource,
    FocusTraversalBlocker,
    InteractionHostMixin,
)
from nuiitivet.widgets.semantics import (
    CONTAINER_ROLES,
    Semantics,
    SemanticsAction,
    SemanticsNode,
    SemanticsRole,
    semantics_target,
)

if TYPE_CHECKING:
    from .window import Window

logger = logging.getLogger(__name__)

#: The id of the entry that stands for the window itself.
ROOT_ID = 0

Rect = tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class SemanticsEntry:
    """One entry of a :class:`SemanticsTree`.

    Attributes:
        id: The entry's identity, the same for as long as its node lives:
            :data:`ROOT_ID` for the window's own entry, else its node's
            ``id`` or a ``part_id`` of that node.
        semantics: What the entry says.
        rect: Where it is painted, ``(x, y, width, height)`` in the window's
            logical pixels.
        children: The ids of the entries beneath it, in reading order.
        actions: What assistive technology can ask of it. While it is
            disabled, at most the focus, where a ``focusable()`` around it
            takes one.
    """

    id: int
    semantics: Semantics
    rect: Rect
    children: tuple[int, ...] = ()
    actions: frozenset[SemanticsAction] = frozenset()


@dataclass(frozen=True, slots=True)
class SemanticsTree:
    """What a window says to assistive technology at one moment.

    Attributes:
        entries: Every entry by id. The window's own is :data:`ROOT_ID`.
        focus: The id of the entry that holds the keyboard focus: the
            focused widget's, else its nearest ancestor's with an entry, else
            the window's own. A focused widget with parts gives the part at
            its focus scope's current stop.
    """

    entries: Mapping[int, SemanticsEntry]
    focus: int = ROOT_ID


# Where an entry came from: its node, and the index of the part it stands for
# (``-1`` for the widget itself).
_Source = tuple[SemanticsNode, int]


class _Builder:
    """One walk of the window, collecting the entries and where they came from."""

    def __init__(self, window: "Window") -> None:
        self._window = window
        self.entries: dict[int, SemanticsEntry] = {}
        self.sources: dict[int, _Source] = {}
        self._open: set[int] = set()
        # The modifier's wrapper that takes the focus for a widget, by the widget's node.
        self._focus_wrappers: dict[int, Widget] = {}
        # The nodes read at a blocking wrapper that such a focus wrapper is around.
        self._read_at_blocker: set[int] = set()

    def build(self) -> SemanticsTree:
        window = self._window
        top: list[int] = []
        roots = window._focus_traversal_roots()
        for root in roots:
            self._walk(root, top, None, in_control=False)
        self.entries[ROOT_ID] = SemanticsEntry(
            id=ROOT_ID,
            semantics=Semantics(role=SemanticsRole.GROUP, label=window.title),
            rect=_rect_of(roots[0] if roots else None),
            children=tuple(top),
        )
        self._drop_unknown_active_descendants()
        return SemanticsTree(entries=self.entries, focus=self._focused_entry())

    def _drop_unknown_active_descendants(self) -> None:
        """Clear each ``active_descendant`` that names no entry of this tree, such as a closed list's option."""
        for entry_id, entry in list(self.entries.items()):
            active = entry.semantics.active_descendant
            if active is not None and active not in self.entries:
                self.entries[entry_id] = replace(entry, semantics=replace(entry.semantics, active_descendant=None))

    def _walk(self, widget: Widget, siblings: list[int], folded: Optional[list[str]], *, in_control: bool) -> None:
        """Add ``widget``'s subtree beneath ``siblings``.

        ``folded`` collects the text an enclosing control or labelled layout
        is read in place of; ``None`` when neither encloses the widget.
        ``in_control`` says it is a control.
        """
        node = widget.semantics_node
        if node is None:
            inner = semantics_target(widget).semantics_node
            if inner is not None and _takes_focus(widget) and takes_input(widget):
                self._focus_wrappers[inner.id] = widget
            elif inner is not None and inner.id in self._focus_wrappers and _blocks(widget):
                # Tab stops outside the blocker: the widget is read, and nothing beneath it.
                if inner.owner is not None and is_shown(inner.owner):
                    self._read_at_blocker.add(inner.id)
                    node = inner
        # A widget that answers with a descendant's node meets it again below.
        said = _describe(node) if node is None or node.id not in self._open else None
        if node is None or said is None or (_forwards(widget, node) and node.id not in self._read_at_blocker):
            if _blocks(widget):
                return
            for child in self._window._focus_traversal_descendants(widget):
                self._walk(child, siblings, folded, in_control=in_control)
            return

        if said.role is SemanticsRole.TEXT and folded is not None:
            # In a layout, a text that takes the focus stays an entry, for the focus to be on.
            if in_control or self.focus_host(node, -1) is None:
                if said.label:
                    folded.append(said.label)
                return

        folds = said.label is not None or said.role not in CONTAINER_ROLES
        children: list[int] = []
        text: Optional[list[str]] = [] if folds else None
        if _blocks(widget):
            # Nothing beneath a blocked host is reachable; only its label is read.
            if text is not None:
                self._collect_text(widget, text)
        else:
            self._open.add(node.id)
            for child in self._window._focus_traversal_descendants(widget):
                self._walk(child, children, text, in_control=in_control or said.role not in CONTAINER_ROLES)
            self._open.discard(node.id)
        if said.label is None and text:
            said = replace(said, label=" ".join(text))

        rect = _rect_of(widget)
        for index, part in enumerate(_parts(node) if node.id not in self._read_at_blocker else ()):
            part_id = node.part_id(index)
            self._add(part_id, part, rect, (), node, index)
            children.append(part_id)
        self._add(node.id, said, rect, tuple(children), node, -1)
        siblings.append(node.id)

    def _collect_text(self, widget: Widget, text: list[str]) -> None:
        """Append the text beneath ``widget`` to ``text``, adding no entry."""
        for child in self._window._focus_traversal_descendants(widget):
            # A hidden widget's wrapper may show more than the widget, as ``stick()`` does its badge.
            if child._wrapped_widget is None and not is_shown(child):
                continue
            said = _describe(child.semantics_node)
            if said is not None and said.role is SemanticsRole.TEXT:
                if said.label:
                    text.append(said.label)
            else:
                self._collect_text(child, text)

    def _add(
        self, entry_id: int, said: Semantics, rect: Rect, children: tuple[int, ...], node: SemanticsNode, part: int
    ) -> None:
        self.entries[entry_id] = SemanticsEntry(
            id=entry_id,
            semantics=said,
            rect=rect,
            children=children,
            actions=_actions(node, said, self.focus_host(node, part), blocked=node.id in self._read_at_blocker),
        )
        self.sources[entry_id] = (node, part)

    def focus_host(self, node: SemanticsNode, part: int) -> Optional[Widget]:
        """The widget whose ``FocusNode`` an entry of ``node`` focuses: its owner, else a wrapper around it.

        A wrapper focuses no part of the widget.
        """
        owner = node.owner
        wrapper = self._focus_wrappers.get(node.id) if part < 0 else None
        if not _takes_focus(owner):
            return wrapper
        if wrapper is not None and (node.id in self._read_at_blocker or _is_disabled(owner)):
            return wrapper
        return owner

    def _focused_entry(self) -> int:
        focused = self._window._focused_node
        owner = focused.owner if focused is not None else None
        if owner is not None and owner.semantics_node is None:
            # A wrapper takes the focus for the widget inside.
            inner = semantics_target(owner).semantics_node
            if inner is not None and inner.id in self.entries:
                return inner.id
        widget: Optional[Widget] = owner
        while widget is not None:
            node = widget.semantics_node
            if node is not None and node.id in self.entries:
                if widget is owner:
                    part = _current_stop(widget)
                    if 0 <= part < len(_parts(node)):
                        return node.part_id(part)
                return node.id
            widget = widget._parent  # type: ignore[assignment]
        return ROOT_ID


def _forwards(widget: Widget, node: SemanticsNode) -> bool:
    """Whether ``widget`` answers with the node of the control it holds, and takes no input itself.

    The entry, with its rect, is then the control's.
    """
    return not isinstance(widget, InteractionHostMixin) and widget._semantics_node is not node


def _takes_focus(widget: Optional[Widget]) -> bool:
    return isinstance(widget, InteractionHostMixin) and widget.get_node(FocusNode) is not None


def _is_disabled(widget: Optional[Widget]) -> bool:
    return isinstance(widget, InteractionHostMixin) and widget.state.disabled


def _describe(node: Optional[SemanticsNode]) -> Optional[Semantics]:
    if node is None:
        return None
    try:
        return node.describe()
    except Exception:
        exception_once(logger, "semantics_describe_exc", "A widget's semantics raised")
        return None


def _parts(node: SemanticsNode) -> tuple[Semantics, ...]:
    try:
        return tuple(node.parts())
    except Exception:
        exception_once(logger, "semantics_parts_exc", "A widget's semantics parts raised")
        return ()


def _actions(
    node: SemanticsNode, said: Semantics, focus_host: Optional[Widget], *, blocked: bool
) -> frozenset[SemanticsAction]:
    actions = set()
    if focus_host is not None and not (said.disabled and focus_host is node.owner):
        actions.add(SemanticsAction.FOCUS)
    if said.disabled or blocked:
        return frozenset(actions)
    if node.supports_activate:
        actions.add(SemanticsAction.ACTIVATE)
    if node.supports_adjust and said.role is SemanticsRole.SLIDER:
        actions.update((SemanticsAction.INCREMENT, SemanticsAction.DECREMENT))
    return frozenset(actions)


def _blocks(widget: Widget) -> bool:
    try:
        return isinstance(widget, FocusTraversalBlocker) and widget.blocks_focus_traversal
    except Exception:
        exception_once(logger, "semantics_blocker_exc", "blocks_focus_traversal raised")
        return False


def _rect_of(widget: Optional[Widget]) -> Rect:
    rect = widget.global_visual_rect if widget is not None else None
    if rect is None:
        return (0.0, 0.0, 0.0, 0.0)
    x, y, w, h = rect
    return (float(x), float(y), float(w), float(h))


def _scope_of(widget: Widget) -> Optional[FocusScope]:
    if not isinstance(widget, InteractionHostMixin):
        return None
    scope = widget.get_node(FocusScope)
    return scope if isinstance(scope, FocusScope) else None


def _current_stop(widget: Widget) -> int:
    scope = _scope_of(widget)
    return scope.policy.current_index() if scope is not None else -1


def build_semantics_tree(window: "Window") -> SemanticsTree:
    """Return what ``window`` says to assistive technology now.

    Must be called on the UI thread, after a layout.
    """
    return _Builder(window).build()


def perform_semantics_action(window: "Window", entry_id: int, action: SemanticsAction) -> bool:
    """Do what assistive technology asked of one entry.

    The action counts as keyboard input: a menu it opens makes its first item
    current, and the focus it moves shows the focus ring. Called only through
    :meth:`Window.perform_semantics_action`, which refuses an action while an
    open modal child blocks the window.

    Args:
        window: The window the entry belongs to.
        entry_id: The entry's id in the window's current tree.
        action: What to do.

    Returns:
        Whether the entry exists and takes the action.
    """
    builder = _Builder(window)
    builder.build()
    entry = builder.entries.get(entry_id)
    source = builder.sources.get(entry_id)
    if entry is None or source is None or action not in entry.actions:
        return False
    node, part = source
    window._last_input_source = FocusSource.KEYBOARD

    if action is SemanticsAction.FOCUS:
        _focus(builder.focus_host(node, part), part)
    elif action is SemanticsAction.ACTIVATE:
        node.activate()
    else:
        node.adjust(part, 1 if action is SemanticsAction.INCREMENT else -1)
    return True


def _focus(host: Optional[Widget], part: int) -> None:
    if not isinstance(host, InteractionHostMixin):
        return
    focus = host.get_node(FocusNode)
    if isinstance(focus, FocusNode):
        focus.request_focus(FocusSource.KEYBOARD)
    scope = _scope_of(host)  # type: ignore[arg-type]
    if part >= 0 and scope is not None:
        scope.policy.set_current(part)


__all__ = [
    "ROOT_ID",
    "SemanticsEntry",
    "SemanticsTree",
    "build_semantics_tree",
    "perform_semantics_action",
]
