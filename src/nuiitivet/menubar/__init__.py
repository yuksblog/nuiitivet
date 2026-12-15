"""Application menu bar: declarative model, styling, and placement.

The menu bar is registered on a window (``Window(menu=nv.MenuBar([...]))``) as
plain declarative data, rendered as an in-app bar below the chrome (or at a
user-placed :class:`MenuBarArea`), or as the macOS global menu bar.
"""

from .model import MenuBar
from .slots import MenuBarArea
from .style import MenuBarStyle
from .theme_data import MenuBarThemeData

__all__ = [
    "MenuBar",
    "MenuBarArea",
    "MenuBarStyle",
    "MenuBarThemeData",
]
