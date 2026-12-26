from __future__ import annotations

from dataclasses import dataclass
from typing import Union

from ..input.cursor import MouseCursor
from ..observable import StateBase
from ..widgeting.modifier import ModifierElement
from ..widgeting.widget import Widget
from ..widgets.interaction import InteractionRegion, ensure_interaction_region

MouseCursorLike = Union[MouseCursor, StateBase[MouseCursor]]


@dataclass(slots=True)
class CursorModifier(ModifierElement):
    """Set the mouse cursor a widget shows while hovered.

    Attributes:
        cursor: The shape, or a State of the shape.
    """

    cursor: MouseCursorLike

    def apply(self, widget: Widget) -> Widget:
        region: InteractionRegion = ensure_interaction_region(widget)
        region.follow_mouse_cursor(self.cursor)
        return region


def cursor(cursor: MouseCursorLike) -> CursorModifier:
    """Show ``cursor`` while the pointer rests on the widget.

    The cursor set here wins over the one the widget's role calls for: a
    button keeps its pointing hand unless this says otherwise, and keeps the
    one set here while disabled. The other modifiers on the widget do not
    change that, before or after this one. A descendant with its own answer
    still wins inside its own bounds, as a button in a card does.

    A State changes the cursor when its value changes, with the pointer
    sitting still.

    Args:
        cursor: The shape to show, or a State of the shape.

    Returns:
        A :class:`CursorModifier` to attach via ``.modifier(...)``.
    """
    return CursorModifier(cursor=cursor)
