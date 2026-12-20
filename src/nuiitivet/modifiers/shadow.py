from dataclasses import dataclass
from ..widgeting.modifier import ModifierElement
from ..widgeting.widget import Widget
from ..rendering.shadow import ShadowLike, Shadows, normalize_shadows
from ..widgets.box import Box, ModifierBox


@dataclass
class ShadowModifier(ModifierElement):
    """Applies one or more shadow layers to a widget."""

    layers: Shadows

    def apply(self, widget: Widget) -> Widget:
        if isinstance(widget, Box):
            widget.shadows = self.layers
            return widget

        return ModifierBox(
            child=widget,
            shadows=self.layers,
            width=widget.width_sizing,
            height=widget.height_sizing,
        )


def shadows(layers: ShadowLike) -> ShadowModifier:
    """Draw a stack of shadow layers behind the widget.

    Args:
        layers: A ``Shadow``, a sequence of them ordered back to front, or
            ``None`` for no shadow. Material Design's elevation, for
            instance, is a key layer over a wider ambient one.

    Returns:
        The modifier to apply.
    """
    return ShadowModifier(layers=normalize_shadows(layers))
