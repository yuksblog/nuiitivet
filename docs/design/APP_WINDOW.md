# App and Window

## Overview

`App` and `Window` let an app show windows with widget trees in them. They
end the app when it is done. Any widget reaches its app and its window.

### Structure

#### An app runs

The app, from its construction to the loop that realizes its windows.

```mermaid
flowchart LR
    code[the app's code]
    app["runtime/<br>app.py"]
    window["runtime/<br>window.py"]
    backend[The Backend]
    pools[the worker pools]
    dev[the dev runner]

    code -- "constructs and runs it" --> app
    app -- "opens the main window" --> window
    app -- "warms the pools" --> pools
    app -- "starts the loop" --> backend
    app -- "hands itself over" --> dev
    dev -- "starts the desktop loop" --> backend
    backend -- "takes the windows to realize" --> app
    app -- "hands over each window that opens while the loop runs" --> backend
    backend -- "realizes the windows it can show" --> window
    backend -- "installs the badge while the loop runs" --> app
    app -- "changes the frame-rate cap" --> backend

    classDef endpoint fill:none
    class code,pools,dev endpoint
```

#### A window joins and leaves the app

A window, from the app it joins to the app it leaves.

```mermaid
flowchart LR
    code[the app's code]
    window["runtime/<br>window.py"]
    app["runtime/<br>app.py"]
    title[observable/]
    tree[the widget tree]
    queues[the frame-start queues]
    menubar[the menu bar]
    tray[the tray]
    badge[the badge]
    dev[the dev runner]

    code -- "opens, operates and closes it" --> window
    window -- "joins the app made last, when it was given none" --> app
    window -- "registers while open" --> app
    window -- "lists the open windows, for its children" --> app
    window -- "reports each change of what is visible" --> app
    app -- "closes every window on exit" --> window
    window -- "follows its title while open" --> title
    window -- "unmounts the root at its close" --> tree
    window -- "runs the ViewModel stops the unmount left" --> queues
    window -- "hands it the menu model" --> menubar
    window -- "reports its close" --> menubar
    window -- "asks whether the tray shows, to warn before a hide" --> tray
    app -- "hands over the count of visible windows, for the Dock icon" --> tray
    app -- "refreshes the badge on each change" --> badge
    app -- "hands over each window as it registers and unregisters" --> dev
    dev -- "lists the open windows" --> app
    dev -- "attaches the dev layers and the recorder" --> window

    classDef endpoint fill:none
    class code,title,tree,queues,menubar,tray,badge,dev endpoint
```

#### A window builds its tree

A window's root, from the content's factory to the mounted tree.

```mermaid
flowchart LR
    code[the app's code]
    window["runtime/<br>window.py"]
    dswindow[a design system's window]
    navigator[the navigator]
    overlay[the overlay]
    containers[the root's containers]
    chrome["runtime/<br>chrome.py"]
    titlebar["runtime/<br>title_bar.py"]
    menubar[the menu bar]
    geometry[the root Geometry]
    app["runtime/<br>app.py"]
    tree[the widget tree]

    window -- "builds the content and the overlay from their factories" --> code
    window -- "asks for the default navigator and overlay" --> dswindow
    window -- "wraps the content in the default root navigator" --> navigator
    window -- "builds the default overlay" --> overlay
    window -- "stacks the navigator and the overlay, below a header or a slot" --> containers
    window -- "reads the decoration it was given" --> chrome
    window -- "wraps a custom header" --> titlebar
    window -- "inserts the default slot below the header" --> menubar
    window -- "puts the root Geometry above the content" --> geometry
    window -- "puts the AppScope at the root" --> app
    window -- "mounts the root" --> tree

    classDef endpoint fill:none
    class code,dswindow,navigator,overlay,containers,menubar,geometry,tree endpoint
```

#### A hot reload swaps the content

A window's content, from the reloaded factory to the new tree mounted in
place of the old.

```mermaid
flowchart LR
    dev[the dev runner]
    window["runtime/<br>window.py"]
    code[the app's code]
    tree[the widget tree]
    queues[the frame-start queues]

    dev -- "rebuilds the content and commits it in place" --> window
    window -- "builds the content and the overlay from their factories" --> code
    window -- "unmounts the old root, mounts the new" --> tree
    window -- "runs the old tree's ViewModel stops" --> queues

    classDef endpoint fill:none
    class dev,code,tree,queues endpoint
```

#### A window takes its size

A window's size and position, from what it was given to what it opens
with.

```mermaid
flowchart LR
    code[the app's code]
    window["runtime/<br>window.py"]
    winsizing["runtime/<br>window_sizing.py"]
    alignment["layout/<br>alignment.py"]
    tree[the widget tree]

    code -- "gives it a size and a position" --> window
    window -- "parses its size and its position" --> winsizing
    winsizing -- "checks a position against the nine points" --> alignment
    window -- "measures the content of an auto side" --> tree

    classDef endpoint fill:none
    class code,alignment,tree endpoint
```

#### A custom header drags the window

A drag of a custom header, from the pointer to the window it moves.

```mermaid
flowchart LR
    titlebar["runtime/<br>title_bar.py"]
    window["runtime/<br>window.py"]
    nodes[the interaction nodes]

    titlebar -- "takes the drag through a draggable node" --> nodes
    titlebar -- "hands on each drag of the header" --> window
    window -- "reports the OS window moved under the drag" --> titlebar
    titlebar -- "shifts the drag's last position by the move" --> nodes

    classDef endpoint fill:none
    class nodes endpoint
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
    code -- "calls the app or the window through a stand-in" --> proxy
    code -- "types a ViewModel's app and window against them" --> protocols
    app -- "makes the stand-in" --> proxy
    window -- "makes the stand-in" --> proxy
    proxy -- "forwards each call to the app it resolves" --> app
    proxy -- "forwards each call to the window it resolves" --> window
    app -- "finds the nearest AppScope, remembered while mounted" --> lookup
    window -- "finds the nearest WindowScope" --> lookup
    lookup -- "walks up the parent links" --> tree
    lookup -- "ends a walk at an AppScope" --> app
    lookup -- "ends a walk at a WindowScope" --> window
    tree -- "runs a stand-in's lookup at each mount" --> lookup
    tree -- "forgets the remembered AppScope at mount and unmount" --> lookup
    others -- "walk up to a provider, an AppScope or a window" --> lookup
    others -- "fall back to the window's navigator or overlay" --> window
    others -- "read the theme an AppScope holds" --> app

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
    app -- "sets the app's theme" --> theme
    theme -- "a theme change" --> app
    app -- "invalidates each open window's readers" --> readers
    app -- "redraws each open window in the new theme" --> window
    window -- "resolves its background in the app's theme" --> theme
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
    pending[the waiting work]

    code -- "renders the main window to a file" --> app
    app -- "renders the main window" --> window
    code -- "renders it to a file" --> window
    bridge -- "renders the window, or a region of it, to an image" --> window
    window -- "runs the work the next frames would" --> queues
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
    bridge[the dev bridge]
    window["runtime/<br>window.py"]
    app["runtime/<br>app.py"]
    input[the pointer dispatch]
    nodes[the interaction nodes]

    backend -- "input events" --> window
    bridge -- "asks whether a modal child blocks it" --> window
    window -- "lists the open windows, for a modal child" --> app
    window -- "hands on a pointer event no modal child blocks" --> input
    window -- "hands on a key, text or semantics action no modal child blocks" --> nodes

    classDef endpoint fill:none
    class bridge,input,nodes endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `runtime/app.py` | `App`, the runtime of the process, which decides when the app ends; `AppScope`, the widget a lookup for the app or the theme ends at |
| `runtime/window.py` | `Window`, one OS window's lifetime; `WindowScope`, the widget a lookup for the window ends at |
| `runtime/proxy.py` | `AppProxy` and `WindowProxy`, the `ContextProxy` subclasses that `App.proxy` and `Window.proxy` make from a widget |
| `runtime/protocols.py` | `AppProtocol` and `WindowProtocol`, the surfaces a ViewModel is typed against, which `App`, `Window` and their stand-ins keep |
| `runtime/chrome.py` | `OSChrome` and `CustomChrome` with its `Border`, the decoration a window asks for |
| `runtime/title_bar.py` | `WindowDragArea`, an `InteractionRegion` subclass, the custom header the user drags the OS window by |
| `runtime/window_sizing.py` | `WindowSizing`, a window's size, fixed or its content's, and `WindowPosition`, its place on a screen |
| `widgeting/context_lookup.py` | the walk up from a widget behind every `X.of()`, and `ContextProxy`, the base of the `X.proxy()` stand-ins that look up at each use, such as `AppProxy` and `NavigatorProxy` |
| The Backend | the loop that realizes the open windows and runs their frames (Platforms) |
| the app's code | the app's own code: its entry point, its widgets and its ViewModels |
| the worker pools | the Pythons and the page's workers that run the functions marked to run off the UI thread: `remote/worker.py` ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the dev runner | the code that runs the app under hot reload on the desktop: `dev/__main__.py`, `dev/session.py`, `dev/controller.py` and `dev/restart.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `observable/` | the `State` a title may be, followed through `StateBase` in `observable/protocols.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the tray | the tray icon an app runs with: `platform/tray.py` ([TRAY_ICON.md](TRAY_ICON.md)) |
| the badge | the badge on the app's Dock or taskbar icon: `platform/badge.py` |
| a design system's window | the `Window` subclass a design system gives its own default navigator, overlay and background ([MATERIAL.md](MATERIAL.md)) |
| the navigator | the root navigator of a window: `navigation/navigator.py` ([NAVIGATION.md](NAVIGATION.md)) |
| the overlay | the overlay of a window: `overlay/overlay.py` ([OVERLAY.md](OVERLAY.md)) |
| the root's containers | the containers that stack the navigator and the overlay and put a header or the menu slot above them: `layout/stack.py`, `layout/column.py` and `layout/container.py` ([LAYOUT.md](LAYOUT.md)) |
| the menu bar | the menu bar of a window and its default slot: `menubar/controller.py` and `menubar/slots.py` ([MENU_BAR.md](MENU_BAR.md)) |
| the root Geometry | the provider that tracks the window's size for `Geometry.of`: `layout/geometry.py` ([GEOMETRY.md](GEOMETRY.md)) |
| the widget tree | the root and the widgets below it, mounted, measured and painted through `widgeting/widget.py` and `widgeting/widget_lifecycle.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the frame-start queues | the size callbacks, the rebuilds and the ViewModel stops a frame runs first, and the function that runs them: `widgeting/frame_start.py`, `widgeting/widget_size_change.py`, `widgeting/widget_binding.py`, `widgeting/widget_builder.py` and `widgeting/view_model.py` ([GEOMETRY.md](GEOMETRY.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [VIEW_MODEL.md](VIEW_MODEL.md)) |
| `layout/alignment.py` | the nine-point vocabulary a position is written in ([LAYOUT.md](LAYOUT.md)) |
| the interaction nodes | the nodes a widget takes input through, `DraggableNode`, the focused `FocusNode` and the `ShortcutNode`s among them: `widgets/interaction.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the other lookups | the code that walks up from a widget to a provider, an `AppScope` or its window, such as `navigation/navigator.py`, `theme/theme.py` and `widgets/editable_text.py` ([NAVIGATION.md](NAVIGATION.md), [THEME.md](THEME.md), [TEXT_EDITING.md](TEXT_EDITING.md)) |
| the theme | the app's current theme and the colours resolved in it: `theme/manager.py`, `theme/plain_theme.py` and `theme/resolver.py` ([THEME.md](THEME.md)) |
| the theme readers | the widgets that read the theme, invalidated through `theme/dependency.py` ([THEME.md](THEME.md)) |
| the layout pass | the frame's layout: `layout/layout_utils.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the dev bridge | the agent's screenshots and actions: `dev/bridge.py` and `_interaction/action.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the waiting work | the work a mount spawned for a loop to run: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the pointer dispatch | the path a pointer event or a dropped file takes to its widget: `runtime/app_events.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| The Backend | The Desktop Backend | The Desktop Backend | The Desktop Backend | `backends/web/runner.py` ([WEB_TARGET.md](WEB_TARGET.md)) |

- A backend sets the app's `_realize_window_hook` before it realizes the
  windows already open, in open order.
- No module but the backend that realizes a window gives it a `_window`, an
  `_event_loop`, a `_mouse_cursor_sink` or a `_ui_scale_sink`.
- The OS close button reaches a window only through
  `_handle_close_request`.

### Sequence

The open windows, from the app's construction to the backend that realizes
each.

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
        B->>W: realizes it, if it can show it
    end
    opt a window opens while the loop runs
        W->>A: registers
        A->>B: hands it over through the hook
        B->>W: realizes it, if it can show it
    end
```

### Rules

- Every widget of a window's tree, the overlay's entries included, sits
  under the window's `AppScope`, then its `WindowScope`, then the root
  `Geometry`.
- While an open modal child blocks a window, no input reaches its tree: no
  pointer, key, text, IME or file-drop event, no semantics action and no
  modifier change. The reset of the modifier keys when the window deactivates
  still reaches it.
- Nothing in `runtime/` imports `backends/`, `dev/` or pyglet at module top
  level.
- `runtime/` imports no design system's package.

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
    eventloop[the event loop]
    thread[the UI thread and the clock]
    tray[the tray]
    badge[the badge]
    pending[the waiting work]
    pyglet[pyglet]

    app -- "starts the loop" --> runner
    runner -- "installs the UI thread and the clock" --> thread
    runner -- "patches its macOS view" --> pyglet
    runner -- "creates and runs the loop" --> eventloop
    eventloop -- "runs on the platform loop" --> pyglet
    runner -- "gives the app the loop and its frame-rate cap" --> app
    runner -- "takes each window to realize, open now or later" --> app
    runner -- "reads the exit policy, for a loop with no window" --> app
    runner -- "installs the tray and the badge while the loop runs" --> app
    app -- "installs and removes it" --> tray
    app -- "shows and removes it" --> badge
    app -- "stops the loop" --> pyglet
    runner -- "drops the work left pending when the loop ends" --> pending
    runner -- "restores pyglet's previous loop when the loop ends" --> pyglet

    classDef endpoint fill:none
    class app,eventloop,thread,tray,badge,pending,pyglet endpoint
```

#### An OS window is made

One open `Window`, from the runner's call to its OS window.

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
    a11y[the accessibility bridge]
    menubar[the menu bar]
    pyglet[pyglet]

    runner -- "reads what the OS window is made from" --> window
    runner -- "reads the OS window style" --> chrome
    runner -- "the app-wide settings the OS window takes" --> app
    runner -- "resolves the window's scale" --> scale
    runner -- "creates and shows the OS window" --> pyglet
    runner -- "places the OS window" --> placement
    placement -- "splits an alignment into its two axes" --> alignment
    placement -- "moves the frame inside the work area" --> pyglet
    runner -- "patches the OS window's input" --> patches
    runner -- "hands the window to the OS's accessibility" --> a11y
    runner -- "attaches the OS window, the loop and the sinks" --> window
    runner -- "reports that the OS window exists" --> window
    window -- "installs the platform bridge" --> menubar

    classDef endpoint fill:none
    class app,window,chrome,scale,alignment,patches,a11y,menubar,pyglet endpoint
```

#### Input reaches the window

The events of one OS window, from pyglet to its `Window`.

```mermaid
flowchart LR
    pyglet[pyglet]
    runner["backends/pyglet/<br>runner.py"]
    window["runtime/<br>window.py"]
    devlayers[the dev input layers]
    journal[the interaction journal]

    pyglet -- "the OS window's events" --> runner
    runner -- "offers an input event first" --> devlayers
    runner -- "records the human's input" --> journal
    runner -- "input events, in logical pixels" --> window
    runner -- "asks whether Escape goes back" --> window
    runner -- "reports the close button" --> window
    runner -- "asks for an activated window's modal child" --> window
    runner -- "brings the modal child forward" --> pyglet

    classDef endpoint fill:none
    class pyglet,window,devlayers,journal endpoint
```

#### The window and its OS window stay in step

The size, the scale, the focus and the cursor, between one `Window` and
its OS window.

```mermaid
flowchart LR
    runner["backends/pyglet/<br>runner.py"]
    window["runtime/<br>window.py"]
    scale[the UI scale]
    patches[the platform patches]
    a11y[the accessibility bridge]
    menubar[the menu bar]
    pyglet[pyglet]

    runner -- "keeps it in step with the OS window" --> window
    runner -- "resolves the window's scale" --> scale
    runner -- "drops the input method's conversation on focus loss" --> patches
    runner -- "the window's focus" --> a11y
    window -- "hands it the OS focus" --> menubar
    window -- "shows a cursor" --> runner
    window -- "re-reads the UI scale" --> runner
    runner -- "takes the cursors pyglet lacks" --> patches
    runner -- "sets the cursor" --> pyglet

    classDef endpoint fill:none
    class window,scale,patches,a11y,menubar,pyglet endpoint
```

#### The window drives its OS window

One `Window`'s calls on its OS window, from the app's code or its title.

```mermaid
flowchart LR
    code[the app's code]
    window["runtime/<br>window.py"]
    pyglet[pyglet]

    code -- "operates and closes it" --> window
    window -- "operates and closes the OS window" --> pyglet
    window -- "sets the caption its title holds" --> pyglet

    classDef endpoint fill:none
    class code,window,pyglet endpoint
```

#### A frame reaches the OS window

One window's frame, from the loop to the pixels on its OS window.

```mermaid
flowchart LR
    eventloop[the event loop]
    runner["backends/pyglet/<br>runner.py"]
    window["runtime/<br>window.py"]
    pyglet[pyglet]
    gpu[the GPU frame]
    chrome["runtime/<br>chrome.py"]
    overlays[the dev overlays]
    a11y[the accessibility bridge]

    eventloop -- "draws the frames" --> runner
    runner -- "draws each open window's frame" --> window
    window -- "presents each frame" --> pyglet
    pyglet -- "the OS window's draw event" --> runner
    runner -- "draws a frame on the GPU" --> gpu
    gpu -- "lays out and paints the window's tree" --> window
    gpu -- "reads the corners and the border" --> chrome
    gpu -- "paints the dev overlays over the frame" --> overlays
    runner -- "paints a raster frame" --> window
    window -- "paints the dev overlays over a raster frame" --> overlays
    runner -- "puts the raster frame on the OS window" --> pyglet
    runner -- "pushes the tree after a changed frame" --> a11y

    classDef endpoint fill:none
    class eventloop,window,pyglet,gpu,chrome,overlays,a11y endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `backends/pyglet/runner.py` | `run_app`, which runs the pyglet loop, and `_realize_window`, which gives one open `Window` its OS window and hands it that window's events |
| `backends/pyglet/window_placement.py` | places the OS window's frame inside the screen's work area |
| `runtime/app.py` | `App` (Overview) |
| `runtime/window.py` | `Window` (Overview) |
| `runtime/chrome.py` | the decoration a window asks for (Overview) |
| `layout/alignment.py` | the nine-point vocabulary (Overview) |
| the event loop | the loop that wakes for the OS events, the clock and a requested frame: `backends/pyglet/event_loop.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the UI thread and the clock | the thread a `State` write is marshalled to, and the clock its callbacks fire on: `runtime/threading.py` and `observable/runtime.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md), [OBSERVABLE.md](OBSERVABLE.md)) |
| the tray | the tray icon an app runs with: `platform/tray.py` ([TRAY_ICON.md](TRAY_ICON.md)) |
| the badge | the badge on the app's Dock or taskbar icon: `platform/badge.py` |
| the waiting work | the work a mount spawned for a loop to run: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| pyglet | the OS windows, their events and the platform loop |
| the UI scale | the scale a window draws at, from the app's request and the OS's: `runtime/ui_scale.py` ([UI_SCALE.md](UI_SCALE.md)) |
| the platform patches | the modules beside the runner that fill in what pyglet lacks on one OS, such as `backends/pyglet/ime/macos.py`, `text_commands_macos.py` and `mouse_cursor_macos.py` ([TEXT_EDITING.md](TEXT_EDITING.md)) |
| the accessibility bridge | the bridge that hands a window's semantics tree to the OS: `backends/pyglet/accessibility.py` and the `accessibility_macos.py`, `accessibility_windows.py` and `accessibility_linux.py` beside it ([ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the GPU frame | the frame drawn through OpenGL: `backends/pyglet/gpu_frame.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the dev input layers | the dev modes that take an input event before the app, such as `dev/source_jump.py`, `dev/comment_mode.py` and `dev/layout_edit_mode.py` ([DEV_MODES.md](DEV_MODES.md)) |
| the dev overlays | the marks the dev tools paint over a frame on screen, such as `dev/comment_overlay.py` and `dev/action_overlay.py` ([DEV_MODES.md](DEV_MODES.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the menu bar | the menu bar of a window: `menubar/controller.py` ([MENU_BAR.md](MENU_BAR.md)) |
| the app's code | the app's own code (Overview) |
| the interaction journal | the record of the human's input: `dev/interaction.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
