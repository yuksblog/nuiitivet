# Make a screen reader say what each widget is for

A screen reader reads a button by its text: "Save, button". An icon button
has no text, so the user hears "button" and cannot tell what it does. This
page shows how to give such a widget a label with `nv.semantics(...)`.

The words in quotes are examples. Each screen reader has its own words for
"button" or "unchecked", and its own order.

The runnable demo is at [`samples/window/screen_reader.py`](https://github.com/yuksblog/nuiitivet/blob/main/samples/window/screen_reader.py).

## Name an icon button

Without a label, the user hears "button". Put `nv.semantics(label=...)` on
the button, and the user hears "Close, button".

```python
nv.IconButton("close", on_click=close).modifier(nv.semantics(label="Close"))
```

An `IconToggleButton` and a `Fab` are named the same way.

## Name a checkbox, a switch, a radio button or a slider

Without a label, the user hears "checkbox, unchecked". The text you put
beside the checkbox does not name it. Put `nv.semantics(label=...)` on the
checkbox itself, and the user hears "Agree, checkbox, unchecked".

```python
nv.Row(
    children=[
        nv.Checkbox(checked=agree).modifier(nv.semantics(label="Agree")),
        nv.Text("I agree"),
    ],
    gap=8,
    cross_alignment="center",
)
```

The user then hears the text too, as "I agree". A `Switch`, a `RadioButton`
and a slider are named the same way.

A `TextField` or a `DropdownField` is read by the `label=` you give the field.
A field made without `label=` takes `nv.semantics(label=...)`, as the checkbox
does.

## Name the two handles of a range slider

Without labels, the user hears "Range start, slider, 20". Nothing says what
the range is of. Put a list of two labels on the slider, the lower handle
first. The user hears "Lowest price, slider, 20", then "Highest price,
slider, 80".

```python
nv.HorizontalRangeSlider(value_start=20, value_end=80, min_value=0, max_value=100).modifier(
    nv.semantics(label=["Lowest price", "Highest price"])
)
```

## Have an icon or an image read

Without a label, an icon or an image is not read. Give it a label and
`role=nv.SemanticsRole.IMAGE`, and the user hears "Warning, image".

```python
nv.Icon("warning").modifier(nv.semantics(label="Warning", role=nv.SemanticsRole.IMAGE))
```

An `nv.Image` takes the same label and role. If an icon only repeats the text
beside it, give it no label.

## Have a row read as one thing

Without a label, the user hears "3 items". The cart icon is not read, so
nothing says where the items are. Put a label on the row, and the user hears
"Cart, 3 items". Here `count` is a `State`, and the label changes with it.

```python
nv.Row(
    children=[nv.Icon("shopping_cart"), nv.Text(count.map(lambda n: f"{n} items"))],
    gap=8,
    cross_alignment="center",
).modifier(nv.semantics(label=count.map(lambda n: f"Cart, {n} items")))
```

A button or a checkbox in the row is still read, after the label. VoiceOver
reads such a row as a group: Ctrl+Option+Shift+Down goes into it, to the
button.

A component of your own is read as one thing the same way, with the label on
the component.

## Name a button inside your own component

Say you write a `CloseButton` whose `build()` returns an icon button. Put the
label on the icon button, inside `build()`, and the user hears "Close,
button".

```python
class CloseButton(nv.ComposableWidget):
    def __init__(self, on_click: Callable[[], None]) -> None:
        super().__init__()
        self._on_click = on_click

    def build(self) -> nv.Widget:
        return nv.IconButton("close", on_click=self._on_click).modifier(nv.semantics(label="Close"))
```

A label put on `CloseButton(...)` does not name the button. The user hears
"Close", then "button".

## Where it works

Turn a screen reader on and step through your window to hear it.

| OS | Read by | Turn it on with |
| --- | --- | --- |
| macOS | VoiceOver | Cmd+F5 |
| Windows | Narrator | Win+Ctrl+Enter |
| Windows | NVDA | Ctrl+Alt+N, once installed |
| Linux | Orca | Super+Alt+S |

## Next Steps

- [Window Management](index.md)
