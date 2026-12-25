"""nuiitivet core package.

This module is the single source of truth for all public *core* symbols
(layout, widgets, state management, theming, animation, modifiers, ...).

Applications should not import from this package directly. Instead they pick a
UI design system root — currently only :mod:`nuiitivet.material` — which
re-exports everything here plus its own widgets::

    import nuiitivet.material as nv

    nv.Column(...)   # core symbol, re-exported here
    nv.Button(...)   # material symbol

That single import is the whole supported surface.
Reaching into the internal modules below (``nuiitivet.layout.column``,
``nuiitivet.widgeting.widget``, ...) is unsupported and may break without notice.

The matplotlib widgets, the names in ``_LAZY_EXPORTS``, are imported on first
access, so that importing this package does not import matplotlib.
"""

import importlib as _importlib
import typing as _typing

if _typing.TYPE_CHECKING:
    from nuiitivet.matplotlib.controller import MatplotlibController
    from nuiitivet.matplotlib.figure import MatplotlibFigure

# Layout
from nuiitivet.layout.column import Column
from nuiitivet.layout.row import Row
from nuiitivet.layout.stack import Stack, StackItem
from nuiitivet.layout.container import Container
from nuiitivet.layout.flow import Flow
from nuiitivet.layout.uniform_flow import UniformFlow
from nuiitivet.layout.grid import Grid, GridItem
from nuiitivet.layout.spacer import Spacer
from nuiitivet.layout.cross_aligned import CrossAligned
from nuiitivet.layout.deck import Deck
from nuiitivet.layout.slot import Slot
from nuiitivet.layout.collapsible import Collapsible
from nuiitivet.layout.scrollable import VerticalScrollable, HorizontalScrollable
from nuiitivet.layout.for_each import ForEach
from nuiitivet.scrolling import (
    ScrollableStyle,
    ScrollbarBehavior,
    ScrollbarStyle,
    ScrollController,
    ScrollDirection,
    ScrollPhysics,
)
from nuiitivet.menubar import (
    MenuBar,
    MenuBarArea,
    MenuBarStyle,
    MenuBarThemeData,
)
from nuiitivet.menus import MenuEntry, MenuRole

# Primitives / Widgets
from nuiitivet.rendering.sizing import Sizing, SizingKind, SizingLike
from nuiitivet.widgeting.widget import Widget, ComposableWidget
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.image import Image
from nuiitivet.rendering.raster import Raster
from nuiitivet.widgets.raster_surface import RasterSurface

# Input filters (rules applied to text as the user types it)
from nuiitivet.widgets.input_filter import (
    InputFilter,
    InputFilterLike,
    allow,
    deny,
    digits_only,
    matching,
    max_length,
)

# Geometry (container-scoped measured size)
from nuiitivet.layout.geometry import Geometry, GeometryProxy
from nuiitivet.rendering.size import Size
from nuiitivet.rendering.shadow import Shadow

# Navigation
from nuiitivet.navigation import Navigator, NavigatorProtocol
from nuiitivet.transition import Transitions

# Overlay
from nuiitivet.overlay import (
    OverlayAware,
    OverlayDismissReason,
    OverlayHandle,
    OverlayPosition,
    OverlayProtocol,
    OverlayResult,
)

# State Management
from nuiitivet.observable import (
    CancelToken,
    Clock,
    ClockCallback,
    State,
    Topic,
    batch,
    combine,
    same_object,
)
from nuiitivet.observable.clocks import Clocks
from nuiitivet.widgeting.view_model import ViewModel
from nuiitivet.remote import RemoteError, WriteOnlyState, server, server_only, worker

# Input (keyboard-modifier masks for ``on_key`` / ``on_key_up`` handlers and
# backend-neutral pointer button codes for ``PointerEvent.button``)
from nuiitivet.input.codes import (
    BUTTON_LEFT,
    BUTTON_MIDDLE,
    BUTTON_RIGHT,
    MOD_ACCEL,
    MOD_ALT,
    MOD_CTRL,
    MOD_META,
    MOD_SHIFT,
)
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.input.events import FileDropEvent
from nuiitivet.input.pointer import PointerEvent, PointerEventType, PointerType
from nuiitivet.input.shortcut import Shortcut, ShortcutBinding, ShortcutScope

# Second argument of every ``on_focus_change`` callback -- ``focusable()`` and
# the text inputs alike -- so it belongs to the public surface with them.
from nuiitivet.widgets.interaction import FocusSource
from nuiitivet.widgets.semantics import SemanticsRole

# Theme
from nuiitivet.theme.theme import Theme
from nuiitivet.theme.type_scale import TypeScale, TypeScaleToken
from nuiitivet.theme.manager import ThemeManager
from nuiitivet.theme.types import ThemeExtension

# Animation
from nuiitivet.animation import (
    Animatable,
    Motion,
    LinearMotion,
    BezierMotion,
    SpringMotion,
)
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import (
    FadePattern,
    SlidePattern,
    ScalePattern,
    FractionalSlidePattern,
)

# Modifiers (exposed flat: ``nv.background(...)``, ``nv.corner_radius(...)``, ...)
from nuiitivet.modifiers import (
    absorb_pointer,
    background,
    block_focus_traversal,
    block_pointer,
    border,
    clickable,
    clip,
    context_menu,
    corner_radius,
    cursor,
    defer_pointer,
    drop_target,
    focusable,
    hoverable,
    key_shortcut,
    popup,
    on_intent,
    on_mount,
    on_size_changed,
    on_unmount,
    opacity,
    overlay_obstacle,
    passthrough_pointer,
    pointer_input,
    pop_guard,
    rotate,
    scale,
    semantics,
    shadows,
    stick,
    tooltip,
    translate,
    visible,
)

# Platform services
from nuiitivet.platform.desktop import Desktop
from nuiitivet.platform.file_dialog import FileDialog, FileDialogError
from nuiitivet.platform.tray import TrayIcon

# Window / runtime
from nuiitivet.runtime.app import AppScope, ExitPolicy
from nuiitivet.runtime.chrome import OSChrome, CustomChrome, Border
from nuiitivet.runtime.protocols import AppProtocol, WindowProtocol
from nuiitivet.runtime.window import Window, WindowScope
from nuiitivet.runtime.window_sizing import (
    WindowPosition,
    WindowPositionLike,
    WindowSizing,
    WindowSizingLike,
)

# Configuration
from nuiitivet.rendering.fonts import Fonts
from nuiitivet.runtime.renderer import RendererError, RendererMode

__all__: list[str] = [
    # Layout
    "Column",
    "Row",
    "Stack",
    "StackItem",
    "Container",
    "Flow",
    "UniformFlow",
    "Grid",
    "GridItem",
    "Spacer",
    "CrossAligned",
    "Deck",
    "Slot",
    "Collapsible",
    "VerticalScrollable",
    "HorizontalScrollable",
    "ScrollableStyle",
    "ScrollbarBehavior",
    "ScrollbarStyle",
    "ScrollController",
    "ScrollDirection",
    "ScrollPhysics",
    "MenuBar",
    "MenuBarArea",
    "MenuEntry",
    "MenuRole",
    "MenuBarStyle",
    "MenuBarThemeData",
    "ForEach",
    # Primitives / Widgets
    "Shadow",
    "Sizing",
    "SizingKind",
    "SizingLike",
    "Widget",
    "ComposableWidget",
    "Box",
    "Image",
    "Raster",
    "RasterSurface",
    "MatplotlibFigure",
    "MatplotlibController",
    # Input filters
    "InputFilter",
    "InputFilterLike",
    "allow",
    "deny",
    "digits_only",
    "matching",
    "max_length",
    # Geometry
    "Geometry",
    "GeometryProxy",
    "Size",
    # Navigation
    "Navigator",
    "NavigatorProtocol",
    "Transitions",
    # Overlay
    "OverlayAware",
    "OverlayDismissReason",
    "OverlayHandle",
    "OverlayPosition",
    "OverlayProtocol",
    "OverlayResult",
    # State Management
    "State",
    "Topic",
    "ViewModel",
    "CancelToken",
    "batch",
    "combine",
    "same_object",
    "Clock",
    "ClockCallback",
    "Clocks",
    "RemoteError",
    "WriteOnlyState",
    "server",
    "server_only",
    "worker",
    # Theme
    "Theme",
    "TypeScale",
    "TypeScaleToken",
    "ThemeManager",
    "ThemeExtension",
    # Animation
    "Animatable",
    "Motion",
    "LinearMotion",
    "BezierMotion",
    "SpringMotion",
    "TransitionDefinition",
    "FadePattern",
    "SlidePattern",
    "ScalePattern",
    "FractionalSlidePattern",
    # Modifiers
    "absorb_pointer",
    "background",
    "block_focus_traversal",
    "block_pointer",
    "border",
    "clickable",
    "clip",
    "context_menu",
    "corner_radius",
    "cursor",
    "defer_pointer",
    "drop_target",
    "focusable",
    "hoverable",
    "key_shortcut",
    "popup",
    "on_intent",
    "on_mount",
    "on_size_changed",
    "on_unmount",
    "opacity",
    "overlay_obstacle",
    "passthrough_pointer",
    "pointer_input",
    "pop_guard",
    "rotate",
    "scale",
    "semantics",
    "shadows",
    "stick",
    "tooltip",
    "translate",
    "visible",
    # Input
    "MOD_SHIFT",
    "MOD_CTRL",
    "MOD_ALT",
    "MOD_META",
    "MOD_ACCEL",
    "BUTTON_LEFT",
    "BUTTON_MIDDLE",
    "BUTTON_RIGHT",
    "FileDropEvent",
    "FocusSource",
    "MouseCursor",
    "PointerEvent",
    "PointerEventType",
    "PointerType",
    "SemanticsRole",
    "Shortcut",
    "ShortcutBinding",
    "ShortcutScope",
    # Platform services
    "Desktop",
    "FileDialog",
    "FileDialogError",
    "TrayIcon",
    # Window / runtime
    "AppProtocol",
    "AppScope",
    "ExitPolicy",
    "Window",
    "WindowPosition",
    "WindowPositionLike",
    "WindowProtocol",
    "WindowScope",
    "WindowSizing",
    "WindowSizingLike",
    "OSChrome",
    "CustomChrome",
    "Border",
    # Configuration
    "Fonts",
    "RendererError",
    "RendererMode",
]

# Names in ``__all__`` that the first access imports: the name and its module.
_LAZY_EXPORTS: dict[str, str] = {
    "MatplotlibFigure": "nuiitivet.matplotlib.figure",
    "MatplotlibController": "nuiitivet.matplotlib.controller",
}


# Hidden from a type checker, which would read every name it does not know as
# this function's ``object``.
if not _typing.TYPE_CHECKING:

    def __getattr__(name: str) -> object:
        """Import a name of ``_LAZY_EXPORTS`` on its first access, and keep it."""
        module_name = _LAZY_EXPORTS.get(name)
        if module_name is None:
            raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
        value = getattr(_importlib.import_module(module_name), name)
        globals()[name] = value
        return value


def __dir__() -> list[str]:
    """List the bound names and the names of ``_LAZY_EXPORTS``."""
    return sorted(set(globals()) | set(_LAZY_EXPORTS))
