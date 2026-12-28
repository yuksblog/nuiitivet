# Other Modifiers

Other modifiers provide additional functionalities to Widgets, such as guarding a screen against a back action.

## On Size Changed

`on_size_changed` reports the widget's own measured size — an `nv.Size` with `.width` / `.height` — after every layout that changed it. It is how a component adapts to the space its parent gave it, which `build()` cannot see.

```python
class Panel(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__(width="wt", height="wt")
        self._wide = nv.State(False)

    def _on_size(self, size: nv.Size) -> None:
        self._wide.value = size.width >= 600

    def build(self) -> nv.Widget:
        return nv.Column([...]).modifier(nv.on_size_changed(self._on_size))
```

Like the lifecycle modifiers it registers on the widget itself and adds no node to the tree. It fires once with the first measurement, then only when the size actually changed — a widget that is merely moved, or re-laid-out at the same size, is silent.

The callback is dispatched **between frames**, never inside the layout pass, so it may safely write `State`s, push routes, or replace children; the effect lands on the next frame. Two consequences: do not resize the measured widget from its own callback, or the report can feed back; and the first call arrives after the first paint, so give the `State` the value the initial size implies to avoid a one-frame transition on startup.

See [Adaptive Layout](../layout/adaptive.md) for the full pattern, and for the case where a *subtree* needs an ancestor's size.

## Pop Guard

`pop_guard` keeps the user on a screen while leaving it would lose something, such as an editor with unsaved text: Escape and the screen's own Back button ask first.

### Declare when the screen may be left

`can_pop` says whether a back action may leave now. Pass a `State[bool]` that follows your own data; here the text equals the saved text:

```python
self.saved = nv.State("Hello")
self.text = nv.State("Hello")
self.unchanged = nv.combine(self.text, self.saved).compute(lambda text, saved: text == saved)
```

```python
nv.Container(...).modifier(nv.pop_guard(self.unchanged, on_pop_blocked=self._ask_to_discard))
```

While `can_pop` is false, Escape and `Navigator.pop()` leave the screen where it is.

### Ask, then leave

`on_pop_blocked` runs when a back action is refused. Open the dialog there; once the user chooses Discard, leave with `pop(force=True)`, which passes the guard:

```python
def _ask_to_discard(self) -> None:
    handle: nv.OverlayHandle[None]
    handle = nv.Overlay.of(self).dialog(
        nv.BasicDialog(
            "Discard changes?",
            "You have unsaved changes.",
            actions=[
                nv.Button("Cancel", on_click=lambda: handle.close(), style=nv.ButtonStyle.text()),
                nv.Button("Discard", on_click=lambda: self._discard(handle), style=nv.ButtonStyle.filled()),
            ],
        ),
        dismiss_on_outside_tap=False,
    )

def _discard(self, handle: nv.OverlayHandle[None]) -> None:
    handle.close()
    nv.Navigator.of(self).pop(force=True)
```

![Pop Guard](../../assets/modifier_others_pop_guard.png)

The full sample is `samples/modifiers/others/pop_guard.py`.

### What to expect

- The guard works wherever it sits in the screen: inside a `Column`, or under `clickable`, `opacity` or any other modifier.
- `can_pop` is read at the moment of the back action. A `State` is not followed, so changing it shows nothing until the next Escape.
- On the first screen of a window, a refusing guard takes Escape too: `on_pop_blocked` runs, and a `key_shortcut("Escape")` does not fire.
- Inside a dialog or a sheet, the guard keeps the entry open against Escape, a tap outside and the sheet's Close button. `OverlayHandle.close()` closes it regardless.
- With several refusing guards on one screen, only the innermost one's `on_pop_blocked` runs, so one dialog opens.

## Stick

The `stick` modifier overlays any widget on top of a target widget at a specified anchor point. Unlike popup modifiers, the overlaid widget is always visible — it is not transient. Because it is a static overlay rather than a dynamic one, it is suited to custom decorations rather than transient indicators like notifications or status updates.

The following example composes a custom symbol by layering a smaller icon over a larger base icon. Because the result is a fixed, decorative composition — not a value that changes at runtime — it is a good fit for `stick`. (Avoid using it for dynamic indicators such as badges or status dots; those represent changing state and belong in transient UI instead.) Any widget can be passed as the overlay.

```python
import nuiitivet.material as nv

def _base_icon(name: str) -> nv.Widget:
    return nv.Icon(name, size=64, style=nv.IconStyle(color="#5F6368"))

def _overlay_icon(name: str, color: str) -> nv.Widget:
    return nv.Icon(name, size=30, style=nv.IconStyle(color=color))

# cloud + upward arrow = "upload to cloud"
upload = _base_icon("cloud").modifier(
    nv.stick(_overlay_icon("arrow_upward", "#1A73E8"), target_anchor="center", content_anchor="center")
)

# folder + star = "favorite folder"
favorite_folder = _base_icon("folder").modifier(
    nv.stick(_overlay_icon("star", "#F9AB00"), target_anchor="center", content_anchor="center")
)

# photo + pencil = "edit photo"
edit_photo = _base_icon("photo").modifier(
    nv.stick(_overlay_icon("edit", "#188038"), target_anchor="center", content_anchor="center")
)
```

![Stick Modifier](../../assets/modifier_others_stick.png)

The `target_anchor` parameter sets the reference point on the **target widget**, and `content_anchor` sets the reference point on the **overlaid widget** that lines up with it. An optional `offset` tuple provides additional pixel adjustment.

The part of an overlaid widget outside the target's rectangle takes no clicks.

## Visible

The `visible()` modifier conditionally shows or hides a widget.
It is a thin composition of `opacity()`, `block_focus_traversal()` and `passthrough_pointer()`:
while hidden the widget is rendered fully transparent, ignores all pointer input and is
skipped by Tab traversal, but it **retains its normal layout space** — the surrounding
layout is not affected. A progress indicator or a `RasterSurface` inside pauses while hidden;
under `opacity(0)` it keeps running.

What a modifier applied after `visible()` draws stays on screen while the widget is hidden: put
`background()` before `visible()` to hide both.

### Basic usage

Pass a `bool` or a `State[bool]` as the condition:

```python
import nuiitivet.material as nv


def _panel(label: str) -> nv.Widget:
    return nv.Card(
        child=nv.Text(label, style=nv.TextStyle(font_size=14)),
        padding=16,
        width=180,
        style=nv.CardStyle.filled(),
    )


content = nv.Column(
    children=[
        nv.Text("visible(True) — always shown", style=nv.TextStyle(font_size=12)),
        _panel("Always shown").modifier(nv.visible(True)),
        nv.Text("visible(False) — hidden, but layout space preserved", style=nv.TextStyle(font_size=12)),
        _panel("Never shown").modifier(nv.visible(False)),
        nv.Text("Sibling below: layout space of hidden widget is reserved", style=nv.TextStyle(font_size=12)),
    ],
    gap=12,
    cross_alignment="start",
    padding=24,
)
```

![Visible Static](../../assets/modifier_others_visible_static.png)

To make visibility reactive, pass a `State[bool]`:

```python
import nuiitivet.material as nv

is_visible: nv.State[bool] = nv.State(True)

widget.modifier(nv.visible(is_visible))
```

Whenever `is_visible.value` changes, the widget instantly appears or disappears (no animation).

### Animated usage

Pass a `TransitionDefinition` to animate the transition between hidden and shown states.
The example below combines a fade and a scale animation:

```python
import nuiitivet.material as nv

_FADE_SCALE = nv.TransitionDefinition(
    motion=nv.LinearMotion(0.25),
    pattern=nv.FadePattern(start_alpha=0.0, end_alpha=1.0)
    | nv.ScalePattern(start_scale_x=0.9, start_scale_y=0.9, end_scale_x=1.0, end_scale_y=1.0),
)


class MyWidget(nv.ComposableWidget):
    is_visible: nv.State[bool] = nv.State(True)

    def build(self) -> nv.Widget:

        def toggle() -> None:
            self.is_visible.value = not self.is_visible.value

        panel = nv.Card(
            child=nv.Text("Animated widget", style=nv.TextStyle(font_size=14)),
            padding=16,
            width=220,
            style=nv.CardStyle.filled(),
        )

        return nv.Column(
            children=[
                nv.Button("Toggle visibility", on_click=toggle, style=nv.ButtonStyle.filled()),
                panel.modifier(nv.visible(self.is_visible, transition=_FADE_SCALE)),
                nv.Text("↑ Layout space is always reserved", style=nv.TextStyle(font_size=12)),
            ],
            gap=12,
            cross_alignment="start",
        )
```

![Visible Animated](../../assets/modifier_others_visible_animated.png)

> **Note:** `visible()` never collapses the widget's layout size.
> If you need the widget to also shrink or grow in the layout during the animation,
> use a layout-aware widget instead.
