"""The Material 3 color roles."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nuiitivet.theme.theme import Theme


class ColorRole(Enum):
    """A Material 3 color role, a color token a Material theme resolves."""

    def resolve(self, theme: "Theme | None" = None) -> str | None:
        """Return this role's color in ``theme``'s Material extension.

        Args:
            theme: The theme to read. ``None`` resolves nothing.

        Returns:
            The color as a hex string, or ``None`` when ``theme`` holds no
            Material extension or no color for this role.
        """
        if theme is None:
            return None
        try:
            from nuiitivet.material.theme.theme_data import MaterialThemeData

            theme_data = theme.extension(MaterialThemeData)
            if theme_data is None:
                return None
            return theme_data.roles.get(self)
        except Exception:
            return None

    PRIMARY = "primary"
    ON_PRIMARY = "onPrimary"
    PRIMARY_CONTAINER = "primaryContainer"
    ON_PRIMARY_CONTAINER = "onPrimaryContainer"
    INVERSE_PRIMARY = "inversePrimary"

    SECONDARY = "secondary"
    ON_SECONDARY = "onSecondary"
    SECONDARY_CONTAINER = "secondaryContainer"
    ON_SECONDARY_CONTAINER = "onSecondaryContainer"

    TERTIARY = "tertiary"
    ON_TERTIARY = "onTertiary"
    TERTIARY_CONTAINER = "tertiaryContainer"
    ON_TERTIARY_CONTAINER = "onTertiaryContainer"

    BACKGROUND = "background"
    ON_BACKGROUND = "onBackground"

    SURFACE = "surface"
    ON_SURFACE = "onSurface"
    INVERSE_SURFACE = "inverseSurface"
    INVERSE_ON_SURFACE = "inverseOnSurface"
    SURFACE_VARIANT = "surfaceVariant"
    ON_SURFACE_VARIANT = "onSurfaceVariant"
    SURFACE_CONTAINER_LOWEST = "surfaceContainerLowest"
    SURFACE_CONTAINER_LOW = "surfaceContainerLow"
    SURFACE_CONTAINER = "surfaceContainer"
    SURFACE_CONTAINER_HIGH = "surfaceContainerHigh"
    SURFACE_CONTAINER_HIGHEST = "surfaceContainerHighest"

    OUTLINE = "outline"
    OUTLINE_VARIANT = "outlineVariant"
    SHADOW = "shadow"
    SCRIM = "scrim"

    ERROR = "error"
    ON_ERROR = "onError"
    ERROR_CONTAINER = "errorContainer"
    ON_ERROR_CONTAINER = "onErrorContainer"


__all__ = ["ColorRole"]
