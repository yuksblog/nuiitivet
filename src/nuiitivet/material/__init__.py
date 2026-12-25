"""Material design system root.

This is the single public import root for Material apps. It re-exports every
core symbol from :mod:`nuiitivet` *and* adds the Material widgets/styles, so a
single import gives access to everything::

    import nuiitivet.material as nv

    nv.Column(...)   # core symbol
    nv.Button(...)   # material symbol

Deep imports (``nuiitivet.material.buttons``, ``nuiitivet.material.styles.*``,
...) are internal and unsupported.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

import nuiitivet as _core

# The core root's names, but those Material binds to its own object (the keys
# of ``_EXPORTS``) and those the core root binds on first access (its
# ``_LAZY_EXPORTS``). Each is named so that a type checker reads its type. A
# test fails when this list and the core root's ``__all__`` disagree.
from nuiitivet import (  # noqa: F401 — listed by ``__all__.extend(_core.__all__)``, which flake8 does not read
    absorb_pointer,
    allow,
    Animatable,
    AppProtocol,
    AppScope,
    background,
    batch,
    BezierMotion,
    block_focus_traversal,
    block_pointer,
    Border,
    border,
    Box,
    BUTTON_LEFT,
    BUTTON_MIDDLE,
    BUTTON_RIGHT,
    CancelToken,
    clickable,
    clip,
    Clock,
    ClockCallback,
    Clocks,
    Collapsible,
    Column,
    combine,
    ComposableWidget,
    Container,
    context_menu,
    corner_radius,
    CrossAligned,
    cursor,
    CustomChrome,
    Deck,
    defer_pointer,
    deny,
    Desktop,
    digits_only,
    drop_target,
    FadePattern,
    FileDialog,
    FileDialogError,
    FileDropEvent,
    Flow,
    focusable,
    FocusSource,
    Fonts,
    ForEach,
    FractionalSlidePattern,
    Geometry,
    GeometryProxy,
    Grid,
    GridItem,
    HorizontalScrollable,
    hoverable,
    Image,
    InputFilter,
    InputFilterLike,
    key_shortcut,
    LinearMotion,
    matching,
    max_length,
    MenuBar,
    MenuBarArea,
    MenuBarStyle,
    MenuBarThemeData,
    MenuEntry,
    MenuRole,
    MOD_ACCEL,
    MOD_ALT,
    MOD_CTRL,
    MOD_META,
    MOD_SHIFT,
    Motion,
    MouseCursor,
    NavigatorProtocol,
    on_intent,
    on_mount,
    on_size_changed,
    on_unmount,
    opacity,
    OSChrome,
    overlay_obstacle,
    OverlayAware,
    OverlayDismissReason,
    OverlayHandle,
    OverlayPosition,
    OverlayResult,
    passthrough_pointer,
    pointer_input,
    PointerEvent,
    PointerEventType,
    PointerType,
    pop_guard,
    popup,
    Raster,
    RasterSurface,
    RemoteError,
    RendererError,
    RendererMode,
    rotate,
    Row,
    same_object,
    scale,
    ScalePattern,
    ScrollableStyle,
    ScrollbarBehavior,
    ScrollbarStyle,
    ScrollController,
    ScrollDirection,
    ScrollPhysics,
    semantics,
    SemanticsRole,
    server,
    server_only,
    Shadow,
    shadows,
    Shortcut,
    ShortcutBinding,
    ShortcutScope,
    Size,
    Sizing,
    SizingKind,
    SizingLike,
    SlidePattern,
    Slot,
    Spacer,
    SpringMotion,
    Stack,
    StackItem,
    State,
    stick,
    Theme,
    ThemeExtension,
    ThemeManager,
    tooltip,
    Topic,
    TransitionDefinition,
    Transitions,
    translate,
    TrayIcon,
    TypeScale,
    TypeScaleToken,
    UniformFlow,
    VerticalScrollable,
    ViewModel,
    visible,
    Widget,
    WindowPosition,
    WindowPositionLike,
    WindowProtocol,
    WindowScope,
    WindowSizing,
    WindowSizingLike,
    worker,
    WriteOnlyState,
)

if TYPE_CHECKING:
    from nuiitivet import MatplotlibController, MatplotlibFigure  # noqa: F401
    from .badge import LargeBadge, SmallBadge
    from .app import ExitPolicy  # noqa: F401
    from .app import MaterialApp as App
    from .window import MaterialWindow as Window  # noqa: F401
    from .divider import HorizontalDivider, VerticalDivider
    from .buttons import (
        Button,
        ExtendedFab,
        Fab,
        IconButton,
        IconToggleButton,
        ToggleButton,
    )
    from .styles.button_style import ButtonStyle, IconButtonStyle, IconToggleButtonStyle
    from .styles.button_size import ButtonSize, FabSize
    from .styles.fab_style import FabStyle
    from .styles.toggle_button_style import ToggleButtonStyle
    from .card import Card
    from .styles.card_style import CardStyle
    from .chip import AssistChip, FilterChip, InputChip, SuggestionChip
    from .dialogs import BasicDialog
    from .loading_indicator import LoadingIndicator
    from .progress_indicators import (
        CircularProgressIndicator,
        IndeterminateCircularProgressIndicator,
        IndeterminateLinearProgressIndicator,
        LinearProgressIndicator,
    )
    from .lists import (
        ExpandableListItem,
        ListAvatar,
        ListGroup,
        ListImage,
        ListItem,
        MultiSelection,
        SingleSelection,
    )
    from .menu import Menu, MenuDivider, MenuItem, SubMenuItem
    from .fab_menu import FabMenu, FabMenuItem
    from .intents import LoadingIntent
    from .icon import Icon
    from .navigation_rail import NavigationRail, RailItem
    from .selection_controls import Checkbox, RadioButton, Switch
    from .slider import (
        HorizontalCenteredSlider,
        HorizontalRangeSlider,
        HorizontalSlider,
        VerticalCenteredSlider,
        VerticalRangeSlider,
        VerticalSlider,
    )
    from .symbols import Symbol, Symbols
    from .text_fields import TextField
    from .styles.text_field_style import TextFieldStyle
    from .dropdown_field import DropdownField, DropdownOption
    from .styles.dropdown_field_style import DropdownFieldStyle
    from .search import DockedSearchBar, SearchBar
    from .styles.search_bar_style import DockedSearchBarStyle, SearchBarStyle
    from .styles.text_style import TextStyle
    from .styles.icon_style import IconStyle
    from .styles.divider_style import DividerStyle
    from .styles.toolbar_style import ToolbarStyle
    from .styles.badge_style import LargeBadgeStyle, SmallBadgeStyle
    from .styles.checkbox_style import CheckboxStyle
    from .styles.chip_style import ChipStyle
    from .styles.dialog_style import DialogStyle
    from .styles.loading_indicator_style import LoadingIndicatorStyle
    from .shapes import MaterialShapeId
    from .styles.list_item_style import ListItemStyle
    from .styles.list_style import ListStyle
    from .styles.menu_style import MenuStyle
    from .styles.navigation_rail_style import NavigationRailStyle
    from .styles.radio_button_style import RadioButtonStyle
    from .styles.slider_style import SliderStyle
    from .styles.snackbar_style import SnackbarStyle
    from .styles.switch_style import SwitchStyle
    from .styles.tooltip_style import RichTooltipStyle, TooltipStyle
    from .styles.progress_indicator_style import (
        CircularProgressIndicatorStyle,
        LinearProgressIndicatorStyle,
    )
    from .snackbar import Snackbar
    from .intents import BasicDialogIntent
    from .theme.color_role import ColorRole
    from .theme.elevation import elevation_shadows
    from .theme.form_factor import FormFactor
    from .theme.scheme_variant import SchemeSpec, SchemeVariant
    from .text import Text
    from .navigator import MaterialNavigator as Navigator  # noqa: F401
    from .overlay import MaterialOverlay as Overlay
    from .overlay import WhileLoading
    from .protocols import MaterialOverlayProtocol as OverlayProtocol  # noqa: F401
    from .theme.material_theme import MaterialThemeFactory as ThemeFactory
    from .toolbar import DockedToolbar, HorizontalFloatingToolbar, VerticalFloatingToolbar
    from .tooltip_widgets import Tooltip, RichTooltip
    from .styles.sheet_style import SideSheetStyle, BottomSheetStyle, StandardSideSheetStyle
    from .sheet import SideSheet, BottomSheet, StandardSideSheet
    from .button_group import (
        GroupButton,
        GroupToggleButton,
        ButtonGroupPosition,
        StandardButtonGroup,
        ConnectedButtonGroup,
    )
    from .styles.button_group_style import (
        StandardButtonGroupStyle,
        ConnectedButtonGroupStyle,
    )
    from .split_button import SplitButton
    from .styles.split_button_style import SplitButtonStyle
    from .transition_spec import MaterialTransitions, MaterialTransitionSpec
    from .transitions import FadeIn, FadeOut, ScaleIn, ScaleOut, SlideInVertically, SlideOutVertically
    from .date_picker import (
        DatePicker,
        DockedDatePicker,
        ModalDatePicker,
        ModalDateRangePicker,
        ModalDateInput,
    )
    from .date_format import (
        DateFormat,
        DEFAULT_DATE_FORMAT,
        parse_date,
        format_date,
        is_date,
    )
    from .calendar_labels import (
        CalendarLabels,
        DEFAULT_CALENDAR_LABELS,
    )
    from .styles.date_picker_style import (
        DatePickerStyle,
        DockedDatePickerStyle,
        ModalDatePickerStyle,
        ModalDateRangePickerStyle,
        ModalDateInputStyle,
    )

# mypy reads the core root's names from this import, and pyright from
# ``__all__.extend(_core.__all__)`` below; neither reads the other's form.
if TYPE_CHECKING:
    from nuiitivet import __all__ as __all__

# The names the API reference lists on Material's page: Material's own, and
# the image and chart widgets of the core root. It reads no other form.
__all__ = [  # noqa: F811
    "App",
    "Window",
    "ExitPolicy",
    "ThemeFactory",
    "SmallBadge",
    "LargeBadge",
    "HorizontalDivider",
    "VerticalDivider",
    "Text",
    "Icon",
    "Symbols",
    "Symbol",
    "Checkbox",
    "RadioButton",
    "Switch",
    "HorizontalSlider",
    "VerticalSlider",
    "HorizontalCenteredSlider",
    "VerticalCenteredSlider",
    "HorizontalRangeSlider",
    "VerticalRangeSlider",
    "Card",
    "CardStyle",
    "AssistChip",
    "FilterChip",
    "InputChip",
    "SuggestionChip",
    "Button",
    "ToggleButton",
    "Fab",
    "ExtendedFab",
    "FabMenu",
    "FabMenuItem",
    "IconButton",
    "IconToggleButton",
    "ButtonStyle",
    "ToggleButtonStyle",
    "IconButtonStyle",
    "IconToggleButtonStyle",
    "ButtonSize",
    "FabStyle",
    "FabSize",
    "TextField",
    "TextFieldStyle",
    "DropdownField",
    "DropdownOption",
    "DropdownFieldStyle",
    "SearchBar",
    "DockedSearchBar",
    "SearchBarStyle",
    "DockedSearchBarStyle",
    "TextStyle",
    "IconStyle",
    "DividerStyle",
    "ToolbarStyle",
    "SmallBadgeStyle",
    "LargeBadgeStyle",
    "CheckboxStyle",
    "ChipStyle",
    "DialogStyle",
    "LoadingIndicatorStyle",
    "MaterialShapeId",
    "ListItemStyle",
    "ListStyle",
    "MenuStyle",
    "NavigationRailStyle",
    "RadioButtonStyle",
    "SliderStyle",
    "SnackbarStyle",
    "SwitchStyle",
    "TooltipStyle",
    "RichTooltipStyle",
    "CircularProgressIndicatorStyle",
    "LinearProgressIndicatorStyle",
    "Snackbar",
    "BasicDialogIntent",
    "ColorRole",
    "elevation_shadows",
    "FormFactor",
    "SchemeSpec",
    "SchemeVariant",
    "NavigationRail",
    "RailItem",
    "Navigator",
    "Overlay",
    "OverlayProtocol",
    "WhileLoading",
    "BasicDialog",
    "LoadingIndicator",
    "LinearProgressIndicator",
    "IndeterminateLinearProgressIndicator",
    "CircularProgressIndicator",
    "IndeterminateCircularProgressIndicator",
    "ExpandableListItem",
    "ListAvatar",
    "ListGroup",
    "ListImage",
    "ListItem",
    "MultiSelection",
    "SingleSelection",
    "Menu",
    "MenuDivider",
    "MenuItem",
    "SubMenuItem",
    "LoadingIntent",
    "DockedToolbar",
    "HorizontalFloatingToolbar",
    "VerticalFloatingToolbar",
    "Tooltip",
    "RichTooltip",
    "MaterialTransitions",
    "MaterialTransitionSpec",
    "SideSheetStyle",
    "BottomSheetStyle",
    "StandardSideSheetStyle",
    "SideSheet",
    "BottomSheet",
    "StandardSideSheet",
    "GroupButton",
    "GroupToggleButton",
    "ButtonGroupPosition",
    "StandardButtonGroupStyle",
    "ConnectedButtonGroupStyle",
    "StandardButtonGroup",
    "ConnectedButtonGroup",
    "SplitButton",
    "SplitButtonStyle",
    "DatePicker",
    "DockedDatePicker",
    "ModalDatePicker",
    "ModalDateRangePicker",
    "ModalDateInput",
    "DatePickerStyle",
    "DockedDatePickerStyle",
    "ModalDatePickerStyle",
    "ModalDateRangePickerStyle",
    "ModalDateInputStyle",
    "DateFormat",
    "DEFAULT_DATE_FORMAT",
    "parse_date",
    "format_date",
    "is_date",
    "CalendarLabels",
    "DEFAULT_CALENDAR_LABELS",
    "FadeIn",
    "FadeOut",
    "ScaleIn",
    "ScaleOut",
    "SlideInVertically",
    "SlideOutVertically",
    "Image",
    "Raster",
    "RasterSurface",
    "MatplotlibFigure",
    "MatplotlibController",
]
# At run time each name is listed once.
if TYPE_CHECKING:
    __all__.extend(_core.__all__)
else:
    __all__.extend([name for name in _core.__all__ if name not in __all__])


_EXPORTS: dict[str, tuple[str, str]] = {
    "App": ("app", "MaterialApp"),
    "Window": ("window", "MaterialWindow"),
    "ExitPolicy": ("app", "ExitPolicy"),
    "ThemeFactory": ("theme", "MaterialThemeFactory"),
    "SmallBadge": ("badge", "SmallBadge"),
    "LargeBadge": ("badge", "LargeBadge"),
    "HorizontalDivider": ("divider", "HorizontalDivider"),
    "VerticalDivider": ("divider", "VerticalDivider"),
    "Text": ("text", "Text"),
    "Icon": ("icon", "Icon"),
    "Symbols": ("symbols", "Symbols"),
    "Symbol": ("symbols", "Symbol"),
    "Checkbox": ("selection_controls", "Checkbox"),
    "RadioButton": ("selection_controls", "RadioButton"),
    "Switch": ("selection_controls", "Switch"),
    "HorizontalSlider": ("slider", "HorizontalSlider"),
    "VerticalSlider": ("slider", "VerticalSlider"),
    "HorizontalCenteredSlider": ("slider", "HorizontalCenteredSlider"),
    "VerticalCenteredSlider": ("slider", "VerticalCenteredSlider"),
    "HorizontalRangeSlider": ("slider", "HorizontalRangeSlider"),
    "VerticalRangeSlider": ("slider", "VerticalRangeSlider"),
    "Card": ("card", "Card"),
    "CardStyle": ("styles.card_style", "CardStyle"),
    "AssistChip": ("chip", "AssistChip"),
    "FilterChip": ("chip", "FilterChip"),
    "InputChip": ("chip", "InputChip"),
    "SuggestionChip": ("chip", "SuggestionChip"),
    "Button": ("buttons", "Button"),
    "ToggleButton": ("buttons", "ToggleButton"),
    "Fab": ("buttons", "Fab"),
    "ExtendedFab": ("buttons", "ExtendedFab"),
    "FabMenu": ("fab_menu", "FabMenu"),
    "FabMenuItem": ("fab_menu", "FabMenuItem"),
    "IconButton": ("buttons", "IconButton"),
    "IconToggleButton": ("buttons", "IconToggleButton"),
    "ButtonStyle": ("styles.button_style", "ButtonStyle"),
    "IconButtonStyle": ("styles.button_style", "IconButtonStyle"),
    "IconToggleButtonStyle": ("styles.button_style", "IconToggleButtonStyle"),
    "ToggleButtonStyle": ("styles.toggle_button_style", "ToggleButtonStyle"),
    "ButtonSize": ("styles.button_size", "ButtonSize"),
    "FabStyle": ("styles.fab_style", "FabStyle"),
    "FabSize": ("styles.button_size", "FabSize"),
    "TextField": ("text_fields", "TextField"),
    "TextFieldStyle": ("styles.text_field_style", "TextFieldStyle"),
    "DropdownField": ("dropdown_field", "DropdownField"),
    "DropdownOption": ("dropdown_field", "DropdownOption"),
    "DropdownFieldStyle": ("styles.dropdown_field_style", "DropdownFieldStyle"),
    "SearchBar": ("search", "SearchBar"),
    "DockedSearchBar": ("search", "DockedSearchBar"),
    "SearchBarStyle": ("styles.search_bar_style", "SearchBarStyle"),
    "DockedSearchBarStyle": ("styles.search_bar_style", "DockedSearchBarStyle"),
    "TextStyle": ("styles.text_style", "TextStyle"),
    "IconStyle": ("styles.icon_style", "IconStyle"),
    "DividerStyle": ("styles.divider_style", "DividerStyle"),
    "ToolbarStyle": ("styles.toolbar_style", "ToolbarStyle"),
    "SmallBadgeStyle": ("styles.badge_style", "SmallBadgeStyle"),
    "LargeBadgeStyle": ("styles.badge_style", "LargeBadgeStyle"),
    "CheckboxStyle": ("styles.checkbox_style", "CheckboxStyle"),
    "ChipStyle": ("styles.chip_style", "ChipStyle"),
    "DialogStyle": ("styles.dialog_style", "DialogStyle"),
    "LoadingIndicatorStyle": ("styles.loading_indicator_style", "LoadingIndicatorStyle"),
    "MaterialShapeId": ("shapes", "MaterialShapeId"),
    "ListItemStyle": ("styles.list_item_style", "ListItemStyle"),
    "ListStyle": ("styles.list_style", "ListStyle"),
    "MenuStyle": ("styles.menu_style", "MenuStyle"),
    "NavigationRailStyle": ("styles.navigation_rail_style", "NavigationRailStyle"),
    "RadioButtonStyle": ("styles.radio_button_style", "RadioButtonStyle"),
    "SliderStyle": ("styles.slider_style", "SliderStyle"),
    "SnackbarStyle": ("styles.snackbar_style", "SnackbarStyle"),
    "SwitchStyle": ("styles.switch_style", "SwitchStyle"),
    "TooltipStyle": ("styles.tooltip_style", "TooltipStyle"),
    "RichTooltipStyle": ("styles.tooltip_style", "RichTooltipStyle"),
    "CircularProgressIndicatorStyle": ("styles.progress_indicator_style", "CircularProgressIndicatorStyle"),
    "LinearProgressIndicatorStyle": ("styles.progress_indicator_style", "LinearProgressIndicatorStyle"),
    "Snackbar": ("snackbar", "Snackbar"),
    "BasicDialogIntent": ("intents", "BasicDialogIntent"),
    "ColorRole": ("theme.color_role", "ColorRole"),
    "elevation_shadows": ("theme.elevation", "elevation_shadows"),
    "FormFactor": ("theme.form_factor", "FormFactor"),
    "SchemeSpec": ("theme.scheme_variant", "SchemeSpec"),
    "SchemeVariant": ("theme.scheme_variant", "SchemeVariant"),
    "NavigationRail": ("navigation_rail", "NavigationRail"),
    "RailItem": ("navigation_rail", "RailItem"),
    "Navigator": ("navigator", "MaterialNavigator"),
    "Overlay": ("overlay", "MaterialOverlay"),
    "OverlayProtocol": ("protocols", "MaterialOverlayProtocol"),
    "WhileLoading": ("overlay", "WhileLoading"),
    "BasicDialog": ("dialogs", "BasicDialog"),
    "LoadingIndicator": ("loading_indicator", "LoadingIndicator"),
    "LinearProgressIndicator": ("progress_indicators", "LinearProgressIndicator"),
    "IndeterminateLinearProgressIndicator": ("progress_indicators", "IndeterminateLinearProgressIndicator"),
    "CircularProgressIndicator": ("progress_indicators", "CircularProgressIndicator"),
    "IndeterminateCircularProgressIndicator": ("progress_indicators", "IndeterminateCircularProgressIndicator"),
    "ExpandableListItem": ("lists", "ExpandableListItem"),
    "ListAvatar": ("lists", "ListAvatar"),
    "ListGroup": ("lists", "ListGroup"),
    "ListImage": ("lists", "ListImage"),
    "ListItem": ("lists", "ListItem"),
    "MultiSelection": ("lists", "MultiSelection"),
    "SingleSelection": ("lists", "SingleSelection"),
    "Menu": ("menu", "Menu"),
    "MenuDivider": ("menu", "MenuDivider"),
    "MenuItem": ("menu", "MenuItem"),
    "SubMenuItem": ("menu", "SubMenuItem"),
    "LoadingIntent": ("intents", "LoadingIntent"),
    "DockedToolbar": ("toolbar", "DockedToolbar"),
    "HorizontalFloatingToolbar": ("toolbar", "HorizontalFloatingToolbar"),
    "VerticalFloatingToolbar": ("toolbar", "VerticalFloatingToolbar"),
    "Tooltip": ("tooltip_widgets", "Tooltip"),
    "RichTooltip": ("tooltip_widgets", "RichTooltip"),
    "MaterialTransitions": ("transition_spec", "MaterialTransitions"),
    "MaterialTransitionSpec": ("transition_spec", "MaterialTransitionSpec"),
    "SideSheetStyle": ("styles.sheet_style", "SideSheetStyle"),
    "BottomSheetStyle": ("styles.sheet_style", "BottomSheetStyle"),
    "StandardSideSheetStyle": ("styles.sheet_style", "StandardSideSheetStyle"),
    "SideSheet": ("sheet", "SideSheet"),
    "BottomSheet": ("sheet", "BottomSheet"),
    "StandardSideSheet": ("sheet", "StandardSideSheet"),
    "GroupButton": ("button_group", "GroupButton"),
    "GroupToggleButton": ("button_group", "GroupToggleButton"),
    "ButtonGroupPosition": ("button_group", "ButtonGroupPosition"),
    "StandardButtonGroupStyle": ("styles.button_group_style", "StandardButtonGroupStyle"),
    "ConnectedButtonGroupStyle": ("styles.button_group_style", "ConnectedButtonGroupStyle"),
    "StandardButtonGroup": ("button_group", "StandardButtonGroup"),
    "ConnectedButtonGroup": ("button_group", "ConnectedButtonGroup"),
    "SplitButton": ("split_button", "SplitButton"),
    "SplitButtonStyle": ("styles.split_button_style", "SplitButtonStyle"),
    "DatePicker": ("date_picker", "DatePicker"),
    "DockedDatePicker": ("date_picker", "DockedDatePicker"),
    "ModalDatePicker": ("date_picker", "ModalDatePicker"),
    "ModalDateRangePicker": ("date_picker", "ModalDateRangePicker"),
    "ModalDateInput": ("date_picker", "ModalDateInput"),
    "DatePickerStyle": ("styles.date_picker_style", "DatePickerStyle"),
    "DockedDatePickerStyle": ("styles.date_picker_style", "DockedDatePickerStyle"),
    "ModalDatePickerStyle": ("styles.date_picker_style", "ModalDatePickerStyle"),
    "ModalDateRangePickerStyle": ("styles.date_picker_style", "ModalDateRangePickerStyle"),
    "ModalDateInputStyle": ("styles.date_picker_style", "ModalDateInputStyle"),
    "DateFormat": ("date_format", "DateFormat"),
    "DEFAULT_DATE_FORMAT": ("date_format", "DEFAULT_DATE_FORMAT"),
    "parse_date": ("date_format", "parse_date"),
    "format_date": ("date_format", "format_date"),
    "is_date": ("date_format", "is_date"),
    "CalendarLabels": ("calendar_labels", "CalendarLabels"),
    "DEFAULT_CALENDAR_LABELS": ("calendar_labels", "DEFAULT_CALENDAR_LABELS"),
    "FadeIn": ("transitions", "FadeIn"),
    "FadeOut": ("transitions", "FadeOut"),
    "ScaleIn": ("transitions", "ScaleIn"),
    "ScaleOut": ("transitions", "ScaleOut"),
    "SlideInVertically": ("transitions", "SlideInVertically"),
    "SlideOutVertically": ("transitions", "SlideOutVertically"),
}


# Names the core root binds on first access are read from it on first access
# here too, so that importing this package does not import matplotlib.
_CORE_LAZY_EXPORTS: frozenset[str] = frozenset(_core._LAZY_EXPORTS.keys() - _EXPORTS.keys())

del _core


# Hidden from a type checker, which would read every name it does not know as
# this function's ``Any``.
if not TYPE_CHECKING:

    def __getattr__(name: str) -> Any:
        if name in _CORE_LAZY_EXPORTS:
            return getattr(importlib.import_module("nuiitivet"), name)
        spec = _EXPORTS.get(name)
        if spec is None:
            raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
        module_name, attr_name = spec
        return getattr(importlib.import_module(f"{__name__}.{module_name}"), attr_name)


def __dir__() -> list[str]:
    return sorted(set(globals()) | _EXPORTS.keys() | _CORE_LAZY_EXPORTS)
