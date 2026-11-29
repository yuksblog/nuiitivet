# UI Scale

The UI scale is the number of device pixels one logical pixel covers in a
window. Layout, painting and hit testing work in logical pixels. The scale
follows the OS by default. An app sets its own with `App(ui_scale=...)`, or
by writing `App.ui_scale` while it runs.

The platform's window API has a unit of its own, the window unit: a point
on macOS, a device pixel on Windows and X11. Two platform numbers feed the
scale. The OS scale is the scale the OS chose for the window's display: the
Windows display scaling, the macOS backing scale factor. The window-unit
ratio is the number of device pixels per window unit: the backing scale
factor on macOS, `1.0` elsewhere.

## Structure

```mermaid
flowchart LR
    app[runtime/app.py]
    resolve[runtime/ui_scale.py]
    runner[backends/pyglet/runner.py]
    window[runtime/window.py]
    gpu[backends/pyglet/gpu_frame.py]
    imewin[backends/pyglet/ime/windows.py]
    imemac[backends/pyglet/ime/macos.py]
    a11y[backends/pyglet/accessibility.py]
    raster[widgets/raster_surface.py]
    web[backends/web/runner.py]
    pyglet[pyglet]

    app -- "_apply_ui_scale(), on a change" --> window
    window -- "_ui_scale_sink()" --> runner
    runner -- "App.ui_scale.value" --> app
    runner -- "resolve_ui_scale(requested, os_scale)" --> resolve
    runner -- "_scale · _window_unit_ratio · width · height" --> window
    runner -- "the OS scale · the window-unit ratio · set_size(w, h)" --> pyglet
    pyglet -- "on_resize(w, h) · on_mouse_*(x, y), in device pixels" --> runner
    window -- "set_size · set_location, in window units" --> pyglet
    gpu -- "_scale" --> window
    imewin -- "pixel_ratio" --> window
    imemac -- "_to_window_units(length)" --> window
    a11y -- "pixel_ratio" --> window
    raster -- "pixel_ratio" --> window
    web -- "_scale = devicePixelRatio" --> window
```

| Module | Role |
| --- | --- |
| `runtime/app.py` | holds `App.ui_scale`, the scale the app asks for, `None` for the OS scale; tells every open window when it changes |
| `runtime/ui_scale.py` | picks the effective scale: the app's request, or the OS scale when there is none |
| `backends/pyglet/runner.py` | writes the effective scale; turns device-pixel sizes and pointer positions into logical ones; turns the size and the position a window opens at into window units; turns a macOS file drop into device pixels |
| `runtime/window.py` | stores the effective scale as `_scale` and the window-unit ratio; publishes the scale as `pixel_ratio`; hands a scale change to its backend; turns a logical length into window units for `resize()`, a custom chrome's drag and the macOS caret; turns pyglet's device-pixel size into window units for `maximize()`, `restore()` and `center()` |
| `backends/pyglet/gpu_frame.py` | sizes the render target in device pixels; scales the canvas by `_scale` |
| `backends/pyglet/ime/windows.py` | places the composition and candidate windows at the caret, in device pixels |
| `backends/pyglet/ime/macos.py` | answers the caret rect AppKit asks for, in window units |
| `backends/pyglet/accessibility.py` | sends the semantics rects to AccessKit in device pixels |
| `widgets/raster_surface.py` | sizes its pixel buffer in device pixels |
| `backends/web/runner.py` | takes the browser's device pixel ratio as the scale; does not read the app's request |
| `pyglet` | the OS windows, their sizes and their events |

## Sequence

#### A window opens

```mermaid
sequenceDiagram
    participant runner as backends/pyglet/runner.py
    participant pyglet as pyglet
    participant app as runtime/app.py
    participant resolve as runtime/ui_scale.py
    participant window as runtime/window.py

    runner->>pyglet: create the OS window, hidden
    runner->>app: App.ui_scale.value
    runner->>resolve: resolve_ui_scale(requested, os_scale)
    resolve-->>runner: scale
    runner->>window: _scale = scale
    runner->>pyglet: set_size(logical size in window units)
    runner->>pyglet: show the OS window
```

#### The app changes the scale

```mermaid
sequenceDiagram
    participant app as runtime/app.py
    participant window as runtime/window.py
    participant runner as backends/pyglet/runner.py
    participant resolve as runtime/ui_scale.py

    app->>window: _apply_ui_scale(), for each open window
    window->>runner: _ui_scale_sink()
    runner->>app: App.ui_scale.value
    runner->>resolve: resolve_ui_scale(requested, os_scale)
    resolve-->>runner: scale
    runner->>window: _scale = scale · width, height = device size / scale
    runner->>window: invalidate()
```

## Promises

- `Window._scale` is the only factor between device pixels and logical
  pixels.
- Only the pyglet backend reads the OS scale and the window-unit ratio.
- pyglet runs with `dpi_scaling="platform"`. Its sizes and pointer positions
  are device pixels on every platform. A file drop on macOS arrives in window
  units.
- Every size and position given to the platform is in window units. A
  logical length passes through `_scale` and the window-unit ratio. A
  device-pixel size passes through the window-unit ratio.
- A change of scale keeps the window's device-pixel size.
