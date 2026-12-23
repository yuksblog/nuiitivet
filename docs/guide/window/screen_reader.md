# Screen Reader

A screen reader reads each widget by its words, its role and its state: "Save,
button", "Chime, checkbox, unchecked". It reads the window with no setup.

The runnable demo is at [`samples/window/screen_reader.py`](https://github.com/yuksblog/nuiitivet/blob/main/samples/window/screen_reader.py).

## What is read with no code

| Widget | What is read |
| --- | --- |
| A button, a chip, a navigation rail item, a menu item, a list item with `on_click` | Its text, then its role: "Save, button" |
| An icon button | Its role, no words: "button" |
| An expandable list item | Its text, its role and whether it is open: "More sounds, button, collapsed" |
| A list item in a `ListGroup` with a `selection` | Its text, then the role and the state of its control: "Chime, checkbox, unchecked" |
| A `ListGroup` whose `selection` is a `SingleSelection` | "radio group", then its items: "Chime, radio button" |
| A text field | Its label, its role and its text: "Name, text field, Ada" |
| A checkbox, a switch, a radio button | Its role and its state, no words: "checkbox, unchecked" |
| A slider | Its role and its value, no words: "slider, 30" |
| A range slider | Two sliders, "Range start" and "Range end", each with its value |
| A menu | "menu", then its items |
| A text | Its words |
| An icon, an image | Nothing |
| A layout | Nothing of its own; its children are read one by one |
| A layout of radio buttons of one group | Each radio button and the text beside it, one by one; nothing says they are one choice |

## Change what is read

A widget whose row says "no words" is read without what it is for. One
whose row says "nothing" is not read at all. Each section below takes one
row of the table and puts `nv.semantics(...)` on that widget.

### An icon button

The user hears "button" alone. Put `nv.semantics(label=...)` on it: "Close,
button".

```python
nv.IconButton("close", on_click=close).modifier(nv.semantics(label="Close"))
```

### A checkbox, a switch, a radio button, a slider

The user hears "checkbox, unchecked": the state, and not what it is for. Put
`nv.semantics(label=...)` on the control: "Agree, checkbox, unchecked".

```python
nv.Row(
    children=[
        nv.Checkbox(checked=agree).modifier(nv.semantics(label="Agree")),
        nv.Text("I agree"),
    ],
    gap=8,
)
```

The text beside it is still read on its own, after the control.

### A range slider's handles

The user hears "Range start, slider, 20", and not what the range is of. Put
`nv.semantics(label=[...])` on the slider: "Lowest price, slider, 20".

```python
nv.HorizontalRangeSlider(value_start=20, value_end=80, min_value=0, max_value=100).modifier(
    nv.semantics(label=["Lowest price", "Highest price"])
)
```

### An icon or an image on its own

The user hears nothing of it. Put
`nv.semantics(label=..., role=nv.SemanticsRole.IMAGE)` on it: "Warning,
image".

```python
nv.Icon("warning").modifier(nv.semantics(label="Warning", role=nv.SemanticsRole.IMAGE))
```

### A row that reads as one thing

The user hears "3 items" alone. The cart icon is not read. Put
`nv.semantics(label=...)` on the layout: it is read once, as "Cart, 3 items".

```python
nv.Row(
    children=[nv.Icon("shopping_cart"), nv.Text("3 items")],
    gap=8,
).modifier(nv.semantics(label="Cart, 3 items"))
```

A control inside the layout is still read, after the layout's label.

### Radio buttons of one group

The user hears them one by one, and not that they are one choice. Put
`nv.semantics(role=nv.SemanticsRole.RADIO_GROUP)` on the layout that holds
them: "radio group", then each radio button and the text beside it.

```python
nv.Column(
    children=[
        nv.Row(
            children=[nv.RadioButton("small", group=size).modifier(nv.semantics(label="Small")), nv.Text("Small")],
            gap=8,
        ),
        nv.Row(
            children=[nv.RadioButton("large", group=size).modifier(nv.semantics(label="Large")), nv.Text("Large")],
            gap=8,
        ),
    ],
).modifier(nv.semantics(role=nv.SemanticsRole.RADIO_GROUP))
```

## Where it works

| OS | Read by |
| --- | --- |
| macOS | VoiceOver |
| Windows | Narrator, NVDA |
| Linux | Orca |
