# Material Widgets

`nuiitivet.material` implements Material Design 3 widgets, with more on the way. This page showcases the available widgets — each with a screenshot and a link to the API reference. Overlay-based widgets (Dialog, BottomSheet, SideSheet, Loading) are covered in [Material Overlay](material_overlay.md). `Image`, `RasterSurface` and `MatplotlibFigure` work the same under any design system and are in [Common Widgets](common_widgets.md).

!!! note "Import convention"
    All widgets shown below are exported from `nuiitivet.material`:

    ```python
    import nuiitivet.material as nv
    ```

---

## Text

Typography component for rendering text with theme-aware styles.

![Text](../../assets/material_widgets_text.png)

[API Reference](../../api/material.md#nuiitivet.material.Text)

---

## Icon

Material Symbols icon component. Specify a symbol name and an optional size.

![Icon](../../assets/material_widgets_icon.png)

[API Reference](../../api/material.md#nuiitivet.material.Icon)

---

## Button

Five M3 button styles — Filled, Tonal, Elevated, Outlined, and Text — plus icon support and disabled state.

![Button](../../assets/material_widgets_button.png)

[API Reference](../../api/material.md#nuiitivet.material.Button)

---

## ToggleButton

Two-state button with selected / unselected appearance. Available in Filled and Outlined styles.

![ToggleButton](../../assets/material_widgets_toggle_button.png)

[API Reference](../../api/material.md#nuiitivet.material.ToggleButton)

---

## IconButton

Compact icon-only buttons in the standard M3 styles, plus a toggle variant.

![IconButton](../../assets/material_widgets_icon_button.png)

[API Reference](../../api/material.md#nuiitivet.material.IconButton)

---

## Fab (Floating Action Button)

Prominent action button. Multiple color variants and three sizes (small / medium / large).

![Fab](../../assets/material_widgets_fab.png)

[API Reference](../../api/material.md#nuiitivet.material.Fab)

---

## ExtendedFab

FAB with a label beside the icon. Toggle its `expanded` `State` to morph between the extended pill and a circular FAB. Available in tonal and solid color variants across all three sizes.

![ExtendedFab](../../assets/material_widgets_extended_fab.png)

[API Reference](../../api/material.md#nuiitivet.material.ExtendedFab)

---

## FabMenu

M3 Expressive FAB menu. A single `is_open` `State` morphs the FAB between its `add` and `close` icons and reveals a stack of labelled `FabMenuItem` actions, dismissed by tapping outside or selecting an action.

![FabMenu](../../assets/material_widgets_fab_menu.png)

API References: [FabMenu](../../api/material.md#nuiitivet.material.FabMenu) ・ [FabMenuItem](../../api/material.md#nuiitivet.material.FabMenuItem)

---

## SplitButton

M3 Expressive split button — a leading action button joined to a trailing button that opens a menu. Available in Filled, Tonal, Elevated, and Outlined styles across sizes XS–L.

![SplitButton](../../assets/material_widgets_split_button.png)

[API Reference](../../api/material.md#nuiitivet.material.SplitButton)

---

## ButtonGroup

Group related actions. `StandardButtonGroup` keeps spacing between buttons; `ConnectedButtonGroup` connects them as a single segmented control.

Pick each button by what a click does. A `GroupButton` runs `on_click` on every
click. A `GroupToggleButton` stays selected until the next click.

![ButtonGroup](../../assets/material_widgets_button_group.png)

API References: [StandardButtonGroup](../../api/material.md#nuiitivet.material.StandardButtonGroup) ・ [ConnectedButtonGroup](../../api/material.md#nuiitivet.material.ConnectedButtonGroup) ・ [GroupButton](../../api/material.md#nuiitivet.material.GroupButton) ・
[GroupToggleButton](../../api/material.md#nuiitivet.material.GroupToggleButton)

---

## Selection Controls

`Checkbox`, `RadioButton` (typically grouped via `RadioGroup`), and `Switch` for boolean / single-select input.

![Selection Controls](../../assets/material_widgets_selection_controls.png)

API References: [Checkbox](../../api/material.md#nuiitivet.material.Checkbox) ・ [RadioButton](../../api/material.md#nuiitivet.material.RadioButton) ・ [Switch](../../api/material.md#nuiitivet.material.Switch)

---

## Slider

Numeric input, split by axis. `HorizontalSlider` / `VerticalSlider` select a value in a range, the `*CenteredSlider` variants are anchored at zero, and the `*RangeSlider` variants select a min/max pair. Horizontal variants are sized with `width`; vertical variants with `height`.

![Slider](../../assets/material_widgets_slider.png)

A `State` passed as `value` receives every move of the handle. `on_change_end`
runs once when the user lets go, and after each arrow key. A value something
else owns, such as a device setting, takes
`HorizontalSlider.deferred(value, on_commit=...)`.

A `State` passed as `min_value` or `max_value` moves the range while the slider
is on screen. A value outside the new range is drawn at the nearest end of the
track. The slider writes nothing to the value, and calls no `on_change`, until
the user moves the handle.

API References: [HorizontalSlider](../../api/material.md#nuiitivet.material.HorizontalSlider) ・ [VerticalSlider](../../api/material.md#nuiitivet.material.VerticalSlider) ・ [HorizontalCenteredSlider](../../api/material.md#nuiitivet.material.HorizontalCenteredSlider) ・ [VerticalCenteredSlider](../../api/material.md#nuiitivet.material.VerticalCenteredSlider) ・ [HorizontalRangeSlider](../../api/material.md#nuiitivet.material.HorizontalRangeSlider) ・ [VerticalRangeSlider](../../api/material.md#nuiitivet.material.VerticalRangeSlider)

---

## TextField

A Material text input field, with features such as leading icons and supporting text.

![TextField](../../assets/material_widgets_text_field.png)

A `State` passed as `value` receives what the user types. No `on_change` is needed to copy the text into it. Recipes such as turning the text into a number and restricting what can be typed are in [Typed Values from Text Input](../state-management/patterns_and_recipes.md#typed-values-from-text-input).

[API Reference](../../api/material.md#nuiitivet.material.TextField)

---

## SearchBar

A search input. `DockedSearchBar` is the same bar with a panel anchored below it.

![SearchBar](../../assets/material_widgets_search_bar.png)

`DockedSearchBar` shows one widget in its panel, passed as `content`. Bind that widget to your own `State`s to change what it shows. The bar itself only opens and closes the panel.

API References: [SearchBar](../../api/material.md#nuiitivet.material.SearchBar) ・ [DockedSearchBar](../../api/material.md#nuiitivet.material.DockedSearchBar)

---

## Card

Container for grouped content. Three variants — Filled, Outlined, Elevated.

![Card](../../assets/material_widgets_card.png)

[API Reference](../../api/material.md#nuiitivet.material.Card)

---

## Chip

Compact actions and choices: `AssistChip`, `FilterChip`, `InputChip`, `SuggestionChip`.

![Chip](../../assets/material_widgets_chip.png)

API References: [AssistChip](../../api/material.md#nuiitivet.material.AssistChip) ・ [FilterChip](../../api/material.md#nuiitivet.material.FilterChip) ・ [InputChip](../../api/material.md#nuiitivet.material.InputChip) ・ [SuggestionChip](../../api/material.md#nuiitivet.material.SuggestionChip)

---

## Badge

Small status indicator that decorates other widgets via a modifier. `SmallBadge` is a dot; `LargeBadge` shows a count.

![Badge](../../assets/material_widgets_badge.png)

API References: [SmallBadge](../../api/material.md#nuiitivet.material.SmallBadge) ・ [LargeBadge](../../api/material.md#nuiitivet.material.LargeBadge)

---

## Divider

Separator line, split by axis. `HorizontalDivider` draws a full-width line (sized with `width`); `VerticalDivider` draws a full-height line (sized with `height`). The cross-axis thickness comes from the style.

![Divider](../../assets/material_widgets_divider.png)

API References: [HorizontalDivider](../../api/material.md#nuiitivet.material.HorizontalDivider) ・ [VerticalDivider](../../api/material.md#nuiitivet.material.VerticalDivider)

---

## ListGroup

A list of `ListItem` rows, for screens such as settings, contacts or files. A `ListItem` placed outside a `ListGroup` stays empty and logs a `TypeError`. A single row is `ListGroup([item])`.

Pass `selection=nv.SingleSelection(state)` or `selection=nv.MultiSelection(state)`, and a click selects a row. Each row draws the selection's control on its trailing side. `nv.MultiSelection(state, side="leading")` suits a wide list such as a file list, where a trailing checkbox ends up far from the name it belongs to.

![List](../../assets/material_widgets_list.png)

API References: [ListGroup](../../api/material.md#nuiitivet.material.ListGroup) ・ [ListItem](../../api/material.md#nuiitivet.material.ListItem) ・ [SingleSelection](../../api/material.md#nuiitivet.material.SingleSelection) ・ [MultiSelection](../../api/material.md#nuiitivet.material.MultiSelection) ・
[ListStyle](../../api/material.md#nuiitivet.material.ListStyle)

---

## Progress Indicators

Linear and circular progress, in determinate and indeterminate variants. `LoadingIndicator` is the M3 Expressive shape-morphing indicator.

![Progress Indicators](../../assets/material_widgets_progress.png)

API References: [LinearProgressIndicator](../../api/material.md#nuiitivet.material.LinearProgressIndicator) ・ [CircularProgressIndicator](../../api/material.md#nuiitivet.material.CircularProgressIndicator) ・ [LoadingIndicator](../../api/material.md#nuiitivet.material.LoadingIndicator)

---

## NavigationRail

Vertical navigation bar with collapsed / expanded states, badges, and an optional menu button. Pairs with [Material Navigator](material_navigator.md) for routing.

![NavigationRail](../../assets/material_widgets_navigation_rail.png)

[API Reference](../../api/material.md#nuiitivet.material.NavigationRail)

---

## Toolbar

Action bar of icon buttons. `DockedToolbar` stretches to its container; `HorizontalFloatingToolbar` / `VerticalFloatingToolbar` are pill-shaped overlays laid out along their respective axis. `Button` / `IconButton` children are recommended per MD3; other widgets (including tooltip-wrapped buttons) are laid out as-is. A button without a style takes the toolbar's colour scheme; a button given a style keeps it. `fab=` places a `Fab` after the pill and colours it the same way.

![Toolbar](../../assets/material_widgets_toolbar.png)

API References: [DockedToolbar](../../api/material.md#nuiitivet.material.DockedToolbar) ・ [HorizontalFloatingToolbar](../../api/material.md#nuiitivet.material.HorizontalFloatingToolbar) ・ [VerticalFloatingToolbar](../../api/material.md#nuiitivet.material.VerticalFloatingToolbar)

---

## Menu

Vertical list of `MenuItem`s. Supports leading icons, trailing shortcut/affordance text, dividers, and disabled items.

![Menu](../../assets/material_widgets_menu.png)

[API Reference](../../api/material.md#nuiitivet.material.Menu)

---

## Tooltip

Contextual hint shown next to a target. `Tooltip` is a plain text label; `RichTooltip` supports a title, body, and action buttons.

![Tooltip](../../assets/material_widgets_tooltip.png)

API References: [Tooltip](../../api/material.md#nuiitivet.material.Tooltip) ・ [RichTooltip](../../api/material.md#nuiitivet.material.RichTooltip)

---

## StandardSideSheet

Docked side panel that sits beside the main content area. Unlike the modal `SideSheet`, it is a permanent part of the layout. Pass a writable `State[bool]` as `opened` and the sheet animates its own width open and closed, staying mounted throughout.

```python
opened: nv.State[bool] = nv.State(True)

nv.Row([
    main_content,
    nv.StandardSideSheet(panel_content, headline="Filters", opened=opened),
])
```

The close icon button writes `opened.value = False` by default. Pass `on_close_click` to intercept the press instead — the callback **replaces** the default, so updating `opened` becomes your responsibility:

```python
def confirm_close() -> None:
    if vm.has_unsaved_changes:
        vm.show_confirm_dialog()
    else:
        opened.value = False

nv.StandardSideSheet(panel_content, opened=opened, on_close_click=confirm_close)
```

With a literal `opened=True` and no `on_close_click`, no close button is rendered: a press would have nothing to act on.

![StandardSideSheet](../../assets/material_widgets_standard_side_sheet.png)

[API Reference](../../api/material.md#nuiitivet.material.StandardSideSheet)

---

## DockedDatePicker

A text field with a trailing calendar icon button. Tapping the icon opens a calendar in a dropdown anchored below the field; the date can also be typed directly.

`value` is the field's **text**, not a date. The date is derived from it, and so is anything the application wants to say about it — the widget flags nothing on its own, so `is_error` and `supporting_text` are derived from the same text and passed in.

```python
self.arrival_text = nv.State("")
self.arrival = self.arrival_text.map(nv.parse_date)      # date | None

nv.DockedDatePicker(value=self.arrival_text, label="Arrival")
```

See [Typed Values from Text Input](../state-management/patterns_and_recipes.md#typed-values-from-text-input) for the recipe, and `nv.DateFormat` for a pattern other than `mm/dd/yyyy`.

The calendar renders English month names and weekday initials in a Sunday-first grid on every platform — it never reads the process locale. To localize it, pass `nv.CalendarLabels`:

```python
import calendar

nv.DockedDatePicker(
    value=self.arrival_text,
    label="Anreise",
    date_format=nv.DateFormat("dd.mm.yyyy"),
    labels=nv.CalendarLabels(
        month_names=("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
                     "August", "September", "Oktober", "November", "Dezember"),
        weekday_labels=("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"),  # Monday first
        first_day_of_week=calendar.MONDAY,
    ),
)
```

`weekday_labels` is always given Monday-first (indexed like `date.weekday()`), whatever `first_day_of_week` says; the default first day is Sunday, per MD3. The header always shows the month before the year, even for languages that write the year first. `DatePicker`, the inline calendar, takes the same `labels`.

![DockedDatePicker](../../assets/material_widgets_docked_date_picker.png)

[API Reference](../../api/material.md#nuiitivet.material.DockedDatePicker)
