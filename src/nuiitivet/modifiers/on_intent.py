from __future__ import annotations

from typing import Optional, TypeVar, Union

from ..input.shortcut import ShortcutScope
from ..observable import ReadOnlyStateProtocol
from ..widgeting.callbacks import ValueCallback
from ..widgeting.modifier import ModifierElement
from ..widgeting.widget import Widget
from ..widgets.interaction import IntentBinding, IntentNode, ensure_interaction_region

_T = TypeVar("_T")


class OnIntentModifier(ModifierElement):
    """Handle the intents of one class, live while the widget's scope condition holds."""

    def __init__(self, intent_type: type, binding: IntentBinding) -> None:
        self.intent_type = intent_type
        self.binding = binding

    def apply(self, widget: Widget) -> Widget:
        region = ensure_interaction_region(widget)

        node = region.get_node(IntentNode)
        if not isinstance(node, IntentNode):
            node = IntentNode()
            region.add_node(node)
        node.bind(self.intent_type, self.binding)

        return region


def on_intent(
    intent_type: type[_T],
    handler: ValueCallback[_T],
    *,
    enabled: Union[bool, ReadOnlyStateProtocol[bool]] = True,
    checked: Optional[ReadOnlyStateProtocol[bool]] = None,
    label: Union[str, ReadOnlyStateProtocol[str], None] = None,
    scope: ShortcutScope = ShortcutScope.FOREGROUND,
) -> OnIntentModifier:
    """Run a handler for the menu entries that carry an intent of one class.

    A menu names what the user wants, ``MenuEntry("Save", intent=Save())``, and
    the widget on screen that handles it decides what happens. An entry whose
    intent no widget handles is disabled.

    The handler is looked for from the widget the user focused last, the menu
    bar left out: a ``FOCUS`` handler around that widget, the innermost first,
    then the ``FOREGROUND`` handlers, then the ``MOUNT`` ones. The first scope
    that has a handler decides, even when that handler is disabled. Two
    handlers in ``FOREGROUND``, or two in ``MOUNT``, are ambiguous: neither
    runs, and a warning is logged.

    Args:
        intent_type: The intent's class. A subclass is a class of its own.
        handler: Called with the intent. May be sync or async; exceptions are
            logged and contained.
        enabled: Whether the entry can be chosen. The entry's own ``enabled``
            must hold too.
        checked: Shows a check on the entry while ``True``. The handler changes
            the value; choosing the entry does not.
        label: Shown instead of the entry's own label.
        scope: When the handler is live.
            :attr:`~nuiitivet.input.shortcut.ShortcutScope.FOREGROUND` (default)
            is for a screen.
            :attr:`~nuiitivet.input.shortcut.ShortcutScope.FOCUS` is for one of
            several panes that handle the same intent.
            :attr:`~nuiitivet.input.shortcut.ShortcutScope.MOUNT` is for an
            app-wide command, on the content root.

    Returns:
        A :class:`OnIntentModifier` to attach via ``.modifier(...)``.

    Raises:
        TypeError: If ``intent_type`` is not a class.
    """
    if not isinstance(intent_type, type):
        raise TypeError(f"on_intent takes the intent's class, got an instance of {type(intent_type).__name__}")
    return OnIntentModifier(intent_type, IntentBinding(handler, enabled, checked, label, scope))
