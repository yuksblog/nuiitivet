"""Material Design Basic Dialog implementation.

This module contains the implementation of the Material Design 3 Basic Dialog.
"""

from __future__ import annotations

import logging
from typing import List, Optional, Union, TYPE_CHECKING

from nuiitivet.rendering.padding import PaddingLike
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.layout.column import Column
from nuiitivet.layout.row import Row
from nuiitivet.material.icon import Icon
from nuiitivet.material.styles.dialog_style import DialogStyle
from nuiitivet.material.styles.text_style import TextStyle
from nuiitivet.material.text import Text
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.theme.type_scale import TypeScale
from nuiitivet.observable import ReadOnlyStateProtocol
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box

if TYPE_CHECKING:
    from nuiitivet.material.symbols import Symbol

_logger = logging.getLogger(__name__)


# The narrowest dialog of MD3.
_SURFACE_WIDTH = 280.0


class BasicDialog(ComposableWidget):
    """Material dialog widget (Basic Dialog).

    Displays a modal dialog with optional icon, title, content, and action buttons.
    Follows Material Design 3 dialog guidelines.
    """

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`DialogStyle`'s presets."""
        return {"style": DialogStyle}

    # The box the last build() made; a subclass may have wrapped it.
    _surface: Optional[Box] = None

    def __init__(
        self,
        title: Optional[Union[str, ReadOnlyStateProtocol[str]]] = None,
        message: Optional[Union[str, ReadOnlyStateProtocol[str]]] = None,
        *,
        icon: Optional[
            Union[
                str,
                "Symbol",
                ReadOnlyStateProtocol[str],
                ReadOnlyStateProtocol["Symbol"],
            ]
        ] = None,
        actions: Optional[List[Widget]] = None,
        style: Optional[DialogStyle] = None,
        width: Optional[float] = None,
        padding: PaddingLike = 0,
        key: Optional[str] = None,
    ):
        """Initialize BasicDialog.

        Args:
            title: Title text, or a State of it.
            message: Message text, or a State of it.
            icon: Icon shown above the title: a ``Symbol``, an icon name, or
                a State of either.
            actions: Action widgets, typically ``Button`` with
                ``ButtonStyle.text()``.
            style: Dialog style override; the theme's default when omitted.
            width: Width in dp, the padding included (MD3 range: 280-560).
                Without one, the dialog surface is 280 wide and the padding
                lies around it.
            padding: Insets from the allocated rect to the dialog surface.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(width=None if width is None else float(width), padding=padding, key=key)
        self.title = title
        self.message = message
        self.icon = icon
        self.actions = actions or []
        self._user_style = style

    @property
    def width(self) -> float:
        """The width given to the dialog, or that of its surface when none was."""
        given = self._width_sizing
        return float(given.value) if self._width_declared and given.kind == "fixed" else _SURFACE_WIDTH

    @width.setter
    def width(self, value: float) -> None:
        self.width_sizing = float(value)

    def _apply_width_sizing(self, value: SizingLike) -> None:
        super()._apply_width_sizing(value)
        if self._surface is not None:
            self._surface.width_sizing = self._surface_width()  # type: ignore[assignment]

    def _surface_width(self) -> SizingLike:
        """The width of the surface: all the dialog has once it is given one."""
        return "wt" if self._width_declared else _SURFACE_WIDTH

    @property
    def style(self) -> DialogStyle:
        """Get the resolved dialog style."""
        if self._user_style is not None:
            return self._user_style

        from nuiitivet.theme.theme import Theme
        from nuiitivet.material.theme.theme_data import MaterialThemeData

        theme_data = Theme.of(self).extension(MaterialThemeData)
        if theme_data:
            return theme_data.basic_dialog_style

        return DialogStyle.default()

    def build(self) -> Widget:
        style = self.style

        children: List[Widget] = []

        # 1. Icon
        if self.icon is not None:
            # MD3 Basic Dialog Icon: Secondary Color
            # Create a simple IconStyle override for color
            from nuiitivet.material.styles.icon_style import IconStyle

            # Note: Icon widget takes 'style' which is IconStyle.
            icon_style = IconStyle(color=ColorRole.SECONDARY, default_size=style.icon_size)

            children.append(
                Icon(
                    name=self.icon,
                    style=icon_style,
                )
            )
            children.append(Box(height=style.icon_bottom_gap))

        # 2. Title — MD3 role: Headline Small.
        if self.title is not None:
            title_style = style.title_text_style
            if title_style is None:
                title_style = TextStyle(color=ColorRole.ON_SURFACE)

            children.append(
                Text(
                    label=self.title,
                    style=title_style,
                    type_scale=TypeScale.HEADLINE_SMALL,
                    alignment="center" if self.icon else "start",
                )
            )
            children.append(Box(height=style.title_content_gap))

        # 3. Content — MD3 role: Body Medium.
        if self.message is not None:
            content_style = style.content_text_style
            if content_style is None:
                content_style = TextStyle(color=ColorRole.ON_SURFACE_VARIANT)

            children.append(
                Text(
                    label=self.message,
                    style=content_style,
                    type_scale=TypeScale.BODY_MEDIUM,
                )
            )

        # 4. Actions
        if self.actions:
            children.append(Box(height=style.content_actions_gap))
            children.append(
                Row(
                    children=self.actions,
                    gap=style.actions_gap,
                    main_alignment=style.actions_alignment,
                    padding=style.actions_padding,
                )
            )

        from nuiitivet.material.theme.elevation import elevation_shadows

        _shadows = elevation_shadows(style.elevation)

        self._surface = Box(
            background_color=style.background,
            corner_radius=style.corner_radius,
            padding=style.content_insets,
            width=self._surface_width(),
            shadows=_shadows,
            child=Column(
                children=children,
                gap=0,
                cross_alignment="start",
            ),
        )
        return self._surface
