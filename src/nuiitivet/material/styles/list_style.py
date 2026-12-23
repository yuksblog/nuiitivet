"""List widget style definitions."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal, TYPE_CHECKING

from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.theme.types import ColorSpec

if TYPE_CHECKING:
    from nuiitivet.theme.theme import Theme

_DIVIDERS = ("none", "full", "inset")


@dataclass(frozen=True)
class ListStyle:
    """Immutable style for Material Design 3 expressive lists.

    Presets: :meth:`standard`, :meth:`segmented`. One item's icon colours:
    ``ListItemStyle``, given to that item.

    Attributes:
        gap: Space between two items, in pixels. A divider widens a
            smaller gap to its own height.
        dividers: Where a divider runs between two items: ``"none"``,
            ``"full"`` for the item's width, ``"inset"`` for the width inside
            the leading and trailing space.
        divider_color: Colour of a divider.
        divider_height: Height of a divider, in pixels.
        container_color: Background of an item.
        selected_container_color: Background of a selected item.
        expanded_container_color: Background of an open expandable item and of
            the items it shows.
        label_color: Colour of the label text.
        supporting_text_color: Colour of the supporting text.
        overline_color: Colour of the overline.
        trailing_text_color: Colour of the trailing text.
        icon_color: Colour of the leading and trailing icons.
        selected_content_color: Colour of the texts and icons of a selected item.
        selected_active_icon_color: Colour of the icons of a selected item
            while it is hovered, focused or pressed.
        expand_icon_color: Colour of an expandable item's chevron.
        expand_icon_container_color: Background of the chevron of a closed
            expandable item.
        expanded_icon_container_color: Background of the chevron of an open
            expandable item.
        avatar_color: Background of an avatar that shows initials.
        avatar_label_color: Colour of an avatar's initials.
        disabled_color: Colour of a disabled item's content, and of the
            container of a disabled selected item.
        disabled_opacity: Opacity applied to ``disabled_color``.
        state_layer_color: Colour of the hover, focus and press layer.
        hover_alpha: Opacity of the layer while hovered.
        focus_alpha: Opacity of the layer while focused from the keyboard.
        pressed_alpha: Opacity of the layer while pressed.
        focus_indicator_color: Colour of the focus indicator.
        focus_indicator_thickness: Width of the focus indicator, drawn inside
            the item.
        leading_space: Space before the first element.
        trailing_space: Space after the last element.
        top_space: Space above the content of a top-aligned item.
        between_space: Space between two elements.
        expanded_gap: Space between an open expandable item and the items it
            shows, and between those items.
        icon_size: Size of the leading and trailing icons.
        avatar_size: Diameter of the avatar.
        expand_icon_container_size: Width and height of the chevron's
            background, a fully rounded shape.
        image_size: Width and height of a leading image.
        video_size: Width and height of a leading video thumbnail.
        large_video_size: Width and height of a large leading video thumbnail.
        media_corner_radius: Corner radius of a leading image or video thumbnail.
        one_line_height: Height of an item with a label alone.
        two_line_height: Height of an item with one more line of text.
        three_line_height: Height of an item with two more lines of text. An
            item of this height or taller aligns its content to the top.
        inner_corner_radius: Corner radius of an item at rest.
        outer_corner_radius: Corner radius at the list's first and last edges.
        hovered_corner_radius: Corner radius of a hovered item.
        active_corner_radius: Corner radius of a focused, pressed or selected item.
    """

    gap: int = 0
    dividers: Literal["none", "full", "inset"] = "none"
    divider_color: ColorSpec = ColorRole.OUTLINE
    divider_height: int = 1

    container_color: ColorSpec = ColorRole.SURFACE
    selected_container_color: ColorSpec = ColorRole.SECONDARY_CONTAINER
    expanded_container_color: ColorSpec = ColorRole.SURFACE
    label_color: ColorSpec = ColorRole.ON_SURFACE
    supporting_text_color: ColorSpec = ColorRole.ON_SURFACE_VARIANT
    overline_color: ColorSpec = ColorRole.ON_SURFACE_VARIANT
    trailing_text_color: ColorSpec = ColorRole.ON_SURFACE_VARIANT
    icon_color: ColorSpec = ColorRole.ON_SURFACE_VARIANT
    selected_content_color: ColorSpec = ColorRole.ON_SECONDARY_CONTAINER
    selected_active_icon_color: ColorSpec = ColorRole.ON_SURFACE
    expand_icon_color: ColorSpec = ColorRole.ON_SURFACE
    expand_icon_container_color: ColorSpec = ColorRole.SURFACE
    expanded_icon_container_color: ColorSpec = ColorRole.SURFACE_CONTAINER
    avatar_color: ColorSpec = ColorRole.PRIMARY_CONTAINER
    avatar_label_color: ColorSpec = ColorRole.ON_PRIMARY_CONTAINER
    disabled_color: ColorSpec = ColorRole.ON_SURFACE
    disabled_opacity: float = 0.38

    state_layer_color: ColorSpec = ColorRole.ON_SURFACE
    hover_alpha: float = 0.08
    focus_alpha: float = 0.1
    pressed_alpha: float = 0.1
    focus_indicator_color: ColorSpec = ColorRole.SECONDARY
    focus_indicator_thickness: float = 3.0

    leading_space: int = 16
    trailing_space: int = 16
    top_space: int = 10
    between_space: int = 12
    expanded_gap: int = 2

    icon_size: int = 20
    avatar_size: int = 40
    expand_icon_container_size: tuple[int, int] = (36, 44)
    image_size: tuple[int, int] = (56, 56)
    video_size: tuple[int, int] = (100, 56)
    large_video_size: tuple[int, int] = (114, 64)
    media_corner_radius: int = 8

    one_line_height: int = 56
    two_line_height: int = 72
    three_line_height: int = 88

    inner_corner_radius: float = 4.0
    outer_corner_radius: float = 16.0
    hovered_corner_radius: float = 12.0
    active_corner_radius: float = 16.0

    def __post_init__(self) -> None:
        if self.dividers not in _DIVIDERS:
            raise ValueError(f"ListStyle.dividers must be one of {_DIVIDERS}, got {self.dividers!r}")

    def item_gap(self) -> int:
        """Return the space the list leaves between two items: the gap, or a taller divider's height."""
        if self.dividers == "none":
            return self.gap
        return max(self.gap, self.divider_height)

    def copy_with(self, **changes: object) -> "ListStyle":
        """Return a copy of this style with selected fields overridden."""
        return replace(self, **changes)  # type: ignore[arg-type]

    @classmethod
    def standard(cls, dividers: Literal["none", "full", "inset"] = "none") -> "ListStyle":
        """Return the standard style: the items touch.

        Args:
            dividers: Where a divider runs between two items: ``"none"``,
                ``"full"`` or ``"inset"``.
        """
        return cls(dividers=dividers)

    @classmethod
    def segmented(cls) -> "ListStyle":
        """Return the segmented style: a gap between the items, no dividers."""
        return cls(gap=2)

    @classmethod
    def default(cls) -> "ListStyle":
        """Return the framework default, ignoring any theme.

        This is what a list renders with before it is mounted, and what
        :meth:`from_theme` falls back to when no Material theme is installed.

        Returns:
            The standard list style.
        """
        return cls.standard()

    @classmethod
    def from_theme(cls, theme: "Theme") -> "ListStyle":
        """Resolve ListStyle from theme.

        Args:
            theme: Theme instance.

        Returns:
            Resolved ``ListStyle``.
        """
        from nuiitivet.material.theme.theme_data import MaterialThemeData

        theme_data = theme.extension(MaterialThemeData)
        if theme_data is not None:
            return theme_data.list_style
        return cls.default()


__all__ = ["ListStyle"]
