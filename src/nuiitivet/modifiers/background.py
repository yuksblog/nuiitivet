from dataclasses import dataclass
from typing import Any
from ..widgeting.modifier import ModifierElement
from ..widgeting.widget import Widget
from ..observable.protocols import StateBase
from ..theme.types import ColorSpec
from ..widgets.box import Box, ModifierBox


@dataclass
class BackgroundModifier(ModifierElement):
    color: ColorSpec | StateBase[Any]

    def apply(self, widget: Widget) -> Widget:
        if isinstance(widget, Box):
            widget.bgcolor = self.color
            return widget

        return ModifierBox(
            child=widget,
            background_color=self.color,
            width=widget.width_sizing,
            height=widget.height_sizing,
        )


def background(color: ColorSpec | StateBase[Any]) -> BackgroundModifier:
    """Fill the widget's box with ``color``.

    A ``Box`` takes the colour itself; any other widget is wrapped in a box
    with its sizing.

    Args:
        color: The fill colour, or a theme token that resolves to one, or a
            State of either.

    Returns:
        The modifier to apply.
    """
    return BackgroundModifier(color)
