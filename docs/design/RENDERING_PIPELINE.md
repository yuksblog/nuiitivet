# Rendering Pipeline

## Overview

The rendering pipeline puts a window's tree on screen after it changes.
Each frame stays within its time.

### Structure

#### A frame is requested and drawn

A frame, from what wakes the backend to the request for the next one.

```mermaid
flowchart LR
    backend[The Backend]
    pass[The Layout Pass]
    window[the window]
    tree[the widget tree]
    observable[observable/]
    overlays[the dev overlays]

    window -- "requests a frame" --> backend
    backend -- "ticks the installed clock" --> observable
    backend -- "draws each shown window's frame" --> window
    backend -- "runs the frame's layout" --> pass
    backend -- "paints the root" --> tree
    window -- "runs a raster image's layout" --> pass
    window -- "paints a raster image" --> tree
    window -- "paints the dev overlays over a raster image" --> overlays
    window -- "asks whether a child is pending" --> pass
    pass -- "lays the root and the pending children out" --> tree

    classDef endpoint fill:none
    class window,tree,observable,overlays endpoint
```

#### A frame's start and length are read

The frame under way, from the backend that marks it to the code that reads
it.

```mermaid
flowchart LR
    backend[The Backend]
    pass[The Layout Pass]
    frameclock["widgeting/<br>frame_clock.py"]
    slowcalls["dev/<br>slow_calls.py"]

    backend -- "marks each frame's start and end" --> frameclock
    pass -- "reads whether a frame is under way, and its length" --> frameclock
    slowcalls -- "reads a frame's length" --> frameclock

    classDef endpoint fill:none
    class slowcalls endpoint
```

#### Idle work runs between frames

A slice of work, from the code that registers it to the backend that runs
it.

```mermaid
flowchart LR
    backend[The Backend]
    idle["widgeting/<br>idle_work.py"]
    lazy["layout/<br>lazy.py"]

    lazy -- "registers a task" --> idle
    backend -- "runs the idle work" --> idle

    classDef endpoint fill:none
    class lazy endpoint
```

#### The collector runs where the pacer allows

The cyclic garbage collector, from the backend's frames to the code that may
run it.

```mermaid
flowchart LR
    backend[The Backend]
    pacer["runtime/<br>gc_pacing.py"]
    collector[the collector]
    patcher["dev/<br>patcher.py"]

    backend -- "collects around the frames" --> pacer
    pacer -- "takes it over while the backend runs" --> collector
    patcher -- "thaws the heap and collects before it counts the living objects" --> collector
    patcher -- "reads whether the pacer froze the heap" --> pacer

    classDef endpoint fill:none
    class collector,patcher endpoint
```

#### A container lays out its children

A container's children, from the container to their layout.

```mermaid
flowchart LR
    pass[The Layout Pass]
    containers[the containers]
    lazy["layout/<br>lazy.py"]
    tree[the widget tree]

    containers -- "lay their children out through it" --> pass
    lazy -- "leaves its container pending at the deadline" --> pass
    pass -- "lays out each child" --> tree

    classDef endpoint fill:none
    class containers,lazy,tree endpoint
```

#### A container paints its children

A container's children, from the container's paint to each child.

```mermaid
flowchart LR
    pass[The Layout Pass]
    containers[the containers]
    tree[the widget tree]

    containers -- "paint their children through it" --> pass
    pass -- "paints each child at its rect" --> tree

    classDef endpoint fill:none
    class containers,tree endpoint
```

#### A widget is measured

A widget's size, from the code that measures it to the measurements kept on
it.

```mermaid
flowchart LR
    measure[The Measure]
    measurers[the code that measures]
    tree[the widget tree]

    measurers -- "measures a widget" --> measure
    measure -- "keeps the widget's measurements on it" --> tree

    classDef endpoint fill:none
    class measurers,tree endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| The Backend | the loop that wakes for the OS events, the clock and a requested frame, and draws the shown windows (Platforms) |
| The Layout Pass | a frame's layout, run to its deadline, and the paint of a container's children at their rects, a clean child from its recording: `layout/layout_utils.py`, `widgeting/unlaid_child.py` and `widgeting/paint_replay.py` (The Layout Pass) |
| The Measure | the measurements kept between layout passes: `layout/measure.py` and `layout/layout_engine.py` (The Measure) |
| `widgeting/frame_clock.py` | whether a frame is under way, when it began and how long a frame is |
| `widgeting/idle_work.py` | the tasks the backend runs between frames, within a budget |
| `runtime/gc_pacing.py` | `GcPacer`, which keeps the collector out of the frames |
| the window | the window a frame is drawn for, which draws a raster image itself on the desktop: `runtime/window.py`, and there `backends/pyglet/runner.py` and pyglet ([APP_WINDOW.md](APP_WINDOW.md)) |
| the widget tree | the root and the widgets below it, which keep their rects, their pending state and their measurements: `widgeting/widget_kernel.py` and `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `observable/` | the clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `dev/slow_calls.py` | the dev bridge's report of a slow call or a slow frame start ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the dev overlays | the marks the dev tools paint over a frame on screen, which ask for a frame to redraw them, such as `dev/comment_overlay.py`, `dev/layout_edit_overlay.py` and `dev/action_overlay.py` ([DEV_MODES.md](DEV_MODES.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `layout/lazy.py` | `LazyItems`, the items a lazy container holds, built as they come into view ([LAYOUT.md](LAYOUT.md)) |
| the containers | the widgets of `layout/` outside the scrolling that size and place children of their own, such as `layout/row.py`, `layout/grid.py` and `layout/deck.py` ([LAYOUT.md](LAYOUT.md)) |
| the code that measures | the code that measures a widget before it places it, such as `layout/row.py`, `widgets/box.py` and `overlay/overlay_position.py` ([LAYOUT.md](LAYOUT.md), [BOX.md](BOX.md), [OVERLAY.md](OVERLAY.md)) |
| `dev/patcher.py` | the hot reload's count of the living objects of a class ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the collector | CPython's cyclic garbage collector |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| The Backend | The Desktop Backend | The Desktop Backend | The Desktop Backend | `backends/web/runner.py` ([WEB_TARGET.md](WEB_TARGET.md)) |

### Sequence

A frame of each shown window, from its start to the work between frames.

```mermaid
sequenceDiagram
    participant B as The Backend
    participant F as widgeting/<br>frame_clock.py
    participant G as runtime/<br>gc_pacing.py
    participant W as the window
    participant C as The Layout Pass
    participant T as the widget tree
    participant I as widgeting/<br>idle_work.py

    B->>F: marks the frame's start
    opt many allocations piled up after the last collection
        B->>G: collects what is due
    end
    loop each shown window
        B->>W: draws the window's frame, its frame-start queues first
        alt on the GPU path or in the browser
            B->>C: runs the frame's layout
            B->>W: settles the focus
            B->>T: paints the root
            B->>W: clears the dirty flags
        else on the desktop's raster path
            W->>C: runs a raster image's layout
            W->>T: paints a raster image
        end
        W->>C: asks whether a child is pending
        opt a child in the window is pending
            W->>B: requests the next frame
        end
    end
    B->>F: marks the frame's end
    B->>G: records the frame's end
    opt nothing else is due at once
        B->>I: runs the idle work
        B->>G: collects what is due
    end
```

### Rules

- A backend draws a frame only after a request for one, its own start or a
  change of its frame-rate cap (`draw_fps`).
- A hidden window draws no frame.
- A frame runs the window's frame-start queues before its layout.
- Every frame marks its start and its end on the frame clock.
- A frame lays the tree out only through `layout_frame`.
- A frame settles the focus after its layout and before its paint.
- While a child in a window is pending, each frame the window draws without
  an error asks for the next one, after it cleared the window's dirty flags.
  The next frame lays the tree out and paints it. It never re-blits the
  cached frame (The Desktop Backend).
- Idle work runs between frames, never inside one. Idle work left over runs
  again without a wait.
- No collection runs during a frame's layout or paint.
- While a backend runs, the collector runs only where its pacer calls it, or
  where the hot reload collects before it counts the living objects.
- Whether the pacer froze the heap is read from `heap_frozen()`, never from
  the collector's frozen count.

## The Desktop Backend

On Windows, Linux and macOS, the frames run on pyglet's loop.

### Structure

#### The loop starts and ends

The pyglet loop, from its start to its end.

```mermaid
flowchart LR
    eventloop["backends/pyglet/<br>event_loop.py"]
    window[the window]
    app["runtime/<br>app.py"]
    observable[observable/]
    aio[the asyncio loop]
    waiting[the waiting work]
    pacer["runtime/<br>gc_pacing.py"]

    window -- "runs the loop" --> eventloop
    window -- "installs the loop's clock" --> observable
    eventloop -- "runs the asyncio loop on the UI thread" --> aio
    eventloop -- "starts the waiting work, or drops it" --> waiting
    window -- "drops the work left when the loop ends" --> waiting
    eventloop -- "hands it the collector while the loop runs" --> pacer
    eventloop -- "asks whether to run on with no window open" --> app

    classDef endpoint fill:none
    class window,app,observable,aio,waiting,pacer endpoint
```

#### An iteration decides whether a frame is drawn

One iteration of the loop, from what wakes it to the frame it draws.

```mermaid
flowchart LR
    eventloop["backends/pyglet/<br>event_loop.py"]
    window[the window]
    app["runtime/<br>app.py"]
    observable[observable/]
    frameclock["widgeting/<br>frame_clock.py"]
    pacer["runtime/<br>gc_pacing.py"]
    idle["widgeting/<br>idle_work.py"]

    window -- "requests a frame" --> eventloop
    window -- "runs an iteration from inside the OS drag loop" --> eventloop
    app -- "changes the frame-rate cap" --> eventloop
    eventloop -- "ticks the installed clock" --> observable
    eventloop -- "dispatches the OS events" --> window
    eventloop -- "draws each shown window's frame" --> window
    eventloop -- "tells it each frame's start, end and length" --> frameclock
    eventloop -- "collects around the frames" --> pacer
    eventloop -- "runs the idle work before a wait" --> idle

    classDef endpoint fill:none
    class window,app,observable,frameclock,pacer,idle endpoint
```

#### A frame is drawn on the GPU

One window's frame, from the window to the GL framebuffer.

```mermaid
flowchart LR
    gpu["backends/pyglet/<br>gpu_frame.py"]
    window[the window]
    pass[The Layout Pass]
    tree[the widget tree]
    chrome["runtime/<br>chrome.py"]
    theme[the theme]
    overlays[the dev overlays]
    profiler["dev/<br>profiling.py"]

    window -- "draws a frame on the GPU" --> gpu
    gpu -- "runs the frame's layout" --> pass
    gpu -- "settles the window's focus" --> window
    gpu -- "paints the root" --> tree
    gpu -- "reads the window's size, scale and background" --> window
    gpu -- "keeps the size it last laid the tree out at" --> window
    gpu -- "reads the corners and the border" --> chrome
    gpu -- "resolves the border's colour" --> theme
    gpu -- "paints the dev overlays over the frame" --> overlays
    gpu -- "records how long the paint took" --> profiler

    classDef endpoint fill:none
    class window,pass,tree,chrome,theme,overlays,profiler endpoint
```

#### A frame reuses the last painted tree

One window's frame on the GPU, from the requests that say whether the tree
changed to the frame that reuses the last painted tree or paints it again.

```mermaid
flowchart LR
    gpu["backends/pyglet/<br>gpu_frame.py"]
    tree[the widget tree]
    dispatch[the pointer dispatch]
    overlays[the dev overlays]
    window[the window]

    tree & dispatch -- "ask for a frame with the tree changed" --> window
    overlays -- "ask for a frame with the tree unchanged" --> window
    window -- "draws a frame on the GPU" --> gpu
    gpu -- "reads whether the tree changed" --> window
    gpu -- "re-blits the window's cached frame while the tree is unchanged" --> window
    gpu -- "paints the root when the tree changed" --> tree
    gpu -- "keeps the painted tree as the window's cached frame" --> window
    gpu -- "paints the dev overlays over the frame" --> overlays
    gpu -- "clears the dirty flags" --> window

    classDef endpoint fill:none
    class tree,dispatch,overlays,window endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `backends/pyglet/event_loop.py` | `ResponsiveEventLoop`, which decides each iteration whether a frame is drawn, and how long the loop sleeps |
| `backends/pyglet/gpu_frame.py` | draws a window's frame into the GL framebuffer, or re-blits its cached frame |
| the window | the window a frame is drawn for, its OS window and the runner that runs the loop, which hold the dirty flags and each path's cached frame: `runtime/window.py`, `backends/pyglet/runner.py` and pyglet ([APP_WINDOW.md](APP_WINDOW.md)) |
| `runtime/app.py` | `App`, the runtime of the process, which owns the frame-rate cap and the exit policy ([APP_WINDOW.md](APP_WINDOW.md)) |
| the asyncio loop | asyncio's event loop on the UI thread ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| the waiting work | the work a mount spawned for a loop to run: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `observable/` | the clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `widgeting/frame_clock.py` | whether a frame is under way and how long a frame is (Overview) |
| `widgeting/idle_work.py` | the tasks run before a wait (Overview) |
| `runtime/gc_pacing.py` | the collector's pacing (Overview) |
| The Layout Pass | the frame's layout (The Layout Pass) |
| the widget tree | the root and the widgets below it, which ask for a frame when they change ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the pointer dispatch | the path a pointer event or a dropped file takes to its widget, which asks for a frame once it is handled: `runtime/app_events.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `runtime/chrome.py` | `CustomChrome`, the corners and the border a window asks for ([APP_WINDOW.md](APP_WINDOW.md)) |
| the theme | the colour a theme resolves: `theme/resolver.py` ([THEME.md](THEME.md)) |
| the dev overlays | the marks the dev tools paint over a frame on screen (Overview) |
| `dev/profiling.py` | the dev session's count of paints and its timing of each painted frame ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |

### Sequence

A desktop frame, from the loop's tick to each shown window's frame on
screen.

```mermaid
sequenceDiagram
    participant L as backends/pyglet/<br>event_loop.py
    participant K as observable/
    participant F as widgeting/<br>frame_clock.py
    participant G as runtime/<br>gc_pacing.py
    participant W as the window
    participant P as backends/pyglet/<br>gpu_frame.py
    participant C as The Layout Pass
    participant T as the widget tree
    participant O as the dev overlays

    L->>K: ticks the installed clock
    L->>W: dispatches the OS events
    opt a frame is requested, and no frame-rate cap is set or its interval has passed
        L->>F: marks the frame's start
        opt many allocations piled up after the last collection
            L->>G: collects what is due
        end
        loop each shown window
            L->>W: draws the window's frame, its frame-start queues first
            alt the GPU path is on and draws
                W->>P: draws a frame on the GPU
                alt the tree is unchanged, and the cached frame fits
                    P->>W: re-blits the window's cached frame
                else
                    P->>C: runs the frame's layout
                    P->>W: settles the window's focus
                    P->>T: paints the root
                    P->>W: keeps the painted tree as the window's cached frame
                end
                P->>O: paints the dev overlays over the frame
                P->>W: clears the dirty flags
            else the GPU path is off or failed
                opt the window is dirty or has no raster image
                    opt the tree changed, or the raster image does not fit
                        W->>C: runs a raster image's layout
                        W->>T: paints a raster image
                    end
                    W->>O: paints the dev overlays over the raster image
                end
            end
            W->>C: asks whether a child is pending
            opt a child in the window is pending
                W->>L: requests the next frame
            end
        end
        L->>F: marks the frame's end
        L->>G: records the frame's end
    end
```

### Rules

- A window whose frame raises stops there. The other windows still draw. Of
  a frame's errors, only a `RendererError` ends the loop.
- A frame either path draws fills the whole back buffer before the flip.
- `_paint_dirty` is cleared only by a frame that painted the tree.
- A frame draws the cached frame only while `_paint_dirty` is clear.
- The cached frame holds no dev overlay.
- The GPU path's cached frame is dropped with the GL context it was drawn
  in.
- `backends/pyglet/gpu_frame.py` imports `dev/` only inside a call.

## The Layout Pass

The layout pass keeps a frame's layout within its share of the frame. It
paints a container's children at the rects the layout gave them, and draws
a child that did not change from its recording.

### Structure

#### A frame's layout runs to its deadline

A layout, inside a frame or outside one, to the widgets laid out now or in a
later frame.

```mermaid
flowchart LR
    utils["layout/<br>layout_utils.py"]
    backend[The Backend]
    window[the window]
    frameclock["widgeting/<br>frame_clock.py"]
    containers[the containers]
    lazy["layout/<br>lazy.py"]
    foreach["layout/<br>for_each.py"]
    bridge[the dev bridge]
    tree[the widget tree]

    backend -- "runs the frame's layout" --> utils
    window -- "runs a raster image's layout" --> utils
    bridge -- "lays the tree out before it acts" --> utils
    window -- "asks whether a child is pending" --> utils
    utils -- "reads whether a frame is under way, and its length" --> frameclock
    containers -- "lay their children out through it" --> utils
    utils -- "takes a provider's children in its place" --> foreach
    lazy -- "leaves its container pending at the deadline" --> utils
    utils -- "lays a widget out, now or in a later frame" --> tree

    classDef endpoint fill:none
    class backend,window,frameclock,containers,lazy,foreach,bridge,tree endpoint
```

#### A widget placed from other widgets' rects follows them

A widget whose layout reads rects outside its subtree, from the frame's
layout to its second pass.

```mermaid
flowchart LR
    utils["layout/<br>layout_utils.py"]
    placed[the placed widgets]
    tree[the widget tree]

    placed -- "are watched while mounted" --> utils
    utils -- "asks whether the rects they read moved" --> placed
    utils -- "lays the root out again, once, when one did" --> tree

    classDef endpoint fill:none
    class placed,tree endpoint
```

#### A child is painted at its rect

A container's children, from the container's paint to each child at its
rect.

```mermaid
flowchart LR
    utils["layout/<br>layout_utils.py"]
    unlaid["widgeting/<br>unlaid_child.py"]
    containers[the containers]
    canvas[the Skia canvas]
    tree[the widget tree]

    containers -- "paint their children through it" --> utils
    utils -- "reads and narrows the clip" --> canvas
    utils -- "paints each child at its rect" --> tree
    utils -- "warns of a child with no rect" --> unlaid
    unlaid -- "reads each ancestor's rect and layout state" --> tree

    classDef endpoint fill:none
    class containers,canvas,tree endpoint
```

#### A clean child is drawn from its recording

A child's recording, from the declarations that allow it to the marks that
have the child painted again.

```mermaid
flowchart LR
    utils["layout/<br>layout_utils.py"]
    replay["widgeting/<br>paint_replay.py"]
    painters[the painters]
    tree[the widget tree]
    profiler["dev/<br>profiling.py"]
    dispatch[the pointer dispatch]
    canvas[the Skia canvas]

    painters & tree -- "declare their draws safe to replay" --> replay
    profiler -- "keeps a wrapped paint declared" --> replay
    painters -- "paint their children through it" --> utils
    utils -- "reads whether every widget of a child declared its draws" --> replay
    utils -- "paints a marked child, or records a clean one" --> painters
    utils -- "records a child, and replays its recording" --> canvas
    utils -- "keeps each child's recording and its mark" --> tree
    painters -- "mark themselves and each ancestor changed" --> tree
    dispatch -- "marks the widget that handled a pointer event" --> tree

    classDef endpoint fill:none
    class painters,tree,profiler,dispatch,canvas endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `layout/layout_utils.py` | lays the tree out against the frame's deadline, and paints a container's children at their rects, a clean child from its recording |
| `widgeting/paint_replay.py` | `replay_safe`, the declaration that skipping a draw on a frame where nothing changed is safe, checked on each draw `REPLAY_HOOKS` names |
| `widgeting/unlaid_child.py` | warns of a child painted with no rect, naming the parent that never laid it out |
| The Backend | the loop that runs the frames (Overview) |
| the window | the window a frame is drawn for, which draws a raster image itself on the desktop: `runtime/window.py`, and there `backends/pyglet/runner.py` and pyglet ([APP_WINDOW.md](APP_WINDOW.md)) |
| the dev bridge | an agent's actions, which lay the tree out outside a frame after they act: `_interaction/action.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `widgeting/frame_clock.py` | whether a frame is under way and how long a frame is (Overview) |
| the containers | the widgets of `layout/` outside the scrolling that size and place children of their own, such as `layout/row.py`, `layout/grid.py` and `layout/deck.py` ([LAYOUT.md](LAYOUT.md)) |
| `layout/lazy.py` | `LazyItems`, the items a lazy container holds, built as they come into view ([LAYOUT.md](LAYOUT.md)) |
| the widget tree | the widgets laid out and painted, which keep their rects, their pending state, their recordings and their change marks: `widgeting/widget_kernel.py` and `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the painters | every widget class that paints, such as `layout/column.py`, `widgets/text.py`, the composable widget of `widgeting/widget_builder.py` and a design system's widgets ([LAYOUT.md](LAYOUT.md), [TYPOGRAPHY.md](TYPOGRAPHY.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [MATERIAL.md](MATERIAL.md)) |
| `dev/profiling.py` | the dev session's count of paints, which wraps each painted class's `paint` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the pointer dispatch | the path a pointer event or a dropped file takes to its widget: `runtime/app_events.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `layout/for_each.py` | `ForEach`, a provider of a container's children, never laid out itself ([LAYOUT.md](LAYOUT.md)) |
| the placed widgets | the widgets whose layout reads the rects of widgets outside their subtree: `overlay/overlay_position.py`, for content that avoids the overlay's obstacles ([OVERLAY.md](OVERLAY.md)) |
| the Skia canvas | the canvas a container paints on, its clip and the recordings of its children, through `rendering/skia/` |

### Sequence

A child the layout leaves pending, from one frame's layout to the next.

```mermaid
sequenceDiagram
    participant B as The Backend
    participant W as the window
    participant U as layout/<br>layout_utils.py
    participant F as widgeting/<br>frame_clock.py
    participant C as the containers
    participant L as layout/<br>lazy.py
    participant T as the widget tree

    B->>U: runs the frame's layout
    U->>F: reads whether a frame is under way, and its length
    opt the root is dirty or resized
        U->>T: lays the root out, which lays out each container below it
    end
    C->>U: lays a child out
    alt past the deadline, and the child's rect is its parent's
        U->>T: leaves the child pending at its rect
    else
        U->>T: lays the child out and records its size
    end
    opt a lazy container's items in view are not all built at the deadline
        L->>U: leaves the container pending
    end
    W->>U: asks whether a child is pending
    opt a child in the window is pending
        W->>B: requests the next frame
        B->>U: runs the next frame's layout
        loop each child still pending, top-down, until the deadline
            U->>T: lays the child out at the rect it kept
        end
    end
```

### Rules

- `_layout_pending` and `_laid_out_size` are written by
  `layout/layout_utils.py` and by the kernel's `layout` only.
- Every canvas a widget is painted on carries the device scale in its
  matrix.
- A wrapper put over a declared draw is declared too.
- `_replay_dirty` is set only by `_mark_replay_dirty` and
  `mark_needs_layout`, on the widget and on every ancestor.
- `widgeting/paint_replay.py` imports no design system's package.
- The pending queue holds each child by a weak reference. A child the tree
  drops is freed while it waits.
- `_placed_from_others` holds the placed widgets weakly.

## The Measure

The measure spares a layout pass the widgets that did not change.

### Structure

#### A measurement is kept

A widget's measurement, from the code that measures to the widget that keeps
it.

```mermaid
flowchart LR
    measure["layout/<br>measure.py"]
    measurers[the code that measures]
    tree[the widget tree]

    measurers -- "measures a widget" --> measure
    measure -- "keeps the widget's measurements on it" --> tree

    classDef endpoint fill:none
    class measurers,tree endpoint
```

#### A single-child container places its child

One child, from its single-child container to its place inside the padding
and the border.

```mermaid
flowchart LR
    engine["layout/<br>layout_engine.py"]
    measure["layout/<br>measure.py"]
    single[the single-child containers]
    tree[the widget tree]
    sizing["rendering/<br>sizing.py"]

    single -- "the padding, border and placement arithmetic" --> engine
    engine -- "reads the owner's padding, border, alignment and layout token" --> single
    engine -- "measures the child" --> measure
    engine -- "reads the child's layout token and sizing" --> tree
    tree -- "drops the caches when a layout parameter changes" --> engine
    engine -- "keys a placement on the sizings" --> sizing

    classDef endpoint fill:none
    class single,tree,sizing endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `layout/measure.py` | the one path a widget's measurement is kept and reused through |
| `layout/layout_engine.py` | `LayoutEngine`, the cached padding, border and placement arithmetic of one single-child container |
| the code that measures | the code that measures a widget before it places it, such as `layout/row.py`, `widgets/box.py` and `overlay/overlay_position.py` ([LAYOUT.md](LAYOUT.md), [BOX.md](BOX.md), [OVERLAY.md](OVERLAY.md)) |
| the single-child containers | the containers of one child laid out inside a padding and a border: `widgets/box.py` and `layout/container.py` ([BOX.md](BOX.md), [LAYOUT.md](LAYOUT.md)) |
| the widget tree | the widgets measured, which keep their measurements and their layout cache token: `widgeting/widget_kernel.py` and `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `rendering/sizing.py` | `Sizing`, how a widget asks for room on one axis ([LAYOUT.md](LAYOUT.md)) |

### Rules

- Only `layout/measure.py` stores a measurement in `_measure_cache`.
