from dataclasses import dataclass
from typing import Any, Optional
from ..widgeting.modifier import ModifierElement
from ..widgeting.widget import Widget
from ..observable.protocols import StateBase
from ..theme.types import ColorSpec
from ..widgets.box import Box, ModifierBox


@dataclass
class BorderModifier(ModifierElement):
    color: Optional[ColorSpec] | StateBase[Any]
    width: float = 0.0

    def apply(self, widget: Widget) -> Widget:
        if isinstance(widget, Box):
            widget.border_color = self.color
            widget.border_width = self.width
            return widget

        return ModifierBox(
            child=widget,
            border_width=self.width,
            border_color=self.color,
            width=widget.width_sizing,
            height=widget.height_sizing,
        )


def border(color: Optional[ColorSpec] | StateBase[Any], width: float = 0.0) -> BorderModifier:
    """Draw a border inside the edge of the widget's box.

    A ``Box`` takes the border itself; any other widget is wrapped in a box
    with its sizing. The width insets the box's child on every side.

    Args:
        color: The border colour, or ``None`` for no border, or a State of
            either.
        width: The border width in pixels.

    Returns:
        The modifier to apply.
    """
    return BorderModifier(color=color, width=width)
