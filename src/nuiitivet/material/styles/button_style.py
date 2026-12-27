"""Canonical ButtonStyle definition for M3 buttons.

``ButtonStyle`` is used by the unified :class:`Button` widget (common style
for all visual variants).  Variant-specific styling is delivered through
size-aware factory methods: :meth:`ButtonStyle.filled`,
:meth:`ButtonStyle.outlined`, :meth:`ButtonStyle.text`,
:meth:`ButtonStyle.elevated`, and :meth:`ButtonStyle.tonal`.

The companion :class:`IconButtonStyle` / :class:`IconToggleButtonStyle`
presets share the same ``ButtonSize`` token set as Button, but pull
container / icon / spacing values from
:data:`ICON_BUTTON_SIZE_TOKENS`.  FAB styling lives in
:mod:`nuiitivet.material.styles.fab_style`.
"""

from dataclasses import dataclass, replace
from typing import Optional, TypeVar, TYPE_CHECKING

from .button_size import (
    BUTTON_SIZE_TOKENS,
    ButtonSize,
    ICON_BUTTON_SIZE_TOKENS,
)
from ..theme.color_role import ColorRole
from .icon_style import clamp_fill
from nuiitivet.rendering.padding import PaddingLike
from nuiitivet.theme.types import ColorSpec

if TYPE_CHECKING:
    from ...theme import Theme

#: Lets :meth:`ButtonStyle.copy_with` keep the subclass it was called on.
_ButtonStyleT = TypeVar("_ButtonStyleT", bound="ButtonStyle")


def _size_content_insets(size: ButtonSize) -> PaddingLike:
    """Return the (leading, 0, trailing, 0) label insets for the given size."""
    tokens = BUTTON_SIZE_TOKENS[size]
    return (tokens["leading_space"], 0, tokens["trailing_space"], 0)


def _size_min_width(size: ButtonSize) -> int:
    """Return a reasonable ``min_width`` for the given size.

    For xs/s/m a 64-dp floor matches the historical touch-target; for l/xl
    the container_height already exceeds that, so we use it as the floor.
    """
    h = BUTTON_SIZE_TOKENS[size]["container_height"]
    return max(64, h)


@dataclass(frozen=True)
class ButtonStyle:
    """Immutable style for the :class:`Button` widget (M3-compliant).

    Use the ``filled`` / ``outlined`` / ``text`` / ``elevated`` / ``tonal``
    factory classmethods (each accepting a :data:`ButtonSize`) rather than
    constructing directly where possible.
    """

    # Container properties
    background: Optional[ColorSpec] = None
    foreground: Optional[ColorSpec] = None
    border_color: Optional[ColorSpec] = None
    border_width: float = 0.0
    corner_radius: int = 20
    #: Corner radius the container morphs to while pressed; ``None`` keeps
    #: ``corner_radius`` under the pointer.
    pressed_corner_radius: Optional[int] = None

    # Sizing
    container_height: int = 40
    #: Insets from the container edge to the label; the MD3 leading / trailing
    #: space. Distinct from ``Widget.padding``, which sits outside the container.
    content_insets: PaddingLike = (16, 0, 16, 0)
    spacing: int = 8
    #: ``None`` on either minimum is the container height, raised to the 48dp
    #: touch target under a form factor that reserves one.
    min_width: Optional[int] = 64
    min_height: Optional[int] = None
    label_font_size: int = 14
    icon_size: int = 20
    #: How filled the icon is drawn, from 0.0 (outlined) to 1.0 (filled), as
    #: the icon font's ``FILL`` axis; clamped to that range. The icon toggle
    #: presets fill the selected state's icon.
    icon_fill: float = 0.0

    # Elevation (for elevated buttons / FAB)
    elevation: int = 0

    # State overlay (hover/press)
    overlay_color: Optional[ColorSpec] = None
    overlay_alpha: float = 0.0

    def __post_init__(self) -> None:
        """Clamp ``icon_fill`` to the ``FILL`` axis range."""
        object.__setattr__(self, "icon_fill", clamp_fill(self.icon_fill))

    def copy_with(self: _ButtonStyleT, **changes) -> _ButtonStyleT:
        """Create a new style instance with specified fields changed.

        Returns the caller's own type, so a :class:`FabStyle` copy is still a
        :class:`FabStyle`.
        """
        return replace(self, **changes)

    def resolve_colors(self, theme: "Theme | None" = None) -> dict:
        """Resolve :class:`ColorRole` entries to concrete RGBA values."""
        from ...theme.resolver import resolve_color_to_rgba

        return {
            "background": resolve_color_to_rgba(self.background, theme=theme) if self.background else None,
            "foreground": resolve_color_to_rgba(self.foreground, theme=theme) if self.foreground else None,
            "border_color": resolve_color_to_rgba(self.border_color, theme=theme) if self.border_color else None,
            "overlay_color": resolve_color_to_rgba(self.overlay_color, theme=theme) if self.overlay_color else None,
        }

    def resolve(self, theme: "Theme | None" = None) -> dict:
        """Compatibility resolver returning a dict shaped like the legacy style."""
        colors = self.resolve_colors(theme=theme)
        resolved = {
            "background": colors.get("background"),
            "foreground": colors.get("foreground"),
            "border_color": colors.get("border_color"),
            "corner_radius": self.corner_radius,
            "content_insets": self.content_insets,
            "spacing": getattr(self, "spacing", 8),
            "min_size": (self.min_width, self.min_height),
            "text_style": None,
        }

        if self.overlay_color is not None:
            try:
                resolved["overlay"] = (self.overlay_color, float(self.overlay_alpha or 0.0))
            except Exception:
                resolved["overlay"] = None
        else:
            resolved["overlay"] = None

        return resolved

    # -- Factory classmethods (size-aware) ----------------------------------

    @classmethod
    def default(cls) -> "ButtonStyle":
        """Return the framework default, ignoring any theme.

        This is what a button renders with before it is mounted, and what a
        button without a theme falls back to.

        Returns:
            The filled style at size ``"s"``.
        """
        return cls.filled("s")

    @classmethod
    def filled(cls, size: ButtonSize = "s") -> "ButtonStyle":
        """Return the filled-variant style at the given M3 size."""
        t = BUTTON_SIZE_TOKENS[size]
        return cls(
            background=ColorRole.PRIMARY,
            foreground=ColorRole.ON_PRIMARY,
            border_width=0.0,
            corner_radius=t["corner_radius"],
            pressed_corner_radius=t["pressed_corner_radius"],
            container_height=t["container_height"],
            content_insets=_size_content_insets(size),
            spacing=t["icon_label_space"],
            min_width=_size_min_width(size),
            label_font_size=t["label_font_size"],
            icon_size=t["icon_size"],
            elevation=0,
            overlay_color=ColorRole.ON_PRIMARY,
            overlay_alpha=0.08,
        )

    @classmethod
    def outlined(cls, size: ButtonSize = "s") -> "ButtonStyle":
        """Return the outlined-variant style at the given M3 size."""
        t = BUTTON_SIZE_TOKENS[size]
        return cls(
            background=None,
            foreground=ColorRole.ON_SURFACE_VARIANT,
            border_color=ColorRole.OUTLINE_VARIANT,
            border_width=t["outline_width"],
            corner_radius=t["corner_radius"],
            pressed_corner_radius=t["pressed_corner_radius"],
            container_height=t["container_height"],
            content_insets=_size_content_insets(size),
            spacing=t["icon_label_space"],
            min_width=_size_min_width(size),
            label_font_size=t["label_font_size"],
            icon_size=t["icon_size"],
            elevation=0,
            overlay_color=ColorRole.ON_SURFACE_VARIANT,
            overlay_alpha=0.08,
        )

    @classmethod
    def text(cls, size: ButtonSize = "s") -> "ButtonStyle":
        """Return the text-variant style at the given M3 size."""
        t = BUTTON_SIZE_TOKENS[size]
        return cls(
            background=None,
            foreground=ColorRole.PRIMARY,
            border_width=0.0,
            corner_radius=t["corner_radius"],
            pressed_corner_radius=t["pressed_corner_radius"],
            container_height=t["container_height"],
            content_insets=_size_content_insets(size),
            spacing=t["icon_label_space"],
            min_width=None,
            label_font_size=t["label_font_size"],
            icon_size=t["icon_size"],
            elevation=0,
            overlay_color=ColorRole.PRIMARY,
            overlay_alpha=0.08,
        )

    @classmethod
    def elevated(cls, size: ButtonSize = "s") -> "ButtonStyle":
        """Return the elevated-variant style at the given M3 size."""
        t = BUTTON_SIZE_TOKENS[size]
        return cls(
            background=ColorRole.SURFACE_CONTAINER_LOW,
            foreground=ColorRole.PRIMARY,
            border_width=0.0,
            corner_radius=t["corner_radius"],
            pressed_corner_radius=t["pressed_corner_radius"],
            container_height=t["container_height"],
            content_insets=_size_content_insets(size),
            spacing=t["icon_label_space"],
            min_width=_size_min_width(size),
            label_font_size=t["label_font_size"],
            icon_size=t["icon_size"],
            elevation=1,
            overlay_color=ColorRole.PRIMARY,
            overlay_alpha=0.08,
        )

    @classmethod
    def tonal(cls, size: ButtonSize = "s") -> "ButtonStyle":
        """Return the tonal-variant style at the given M3 size."""
        t = BUTTON_SIZE_TOKENS[size]
        return cls(
            background=ColorRole.SECONDARY_CONTAINER,
            foreground=ColorRole.ON_SECONDARY_CONTAINER,
            border_width=0.0,
            corner_radius=t["corner_radius"],
            pressed_corner_radius=t["pressed_corner_radius"],
            container_height=t["container_height"],
            content_insets=_size_content_insets(size),
            spacing=t["icon_label_space"],
            min_width=_size_min_width(size),
            label_font_size=t["label_font_size"],
            icon_size=t["icon_size"],
            elevation=0,
            overlay_color=ColorRole.ON_SECONDARY_CONTAINER,
            overlay_alpha=0.08,
        )


class IconButtonStyle:
    """Preset factories for icon-only button styles.

    Each factory accepts a :data:`ButtonSize` argument that drives container
    size, icon size, corner radius, and outline width from
    :data:`ICON_BUTTON_SIZE_TOKENS`.  Defaults to ``"s"`` (40dp).
    """

    @staticmethod
    def _base(size: ButtonSize) -> dict:
        """Return common size-driven keyword arguments for IconButton styles."""
        t = ICON_BUTTON_SIZE_TOKENS[size]
        h = t["container_height"]
        return dict(
            corner_radius=t["corner_radius"],
            pressed_corner_radius=t["pressed_corner_radius"],
            container_height=h,
            content_insets=0,
            min_width=None,
            icon_size=t["icon_size"],
        )

    @classmethod
    def default(cls) -> ButtonStyle:
        """Return the framework default, ignoring any theme.

        This is what an icon button renders with before it is mounted, and
        what an icon button without a theme falls back to.

        Returns:
            The standard icon-button style at size ``"s"``.
        """
        return cls.standard("s")

    @classmethod
    def standard(cls, size: ButtonSize = "s") -> ButtonStyle:
        """Return the standard icon-button style at the given M3 size."""
        return ButtonStyle(
            background=None,
            foreground=ColorRole.ON_SURFACE_VARIANT,
            border_width=0.0,
            elevation=0,
            overlay_color=ColorRole.ON_SURFACE,
            overlay_alpha=0.12,
            **cls._base(size),
        )

    @classmethod
    def filled(cls, size: ButtonSize = "s") -> ButtonStyle:
        """Return the filled icon-button style at the given M3 size."""
        return ButtonStyle(
            background=ColorRole.PRIMARY,
            foreground=ColorRole.ON_PRIMARY,
            border_width=0.0,
            elevation=0,
            overlay_color=ColorRole.ON_PRIMARY,
            overlay_alpha=0.12,
            **cls._base(size),
        )

    @classmethod
    def outlined(cls, size: ButtonSize = "s") -> ButtonStyle:
        """Return the outlined icon-button style at the given M3 size."""
        t = ICON_BUTTON_SIZE_TOKENS[size]
        return ButtonStyle(
            background=None,
            foreground=ColorRole.ON_SURFACE_VARIANT,
            border_color=ColorRole.OUTLINE_VARIANT,
            border_width=t["outline_width"],
            elevation=0,
            overlay_color=ColorRole.ON_SURFACE,
            overlay_alpha=0.12,
            **cls._base(size),
        )

    @classmethod
    def tonal(cls, size: ButtonSize = "s") -> ButtonStyle:
        """Return the tonal icon-button style at the given M3 size."""
        return ButtonStyle(
            background=ColorRole.SECONDARY_CONTAINER,
            foreground=ColorRole.ON_SECONDARY_CONTAINER,
            border_width=0.0,
            elevation=0,
            overlay_color=ColorRole.ON_SECONDARY_CONTAINER,
            overlay_alpha=0.12,
            **cls._base(size),
        )

    @classmethod
    def vibrant(cls, size: ButtonSize = "s") -> ButtonStyle:
        """Return the vibrant icon-button style at the given M3 size.

        Intended for use on vibrant containers such as a vibrant toolbar.
        """
        return ButtonStyle(
            background=None,
            foreground=ColorRole.ON_PRIMARY_CONTAINER,
            border_width=0.0,
            elevation=0,
            overlay_color=ColorRole.ON_PRIMARY_CONTAINER,
            overlay_alpha=0.12,
            **cls._base(size),
        )

    @classmethod
    def filled_vibrant(cls, size: ButtonSize = "s") -> ButtonStyle:
        """Return the filled vibrant icon-button style at the given M3 size."""
        return ButtonStyle(
            background=ColorRole.PRIMARY,
            foreground=ColorRole.ON_PRIMARY,
            border_width=0.0,
            elevation=0,
            overlay_color=ColorRole.ON_PRIMARY,
            overlay_alpha=0.12,
            **cls._base(size),
        )

    @classmethod
    def outlined_vibrant(cls, size: ButtonSize = "s") -> ButtonStyle:
        """Return the outlined vibrant icon-button style at the given M3 size."""
        t = ICON_BUTTON_SIZE_TOKENS[size]
        return ButtonStyle(
            background=None,
            foreground=ColorRole.ON_PRIMARY_CONTAINER,
            border_color=ColorRole.ON_PRIMARY_CONTAINER,
            border_width=t["outline_width"],
            elevation=0,
            overlay_color=ColorRole.ON_PRIMARY_CONTAINER,
            overlay_alpha=0.12,
            **cls._base(size),
        )

    @classmethod
    def tonal_vibrant(cls, size: ButtonSize = "s") -> ButtonStyle:
        """Return the tonal vibrant icon-button style at the given M3 size."""
        return ButtonStyle(
            background=ColorRole.SURFACE_CONTAINER_HIGHEST,
            foreground=ColorRole.ON_SURFACE,
            border_width=0.0,
            elevation=0,
            overlay_color=ColorRole.ON_SURFACE,
            overlay_alpha=0.12,
            **cls._base(size),
        )


def _icon_selected(style: ButtonStyle, size: ButtonSize) -> ButtonStyle:
    """Return ``style`` with the selected (square) container shape of ``size`` and a filled icon."""
    return style.copy_with(corner_radius=ICON_BUTTON_SIZE_TOKENS[size]["square_corner_radius"], icon_fill=1.0)


@dataclass(frozen=True)
class IconToggleButtonStyle:
    """State-paired style for icon toggle button widgets.

    The unselected style keeps the round container and an outlined icon, the
    selected style the square container and a filled icon
    (:attr:`ButtonStyle.icon_fill`); the widget morphs between them.

    Presets: :meth:`standard`, :meth:`filled`, :meth:`outlined`, :meth:`tonal`.
    """

    selected: ButtonStyle
    unselected: ButtonStyle

    @classmethod
    def standard(cls, size: ButtonSize = "s") -> "IconToggleButtonStyle":
        """Return styles for the standard icon-toggle button variant."""
        base = IconButtonStyle._base(size)
        return cls(
            selected=_icon_selected(
                ButtonStyle(
                    background=ColorRole.SECONDARY_CONTAINER,
                    foreground=ColorRole.ON_SECONDARY_CONTAINER,
                    border_width=0.0,
                    elevation=0,
                    overlay_color=ColorRole.ON_SECONDARY_CONTAINER,
                    overlay_alpha=0.12,
                    **base,
                ),
                size,
            ),
            unselected=IconButtonStyle.standard(size),
        )

    @classmethod
    def filled(cls, size: ButtonSize = "s") -> "IconToggleButtonStyle":
        """Return styles for the filled icon-toggle button variant."""
        base = IconButtonStyle._base(size)
        return cls(
            selected=_icon_selected(IconButtonStyle.filled(size), size),
            unselected=ButtonStyle(
                background=ColorRole.SURFACE_CONTAINER_HIGHEST,
                foreground=ColorRole.ON_SURFACE_VARIANT,
                border_width=0.0,
                elevation=0,
                overlay_color=ColorRole.ON_SURFACE,
                overlay_alpha=0.12,
                **base,
            ),
        )

    @classmethod
    def outlined(cls, size: ButtonSize = "s") -> "IconToggleButtonStyle":
        """Return styles for the outlined icon-toggle button variant."""
        t = ICON_BUTTON_SIZE_TOKENS[size]
        base = IconButtonStyle._base(size)
        return cls(
            selected=_icon_selected(
                ButtonStyle(
                    background=ColorRole.INVERSE_SURFACE,
                    foreground=ColorRole.INVERSE_ON_SURFACE,
                    border_color=ColorRole.INVERSE_SURFACE,
                    border_width=t["outline_width"],
                    elevation=0,
                    overlay_color=ColorRole.INVERSE_ON_SURFACE,
                    overlay_alpha=0.12,
                    **base,
                ),
                size,
            ),
            unselected=IconButtonStyle.outlined(size),
        )

    @classmethod
    def tonal(cls, size: ButtonSize = "s") -> "IconToggleButtonStyle":
        """Return styles for the tonal icon-toggle button variant."""
        base = IconButtonStyle._base(size)
        return cls(
            selected=_icon_selected(
                ButtonStyle(
                    background=ColorRole.TERTIARY_CONTAINER,
                    foreground=ColorRole.ON_TERTIARY_CONTAINER,
                    border_width=0.0,
                    elevation=0,
                    overlay_color=ColorRole.ON_TERTIARY_CONTAINER,
                    overlay_alpha=0.12,
                    **base,
                ),
                size,
            ),
            unselected=ButtonStyle(
                background=ColorRole.SECONDARY_CONTAINER,
                foreground=ColorRole.ON_SECONDARY_CONTAINER,
                border_width=0.0,
                elevation=0,
                overlay_color=ColorRole.ON_SECONDARY_CONTAINER,
                overlay_alpha=0.12,
                **base,
            ),
        )

    # -- Theme resolution ----------------------------------------------------

    @classmethod
    def default(cls) -> "IconToggleButtonStyle":
        """Return the framework default, ignoring any theme.

        This is what an icon toggle button renders with before it is mounted,
        and what :meth:`from_theme` falls back to when no Material theme is
        installed.

        Returns:
            The standard icon-toggle style at size ``"s"``.
        """
        return cls.standard()

    @classmethod
    def from_theme(cls, theme: "Theme") -> "IconToggleButtonStyle":
        """Resolve the icon-toggle style from ``theme``.

        Args:
            theme: Theme instance.

        Returns:
            Resolved icon-toggle style.
        """
        from nuiitivet.material.theme.theme_data import MaterialThemeData

        theme_data = theme.extension(MaterialThemeData)
        if theme_data is not None:
            return theme_data.icon_toggle_button_style
        return cls.default()


__all__ = ["ButtonStyle", "IconButtonStyle", "IconToggleButtonStyle"]
