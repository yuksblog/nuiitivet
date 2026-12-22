"""Icon widget style."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Optional, Tuple

from ..theme.color_role import ColorRole
from nuiitivet.theme.types import ColorSpec

if TYPE_CHECKING:
    from nuiitivet.theme.theme import Theme


def clamp_fill(value: float) -> float:
    """Clamp an icon fill to the ``FILL`` axis range, 0.0 to 1.0."""
    return max(0.0, min(1.0, float(value)))


@dataclass(frozen=True)
class IconStyle:
    """Immutable style for Icon widgets (M3-compliant).

    Attributes:
        default_size: Icon size in dp when the widget gives none.
        family: Material Symbols family: "outlined", "rounded", "sharp", or
            "icons" for the legacy Material Icons font.
        color: Glyph color.
        fill: How filled the glyph is drawn, from 0.0 (outlined) to 1.0
            (filled), applied as the font's ``FILL`` axis. A value outside
            the range is clamped. A custom font without the axis draws the
            same at every value.
        font_family_priority: Font families tried in order for the glyph.
        custom_font_family: Icon font registered with :meth:`Fonts.register`;
            used in place of the built-in lookup.
        style_to_family: Font family for each *family* value; filled in on
            construction.
    """

    # Size
    default_size: int = 24

    # Family (outlined, rounded, sharp, icons)
    family: str = "outlined"

    # Colors
    color: ColorSpec = ColorRole.ON_SURFACE

    # Variable-font FILL axis position, 0.0 (outlined) to 1.0 (filled)
    fill: float = 0.0

    # Material Symbols font family priority
    # Try "outlined" style first, then fall back to legacy "icons"
    font_family_priority: Tuple[str, ...] = (
        "Material Symbols Outlined",
        "Material Symbols Rounded",
        "Material Symbols Sharp",
        "Material Icons",
    )

    # Custom icon font registered via register_font(); overrides built-in font lookup.
    custom_font_family: Optional[str] = None

    # Material style mapping (for font family selection)
    style_to_family: dict[str, str] = None  # type: ignore[assignment]

    def __post_init__(self):
        """Clamp ``fill`` and initialize the style_to_family mapping."""
        # Use object.__setattr__ because dataclass is frozen
        object.__setattr__(self, "fill", clamp_fill(self.fill))
        object.__setattr__(
            self,
            "style_to_family",
            {
                "outlined": "Material Symbols Outlined",
                "rounded": "Material Symbols Rounded",
                "sharp": "Material Symbols Sharp",
                "icons": "Material Icons",
            },
        )

    def copy_with(self, **changes) -> "IconStyle":
        """Create a new style instance with specified fields changed."""
        return replace(self, **changes)

    def resolve_color(self, color: ColorSpec, theme: "Theme | None" = None) -> tuple[int, int, int, int]:
        """Resolve ColorRole to an (r,g,b,a) tuple using the theme resolver."""
        from nuiitivet.theme.resolver import resolve_color_to_rgba

        return resolve_color_to_rgba(color, theme=theme)

    def get_font_family(self, style: str) -> str:
        """Get font family name for given style."""
        return self.style_to_family.get(style, self.font_family_priority[0])


__all__ = ["IconStyle"]
