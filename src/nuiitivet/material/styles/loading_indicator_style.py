"""LoadingIndicatorStyle definition for M3 Expressive loading indicator."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional, Sequence, TYPE_CHECKING

from ..theme.color_role import ColorRole
from nuiitivet.theme.types import ColorSpec
from nuiitivet.animation.motion import Motion
from nuiitivet.material.motion import EXPRESSIVE_SLOW_SPATIAL

if TYPE_CHECKING:
    from ...theme import Theme
    from ..shapes import MaterialShapeId


@dataclass(frozen=True)
class LoadingIndicatorStyle:
    """Style for LoadingIndicator widgets (M3-compliant).

    The dataclass provides style configuration for the M3 Expressive loading indicator,
    including colors, sizing, and animation parameters.

    Presets: :meth:`default`, :meth:`contained`.
    """

    # Colors. The container is fully rounded, so the indicator's size sets
    # its radius; MD3 gives it no elevation.
    foreground: ColorSpec = ColorRole.PRIMARY
    background: Optional[ColorSpec] = None  # The container; None paints none

    # Sizing
    # M3 spec: 48dp container with 38dp active indicator
    active_size_ratio: float = 38.0 / 48.0

    # Animation
    # Default motion uses Expressive Default Effects.
    # Note: The duration is defined by the motion token (approx 0.2s for EXPRESSIVE_DEFAULT_EFFECTS).
    motion: Motion = EXPRESSIVE_SLOW_SPATIAL
    shapes: Sequence["MaterialShapeId"] = ()  # Set to DEFAULT_LOADING_INDICATOR_SEQUENCE in default()

    def copy_with(self, **changes) -> "LoadingIndicatorStyle":
        """Create a new style instance with specified fields changed."""
        return replace(self, **changes)

    def resolve_colors(self, theme: "Theme | None" = None) -> dict:
        """Resolve ColorRole to concrete color values."""
        from ...theme.resolver import resolve_color_to_rgba

        return {
            "foreground": resolve_color_to_rgba(self.foreground, theme=theme) if self.foreground else None,
            "background": resolve_color_to_rgba(self.background, theme=theme) if self.background else None,
        }

    @classmethod
    def default(cls) -> "LoadingIndicatorStyle":
        """Standard loading indicator (no container)."""
        from ..shapes import DEFAULT_LOADING_INDICATOR_SEQUENCE

        return cls(shapes=DEFAULT_LOADING_INDICATOR_SEQUENCE)

    @classmethod
    def contained(cls) -> "LoadingIndicatorStyle":
        """Contained loading indicator: the shape on a primary-container fill."""
        from ..shapes import DEFAULT_LOADING_INDICATOR_SEQUENCE

        return cls(
            foreground=ColorRole.ON_PRIMARY_CONTAINER,
            background=ColorRole.PRIMARY_CONTAINER,
            shapes=DEFAULT_LOADING_INDICATOR_SEQUENCE,
        )

    @classmethod
    def from_theme(cls, theme: "Theme", variant: str = "default") -> "LoadingIndicatorStyle":
        """Get style from theme for a given variant.

        Args:
            theme: Theme to load style from.
            variant: Variant name ("default" or "contained").

        Returns:
            LoadingIndicatorStyle from theme or default.
        """
        from nuiitivet.material.theme.theme_data import MaterialThemeData

        theme_data = theme.extension(MaterialThemeData)
        v = (variant or "").lower()

        if theme_data:
            if v in ("contained", "container"):
                return theme_data.contained_loading_indicator_style
            return theme_data.loading_indicator_style

        # Fallback
        if v in ("contained", "container"):
            return cls.contained()
        return cls.default()


__all__ = ["LoadingIndicatorStyle"]
