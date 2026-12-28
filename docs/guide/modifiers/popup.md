# Popup Modifiers

Popup modifiers show content on top of the window, at the widget they modify:
a menu, a tooltip, a right-click menu. A scroll view or a clipped card around
the widget does not cut the content off.

Pick the one that matches how the content opens and closes:

| Modifier | Opens when | Anchored to | Closes when |
| --- | --- | --- | --- |
| [`popup`](#popup) | you set your `State[bool]` to `True` | the widget's rect | you set it back to `False`, an outside click, Escape, or the widget is hidden |
| [`tooltip`](#tooltip) | the pointer rests on the widget or focus arrives | the widget's rect | the pointer or focus leaves, the widget is clicked or hidden, or Escape |
| [`context_menu`](#context_menu) | the widget is right-clicked | the click point | you set its `State[bool]` to `False`, an outside click, Escape, or the widget is hidden |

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

The menu also closes when the button is hidden, for example when a `Deck`
switches to another page. `is_open` is then `False`. If you set it to `True`
while the button is hidden, the menu opens once the button is shown.

The menu opens below the button. The [API reference](../../api/modifiers.md#nuiitivet.modifiers.popup.popup) lists the options for where a
popup opens and what closes it.

### Show a hint while a field has the focus

A password field shows its rules while the user types in it. Set `is_open`
from the field's `on_focus_change`, and pass `passthrough=True`. Without it,
the popup takes the focus from the field, and the rules close as soon as they
open.

```python
is_open = nv.State(False)

rules = nv.Card(
    nv.Column([nv.Text("At least 8 characters"), nv.Text("At least one number")], gap=4),
    padding=12,
)


def follow_focus(focused: bool, source: nv.FocusSource) -> None:
    is_open.value = focused


nv.TextField(label="Password", obscure_text=True, on_focus_change=follow_focus).modifier(
    nv.popup(rules, is_open=is_open, passthrough=True, offset=(0.0, 4.0))
)
```

![popup Modifier (field hint)](../../assets/modifier_popup_field_hint.png)

Use this for content the user only reads. For suggestions the user clicks, use
[`DockedSearchBar`](../design-system/material_widgets.md#searchbar). In the popup above, a click on a suggestion would take the
focus from the field. The popup would close, and the suggestion's `on_click`
would not run.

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

The two anchors and `offset` place the tooltip 4 px above the icon button.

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
