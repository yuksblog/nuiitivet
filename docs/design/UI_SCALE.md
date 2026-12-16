# UI Scale

## The UI Scale

The UI scale keeps the widget tree in logical pixels on every display. A
desktop window draws the tree at the scale the app asks for, or at the OS
scale. A page draws it at the browser's device pixel ratio.

### Structure

#### The app asks for a scale

A scale the app asks for, from the app's code to each open window's backend.

```mermaid
flowchart LR
    code[the app's code]
    app["runtime/<br>app.py"]
    uiscale["runtime/<br>ui_scale.py"]
    window["runtime/<br>window.py"]
    runner["backends/pyglet/<br>runner.py"]

    code -- "asks for a scale, or for the OS scale" --> app
    app -- "checks the scale it is constructed with" --> uiscale
    app -- "hands each open window a UI scale change" --> window
    window -- "re-reads the UI scale" --> runner

    classDef endpoint fill:none
    class code,app,window,runner endpoint
```

#### A desktop window takes its scale

A desktop window's scale, from the OS window and the app to the window that
holds it.

```mermaid
flowchart LR
    pyglet[pyglet]
    runner["backends/pyglet/<br>runner.py"]
    app["runtime/<br>app.py"]
    uiscale["runtime/<br>ui_scale.py"]
    window["runtime/<br>window.py"]

    pyglet -- "the OS window's events" --> runner
    window -- "re-reads the UI scale" --> runner
    runner -- "reads the OS window's size and pixel ratio" --> pyglet
    runner -- "reads the scale the app asks for" --> app
    runner -- "resolves the window's scale" --> uiscale
    runner -- "keeps the window's scale and size in step" --> window

    classDef endpoint fill:none
    class pyglet,runner,app,window endpoint
```

#### A page takes the browser's device pixel ratio

The window's scale in a browser, from the page's canvas to the window.

```mermaid
flowchart LR
    host["backends/web/static/<br>host.mjs"]
    web["backends/web/<br>runner.py"]
    window["runtime/<br>window.py"]

    host -- "reports a resize or a new device pixel ratio" --> web
    web -- "reads the canvas's size and the device pixel ratio" --> host
    web -- "keeps the window's scale and size in step" --> window

    classDef endpoint fill:none
    class host,web,window endpoint
```

#### Input reaches the window in logical pixels

An input event, from the OS window, the page or the agent to the window that
dispatches it.

```mermaid
flowchart LR
    pyglet[pyglet]
    runner["backends/pyglet/<br>runner.py"]
    devlayers[the dev input layers]
    window["runtime/<br>window.py"]
    host["backends/web/static/<br>host.mjs"]
    web["backends/web/<br>runner.py"]
    bridge[the dev bridge]

    pyglet -- "the OS window's input" --> runner
    runner -- "offers an input event first, in logical pixels" --> devlayers
    runner -- "input events, in logical pixels" --> window
    host -- "pointer events, in logical pixels" --> web
    web -- "input events, in logical pixels" --> window
    bridge -- "an agent's input, in logical pixels" --> window

    classDef endpoint fill:none
    class pyglet,runner,devlayers,window,host,web,bridge endpoint
```

#### A new OS window is sized and placed

A desktop window's size and position, from the backend to the OS window it
opens.

```mermaid
flowchart LR
    runner["backends/pyglet/<br>runner.py"]
    placement["backends/pyglet/<br>window_placement.py"]
    pyglet[pyglet]

    runner -- "sizes the new OS window, in window units" --> pyglet
    runner -- "places the OS window, with the window-unit ratio" --> placement
    placement -- "reads the OS window's size, in device pixels" --> pyglet
    placement -- "moves the frame, in window units" --> pyglet

    classDef endpoint fill:none
    class runner,placement,pyglet endpoint
```

#### The window resizes and moves its OS window

A size or a position the app's code or a custom header sets, from the
window to its OS window.

```mermaid
flowchart LR
    code[the app's code]
    titlebar["runtime/<br>title_bar.py"]
    window["runtime/<br>window.py"]
    pyglet[pyglet]

    code -- "operates it" --> window
    titlebar -- "hands on each drag of the header, in logical pixels" --> window
    window -- "reads the OS window's size, in device pixels" --> pyglet
    window -- "sets the OS window's size and position, in window units" --> pyglet

    classDef endpoint fill:none
    class code,titlebar,window,pyglet endpoint
```

#### A frame or a screenshot is drawn in device pixels

A frame or a screenshot, from the code that asks for it to the tree painted
at the window's scale.

```mermaid
flowchart LR
    runner["backends/pyglet/<br>runner.py"]
    gpu[the GPU frame]
    window["runtime/<br>window.py"]
    bridge[the dev bridge]
    web["backends/web/<br>runner.py"]
    tree[the widget tree]

    runner -- "draws a frame on the GPU" --> gpu
    gpu -- "reads the window's size and scale" --> window
    gpu -- "paints the root on a canvas scaled to device pixels" --> tree
    runner -- "has a raster frame painted at the window's scale" --> window
    bridge -- "takes a screenshot at the window's scale" --> window
    window -- "paints the root on a canvas scaled to device pixels" --> tree
    web -- "paints the root on a canvas scaled to device pixels" --> tree

    classDef endpoint fill:none
    class runner,gpu,window,bridge,web,tree endpoint
```

#### A widget draws its own pixels

A pixel buffer, from the widget that shows it to the code that fills it at
the device size.

```mermaid
flowchart LR
    surfaces[the raster surfaces]
    window["runtime/<br>window.py"]
    code[the app's code]

    surfaces -- "read the window's scale at each layout" --> window
    window -- "marks the mounted ones for layout at a scale change" --> surfaces
    surfaces -- "ask for the pixels at their device size" --> code

    classDef endpoint fill:none
    class surfaces,window,code endpoint
```

#### The caret reaches the input method

The caret of the focused field, from the window's IME manager to the OS
input method on the desktop.

```mermaid
flowchart LR
    runner["backends/pyglet/<br>runner.py"]
    patches[the IME patches]
    ime["platform/<br>ime.py"]
    window["runtime/<br>window.py"]
    osime[the OS input method]

    runner -- "publishes the OS window's location, in window units" --> ime
    patches -- "read the caret and the OS window's location" --> ime
    patches -- "turn the caret into window units" --> window
    patches -- "the caret, in window units" --> osime

    classDef endpoint fill:none
    class runner,patches,ime,window,osime endpoint
```

#### The semantics rects reach assistive technology

A window's semantics tree, from the bridge that sends it to assistive
technology.

```mermaid
flowchart LR
    akbridge[the accessibility bridge]
    window["runtime/<br>window.py"]
    pyglet[pyglet]
    at[assistive technology]

    akbridge -- "reads the window's scale" --> window
    akbridge -- "reads the OS window's bounds, on Linux" --> pyglet
    akbridge -- "the tree, its root scaled to device pixels" --> at

    classDef endpoint fill:none
    class akbridge,window,pyglet,at endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `runtime/ui_scale.py` | the one answer to the scale a desktop window draws at: the app's request, or the OS scale where it makes none |
| the app's code | the app's own code: its entry point, its widgets and its ViewModels |
| `runtime/app.py` | `App`, which holds `App.ui_scale`, the scale the app asks for ([APP_WINDOW.md](APP_WINDOW.md)) |
| `runtime/window.py` | `Window`, the holder of its scale and its window-unit ratio ([APP_WINDOW.md](APP_WINDOW.md)) |
| `backends/pyglet/runner.py` | the desktop backend, which gives one open `Window` its OS window and hands it that window's events ([APP_WINDOW.md](APP_WINDOW.md)) |
| `backends/pyglet/window_placement.py` | places the OS window's frame inside the screen's work area ([APP_WINDOW.md](APP_WINDOW.md)) |
| pyglet | the OS windows, which report sizes and pointer events in device pixels and take sizes and positions in window units: a point on macOS, a device pixel on Windows and Linux |
| `backends/web/runner.py` | the browser backend, which takes the browser's device pixel ratio as the scale and never reads the app's request ([WEB_TARGET.md](WEB_TARGET.md)) |
| `backends/web/static/host.mjs` | the page's host, which owns the canvas and the input, and reads the browser's device pixel ratio ([WEB_TARGET.md](WEB_TARGET.md)) |
| `runtime/title_bar.py` | `WindowDragArea`, the custom header the user drags the OS window by ([APP_WINDOW.md](APP_WINDOW.md)) |
| the dev input layers | the dev modes that take an input event before the app, such as `dev/source_jump.py`, `dev/comment_mode.py` and `dev/layout_edit_mode.py` ([DEV_MODES.md](DEV_MODES.md)) |
| the dev bridge | the agent's screenshots and actions: `dev/bridge.py` and `_interaction/action.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the GPU frame | the frame drawn through OpenGL: `backends/pyglet/gpu_frame.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the widget tree | the root and the widgets below it, laid out and painted in logical pixels: `widgeting/widget_kernel.py` and `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the raster surfaces | the widgets that show pixels made at their device size: `widgets/raster_surface.py` and `matplotlib/figure.py` |
| `platform/ime.py` | `IMEManager`, the caret of the window's focused field and the OS window's location ([TEXT_EDITING.md](TEXT_EDITING.md)) |
| the IME patches | the modules that hand the OS input method the caret: `backends/pyglet/ime/windows.py` and `backends/pyglet/ime/macos.py` ([TEXT_EDITING.md](TEXT_EDITING.md)) |
| the OS input method | composes the text and asks for the caret |
| the accessibility bridge | the bridge that hands a window's semantics tree to the OS: `backends/pyglet/accessibility.py` and the `accessibility_macos.py`, `accessibility_windows.py` and `accessibility_linux.py` beside it ([ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| assistive technology | the clients of the OS's accessibility API, such as Narrator, Orca and VoiceOver |

### Sequence

A change of `App.ui_scale`, from the app's code to the next frame's layout.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant A as runtime/<br>app.py
    participant W as runtime/<br>window.py
    participant R as backends/pyglet/<br>runner.py
    participant P as pyglet
    participant U as runtime/<br>ui_scale.py
    participant G as the GPU frame
    participant T as the widget tree
    participant S as the raster surfaces

    C->>A: asks for a scale
    loop each open window
        A->>W: hands it the UI scale change
        W->>R: re-reads the UI scale
        R->>P: reads the OS window's size and pixel ratio
        R->>U: resolves the window's scale
        R->>W: writes the scale and the logical size
        W->>S: marks each one mounted in the window for layout
        R->>W: requests a frame
    end
    alt on the GPU path
        R->>G: draws the next frame
        G->>T: lays the root out at the new logical size
    else on the raster path
        R->>W: has a raster frame painted at the new scale
        W->>T: lays the root out at the new logical size
    end
    T->>S: lays out each marked one at the new scale
```

### Rules

- A window's `_scale` is the one factor between its logical pixels and its
  device pixels.
- The window-unit ratio is the one factor between a window's device pixels
  and its window units.
- Only `backends/pyglet/runner.py` reads the OS scale and the window-unit
  ratio from the platform.
- Only `backends/web/runner.py` reads the browser's device pixel ratio.
- Only `backends/pyglet/runner.py` and `backends/web/runner.py` write
  `_scale`.
- Only `backends/pyglet/runner.py` writes `_window_unit_ratio`.
- On the desktop, every size and position handed to the OS window or to the
  OS input method is in window units.
- A change of `App.ui_scale` keeps each window's device-pixel size.
- After a change of a window's `_scale`, the next frame lays out the root
  and every raster surface mounted in that window.
