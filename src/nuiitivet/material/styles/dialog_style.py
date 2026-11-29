"""Dialog widget style.

Provides the DialogStyle dataclass for Dialog widget styling.
"""

from dataclasses import dataclass, replace
from typing import Optional, TYPE_CHECKING

from nuiitivet.rendering.padding import PaddingLike
from nuiitivet.theme.types import ColorSpec
from ..theme.color_role import ColorRole
from .text_style import TextStyle

if TYPE_CHECKING:
    from ...theme import Theme


@dataclass(frozen=True)
class DialogStyle:
    """Immutable style for Dialog widgets (MD3 Basic Dialog).

    Presets: :meth:`basic`.
    """

    # Container properties
    background: ColorSpec = ColorRole.SURFACE_CONTAINER_HIGH
    elevation: int = 3  # MD3 elevation level (0–5); level 3 = 6 dp

    # Shape
    corner_radius: float = 28.0

    # Layout Constraints
    min_width: float = 280.0
    max_width: float = 560.0
    content_insets: PaddingLike = 24  # Insets from the container edge to the content

    # Text visual overrides (color / font_family). Typography roles are fixed
    # by MD3: title = Headline Small, content = Body Medium.
    title_text_style: Optional[TextStyle] = None
    content_text_style: Optional[TextStyle] = None

    # Content Layout
    icon_size: int = 24
    icon_bottom_gap: int = 16  # Gap between icon and title
    title_content_gap: int = 16
    content_actions_gap: int = 24
    actions_padding: PaddingLike = (0, 0, 0, 0)  # Additional padding for actions area if needed
    actions_gap: int = 8
    actions_alignment: str = "end"  # 'start', 'center', 'end', 'space-between'

    def copy_with(self, **changes) -> "DialogStyle":
        """Create a new style instance with specified fields changed."""
        return replace(self, **changes)

    def resolve_colors(self, theme: "Theme | None" = None) -> dict:
        """Resolve abstract colors to concrete RGBA."""
        from ...theme.resolver import resolve_color_to_rgba

        return {
            "background": resolve_color_to_rgba(self.background, theme=theme),
        }

    @classmethod
    def default(cls) -> "DialogStyle":
        """Return the framework default, ignoring any theme.

        This is what a dialog renders with before it is mounted, and what
        :meth:`from_theme` falls back to when no Material theme is installed.

        Returns:
            The basic dialog style.
        """
        return cls.basic()

    @classmethod
    def basic(cls) -> "DialogStyle":
        """Default Basic Dialog style."""
        return cls()
