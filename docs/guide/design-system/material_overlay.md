# Material Overlay

`MaterialOverlay` is a Material Design 3-flavored subclass of `Overlay` — the framework's system for displaying content above the main widget tree. It is automatically configured by `App`.

!!! note "Import convention"
    Import `App` and `Overlay` from `nuiitivet.material`.

    ```python
    import nuiitivet.material as nv
    ```

    The rest of this guide follows this convention.

The base `Overlay` exposes one primitive, `show()` — see [Primitives](../overlay/primitives.md) for details. `MaterialOverlay` wraps it with two additions:

1. **Shortcut methods** — `dialog()`, `snackbar()`, `bottom_sheet()`, `side_sheet()`, `loading()` — each pre-configured with the correct MD3 position and transition.
2. **Intent resolution** — shortcuts accept plain data objects (intents) in addition to widgets, decoupling business logic from the widget layer.

## Accessing Overlay

`App` owns an `Overlay`. Reach it from any mounted widget with `Overlay.of(self)`.

```python
import nuiitivet.material as nv

overlay = nv.Overlay.of(self)
```

The nearest ancestor `Overlay` wins, falling back to the App's when there is no
nested one above you. Pass `root=True` to skip a nested overlay and target the
App's:

```python
overlay = nv.Overlay.of(self, root=True)
```

Under a `MaterialApp` the App's overlay is a `MaterialOverlay`, so
`MaterialOverlay.of(self)` returns it with the subclass type intact and the
shortcuts below available. See [Overlay](../overlay/index.md) for the full
lookup rules.

## Shortcuts at a Glance

| Shortcut | `show()` call | Scrim |
| -------- | ------------- | ----- |
| `dialog()` | `show(dialog, backdrop=True, dismiss_on_outside_tap=...)` | Fade |
| `snackbar()` | `show(widget, passthrough=True, timeout=...)` | None |
| `side_sheet()` | `show(sheet, backdrop=True, dismiss_on_outside_tap=...)` | Fade |
| `bottom_sheet()` | `show(sheet, backdrop=True, dismiss_on_outside_tap=...)` | Fade |
| `loading()` | `show(widget, passthrough=True)` | None |

Every shortcut returns an `OverlayHandle`. You can await it to receive the result after the overlay closes:

```python
handle = overlay.dialog(...)
result = await handle   # OverlayResult[T]
if result.value is True:
    ...
```

For a full treatment of the handle/await pattern and MVVM architecture, see [Dialogs](../overlay/dialogs.md).

## Dialog

Displays a modal dialog with a scrim. This is the most common use case; refer to [Dialogs](../overlay/dialogs.md) for the complete guide including custom dialogs, `OverlayAware`, and MVVM patterns.

```python
import nuiitivet.material as nv

handle: nv.OverlayHandle[bool]
handle = overlay.dialog(
    nv.BasicDialog(
        title="Delete item?",
        message="This action cannot be undone.",
        actions=[
            nv.Button("Cancel", on_click=lambda: handle.close(None), style=nv.ButtonStyle.text()),
            nv.Button("Delete", on_click=lambda: handle.close(True), style=nv.ButtonStyle.text()),
        ],
    )
)
```

| Parameter | Type | Default | Description |
| --------- | ---- | ------- | ----------- |
| `dialog` | `Widget \| Any` | required | Dialog widget, or an intent resolved by the overlay |
| `dismiss_on_outside_tap` | `bool` | `True` | Dismiss when tapping the scrim |

For a non-standard transition or backdrop, call `show()` directly. Dialogs do not auto-dismiss, so there is no `timeout` parameter.

## Snackbar

Displays a brief, non-blocking message at the bottom of the screen. Background interaction remains active. Automatically dismisses after `duration` seconds.

```python
overlay.snackbar("Item deleted")
```

Pass a `Snackbar` widget for more control over appearance:

```python
import nuiitivet.material as nv

overlay.snackbar(nv.Snackbar("Upload complete"))
```

| Parameter | Type | Default | Description |
| --------- | ---- | ------- | ----------- |
| `message` | `str \| Snackbar` | required | Message text or a `Snackbar` widget |
| `duration` | `float` | `3.0` | Display duration in seconds |

![Snackbar](../../assets/material_overlay_snackbar.png)

### Placement

The snackbar sits at the bottom center, 24 px above the window's edge. A FAB,
a `FabMenu`, or a floating or docked toolbar it would cover pushes it up: it
sits 24 px above them, and their buttons stay clickable. When they leave the
screen, the snackbar moves back down.

A bar of your own gets the same treatment from `overlay_obstacle()`. In
`samples/design-system/material_overlay/snackbar_placement.py`, a status bar
under a floating toolbar keeps the snackbar above both:

```python
nv.Box(
    child=nv.Text("3 files"),
    width="wt",
    height=32,
    padding=(16, 0, 16, 0),
    alignment="center-left",
    background_color=nv.ColorRole.SURFACE_CONTAINER,
).modifier(nv.overlay_obstacle())
```

![Snackbar above a floating toolbar and a status bar](../../assets/material_overlay_snackbar_placement.png)

`overlay_obstacle(False)` on a FAB or a toolbar lets the snackbar cover it.

Keep in mind:

- **A bar hidden with `visible(False)` or moved with `translate()` still
  pushes the snackbar up from where the layout put it.** Both act at paint
  time.
- **With no room above the bars, the snackbar stays at the bottom** and
  covers them.
- **A FAB inside a dialog or a sheet does not move the snackbar.** A bar
  under an open dialog still does.

## Side Sheet

Displays a modal sheet that slides in from a side edge. The slide-in edge is a placement concern owned by `side_sheet()`: the `side` argument drives three things at once — the slide direction of the transition, the screen-edge alignment, and which (inner, away-from-edge) corners are rounded. The corner rounding is applied by `side_sheet()` via the `corner_radius` modifier, so the `SideSheet` widget itself renders a square container.

```python
import nuiitivet.material as nv

overlay.side_sheet(
    nv.SideSheet(
        headline="Settings",
        content=nv.Text("Sheet content here"),
    ),
    side="right",
)
```

| Parameter | Type | Default | Description |
| --------- | ---- | ------- | ----------- |
| `sheet` | `SideSheet \| Any` | required | Side sheet widget, or an intent resolved by the overlay |
| `side` | `"right" \| "left"` | `"right"` | Edge the sheet slides in from |
| `dismiss_on_outside_tap` | `bool` | `True` | Dismiss when tapping the scrim |

![Side Sheet](../../assets/material_overlay_side_sheet.png)

## Bottom Sheet

Displays a modal sheet that slides up from the bottom edge. The same principle as `side_sheet()` applies: the transition direction (slide from bottom), screen-edge position (bottom-center), and corner radii (top two corners rounded, bottom edge flush) must all stay consistent. Because all three are determined solely by the fact that it is a bottom sheet, `bottom_sheet()` accepts only a `BottomSheet` widget, or an intent that resolves to one.

```python
import nuiitivet.material as nv

overlay.bottom_sheet(
    nv.BottomSheet(
        headline="Options",
        content=nv.Text("Sheet content here"),
    )
)
```

| Parameter | Type | Default | Description |
| --------- | ---- | ------- | ----------- |
| `sheet` | `BottomSheet \| Any` | required | Bottom sheet widget, or an intent resolved by the overlay |
| `dismiss_on_outside_tap` | `bool` | `True` | Dismiss when tapping the scrim |

![Bottom Sheet](../../assets/material_overlay_bottom_sheet.png)

## Loading Indicator

Displays a centered loading indicator. The overlay is pass-through — background content remains visible and interactive, and there is no dismiss gesture. Use `handle.close(None)` or `while_loading()` to dismiss it.

### Manual Control

```python
handle = overlay.loading()
perform_long_task()
handle.close(None)
```

### Context Manager

`while_loading()` shows the indicator and guarantees it is dismissed when the block exits, even on exceptions:

```python
async with nv.Overlay.of(self).while_loading():
    await fetch_data()
```

### Custom Indicator

```python
async with nv.Overlay.of(self).while_loading(my_custom_widget):
    await fetch_data()
```

![Loading Indicator](../../assets/material_overlay_loading.png)

## Material Design 3 Transitions

Each shortcut except `loading()` applies a pre-configured MD3 transition automatically; a loading indicator appears and disappears at once. The transitions use Material Expressive spring-based easing (`EXPRESSIVE_DEFAULT_EFFECTS`).

| Shortcut | Enter | Exit | Scrim |
| -------- | ----- | ---- | ----- |
| `dialog` | Fade in + scale up from 92% | Fade out + scale down to 96% | Fades with content |
| `snackbar` | Fade in + slide up 20 px | Fade out | None |
| `bottom_sheet` | Slide in from bottom edge | Slide out to bottom edge | Fades with content |
| `side_sheet` | Slide in from side edge | Slide out to side edge | Fades with content |
| `loading` | Instant | Instant | None |

These shortcuts accept only their typed arguments — a `Widget` or an intent for `dialog()`, `loading()`, `bottom_sheet()` and `side_sheet()`, and `str`/`Snackbar` for `snackbar()`. None of them takes a transition or a position: each shortcut owns the MD3 transition, screen-edge position, and (for sheets) corner radii, so they stay consistent. `bottom_sheet()` derives everything from the fact that it is a bottom sheet; `side_sheet()` derives it from its `side` argument.

To display fully custom overlay content with a non-standard transition or backdrop, call `show()` directly.

## Intent System

Intents let view models request overlays without importing widget classes. Pass a plain data object to a shortcut; `Overlay` resolves it to the correct widget through its `intents`.

### Built-in Intents

| Intent | Resolves to | Shortcut |
| ------ | ----------- | -------- |
| `BasicDialogIntent` | `BasicDialog` with an OK button | `dialog()` |
| `LoadingIntent` | Built-in `LoadingIndicator` | `loading()` |

```python
import nuiitivet.material as nv

overlay.dialog(nv.BasicDialogIntent(title="Error", message="Something went wrong."))
```

### Custom Intents

Pass a mapping from intent type to widget factory as the overlay's `intents`, and the overlay factory to the `Window`:

```python
from dataclasses import dataclass
import nuiitivet.material as nv


@dataclass(frozen=True)
class ConfirmIntent:
    message: str


class ConfirmDialog(nv.ComposableWidget, nv.OverlayAware[bool]):
    def __init__(self, message: str) -> None:
        super().__init__()
        self.message = message

    def build(self) -> nv.Widget:
        handle = self.overlay_handle
        return nv.BasicDialog(
            title="Confirm",
            message=self.message,
            actions=[
                nv.Button("Cancel", on_click=lambda: handle.close(False), style=nv.ButtonStyle.text()),
                nv.Button("OK", on_click=lambda: handle.close(True), style=nv.ButtonStyle.text()),
            ],
        )


def build_overlay() -> nv.Overlay:
    return nv.Overlay(intents={ConfirmIntent: lambda intent: ConfirmDialog(intent.message)})


nv.App(nv.Window(content=HomeScreen, overlay=build_overlay)).run()
```

Dispatch from anywhere in the widget tree:

```python
async def on_submit(self) -> None:
    handle = nv.Overlay.of(self).dialog(ConfirmIntent(message="Submit form?"))
    result = await handle
    if result.value is True:
        self.submit()
```

A sheet shortcut takes an intent the same way. The factory returns the sheet widget, and the shortcut keeps its placement arguments:

```python
from dataclasses import dataclass
import nuiitivet.material as nv


@dataclass(frozen=True)
class SettingsIntent:
    title: str


def build_settings_sheet(intent: SettingsIntent) -> nv.Widget:
    return nv.SideSheet(
        nv.Box(
            nv.Column(
                children=[nv.Text("Setting 1"), nv.Text("Setting 2")],
                gap=12,
                cross_alignment="start",
            ),
            padding=24,
        ),
        headline=intent.title,
    )


def build_overlay() -> nv.Overlay:
    return nv.Overlay(intents={SettingsIntent: build_settings_sheet})


class SheetIntentDemo(nv.ComposableWidget):
    def open_settings(self) -> None:
        nv.Overlay.of(self).side_sheet(SettingsIntent(title="Settings"), side="left")
```

For more on intents in the context of MVVM architecture, see [Dialogs — Architecting Dialogs in MVVM](../overlay/dialogs.md#architecting-dialogs-in-mvvm).

---

[API Reference](../../api/material.md#nuiitivet.material.MaterialOverlay)
