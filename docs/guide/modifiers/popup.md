# Popup Modifiers

Popup modifiers show content on top of the window, next to the widget they
modify: a menu, a tooltip, a right-click menu. The content shows whole, even
when the widget sits in a scroll view or a clipped card.

Pick the one that matches how the content opens:

| Modifier | Opens when | Anchored to | Closes when |
| --- | --- | --- | --- |
| [`popup`](#popup) | your `State[bool]` turns `True` | the widget's rect | you set it back to `False`, an outside click, or Escape |
| [`tooltip`](#tooltip) | the pointer rests on the widget or focus arrives | the widget's rect | the pointer or focus leaves, or the widget is clicked |
| [`context_menu`](#context_menu) | the widget is right-clicked | the click point | an outside click, or Escape |

The samples of this page are in `samples/modifiers/popup/`.

## popup

Use `popup` for a menu button that opens its menu. Hold the open state in a
`State[bool]` and pass it as `is_open`. The button's `on_click` opens it.

```python
is_open = nv.State(False)


def show() -> None:
    is_open.value = True


def close() -> None:
    is_open.value = False


menu = nv.Menu(
    items=[
        nv.MenuItem("New", on_click=close),
        nv.MenuItem("Open...", on_click=close),
        nv.MenuDivider(),
        nv.MenuItem("Save", leading_icon="save", on_click=close),
    ],
)

nv.Button("File", on_click=show).modifier(nv.popup(menu, is_open=is_open))
```

![popup Modifier (menu)](../../assets/modifier_popup_menu.png)

A click on an item leaves the menu open, so each item's handler sets `is_open`
back to `False`.

### Let input through

Pass `passthrough=True` for a panel the user works around, such as a list of
keyboard shortcuts. A click behind it reaches the widget there, and the panel
stays up:

```python
nv.popup(info_panel, is_open=is_open, passthrough=True)
```

![popup Modifier (passthrough)](../../assets/modifier_popup_passthrough.png)

For a blocking popup that must stay open on an outside click, pass
`dismiss_on_outside_tap=False`.

### Clicks on the anchor

A click on the widget closes a blocking popup and does not reach the widget. On
a search field with suggestions, that click closes the suggestions instead of
moving the caret. Pass `anchor_passthrough=True`, and the click moves the caret
while the suggestions stay.

### Placement

To centre the content above the widget, place the content's bottom centre on
the widget's top centre. Both anchors take the nine points of [alignment](../layout/alignment.md#positioning-a-single-element):

```python
# Centred above the widget, with a 4 px gap
nv.popup(
    panel,
    is_open=is_open,
    target_anchor="top-center",
    content_anchor="bottom-center",
    offset=(0.0, -4.0),
)
```

### Staying on screen

Near the bottom of the window, content anchored below the widget opens above
it instead. A gap set by `offset` stays a gap.

Pass `flip=False` when the content must stay on the side you asked for, such as
a calendar below its date field. In a short window, the calendar then runs past
the bottom edge instead of opening above the field:

```python
field.modifier(nv.popup(calendar, is_open=is_open, offset=(0.0, 2.0), flip=False))
```

## tooltip

Use `tooltip` for a hint on an icon button whose icon alone may not say what
it does. Pass the hint as a `Tooltip`:

```python
nv.IconButton("delete", on_click=delete).modifier(nv.tooltip(nv.Tooltip("Delete")))
```

![tooltip Modifier](../../assets/modifier_popup_tooltip.png)

`target_anchor`, `content_anchor` and `offset` move it as in [Placement](#placement).

### If the tooltip needs a button

A `RichTooltip` with a button opens through `popup`: the pointer cannot reach a
button on a `tooltip`. A click on the widget opens it, and the action closes
it:

```python
is_open = nv.State(False)


def show() -> None:
    is_open.value = True


def close() -> None:
    is_open.value = False


tip = nv.RichTooltip(
    "Autosave keeps a copy of the file every five minutes.",
    subhead="Autosave",
    action_label="Got it",
    on_action_click=close,
)

nv.IconButton("info", on_click=show).modifier(
    nv.popup(
        tip,
        is_open=is_open,
        target_anchor="top-center",
        content_anchor="bottom-center",
        offset=(0.0, -4.0),
    )
)
```

![Rich tooltip with actions](../../assets/modifier_popup_rich_tooltip.png)

A `RichTooltip` without actions goes in `tooltip`, as a `Tooltip` does.

## context_menu

Use `context_menu` for a menu on a right-click, such as on a photo or a list
row. No `State` is needed:

```python
photo.modifier(
    nv.context_menu(
        nv.Menu(
            items=[
                nv.MenuItem("Open", leading_icon="open_in_new"),
                nv.MenuItem("Rename", leading_icon="edit"),
                nv.MenuDivider(),
                nv.MenuItem("Delete", leading_icon="delete"),
            ],
        )
    )
)
```

![context_menu Modifier](../../assets/modifier_popup_context_menu.png)

To place other content at a click point, use [`OverlayPosition.at_pointer()`](../overlay/primitives.md#relative-to-a-point).
