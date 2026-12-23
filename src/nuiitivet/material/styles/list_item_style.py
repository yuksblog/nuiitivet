"""Per-item colours of a list item."""

from __future__ import annotations

from dataclasses import dataclass, replace

from nuiitivet.theme.types import ColorSpec


@dataclass(frozen=True)
class ListItemStyle:
    """Immutable colours of one ``ListItem`` over the colours of its list.

    A field left ``None`` takes the colour of the list's ``ListStyle``. A
    colour given here wins over ``ListStyle.icon_color``,
    ``ListStyle.selected_content_color`` and
    ``ListStyle.selected_active_icon_color``: the icon keeps it while the item
    is hovered, focused, pressed or selected. A disabled item paints the icon
    in the list's disabled colour all the same. A colour for a part the item
    does not have, such as ``trailing_icon_color`` on an item with no
    trailing icon, is ignored, so one style serves every item of a list.

    The style holds no size: the sizes belong to the list's ``ListStyle``.

    Attributes:
        leading_icon_color: Colour of the leading icon.
        trailing_icon_color: Colour of the trailing icon.
    """

    leading_icon_color: ColorSpec = None
    trailing_icon_color: ColorSpec = None

    def copy_with(self, **changes: object) -> "ListItemStyle":
        """Return a copy of this style with selected fields overridden."""
        return replace(self, **changes)  # type: ignore[arg-type]


__all__ = ["ListItemStyle"]
