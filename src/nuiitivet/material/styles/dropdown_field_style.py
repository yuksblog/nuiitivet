"""DropdownField style definitions."""

from __future__ import annotations

from dataclasses import dataclass, field as dataclass_field, replace
from typing import TYPE_CHECKING, Any

from nuiitivet.material.styles.menu_style import MenuStyle
from nuiitivet.material.styles.text_field_style import TextFieldStyle
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.theme.types import ColorSpec

if TYPE_CHECKING:
    from nuiitivet.theme.theme import Theme


@dataclass(frozen=True)
class DropdownFieldStyle:
    """Style for :class:`DropdownField`: its field, its menu, and what only a dropdown has.

    The field is drawn as a :class:`TextField` and the menu as a :class:`Menu`,
    so a dropdown lines up with the text fields and the menus beside it.

    Presets: :meth:`filled`, :meth:`outlined`.

    MD3 reference: ``md.comp.filled-select.*`` / ``md.comp.outlined-select.*``
    for the field. The menu follows the Expressive menu, not the select set's
    menu tokens.
    """

    field: TextFieldStyle = dataclass_field(default_factory=TextFieldStyle.filled)
    menu: MenuStyle = dataclass_field(default_factory=MenuStyle.standard)

    # md.comp.*-select.text-field.focus.trailing-icon.color: the arrow takes
    # the focus colour while the field is focused or its menu is open.
    focused_trailing_icon_color: ColorSpec = ColorRole.PRIMARY

    # No MD3 token: the same gap as the docked date picker's dropdown.
    menu_gap: float = 4.0

    def copy_with(self, **changes: Any) -> "DropdownFieldStyle":
        """Return a copy of this style with the given fields changed.

        Args:
            **changes: Fields to change.

        Returns:
            The new style.
        """
        return replace(self, **changes)

    @classmethod
    def filled(cls) -> "DropdownFieldStyle":
        """Return the filled dropdown: a filled field over the standard menu."""
        return cls(field=TextFieldStyle.filled(), menu=MenuStyle.standard())

    @classmethod
    def outlined(cls) -> "DropdownFieldStyle":
        """Return the outlined dropdown: an outlined field over the standard menu."""
        return cls(field=TextFieldStyle.outlined(), menu=MenuStyle.standard())

    @classmethod
    def default(cls) -> "DropdownFieldStyle":
        """Return the framework default, ignoring any theme.

        This is what a dropdown renders with before it is mounted, and what
        :meth:`from_theme` falls back to when no Material theme is installed.

        Returns:
            The filled dropdown style.
        """
        return cls.filled()

    @classmethod
    def from_theme(cls, theme: "Theme") -> "DropdownFieldStyle":
        """Resolve the default style from the theme's text field and menu styles.

        A theme that restyles its text fields and menus restyles its
        dropdowns with them.

        Args:
            theme: Theme instance.

        Returns:
            The theme's filled text field style over the theme's menu style,
            or :meth:`default` without a Material theme.
        """
        from nuiitivet.material.theme.theme_data import MaterialThemeData

        theme_data = theme.extension(MaterialThemeData)
        if theme_data is None:
            return cls.default()
        return cls(field=theme_data.filled_text_field_style, menu=theme_data.menu_style)


__all__ = ["DropdownFieldStyle"]
