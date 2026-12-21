"""Find the widget that handles an intent."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

from nuiitivet.common.logging_once import warning_once
from nuiitivet.common.type_name import type_qualname
from nuiitivet.input.shortcut import ShortcutScope
from nuiitivet.widgets.interaction import IntentBinding, IntentNode, InteractionHostMixin

from ..widgeting.widget import Widget
from .shortcut_dispatch import is_foreground, logger

if TYPE_CHECKING:
    from .window import Window


@dataclass(frozen=True)
class IntentTarget:
    """The handler an intent goes to now."""

    node: IntentNode
    binding: IntentBinding

    def run(self, intent: object) -> None:
        """Call the handler with ``intent``."""
        self.node.trigger(self.binding, intent)


class IntentTargets:
    """The handlers of a window's tree as it is now.

    The tree is walked once, for the first intent that needs it, so a menu asks
    one instance about all its entries. Do not keep one: the tree moves on.
    """

    def __init__(self, window: "Window") -> None:
        self._window = window
        self._nodes: Optional[list[IntentNode]] = None

    def find(self, intent: object) -> Optional[IntentTarget]:
        """Return the handler of ``intent``, enabled or not, or ``None``."""
        if self._window._modal_blocked():
            return None
        target = self._around_focus(intent)
        if target is not None:
            return target
        for scope in (ShortcutScope.FOREGROUND, ShortcutScope.MOUNT):
            found = self._in_scope(intent, scope)
            if len(found) > 1:
                self._warn_ambiguous(intent, scope, found)
                return None
            if found:
                return found[0]
        return None

    def _around_focus(self, intent: object) -> Optional[IntentTarget]:
        widget: Optional[Widget] = self._window._intent_origin()
        while widget is not None:
            if isinstance(widget, InteractionHostMixin):
                node = widget.get_node(IntentNode)
                if isinstance(node, IntentNode):
                    binding = node.match(intent, ShortcutScope.FOCUS)
                    if binding is not None and is_foreground(widget):
                        return IntentTarget(node, binding)
            widget = getattr(widget, "_parent", None)
        return None

    def _in_scope(self, intent: object, scope: ShortcutScope) -> list[IntentTarget]:
        if self._nodes is None:
            self._nodes = self._window._collect_nodes(IntentNode)
        found: list[IntentTarget] = []
        for node in self._nodes:
            binding = node.match(intent, scope)
            owner = node.owner
            if binding is None or owner is None:
                continue
            if scope is ShortcutScope.FOREGROUND and not is_foreground(owner):
                continue
            found.append(IntentTarget(node, binding))
        return found

    @staticmethod
    def _warn_ambiguous(intent: object, scope: ShortcutScope, found: list[IntentTarget]) -> None:
        name = type_qualname(type(intent))
        warning_once(
            logger,
            f"app_ambiguous_intent:{scope.value}:{name}",
            "Ambiguous %s intent: %s has %d handlers. Running none — "
            "use ShortcutScope.FOCUS if the target depends on which one is active.",
            scope.value,
            name,
            len(found),
        )
