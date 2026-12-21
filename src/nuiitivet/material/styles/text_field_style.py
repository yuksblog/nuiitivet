from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal, Optional, Tuple, TYPE_CHECKING

from ..theme.color_role import ColorRole
from ..theme.form_factor import check_density
from nuiitivet.theme.types import ColorSpec

if TYPE_CHECKING:
    from ...theme import Theme


TextFieldMode = Literal["filled", "outlined"]


@dataclass(frozen=True)
class TextFieldStyle:
    """Style configuration for :class:`TextField` (M3-compliant).

    The visual variant is captured by the :attr:`mode` field: ``"filled"``
    draws an underline indicator with top-rounded container corners while
    ``"outlined"`` draws a full rectangular border. Use the :meth:`filled`
    and :meth:`outlined` factory methods to obtain the standard presets.

    A disabled field paints with the ``disabled_*`` colours, in error or not.
    """

    # Visual mode (drives container shape and indicator drawing)
    mode: TextFieldMode = "filled"

    # Container
    container_color: ColorSpec = ColorRole.SURFACE_CONTAINER_HIGHEST
    disabled_container_color: ColorSpec = (ColorRole.ON_SURFACE, 0.04)

    # Border / Indicator
    indicator_color: ColorSpec = ColorRole.ON_SURFACE_VARIANT
    indicator_width: float = 1.0
    focused_indicator_color: ColorSpec = ColorRole.PRIMARY
    focused_indicator_width: float = 2.0
    error_indicator_color: ColorSpec = ColorRole.ERROR
    disabled_indicator_color: ColorSpec = (ColorRole.ON_SURFACE, 0.38)

    # Text
    text_color: ColorSpec = ColorRole.ON_SURFACE
    disabled_text_color: ColorSpec = (ColorRole.ON_SURFACE, 0.38)
    label_color: ColorSpec = ColorRole.ON_SURFACE_VARIANT
    focused_label_color: ColorSpec = ColorRole.PRIMARY
    error_label_color: ColorSpec = ColorRole.ERROR
    disabled_label_color: ColorSpec = (ColorRole.ON_SURFACE, 0.38)
    supporting_text_color: ColorSpec = ColorRole.ON_SURFACE_VARIANT
    error_supporting_text_color: ColorSpec = ColorRole.ERROR
    disabled_supporting_text_color: ColorSpec = (ColorRole.ON_SURFACE, 0.38)

    # Icons. A disabled field tints both icons, a field in error its trailing
    # icon; otherwise they keep their own colour.
    disabled_icon_color: ColorSpec = (ColorRole.ON_SURFACE, 0.38)
    error_trailing_icon_color: ColorSpec = ColorRole.ERROR

    # Cursor & Selection
    cursor_color: ColorSpec = ColorRole.PRIMARY
    error_cursor_color: ColorSpec = ColorRole.ERROR
    # MD3 names no role for selected text. Behind ON_SURFACE text, PRIMARY at 30% keeps at least 3:1
    # in every scheme; PRIMARY_CONTAINER does not.
    selection_color: ColorSpec = (ColorRole.PRIMARY, 0.3)

    # Shape
    border_radius: float = 4.0  # Top corners for filled, all for outlined

    # Layout. ``container_height`` is also the first row of a multi-line field.
    container_height: int = 56
    content_insets: Tuple[int, int, int, int] = (16, 16, 16, 16)  # L, T, R, B
    # Density step, 4dp each. ``None`` follows the theme's form factor. The lowest is -5.
    density: Optional[int] = None

    def __post_init__(self) -> None:
        check_density(self.density, "TextFieldStyle.density")

    def copy_with(self, **changes) -> "TextFieldStyle":
        """Create a new style instance with specified fields changed."""
        return replace(self, **changes)

    @classmethod
    def default(cls) -> "TextFieldStyle":
        """Return the framework default, ignoring any theme.

        This is what a text field renders with before it is mounted, and
        what :meth:`from_theme` falls back to when no Material theme is
        installed.

        Returns:
            The filled text field style.
        """
        return cls.filled()

    @classmethod
    def filled(cls) -> "TextFieldStyle":
        """Default M3 Filled TextField style."""
        return cls(
            mode="filled",
            container_color=ColorRole.SURFACE_CONTAINER_HIGHEST,
            disabled_container_color=(ColorRole.ON_SURFACE, 0.04),
            indicator_color=ColorRole.ON_SURFACE_VARIANT,
            disabled_indicator_color=(ColorRole.ON_SURFACE, 0.38),
            border_radius=4.0,
            content_insets=(16, 8, 16, 8),  # Adjusted for label
        )

    @classmethod
    def outlined(cls) -> "TextFieldStyle":
        """Default M3 Outlined TextField style."""
        return cls(
            mode="outlined",
            container_color=(0, 0, 0, 0),  # Transparent
            disabled_container_color=(0, 0, 0, 0),
            indicator_color=ColorRole.OUTLINE,
            disabled_indicator_color=(ColorRole.ON_SURFACE, 0.12),
            focused_indicator_width=3.0,  # MD3: focused outline width = 3dp
            border_radius=4.0,
            content_insets=(16, 16, 16, 16),
        )

    @classmethod
    def from_theme(cls, theme: "Theme") -> "TextFieldStyle":
        """Resolve the default :class:`TextFieldStyle` for the given theme.

        Returns the theme's filled text field style if a Material theme
        extension is present, otherwise a fresh :meth:`filled` preset.
        """
        from nuiitivet.material.theme.theme_data import MaterialThemeData

        theme_data = theme.extension(MaterialThemeData)
        if theme_data:
            return theme_data.filled_text_field_style
        return cls.default()
