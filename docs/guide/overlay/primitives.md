# Overlay Primitives

The base `Overlay` exposes one primitive, `show()`, for displaying content above the widget tree. Instead of a scenario name, you pick the behaviour with independent flags. See [Overview](index.md) for context.

## `show`

```python
import nuiitivet.material as nv

overlay = nv.Overlay.of(self)

handle = overlay.show(
    nv.Container(
        width=300, height=200,
        child=nv.Text("Modal content"),
    ),
    backdrop=True,
)

result = await handle   # OverlayResult[Any]
```

| Parameter | Type | Default | Description |
| --------- | ---- | ------- | ----------- |
| `content` | `Widget` | required | Widget to display |
| `passthrough` | `bool` | `False` | Whether input reaches the content behind the overlay |
| `dismiss_on_outside_tap` | `bool` | `False` | Dismiss when a tap lands outside the content |
| `dismiss_on_back` | `bool` | `True` | Dismiss on a back action, such as Esc |
| `passthrough_rect` | rect provider `\| None` | `None` | A window rect the blocking layer leaves alone — a tap there reaches the app behind and never dismisses |
| `backdrop` | `bool` | `False` | Whether the design system paints a backdrop behind the content |
| `timeout` | `float \| None` | `None` | Auto-dismiss after seconds |
| `position` | `OverlayPosition \| None` | `None` (center) | Positioning strategy |
| `transition` | `TransitionSpec \| None` | `None` | Entry/exit transition |

The flags are about **input**, except `backdrop`, which is about **appearance**:

- `passthrough` decides whether the app behind the overlay stays usable — for pointer *and* keyboard.
- `dismiss_on_outside_tap` decides whether a tap outside the content closes the overlay. Any button dismisses, not just the primary one.
- `dismiss_on_back` decides whether Esc closes the overlay. With `False`,
  the overlay stays open, and `passthrough` decides what Esc does. With
  `passthrough=False`, as for a dialog, Esc does nothing. With
  `passthrough=True`, as for a toast, Esc closes the dialog below the toast.
  With no dialog open, Esc goes back one screen. On the first screen it does
  nothing unless the app binds it
  ([Escape](../modifiers/interaction.md#escape)).
- `passthrough_rect` carves one window-coordinate rect out of the blocking layer: a tap inside it is neither blocked nor an outside tap. It is a zero-argument callable returning `(x, y, w, h)` (or `None`), so the rect can track a moving anchor. This is how `popup(anchor_passthrough=True)` keeps a tap on its anchor from dismissing. Inert with `passthrough=True`.
- `backdrop` only decides whether a dimming layer is painted. It never blocks input on its own; that is `passthrough`'s job. `backdrop=True, passthrough=True` (dimmed but clickable through) is legal.

### Common combinations

```python
# Dialog: blocks the app, dims it, closes on an outside tap or Esc
overlay.show(dialog, backdrop=True, dismiss_on_outside_tap=True)

# Toast: floats above the UI without blocking it or taking Esc, auto-dismisses
overlay.show(
    nv.Text("Operation complete"),
    passthrough=True,
    dismiss_on_back=False,
    timeout=3.0,
    position=nv.OverlayPosition.aligned("bottom-center", offset=(0, -24)),
)

# Must-choose dialog: closes only through its buttons
overlay.show(dialog, backdrop=True, dismiss_on_back=False)

# Menu: blocks the app without dimming it, closes on an outside tap or Esc
overlay.show(
    MenuWidget(),
    dismiss_on_outside_tap=True,
    position=nv.OverlayPosition.aligned("top-left"),
)
```

`passthrough=True` together with an explicit `dismiss_on_outside_tap=True` raises `ValueError`: pointer dispatch resolves a single hit target, so a layer can pass a tap through or observe it, never both.

## OverlayHandle and OverlayResult

`show()` returns an `OverlayHandle`. You can close the overlay programmatically or await the result.

```python
handle = overlay.show(widget, backdrop=True)

# Close programmatically
handle.close("confirmed")

# Await the result
result = await handle   # OverlayResult[Any]
print(result.value)     # "confirmed"
print(result.reason)    # OverlayDismissReason.CLOSED
```

`OverlayResult` carries the value passed to `close()` and a `reason` indicating how the overlay was dismissed:

| Reason | Trigger |
| ------ | ------- |
| `CLOSED` | `handle.close(value)` called explicitly, or Esc pressed (`dismiss_on_back=True`) |
| `OUTSIDE_TAP` | User tapped outside (`dismiss_on_outside_tap=True`) |
| `TIMEOUT` | `timeout` elapsed |
| `DISPOSED` | Entry removed without explicit close |

## OverlayPosition

`OverlayPosition` is the single type describing where overlay content goes. Build one with a named constructor — never by calling the class directly — and pass it as `position=` to any show API.

| Constructor | Places content relative to |
| --- | --- |
| `OverlayPosition.aligned(alignment, *, offset, avoid_obstacles)` | the overlay root (the whole window) |
| `OverlayPosition.anchored(rect_provider, target_anchor, content_anchor, offset)` | a widget's screen rect |
| `OverlayPosition.at_point(x, y, *, content_anchor, offset)` | a screen point |
| `OverlayPosition.at_pointer(event, *, content_anchor, offset)` | a `PointerEvent`'s screen point |

### Relative to the overlay root

`aligned()` takes one of the nine-point placements: `top-left`, `top-center`, `top-right`, `center-left`, `center`, `center-right`, `bottom-left`, `bottom-center`, `bottom-right`.

```python
# Bottom center with 24 px upward offset
position = nv.OverlayPosition.aligned("bottom-center", offset=(0, -24))
```

With `avoid_obstacles=True`, a `bottom-*` placement moves up and a `top-*`
one moves down until it clears the FABs, the toolbars and the widgets marked
with `overlay_obstacle()`. It stays `abs(dy)` away from them. A `center-*`
placement refuses the option with a `ValueError`. `snackbar()` places its
snackbar this way: see [Material Overlay](../design-system/material_overlay.md#placement).

### Relative to a widget

`anchored()` lines up `content_anchor` on the content with `target_anchor` on the anchor widget. The content is placed again in any frame that moves the anchor, so it follows an anchor that animates. This is what the [`popup` modifier](../modifiers/popup.md) builds for you.

### Relative to a point

A point has no extent, so there is no `target_anchor` to choose — `content_anchor` alone decides which corner of the content lands on the point.

```python
def on_press(event: nv.PointerEvent) -> None:
    nv.Overlay.of(self).show(
        indicator,
        passthrough=True,
        position=nv.OverlayPosition.at_pointer(
            event,
            content_anchor="bottom-center",
            offset=(0, -8),
        ),
    )

image.modifier(nv.pointer_input(on_press=on_press))
```

Prefer `at_pointer(event)` over `at_point(event.x, event.y)`: a `PointerEvent` carries both screen (`x`/`y`) and widget-relative (`local_x`/`local_y`) coordinates, and only the screen pair is meaningful to an overlay. Passing the event lets the constructor pick the right one.

For the common "right-click → menu at the cursor" case, reach for the [`context_menu` modifier](../modifiers/popup.md#context_menu) instead — it tracks the click point for you.

### Staying on screen

Anchored and point positions keep their content inside the viewport, so a menu opened near the right or bottom edge stays in view rather than being clipped. An anchored position does it without ever covering its anchor: `flip` places the content against the anchor's opposite edge when the anchored side has no room, and `shift` slides it along the cross axis only. Pass `flip=False` to keep the content on the side you asked for and let it overflow instead, or `shift=False` to opt out of sliding.

## OverlayAware

Widgets that need to close themselves can implement `OverlayAware[T]`. When displayed through any `Overlay` show API, the framework automatically injects the handle into the widget before mounting:

```python
import nuiitivet.material as nv

class MyDialog(nv.ComposableWidget, nv.OverlayAware[str]):
    def on_confirm(self) -> None:
        self.overlay_handle.close("confirmed")

    def build(self) -> nv.Widget:
        ...
```
