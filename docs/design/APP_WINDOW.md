# App and Window

## Overview

`App` and `Window` let an app open OS windows with widget trees in them,
reach the app and each window from any widget, and end when the app is done.

### Structure

#### An app runs

The app, from its construction to the loop that realizes its windows.

```mermaid
flowchart LR
    code[the app's code]
    app["runtime/<br>app.py"]
    window["runtime/<br>window.py"]
    backend[The Backend]
    dev[the dev runner]

    code -- "runs it, constructed around the main window" --> app
    app -- "opens the main window" --> window
    app -- "starts the loop" --> backend
    app -- "hands itself over" --> dev
    dev -- "starts the desktop loop" --> backend
    dev -- "instruments each window as it registers and unregisters" --> app
    backend -- "takes the windows to realize" --> app
    app -- "hands over each window that opens while the loop runs" --> backend
    backend -- "realizes it" --> window

    classDef endpoint fill:none
    class code,dev endpoint
```

#### A window opens and closes

A window, from its construction to its close.

```mermaid
flowchart LR
    code[the app's code]
    window["runtime/<br>window.py"]
    app["runtime/<br>app.py"]
    chrome["runtime/<br>chrome.py"]
    titlebar["runtime/<br>title_bar.py"]
    winsizing["runtime/<br>window_sizing.py"]
    alignment["layout/<br>alignment.py"]
    nodes[the interaction nodes]
    navigator[the navigator]
    overlay[the overlay]
    geometry[the root Geometry]
    tree[the widget tree]
    viewmodels[the ViewModels]
    menubar[the menu bar]
    tray[the tray]
    badge[the badge]
    dev[the dev runner]

    code -- "constructs, opens, operates and closes it" --> window
    window -- "parses its size and its position" --> winsizing
    winsizing -- "checks a position against the nine points" --> alignment
    window -- "joins the app made last, when it was given none" --> app
    window -- "registers while open" --> app
    window -- "reports a shown or hidden window" --> app
    app -- "closes every window on exit" --> window
    window -- "the decoration it was given" --> chrome
    window -- "wraps a custom header" --> titlebar
    titlebar -- "a drag of the header" --> window
    window -- "reports the OS window moved under the drag" --> titlebar
    titlebar -- "takes the drag through a draggable node" --> nodes
    window -- "builds the root navigator around the content" --> navigator
    window -- "builds the overlay from its factory" --> overlay
    window -- "puts the root Geometry above the content" --> geometry
    window -- "mounts and unmounts the root" --> tree
    window -- "measures the content of an auto side" --> tree
    window -- "stops the ViewModels of an unmounted root" --> viewmodels
    window -- "drives the window's menu bar" --> menubar
    app -- "the visible windows, for the Dock icon" --> tray
    app -- "shows the badge again for a shown window" --> badge
    dev -- "rebuilds the content and commits it in place" --> window

    classDef endpoint fill:none
    class code,alignment,nodes,navigator,overlay,geometry,tree,viewmodels,menubar,tray,badge,dev endpoint
```

#### A widget finds its app and its window

A lookup from a widget, at once or through a stand-in kept for later.

```mermaid
flowchart LR
    code[the app's code]
    app["runtime/<br>app.py"]
    window["runtime/<br>window.py"]
    proxy["runtime/<br>proxy.py"]
    protocols["runtime/<br>protocols.py"]
    lookup["widgeting/<br>context_lookup.py"]
    tree[the widget tree]
    others[the other lookups]

    code -- "resolves the app from a mounted widget" --> app
    code -- "resolves the window from a mounted widget" --> window
    code -- "keeps a stand-in made from a widget" --> proxy
    code -- "types the app and the window a ViewModel takes" --> protocols
    proxy -- "forwards their surface" --> protocols
    proxy -- "builds on the stand-in base" --> lookup
    app -- "makes the stand-in" --> proxy
    window -- "makes the stand-in" --> proxy
    proxy -- "forwards each call to the app it resolves" --> app
    proxy -- "forwards each call to the window it resolves" --> window
    app -- "finds the nearest scope, remembered while mounted" --> lookup
    window -- "finds the nearest scope" --> lookup
    lookup -- "the AppScope a walk ends at" --> app
    lookup -- "the WindowScope a walk ends at" --> window
    tree -- "runs a stand-in's lookup at each mount" --> lookup
    tree -- "forgets the remembered AppScope at mount and unmount" --> lookup
    others -- "walk up to a provider, or to the window that owns one" --> lookup
    others -- "build their stand-ins on the base" --> lookup

    classDef endpoint fill:none
    class code,tree,others endpoint
```

#### An app-wide setting reaches the windows

A theme or a UI scale, from the app to every open window.

```mermaid
flowchart LR
    code[the app's code]
    app["runtime/<br>app.py"]
    window["runtime/<br>window.py"]
    theme[the theme]
    readers[the theme readers]

    code -- "switches the theme or the UI scale" --> app
    app -- "holds the app's theme" --> theme
    theme -- "a theme change" --> app
    app -- "invalidates each open window's readers" --> readers
    app -- "redraws each open window in the new theme" --> window
    app -- "hands each open window a UI scale change" --> window

    classDef endpoint fill:none
    class code,theme,readers endpoint
```

#### A window takes part in a frame

A window's part in each frame, which [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md) draws whole.

```mermaid
flowchart LR
    backend[The Backend]
    window["runtime/<br>window.py"]
    queues[the frame-start queues]
    pass[the layout pass]

    backend -- "runs the window's part of each frame" --> window
    window -- "runs the frame-start queues" --> queues
    window -- "asks whether a child is pending" --> pass
    window -- "requests a frame" --> backend

    classDef endpoint fill:none
    class queues,pass endpoint
```

#### A window renders to a file

A window drawn once, with no loop, into a file or an image.

```mermaid
flowchart LR
    code[the app's code]
    bridge[the dev bridge]
    app["runtime/<br>app.py"]
    window["runtime/<br>window.py"]
    queues[the frame-start queues]
    pass[the layout pass]
    tree[the widget tree]
    pending[the async work]

    code -- "renders the main window to a file" --> app
    app -- "renders the main window" --> window
    code -- "renders it to a file" --> window
    bridge -- "renders a region to an image" --> window
    window -- "runs the rebuilds and the size callbacks a frame would" --> queues
    window -- "lays the root out" --> pass
    window -- "paints the root" --> tree
    window -- "drops the work no loop will run" --> pending

    classDef endpoint fill:none
    class code,bridge,queues,pass,tree,pending endpoint
```

#### A modal child blocks its parent

The input of a window that a modal child window blocks.

```mermaid
flowchart LR
    backend[The Backend]
    window["runtime/<br>window.py"]
    app["runtime/<br>app.py"]
    input[the pointer dispatch]

    backend -- "input events" --> window
    window -- "the open windows, for a modal child" --> app
    window -- "hands on a pointer event no modal child blocks" --> input

    classDef endpoint fill:none
    class input endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `runtime/app.py` | `App`, the runtime of the process, which decides when the app ends; `AppScope`, the widget a lookup for the app or the theme ends at |
| `runtime/window.py` | `Window`, one OS window's lifetime; `WindowScope`, the widget a lookup for the window ends at |
| `runtime/proxy.py` | `AppProxy` and `WindowProxy`, the stand-ins `App.proxy` and `Window.proxy` make from a widget |
| `runtime/protocols.py` | `AppProtocol` and `WindowProtocol`, the surfaces a ViewModel is typed against |
| `runtime/chrome.py` | `OSChrome` and `CustomChrome`, the decoration a window asks for |
| `runtime/title_bar.py` | `WindowDragArea`, the custom header the user drags the OS window by |
| `runtime/window_sizing.py` | `WindowSizing`, a window's size, fixed or its content's, and `WindowPosition`, its place on a screen |
| `widgeting/context_lookup.py` | the walk up from a widget behind every `X.of()`, and `ContextProxy`, the base of every `X.proxy()` |
| The Backend | the loop that realizes the open windows and runs their frames (Platforms) |
| `layout/alignment.py` | the nine-point vocabulary a position is written in ([LAYOUT.md](LAYOUT.md)) |
| the app's code | the app's own code: its entry point, its widgets and its ViewModels |
| the dev runner | `dev/__main__.py`, `dev/session.py` and `dev/controller.py`, which run the app under hot reload ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the interaction nodes | `widgets/interaction.py`, where `InteractionRegion` and `DraggableNode` live ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the navigator | `navigation/navigator.py`, the root navigator of a window ([NAVIGATION.md](NAVIGATION.md)) |
| the overlay | `overlay/overlay.py`, the overlay of a window ([OVERLAY.md](OVERLAY.md)) |
| the root Geometry | `layout/geometry.py`, which tracks the window's size for `Geometry.of` ([GEOMETRY.md](GEOMETRY.md)) |
| the widget tree | the root and the widgets below it, mounted through `widgeting/widget_lifecycle.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the ViewModels | `widgeting/view_model.py` ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| the menu bar | `menubar/controller.py`, the menu bar of a window ([MENU_BAR.md](MENU_BAR.md)) |
| the tray | `platform/tray.py` ([TRAY_ICON.md](TRAY_ICON.md)) |
| the badge | `platform/badge.py`, the badge on the app's Dock or taskbar icon |
| the other lookups | `Overlay.of`, `Navigator.of`, `Theme.of` and the stand-ins of the first two, and the widgets that find their window: `overlay/`, `navigation/`, `theme/theme.py`, `theme/dependency.py`, `menubar/`, `widgets/editable_text.py`, `widgets/interaction.py` and `widgets/raster_surface.py` ([OVERLAY.md](OVERLAY.md), [NAVIGATION.md](NAVIGATION.md), [STYLE_THEME.md](STYLE_THEME.md), [THEME_CONSUMPTION.md](THEME_CONSUMPTION.md), [MENU_BAR.md](MENU_BAR.md), [TEXT_EDITING.md](TEXT_EDITING.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the theme | `theme/manager.py`, which holds the app's current theme ([STYLE_THEME.md](STYLE_THEME.md)) |
| the theme readers | `theme/dependency.py`, which invalidates the widgets that read the theme ([THEME_CONSUMPTION.md](THEME_CONSUMPTION.md)) |
| the dev bridge | `dev/bridge.py`, which renders a window for an agent ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the frame-start queues | `widgeting/widget_size_change.py`, `widgeting/widget_binding.py`, `widgeting/widget_builder.py` and `widgeting/view_model.py`: the size callbacks, the rebuilds and the ViewModel stops a frame runs first ([GEOMETRY.md](GEOMETRY.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [VIEW_MODEL.md](VIEW_MODEL.md)) |
| the layout pass | `layout/layout_utils.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the async work | `widgeting/callbacks.py`, the work a mount spawned for a loop to run ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the pointer dispatch | `runtime/app_events.py`, which takes a pointer event to its widget ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |

### Types

The classes an app or a design system constructs and subclasses, and the
stand-ins a ViewModel holds.

```mermaid
classDiagram
    App <|-- MaterialApp
    Window <|-- MaterialWindow
    AppProtocol <|.. App
    WindowProtocol <|.. Window
    AppProtocol <|.. AppProxy
    WindowProtocol <|.. WindowProxy
    ContextProxy <|-- AppProxy
    ContextProxy <|-- WindowProxy
    Widget <|-- AppScope
    Widget <|-- WindowScope
    App *-- Window : the open windows
    App *-- TrayIcon
    Window *-- AppScope : the root
    AppScope *-- WindowScope : its child
    Window *-- OSChrome
    Window *-- CustomChrome
    CustomChrome *-- Border
    Window *-- Navigator
    Window *-- Overlay
```

| Class | Role |
| --- | --- |
| `App` | the runtime of the process, constructed around its main window |
| `MaterialApp` | an `App` whose default theme is Material's, in `material/app.py` |
| `Window` | one OS window's lifetime; its `_build_default_navigator` and `_build_default_overlay` give a window without its own the defaults |
| `MaterialWindow` | a `Window` with Material's navigator, overlay and background, in `material/window.py` |
| `AppProtocol`, `WindowProtocol` | what a ViewModel calls on the app and on its window |
| `ContextProxy` | a stand-in that resolves an `of()` lookup from one widget at each use |
| `AppProxy`, `WindowProxy` | the stand-ins for the app and the window |
| `AppScope` | the widget a lookup for the app or the theme ends at |
| `WindowScope` | the widget a lookup for the window ends at |
| `OSChrome` | an OS title bar, in one of the OS's window styles |
| `CustomChrome`, `Border` | a header drawn in the tree, with the window's corners and border |
| `TrayIcon` | the tray icon an app runs with ([TRAY_ICON.md](TRAY_ICON.md)) |
| `Navigator`, `Overlay` | the root navigator and the overlay ([NAVIGATION.md](NAVIGATION.md), [OVERLAY.md](OVERLAY.md)) |
| `Widget` | the base ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| The Backend | The Desktop Backend | The Desktop Backend | The Desktop Backend | `backends/web/runner.py` ([WEB_TARGET.md](WEB_TARGET.md)) |

- A backend sets the app's `_realize_window_hook` before it realizes the
  windows already open, in open order.
- Only the backend that realizes a window gives it a `_window`, an
  `_event_loop`, a `_mouse_cursor_sink` and a `_ui_scale_sink`.
- The OS close button reaches a window only through
  `_handle_close_request`.

### Sequence

#### The loop realizes the windows

The main window, from the app's construction to the backend that realizes
it.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant A as runtime/<br>app.py
    participant W as runtime/<br>window.py
    participant D as the dev runner
    participant B as The Backend

    C->>A: constructs it around the main window
    A->>W: opens the main window
    W->>A: registers, with no loop to realize it yet
    C->>A: runs it
    alt under the dev runner
        A->>D: hands itself over, and returns
        D->>B: starts the desktop loop
    else
        A->>B: starts the loop
    end
    B->>A: sets the realize hook
    loop each window open so far, in open order
        B->>W: realizes it
    end
    opt a window opens while the loop runs
        W->>A: registers
        A->>B: hands it over through the hook
        B->>W: realizes it
    end
```

#### A window opens

One `open()`, from the root factory to the backend.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant W as runtime/<br>window.py
    participant A as runtime/<br>app.py
    participant N as the navigator
    participant O as the overlay
    participant T as the widget tree
    participant B as The Backend

    C->>W: opens it
    opt it was given no app
        W->>A: joins the app made last
    end
    W->>N: builds the root navigator around the content, unless the content is one
    W->>O: builds the overlay from its factory
    W->>T: puts the chrome, the scopes and the root Geometry above the navigator and the overlay
    W->>T: mounts the root
    opt a dimension is auto
        W->>T: measures the content
    end
    W->>A: registers
    opt the loop runs
        A->>B: hands it over through the hook
    end
```

#### A window closes

One `close()`, from its children to the menu bar.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant W as runtime/<br>window.py
    participant Wo as runtime/<br>window.py (another)
    participant T as the widget tree
    participant V as the ViewModels
    participant B as The Backend
    participant A as runtime/<br>app.py
    participant M as the menu bar

    C->>W: closes it
    loop each open child, children of children included
        W->>Wo: closes it
    end
    W->>T: unmounts the root
    W->>V: stops the ViewModels of the unmounted root
    opt the window has an OS window
        W->>B: closes the OS window
    end
    W->>A: unregisters
    opt the exit policy ends the app
        A->>Wo: closes every window still open, the last opened first
        opt on the desktop
            A->>B: stops the loop
        end
    end
    W->>M: reports the close
```

### Rules

- Every widget of a window's tree, the overlay's entries included, sits
  under the window's `AppScope`, then its `WindowScope`, then the root
  `Geometry`.
- While an open modal child blocks a window, `_dispatch_mouse_*`,
  `_dispatch_key_*`, `_dispatch_text*`, `_dispatch_ime_composition` and
  `_dispatch_file_drop` deliver nothing. A blocked key or text entry returns
  `True`.
- Nothing in `runtime/` imports `backends/` or pyglet at module top level.

## The Desktop Backend

On Windows, Linux and macOS, the app runs on pyglet, with an OS window for
each open `Window`.

### Structure

#### The pyglet loop

The pyglet loop, from its start to its end.

```mermaid
flowchart LR
    runner["backends/pyglet/<br>runner.py"]
    app["runtime/<br>app.py"]
    window["runtime/<br>window.py"]
    eventloop[the event loop]
    thread[the UI thread and the clock]
    tray[the tray]
    badge[the badge]
    pending[the async work]
    pyglet[pyglet]

    app -- "starts the loop" --> runner
    runner -- "the UI thread and its clock" --> thread
    runner -- "creates and runs the loop" --> eventloop
    eventloop -- "draws the frames" --> runner
    eventloop -- "runs on the platform loop" --> pyglet
    runner -- "draws each open window's frame" --> window
    runner -- "takes each window to realize, open now or later" --> app
    runner -- "reads the exit policy, for a loop with no window" --> app
    runner -- "installs the tray and the badge while the loop runs" --> app
    app -- "installs and removes it" --> tray
    app -- "shows and removes it" --> badge
    app -- "stops the loop" --> pyglet
    runner -- "drops the work left pending when the loop ends" --> pending

    classDef endpoint fill:none
    class app,window,eventloop,thread,tray,badge,pending,pyglet endpoint
```

#### An OS window is made

One open `Window`, from the app's hand-over to its shown OS window.

```mermaid
flowchart LR
    runner["backends/pyglet/<br>runner.py"]
    app["runtime/<br>app.py"]
    window["runtime/<br>window.py"]
    chrome["runtime/<br>chrome.py"]
    scale[the UI scale]
    placement["backends/pyglet/<br>window_placement.py"]
    alignment["layout/<br>alignment.py"]
    patches[the platform patches]
    a11y[assistive technology]
    pyglet[pyglet]

    runner -- "reads what the OS window is made from" --> window
    runner -- "the OS window style" --> chrome
    runner -- "the app-wide settings the OS window takes" --> app
    runner -- "resolves the window's scale" --> scale
    runner -- "creates and shows the OS window" --> pyglet
    runner -- "places the OS window" --> placement
    placement -- "splits an alignment into its two axes" --> alignment
    placement -- "moves the frame inside the work area" --> pyglet
    runner -- "patches the OS window's input" --> patches
    runner -- "hands the window to the OS's accessibility" --> a11y
    runner -- "attaches the OS window, the loop and the sinks" --> window

    classDef endpoint fill:none
    class app,window,chrome,scale,alignment,patches,a11y,pyglet endpoint
```

#### The OS window's events

The events of one OS window, to its `Window`, and the calls back.

```mermaid
flowchart LR
    runner["backends/pyglet/<br>runner.py"]
    window["runtime/<br>window.py"]
    pyglet[pyglet]
    devlayers[the dev input layers]
    journal[the interaction journal]
    patches[the platform patches]
    a11y[assistive technology]
    gpu[the GPU frame]

    pyglet -- "the OS window's events" --> runner
    runner -- "offers each input event first" --> devlayers
    runner -- "records the human's input" --> journal
    runner -- "input events, in logical pixels" --> window
    runner -- "keeps it in step with the OS window" --> window
    runner -- "the close button" --> window
    runner -- "asks for an activated window's modal child" --> window
    runner -- "brings the modal child forward" --> pyglet
    runner -- "draws a frame on the GPU" --> gpu
    runner -- "paints a raster frame" --> window
    runner -- "drops the input method's conversation on focus loss" --> patches
    runner -- "the window's focus" --> a11y
    runner -- "pushes the tree after a changed frame" --> a11y
    window -- "shows a cursor" --> runner
    window -- "re-reads the UI scale" --> runner
    runner -- "sets the cursor" --> pyglet
    window -- "operates and closes the OS window" --> pyglet
    window -- "presents each frame" --> pyglet

    classDef endpoint fill:none
    class window,pyglet,devlayers,journal,patches,a11y,gpu endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `backends/pyglet/runner.py` | `run_app`, which runs the pyglet loop, and `_realize_window`, which gives one open `Window` its OS window and hands it that window's events |
| `runtime/app.py` | `App` (Overview) |
| `runtime/window.py` | `Window` (Overview) |
| `runtime/chrome.py` | the decoration a window asks for (Overview) |
| the event loop | `backends/pyglet/event_loop.py`, which wakes for the OS events, the clock and a requested frame ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the UI thread and the clock | `runtime/threading.py` and `observable/runtime.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md), [OBSERVABLE.md](OBSERVABLE.md)) |
| the tray | `platform/tray.py` ([TRAY_ICON.md](TRAY_ICON.md)) |
| the badge | `platform/badge.py`, the badge on the app's Dock or taskbar icon |
| the async work | `widgeting/callbacks.py`, the work a mount spawned for a loop to run ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| pyglet | the OS windows, their events and the platform loop |
| the UI scale | `runtime/ui_scale.py` ([UI_SCALE.md](UI_SCALE.md)) |
| `backends/pyglet/window_placement.py` | places the OS window's frame inside the screen's work area |
| `layout/alignment.py` | the nine-point vocabulary (Overview) |
| the platform patches | `backends/pyglet/ime/macos.py`, `ime/windows.py`, `ime/linux.py`, `text_commands_macos.py`, `first_mouse_macos.py` and `mouse_cursor_macos.py`: the input method, the caret keys, the first click and the cursors pyglet lacks ([TEXT_EDITING.md](TEXT_EDITING.md)) |
| assistive technology | `backends/pyglet/accessibility.py` and the `accessibility_macos.py`, `accessibility_windows.py` and `accessibility_linux.py` beside it ([ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the GPU frame | `backends/pyglet/gpu_frame.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the dev input layers | `dev/source_jump.py`, `dev/comment_mode.py` and `dev/layout_edit_mode.py` ([DEV_MODES.md](DEV_MODES.md)) |
| the interaction journal | `dev/interaction.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |

### Sequence

#### The loop starts and ends

One `run_app`, from the UI thread to the cleared windows.

```mermaid
sequenceDiagram
    participant A as runtime/<br>app.py
    participant R as backends/pyglet/<br>runner.py
    participant K as the UI thread and the clock
    participant L as the event loop
    participant W as runtime/<br>window.py
    participant P as the async work

    A->>R: starts the loop
    R->>K: names the UI thread, installs pyglet's clock
    R->>L: creates the loop
    R->>A: sets the loop
    R->>K: installs the loop's clock
    R->>A: sets the realize hook
    loop each window open so far, in open order
        R->>W: realizes it
    end
    R->>A: installs the tray and the badge
    R->>L: runs the loop
    L-->>R: the loop has ended
    R->>P: drops the work left pending
    R->>A: removes the badge, then the tray
    R->>A: clears the loop and the realize hook
    R->>W: clears each open window's OS window and loop
```

#### A window is realized

One open `Window`, from the app's hand-over to the attached scale sink.

```mermaid
sequenceDiagram
    participant A as runtime/<br>app.py
    participant R as backends/pyglet/<br>runner.py
    participant W as runtime/<br>window.py
    participant P as pyglet
    participant Q as backends/pyglet/<br>window_placement.py
    participant X as the platform patches
    participant Y as assistive technology

    A->>R: hands over a window that opened
    R->>W: reads the size, the title, the chrome and whether it is hidden
    R->>P: creates the OS window, hidden
    R->>A: reads the requested scale
    R->>P: sizes the OS window for the scale
    R->>W: attaches the OS window and the loop
    R->>A: reads the icon
    R->>P: sets the icon
    R->>W: attaches the cursor sink, reports the OS window exists
    R->>Q: places the OS window
    Q->>P: moves the frame inside the work area
    R->>X: patches the input method, the caret keys and the first click
    R->>Y: installs the bridge
    opt the window is not hidden
        R->>P: shows and activates the OS window
    end
    R->>W: attaches the scale sink
```

### Rules

- After `run_app` returns, the app holds neither the ended loop nor its
  realize hook, and no open window holds the loop or its OS window.
