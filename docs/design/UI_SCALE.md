# UI Scale

## UI Scale

The widget tree is laid out, painted and handed its input in logical pixels,
at every UI scale.

### Structure

The roles that keep the widget tree in logical pixels, and who reaches whom.

```mermaid
flowchart LR
    app[the app]
    window[the window]
    backend[the backend]
    osb[the OS or the browser]
    tree[the widget tree]
    imepatches[the IME patches]
    subgraph S[the UI scale]
        uiscale["runtime/<br>ui_scale.py"]
    end

    backend --> S
    app --> window
    backend --> window & osb & tree
    window --> osb & tree
    imepatches --> window & osb

    classDef endpoint fill:none
    class app,window,backend,osb,tree,imepatches endpoint
```

| Box | Role |
| --- | --- |
| `runtime/ui_scale.py` | the one answer to the scale a desktop window draws at |
| the app | `App`, which hands a change of `App.ui_scale` to each open window: `runtime/app.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the window | `Window`, one window of the app at its own scale: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the backend | the code that runs a window on its platform: `backends/pyglet/runner.py`, `backends/pyglet/window_placement.py` and `backends/pyglet/gpu_frame.py` on the desktop, `backends/web/runner.py` and `backends/web/static/host.mjs` in a browser ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the OS or the browser | what shows a window on the screen: the OS windows, reached through pyglet, and the OS input method on the desktop, the browser in a page |
| the widget tree | the root and the widgets below it, laid out and painted in logical pixels, such as `widgeting/widget_kernel.py` and `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the IME patches | the modules that hand the OS input method the caret of the focused field: `backends/pyglet/ime/windows.py` and `backends/pyglet/ime/macos.py` ([TEXT_EDITING.md](TEXT_EDITING.md)) |

### Rules

- Only the backend reads a display's scale: `backends/pyglet/runner.py`
  the OS scale and the window-unit ratio, `backends/web/static/host.mjs`
  the browser's device pixel ratio.
- A desktop backend takes each window's scale from `resolve_ui_scale()`.
- A browser backend takes the device pixel ratio as its window's scale,
  whatever `App.ui_scale` asks.
- Only `backends/pyglet/runner.py` and `backends/web/runner.py` call
  `Window._set_scale()`.
- Outside `Window`, only `backends/pyglet/runner.py` writes
  `Window._window_unit_ratio`.
- Code that draws a window's frame lays its root out at the window's
  `width` and `height`, on a canvas scaled by `Window.pixel_ratio`.
- On the desktop, every size and position handed to the OS window or to the
  OS input method is in window units: device pixels divided by the window's
  window-unit ratio.
- A desktop backend answers a change of `App.ui_scale` at the OS window's
  current device-pixel size.
