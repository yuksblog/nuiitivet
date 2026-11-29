"""Tooltip style definitions."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.theme.types import ColorSpec

if TYPE_CHECKING:
    from nuiitivet.theme.theme import Theme


@dataclass(frozen=True)
class TooltipStyle:
    """Immutable style for Material Design 3 plain tooltip widgets.

    Presets: :meth:`standard`.
    """

    container_color: ColorSpec = ColorRole.INVERSE_SURFACE
    content_color: ColorSpec = ColorRole.INVERSE_ON_SURFACE
    corner_radius: int = 4
    horizontal_padding: int = 8
    vertical_padding: int = 4
    min_height: int = 24
    max_width: int = 320
    elevation: int = 0
    text_size: int = 12
    line_height: int = 16

    def copy_with(self, **changes) -> "TooltipStyle":
        """Return a copy of this style with selected fields overridden."""
        return replace(self, **changes)

    @classmethod
    def default(cls) -> "TooltipStyle":
        """Return the framework default, ignoring any theme.

        This is what a tooltip renders with before it is mounted, and what
        :meth:`from_theme` falls back to when no Material theme is installed.

        Returns:
            The standard tooltip style.
        """
        return cls.standard()

    @classmethod
    def standard(cls) -> "TooltipStyle":
        """Return the standard plain tooltip style."""
        return cls()

    @classmethod
    def from_theme(cls, theme: "Theme", variant: str = "standard") -> "TooltipStyle":
        """Resolve TooltipStyle from theme.

        Args:
            theme: Theme instance (reserved for future extension).
            variant: Currently supports ``"standard"``.

        Returns:
            Resolved ``TooltipStyle``.
        """
        _ = theme
        _ = variant
        return cls.default()


@dataclass(frozen=True)
class RichTooltipStyle:
    """Immutable style for Material Design 3 rich tooltip widgets.

    Presets: :meth:`standard`.
    """

    container_color: ColorSpec = ColorRole.SURFACE_CONTAINER
    supporting_text_color: ColorSpec = ColorRole.ON_SURFACE_VARIANT
    subhead_color: ColorSpec = ColorRole.ON_SURFACE_VARIANT
    action_color: ColorSpec = ColorRole.PRIMARY
    corner_radius: int = 12
    horizontal_padding: int = 16
    top_padding: int = 12
    bottom_padding: int = 8
    min_width: int = 160
    max_width: int = 320
    #: MD3 elevation *level*, not a dp value -- level 2 is the spec's 3dp.
    elevation: int = 2
    subhead_text_size: int = 14
    supporting_text_size: int = 14

    def copy_with(self, **changes) -> "RichTooltipStyle":
        """Return a copy of this style with selected fields overridden."""
        return replace(self, **changes)

    @classmethod
    def default(cls) -> "RichTooltipStyle":
        """Return the framework default, ignoring any theme.

        This is what a rich tooltip renders with before it is mounted, and
        what :meth:`from_theme` falls back to when no Material theme is
        installed.

        Returns:
            The standard rich tooltip style.
        """
        return cls.standard()

    @classmethod
    def standard(cls) -> "RichTooltipStyle":
        """Return the standard rich tooltip style."""
        return cls()

    @classmethod
    def from_theme(cls, theme: "Theme", variant: str = "standard") -> "RichTooltipStyle":
        """Resolve RichTooltipStyle from theme.

        Args:
            theme: Theme instance (reserved for future extension).
            variant: Currently supports ``"standard"``.

        Returns:
            Resolved ``RichTooltipStyle``.
        """
        _ = theme
        _ = variant
        return cls.default()


__all__ = ["TooltipStyle", "RichTooltipStyle"]
