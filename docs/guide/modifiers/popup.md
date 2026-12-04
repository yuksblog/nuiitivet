# Popup Modifiers

Popup modifiers attach transient overlay content to a widget — menus, dropdowns, and tooltips that float above the widget tree and are not clipped by it.

Pick the one that matches how the content opens:

| Modifier | Opens when | Anchored to | Closes when |
| --- | --- | --- | --- |
| [`popup`](#popup) | your `State[bool]` turns `True` | the widget's rect | you set it back to `False`, or an outside tap |
| [`tooltip`](#tooltip) | the pointer hovers or focus arrives | the widget's rect | the pointer or focus leaves, or the widget is clicked |
| [`context_menu`](#context_menu) | the widget is right-clicked | the click point | an outside tap |

## popup

`popup` opens a floating overlay anchored to the widget it modifies. You own the open state: pass a `State[bool]` as `is_open` and toggle it.

```python
import nuiitivet.material as nv

is_open: nv.State[bool] = nv.State(False)

button.modifier(nv.popup(nv.Menu(items=[...]), is_open=is_open))
```

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `content` | `Widget` | required | Widget shown in the overlay |
| `is_open` | `State[bool] \| None` | `None` | Open state you control |
| `passthrough` | `bool` | `False` | Whether input reaches the UI behind the popup |
| `dismiss_on_outside_tap` | `bool \| None` | `None` | Whether an outside tap closes it; follows `passthrough` |
| `anchor_passthrough` | `bool` | `False` | Whether a tap on the anchor passes through to it instead of counting as an outside tap |
| `target_anchor` | placement string | `"bottom-left"` | Reference point on the **anchor widget** |
| `content_anchor` | placement string | `"top-left"` | Reference point on the **content** |
| `offset` | `(float, float)` | `(0.0, 0.0)` | Extra `(dx, dy)` in pixels |
| `flip` | `bool` | `True` | May open against the anchor's opposite edge when short of room |
| `shift` | `bool` | `True` | May slide sideways to stay in view |
| `transition` | `TransitionSpec \| None` | `None` | Entry/exit animation |

### Blocking or floating

Two calls cover almost every case:

| Call | Result |
| --- | --- |
| `popup(x, is_open=…)` | Blocks input behind it and closes on an outside tap — the **menu** shape |
| `popup(x, is_open=…, passthrough=True)` | Lets input through and stays open on an outside tap — the **toast** shape |

You rarely set `dismiss_on_outside_tap` yourself — left at `None` it follows `passthrough`. Set it explicitly only for a blocking popup that must *not* close on an outside tap (`passthrough=False, dismiss_on_outside_tap=False`). Combining `passthrough=True` with `dismiss_on_outside_tap=True` raises `ValueError`: a popup that lets a tap through cannot also observe it.

`anchor_passthrough` is the `passthrough` axis scoped to the anchor's own rect. The default `False` treats a tap on the anchor like any other outside tap — right for a toggle anchor such as a menu button, where re-tapping it should put the popup away. Pass `True` when the tap means something *on* the anchor — a search field, where a click moves the caret: the anchor's rect is exempted from the blocking layer, so the tap reaches the anchor and the popup stays up.

Leaving `is_open` at `None` is legal, but the modifier then owns the `State` and you have nothing to open the popup with. Always pass your own.

### Placement

`target_anchor` names a point on the anchor widget, `content_anchor` names the point on the content that is placed onto it, and `offset` nudges the result. The defaults (`"bottom-left"` → `"top-left"`) hang the content below the widget, left edges aligned.

Both accept `"top-left"`, `"top-center"`, `"top-right"`, `"center-left"`, `"center"`, `"center-right"`, `"bottom-left"`, `"bottom-center"`, `"bottom-right"`.

```python
# Centered above the widget, with a 4 px gap
nv.popup(
    panel,
    is_open=is_open,
    target_anchor="top-center",
    content_anchor="bottom-center",
    offset=(0.0, -4.0),
)
```

The anchor rect is re-read on every layout pass, so the content follows the widget as it moves or resizes.

### Staying on screen

A popup near a window edge may not fit where you anchored it. Two behaviours handle that, both on by default:

| | What it does |
| --- | --- |
| `flip` | No room below the anchor? Open against its **top** edge instead — and mirror left/right the same way. The `offset` is mirrored with it, so a gap stays a gap. If neither side fits, the anchored side is kept and the content overflows. |
| `shift` | Slide the content along the **cross** axis to stay in view — horizontally for a popup below its anchor, vertically for one beside it. |

Neither ever moves the content along the placement axis, so **a popup cannot end up covering its own anchor**.

Turn `flip` off when the content must stay on the side you asked for, and let it overflow the window instead:

```python
field.modifier(nv.popup(calendar, is_open=is_open, offset=(0.0, 2.0), flip=False))
```

`DockedDatePicker` and `DockedSearchBar` both do this — in a short window their panels stay below the field rather than jumping above it and hiding what you are typing into.

### Example: menu

```python
import nuiitivet.material as nv

is_open: nv.State[bool] = nv.State(False)

def toggle() -> None:
    is_open.value = not is_open.value

def close() -> None:
    is_open.value = False

menu = nv.Menu(
    items=[
        nv.MenuItem("New", on_click=lambda: print("New")),
        nv.MenuItem("Open...", on_click=lambda: print("Open")),
        nv.MenuDivider(),
        nv.MenuItem("Save", leading_icon="save", on_click=lambda: print("Save")),
        nv.MenuItem("Close", on_click=close),
    ],
    on_dismiss=close,
)

anchor = (
    nv.Container(
        width=160,
        height=40,
        child=nv.Text("Open menu"),
        alignment="center",
    )
    .modifier(nv.background("#4CAF50") | nv.corner_radius(8) | nv.clickable(on_click=toggle))
    .modifier(
        nv.popup(
            menu,
            is_open=is_open,
            target_anchor="bottom-left",
            content_anchor="top-left",
            offset=(0.0, 4.0),
        )
    )
)
```

![popup Modifier (menu)](../../assets/modifier_popup_menu.png)

### Example: pass-through panel

With `passthrough=True` the overlay floats above the UI without blocking it, and an outside click goes to whatever is underneath instead of closing the popup.

```python
import nuiitivet.material as nv

is_open: nv.State[bool] = nv.State(False)

def toggle() -> None:
    is_open.value = not is_open.value

info_panel = nv.Card(
    child=nv.Column(
        children=[
            nv.Text("Keyboard Shortcuts"),
            nv.HorizontalDivider(padding=(4, 0)),
            nv.Text("Ctrl+N  New file"),
            nv.Text("Ctrl+O  Open file"),
            nv.Text("Ctrl+S  Save"),
            nv.Text("Ctrl+Z  Undo"),
        ],
        gap=6,
        cross_alignment="start",
    ),
    padding=16,
    width=200,
    style=nv.CardStyle.elevated(),
)

anchor = (
    nv.Container(
        width=160,
        height=40,
        child=nv.Text("Show shortcuts"),
        alignment="center",
    )
    .modifier(nv.background("#2196F3") | nv.corner_radius(8) | nv.clickable(on_click=toggle))
    .modifier(
        nv.popup(
            info_panel,
            is_open=is_open,
            passthrough=True,
            target_anchor="bottom-left",
            content_anchor="top-left",
            offset=(0.0, 4.0),
        )
    )
)
```

![popup Modifier (passthrough)](../../assets/modifier_popup_passthrough.png)

## tooltip

The `tooltip` modifier attaches tooltip behavior to any widget. The tooltip
opens when the user hovers or focuses the widget (on desktop) or long-presses
it (on touch). On desktop it hides as soon as the pointer or focus leaves, by
default. A click on the widget hides it too, until the pointer leaves and
comes back.

Unlike `popup`, `tooltip` has no open state to wire up — its lifecycle is driven entirely by pointer and focus events. It always floats, so it never blocks the UI underneath.

```python
import nuiitivet.material as nv

target = nv.Container(
    width=160,
    height=40,
    child=nv.Text("Hover me"),
    alignment="center",
).modifier(
    nv.tooltip(nv.Tooltip("This is a tooltip"))
)
```

![tooltip Modifier](../../assets/modifier_popup_tooltip.png)

The `content` widget is usually a `Tooltip` or `RichTooltip` from `nuiitivet.material`, but any widget is accepted.

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `content` | `Widget` | required | Widget shown in the tooltip |
| `show_delay` | `float` | `0.5` | Seconds the pointer rests on the widget, or focus stays on it, before it opens |
| `hide_delay` | `float` | `0.0` | Seconds after the pointer or focus leaves before it hides |
| `touch_show_delay` | `float` | `0.5` | Seconds a touch is held on the widget before it opens |
| `touch_hide_delay` | `float` | `1.5` | Seconds it stays after the finger lifts |
| `target_anchor` | placement string | `"top-center"` | Reference point on the **anchor widget** |
| `content_anchor` | placement string | `"bottom-center"` | Reference point on the **content** |
| `offset` | `(float, float)` | `(0.0, -4.0)` | Extra `(dx, dy)` in pixels |
| `transition` | `TransitionSpec \| None` | `None` | Entry/exit animation |

Placement works exactly as in [popup](#placement). The defaults centre the tooltip above
the widget.

### A rich tooltip with actions

A tooltip hides as the pointer leaves the widget, so the pointer never reaches
the tooltip's buttons. Show a `RichTooltip` with action buttons through
`popup` instead. A click on the widget opens it. An outside tap closes it, and
so does the action, which sets `is_open` back to `False`. The placement
arguments put it above the widget, where a tooltip opens.

```python
import nuiitivet.material as nv

is_open: nv.State[bool] = nv.State(False)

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

info = nv.IconButton("info", on_click=show).modifier(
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

The `context_menu` modifier opens a menu **at the pointer** when the widget is right-clicked (secondary button). It closes on an outside tap.

Where `popup` anchors to the widget's rect and is driven by an external `is_open`, a context menu is driven by the click itself. The modifier owns both the open state and the transient click coordinate, so neither appears in your code — there is no `State` to wire up and no pointer handler to write.

```python
import nuiitivet.material as nv

tile = nv.Container(
    width=160,
    height=110,
    child=nv.Text("Photo"),
    alignment="center",
).modifier(
    nv.background("#90CAF9")
    | nv.corner_radius(12)
    | nv.context_menu(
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

There is no `target_anchor` here — a point has no extent, so `content_anchor` alone decides which corner of the menu lands on the click point (default `"top-left"`, so the menu hangs down-right of the cursor). A right-click near the right or bottom edge pulls the menu back into view instead of clipping it.

A second right-click elsewhere dismisses the open menu rather than moving it, because outside-tap dismissal fires for any button.

For an imperative variant — placing arbitrary content at a click point without a menu — use [`OverlayPosition.at_pointer()`](../overlay/primitives.md#relative-to-a-point) directly.
