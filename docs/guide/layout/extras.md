# Layout Extras

This section introduces components for special arrangements that cannot be expressed by basic layouts like Column or Row.

## Stack

Arranges elements in stacking order (Z-order).
Use this when you want to place text over a background image or display a notification badge over an icon.

- The first written element goes to the back (bottom).
- The last written element goes to the front (top).

```python
import nuiitivet.material as nv

nv.Stack(
    width=200,
    height=200,
    alignment="center",  # Default alignment position
    children=[
        nv.Card(
            nv.Text(""),
            width=200,
            height=200,
            style=nv.CardStyle(background="#BBDEFB"),
        ),
        nv.Card(
            nv.Text(""),
            width=150,
            height=150,
            style=nv.CardStyle(background="#90CAF9"),
        ),
        nv.Card(
            nv.Text("Overlay Text"),
            width=100,
            height=100,
            alignment="center",
            style=nv.CardStyle(background="#64B5F6"),
        ),
    ],
)
```

### Sizing a Stack child

Stack children overlap instead of sharing an axis, so **every** weight child is
the sole claimant on its axis: `width="wt"` on a Stack child means *fill the
Stack*, not *take a share of it*. There is no fraction-of-parent spec — see
[Sizing](sizing.md).

That makes `"wt"` the right choice for a full-size layer (a scrim, or a
transparent aligner holding a floating button), and fixed sizes the right choice
for boxes that must nest inside each other, as above.

![Stack example](../../assets/layout_extras_stack.png)

## Deck (Conditional Display)

A component that displays **only one** child at a time from multiple children.
Used for tab switching or content switching in side menus.

The index is a `State[int]`, and the buttons write it. A lambda cannot
assign, so the write uses [`set()`](../state-management/basic_api.md#writing-from-a-lambda):

```python
import nuiitivet.material as nv

current_index = nv.State(0)

menu = nv.Column(
    padding=8,
    gap=8,
    children=[
        nv.Button("Tab 1", on_click=lambda: current_index.set(0), style=nv.ButtonStyle.filled()),
        nv.Button("Tab 2", on_click=lambda: current_index.set(1), style=nv.ButtonStyle.filled()),
        nv.Button("Tab 3", on_click=lambda: current_index.set(2), style=nv.ButtonStyle.filled()),
    ],
)

body = nv.Deck(
    index=current_index,
    width="wt",
    height="wt",
    children=[
        nv.Container(
            alignment="center",
            width="wt",
            height="wt",
            child=nv.Text("Tab 1 Content"),
        ).modifier(nv.background("#BBDEFB")),
        nv.Container(
            alignment="center",
            width="wt",
            height="wt",
            child=nv.Text("Tab 2 Content"),
        ).modifier(nv.background("#C8E6C9")),
        nv.Container(
            alignment="center",
            width="wt",
            height="wt",
            child=nv.Text("Tab 3 Content"),
        ).modifier(nv.background("#FFE0B2")),
    ],
)

contents = nv.Row(
    gap=12,
    width="wt",
    children=[menu, body],
)
```

![Deck example](../../assets/layout_extras_deck.png)

Every page stays mounted, so a page you come back to is as you left it. A
progress indicator or a `RasterSurface` on a page you left pauses, and goes
on when you select the page again. A task or a timer of your own keeps
running.

### Transition

Pass `transition=` to animate the switch. The page you select enters with
it, and the page you leave plays it in reverse:

```python
body = nv.Deck(
    index=current_index,
    transition=nv.FadeIn(duration=0.2),
    width="wt",
    height="wt",
    children=[...],
)
```

Select the page you left before it is gone, and it turns back from where
it was. With no `width` or `height`, what sits below the Deck moves only
once the exit ends.

`transition_out=` gives the exit a transition of its own. A page cut off
part-way goes on from where it is: a page sliding out to the left that
you select again slides back in from the left, and a page still coming in
when you select the next one leaves the way `transition_out=` says.

> Pass `transition_out=nv.FadeIn(duration=0.1)` for a quicker fade out,
> not `nv.FadeOut()`. `nv.FadeOut()` plays the wrong way round: the page
> appears as it leaves.

## Slot (One Child from a Value)

A `Slot` shows the widget your builder makes from a `State`'s value: the
settings panel of the selected file, a message that is there only while
there is one. Each time `selected` changes, your lambda builds the new
panel. Return `None`, and the Slot shows nothing:

```python
import nuiitivet.material as nv

selected: nv.State[str | None] = nv.State("photo.png")

panel = nv.Slot(
    selected,
    lambda name: settings_panel(name) if name is not None else None,  # your panel for the file
    width="wt",
)
```

![Slot example](../../assets/layout_extras_slot.png)

Your builder gets `None` too; that is what the `if name is not None` is
for. Select an item equal to the last one, such as a dataclass with the
same fields, and the panel built for the first stays. To build a panel
per item, pass a State of the item's identity, such as
`selected.map(lambda item: item.id)`; the builder then looks the item up
by its id.

A panel you come back to is built afresh: text typed into it, its scroll
position, a ticked checkbox are gone. A `Deck` keeps them.

The full sample is `samples/layout/extras/slot_demo.py`.

### Size

An error message under a button pushes what is below it down while there
is a message, and takes no room once it is `None`:

```python
error: nv.State[str | None] = nv.State("Could not reach the server.")

nv.Slot(
    error,
    lambda text: nv.Text(text, style=nv.TextStyle(color=nv.ColorRole.ERROR)) if text is not None else None,
)
```

![Slot message example](../../assets/layout_extras_slot_message.png)

In a `Column` with `gap=`, an empty Slot still leaves two gaps where the
message was. The sample is `samples/layout/extras/slot_message_demo.py`.

### Transition

`transition=` and `transition_out=` work as on a [Deck](#transition). Unlike a Deck page,
switch back before the old panel has gone, and both show: the old one still
fading out under a new one fading in.

### Slot, Deck, visible() or builder()

| You want to | Use |
| --- | --- |
| Show the child built for a value, or nothing | `Slot` |
| Switch between pages that keep what was typed into them | `Deck` |
| Hide a widget and keep its room | `visible()` |
| Show one widget per item of a list | `Column.builder()` and the other `builder()`s |

## Flow (Wrap Layout)

Arranges elements from left to right and automatically wraps to the next line when exceeding the parent width.
Suitable for tag lists or card lists.

```python
import nuiitivet.material as nv

tags = ["Python", "UI", "Framework", "Layout", "Grid", "Flex"]

nv.Flow(
    main_gap=8,
    cross_gap=8,
    padding=8,
    children=[
        nv.Card(nv.Text(tag), style=nv.CardStyle.outlined()) for tag in tags
    ],
)
```

![Flow example](../../assets/layout_extras_flow.png)

> To generate the children from a data collection (including reactive updates), see [Dynamic Children](dynamic.md).

## UniformFlow (Uniform Grid)

Arranges elements into a grid with **uniform column widths**.
Use this for tile layouts where each cell should align and size consistently.

```python
import nuiitivet.material as nv

tiles = ["A", "B", "C", "D", "E", "F", "G", "H", "I"]

nv.UniformFlow(
    columns=3,
    main_gap=8,
    cross_gap=8,
    padding=8,
    aspect_ratio=1.0,
    children=[
        nv.Card(nv.Text(t), alignment="center", padding=12, width="wt", height="wt")
        for t in tiles
    ],
)
```

![UniformFlow example](../../assets/layout_extras_uniform_flow.png)

### Flow vs UniformFlow

- Use **Flow** for wrapping rows with variable-width items (tags, chips, variable text).
- Use **UniformFlow** for grid-like layouts with uniform columns (tiles, cards, image grids).

> To generate the children from a data collection (including reactive updates), see [Dynamic Children](dynamic.md).

## Container (Decoration/Size Control)

A wrapper with a single child element.
Used to add padding to child elements, fix sizes, or specify alignment.
(Similar to `div` in HTML)

```python
import nuiitivet.material as nv

nv.Container(
    nv.Button("Centered Content", style=nv.ButtonStyle.filled()),
    width=250,
    height=200,
    alignment="center",
    padding=16,
)
```

![Container example](../../assets/layout_extras_container.png)

## Spacer (Space Adjustment)

An invisible widget useful when you want to create flexible spacing.
Useful for pushing elements to both ends within `Row` or `Column`.

```python
import nuiitivet.material as nv

nv.Row(
    padding=16,
    gap=16,
    width=500,
    children=[
        nv.Button("Left 1", style=nv.ButtonStyle.outlined()),
        nv.Button("Left 2", style=nv.ButtonStyle.outlined()),
        nv.Spacer(width="wt"),
        nv.Button("Right", style=nv.ButtonStyle.filled()),
    ],
)
```

![Spacer example](../../assets/layout_extras_spacer.png)

## Collapsible (Animated Expand/Collapse)

Smoothly expands or collapses a child widget, shifting the surrounding layout as it animates.
Use this for expandable panels, side sheets, and accordion-style sections.

- When `opened` is `False`, the child shrinks to zero size along the animated axis.
- When `opened` is `True`, it expands back to the child's natural size.

The child stays mounted while closed. A progress indicator or a
`RasterSurface` in it pauses once it has closed, and goes on when it opens.

```python
import nuiitivet.material as nv

nv.Collapsible(
    nv.Card(
        nv.Column(
            padding=16,
            gap=8,
            children=[
                nv.Text("Format: PDF / EPUB / HTML"),
                nv.Text("Size: 4.2 MB"),
                nv.Text("License: MIT"),
            ],
        ),
    ),
    opened=self.opened,
)
```

![Collapsible example](../../assets/layout_extras_collapsible.png)

### visible() vs Collapsible

| | `visible()` modifier | `Collapsible` |
| --- | --- | --- |
| Layout space | Always occupied | Shrinks to zero when closed |
| Animation | Opacity / scale fade | Smooth expand/collapse with layout reflow |
| Use case | Fade in/out without shifting siblings | Accordion panels, side sheets |
