# Popup Modifiers

Popup modifiers show content on top of the window, at the widget they modify:
a menu, a tooltip, a right-click menu. A scroll view or a clipped card around
the widget does not cut the content off.

Pick the one that matches how the content opens and closes:

| Modifier | Opens when | Anchored to | Closes when |
| --- | --- | --- | --- |
| [`popup`](#popup) | you set your `State[bool]` to `True` | the widget's rect | you set it back to `False`, an outside click, or Escape |
| [`tooltip`](#tooltip) | the pointer rests on the widget or focus arrives | the widget's rect | the pointer or focus leaves, the widget is clicked, or Escape |
| [`context_menu`](#context_menu) | the widget is right-clicked | the click point | you set its `State[bool]` to `False`, an outside click, or Escape |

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
keyboard shortcuts:

```python
nv.popup(info_panel, is_open=is_open, passthrough=True)
```

![popup Modifier (passthrough)](../../assets/modifier_popup_passthrough.png)

The user clicks the widgets behind the panel while it stays up. Esc closes it.
Over a dialog, that Esc does not reach the dialog. Pass `dismiss_on_back=False`
as well, and Esc closes the dialog instead.

### Let clicks reach the widget

On a search field with suggestions, a click on the field closes the
suggestions instead of moving the caret. Pass `anchor_passthrough=True`, and
the click moves the caret while the suggestions stay.

### Placement

To centre the content 4 px above the widget, place the content's bottom centre
(`content_anchor`) on the widget's top centre (`target_anchor`). Both take the
nine points of [alignment](../layout/alignment.md#positioning-a-single-element):

```python
nv.popup(
    panel,
    is_open=is_open,
    target_anchor="top-center",
    content_anchor="bottom-center",
    offset=(0.0, -4.0),
)
```

#### Staying on screen

Near the bottom of the window, content anchored below the widget opens above
it instead. The gap from `offset` stays between the widget and the content.

Pass `flip=False` when the content must stay on the side you asked for, such as
a calendar below its date field:

```python
field.modifier(nv.popup(calendar, is_open=is_open, offset=(0.0, 2.0), flip=False))
```

In a short window, the calendar then runs past the bottom edge.

## tooltip

Use `tooltip` for a hint on an icon button whose icon alone may not say what
it does. Pass the hint as a `Tooltip`:

```python
nv.IconButton("delete", on_click=delete).modifier(nv.tooltip(nv.Tooltip("Delete")))
```

![tooltip Modifier](../../assets/modifier_popup_tooltip.png)

The tooltip also opens on a disabled widget, so a greyed-out button can still
say what it is. Tab opens it only on a widget that takes the focus itself, such
as a button. On a plain text, a text field or a disabled widget it opens for
the pointer only.

### If the tooltip hides before its button is clicked

On a `tooltip`, a `RichTooltip` hides as the pointer moves onto its button.
Show it through `popup` instead. The icon button's click opens it, and the
action's handler closes it:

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

## context_menu

Use `context_menu` for a menu on a right-click, such as on a photo or a list
row. Hold the open state in a `State[bool]` and pass it as `is_open`. A
right-click opens the menu at the click point:

```python
is_open = nv.State(False)


def run(action: str) -> None:
    print(action)
    is_open.value = False


photo.modifier(
    nv.context_menu(
        nv.Menu(
            items=[
                nv.MenuItem("Open", leading_icon="open_in_new", on_click=lambda: run("Open")),
                nv.MenuItem("Rename", leading_icon="edit", on_click=lambda: run("Rename")),
                nv.MenuDivider(),
                nv.MenuItem("Delete", leading_icon="delete", on_click=lambda: run("Delete")),
            ],
        ),
        is_open=is_open,
    )
)
```

![context_menu Modifier](../../assets/modifier_popup_context_menu.png)

As with `popup`, a click on an item leaves the menu open, so each item's
handler sets `is_open` back to `False`.

To open content at the point of a click other than a right-click, use
[`OverlayPosition.at_pointer()`](../overlay/primitives.md#relative-to-a-point).

## Next Steps

- [Lifecycle](lifecycle.md)
- [Modifiers Overview](index.md)
