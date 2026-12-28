from dataclasses import dataclass
from ..widgeting.modifier import ModifierElement
from ..widgeting.widget import Widget
from ..widgets.box import Box, ModifierBox


@dataclass
class ClipModifier(ModifierElement):
    def apply(self, widget: Widget) -> Widget:
        if isinstance(widget, Box):
            widget.clip_content = True
            return widget

        box = ModifierBox(child=widget)
        box.clip_content = True
        return box


def clip() -> ClipModifier:
    """Clip the widget's content to its box, for paint and for hits.

    A ``Box`` turns its own clip on; any other widget is wrapped in a box
    with its sizing.

    Returns:
        The modifier to apply.
    """
    return ClipModifier()
