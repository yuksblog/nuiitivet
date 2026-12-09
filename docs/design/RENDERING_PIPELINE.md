# Rendering Pipeline

## Overview

The backend is the loop that runs the frames: pyglet's on the desktop, the
browser's in a page. It draws only when something asks for a frame. It then
draws every shown window. A frame runs the window's frame-start queues, lays
its tree out, paints it and presents it. A container measures a child before
it places it. The measurements are kept between passes. A frame's layout
stops at its deadline, a share of the frame. A child the layout stopped at is
pending: it keeps its rect and its last layout until a later frame lays it
out. Idle work is what the backend runs between frames.

### Structure

A frame is requested and drawn:

```mermaid
flowchart LR
    backend[The Backend]
    pass[The Layout Pass]
    frameclock["widgeting/<br>frame_clock.py"]
    window[the window]
    tree[the widget tree]
    observable[observable/]
    slowcalls["dev/<br>slow_calls.py"]

    window -- "requests a frame" --> backend
    backend -- "ticks the installed clock" --> observable
    backend -- "marks each frame's start and end" --> frameclock
    backend -- "draws each shown window's frame" --> window
    backend -- "runs the frame's layout" --> pass
    backend -- "paints the root" --> tree
    window -- "asks whether a child is pending" --> pass
    pass -- "lays the root and the pending children out" --> tree
    pass -- "whether a frame is under way, and its length" --> frameclock
    slowcalls -- "reads a frame's length" --> frameclock

    classDef endpoint fill:none
    class window,tree,observable,slowcalls endpoint
```

The work between frames:

```mermaid
flowchart LR
    backend[The Backend]
    idle["widgeting/<br>idle_work.py"]
    pacer["runtime/<br>gc_pacing.py"]
    containers[the containers]
    patcher["dev/<br>patcher.py"]
    collector[the collector]

    backend -- "runs the idle work" --> idle
    containers -- "registers a task" --> idle
    backend -- "collects around the frames" --> pacer
    pacer -- "holds it while the backend runs" --> collector
    pacer -- "runs its collections" --> collector
    patcher -- "whether the pacer froze the heap" --> pacer

    classDef endpoint fill:none
    class containers,patcher,collector endpoint
```

A container lays its children out and paints them:

```mermaid
flowchart LR
    pass[The Layout Pass]
    measure[The Measure]
    containers[the containers]
    tree[the widget tree]

    containers -- "lay out and paint their children through it" --> pass
    containers -- "measure a child" --> measure
    measure -- "keeps a widget's measurements on it" --> tree

    classDef endpoint fill:none
    class containers,tree endpoint
```

| Module | Role |
| --- | --- |
| The Backend | the loop that wakes for the OS events, the clock and a requested frame, and draws the shown windows |
| The Layout Pass | runs a frame's layout to its deadline and paints a container's children at their rects |
| The Measure | the caches that keep a layout pass proportional to what changed |
| `widgeting/frame_clock.py` | whether a frame is under way, when it began and how long a frame is |
| `widgeting/idle_work.py` | the tasks the backend runs between frames, each within its slice |
| `runtime/gc_pacing.py` | `GcPacer`: keeps the collector out of the frame |
| the window | `runtime/window.py`, with `backends/pyglet/runner.py` and pyglet on the desktop ([APP_WINDOW.md](APP_WINDOW.md)) |
| the widget tree | the root and the widgets below it ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `observable/` | `observable/runtime.py`, which holds the installed clock ([OBSERVABLE.md](OBSERVABLE.md)) |
| `dev/slow_calls.py` | the dev bridge's report of a slow call or a slow frame start ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the containers | the containers of `layout/`, the lazy provider among them ([LAYOUT.md](LAYOUT.md)) |
| `dev/patcher.py` | the hot reload's heap scan ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the collector | CPython's cyclic garbage collector |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| The Backend | The Desktop Backend | The Desktop Backend | The Desktop Backend | `backends/web/runner.py` ([WEB_TARGET.md](WEB_TARGET.md)) |

- A backend has the window run its frame-start queues, settle its focus and
  request the next frame through the window's own methods.

### Sequence

#### A frame

```mermaid
sequenceDiagram
    participant B as The Backend
    participant F as widgeting/frame_clock.py
    participant G as runtime/gc_pacing.py
    participant W as the window
    participant C as The Layout Pass
    participant T as the widget tree
    participant I as widgeting/idle_work.py

    B->>F: marks the frame's start
    opt many allocations piled up after the last collection
        B->>G: collects what is due
    end
    loop each shown window
        B->>W: runs the frame-start queues
        B->>C: runs the frame's layout
        B->>W: settles the focus
        B->>T: paints the root
        B->>W: clears the dirty flags
        W->>C: asks whether a child is pending
        opt a child in the window is pending
            W->>B: requests the next frame
        end
    end
    B->>F: marks the frame's end
    B->>G: records the frame's end
    opt the backend is about to wait
        B->>I: runs the idle work
        B->>G: collects what is due
    end
```

### Rules

- The backend draws only after a request for a frame, its own start or a
  change of its frame-rate cap (`draw_fps`).
- A hidden window draws no frame.
- Every frame marks its start and its end on the frame clock.
- A frame lays the tree out only through `layout_frame`.
- A frame settles the focus after its layout and before its paint.
- While a child in a window is pending, every frame the window draws without
  an error requests the next one. The next frame lays the tree out and paints
  it. It never re-blits the cached frame ([PAINT_CACHE.md](PAINT_CACHE.md)).
- Idle work runs between frames, never inside one. Idle work left over runs
  again without a wait.
- No collection runs during a frame's layout or paint.
- While a backend runs, the collector runs only where its pacer calls it, or
  where the hot reload collects before a heap scan.
- Whether the pacer froze the heap is read from `heap_frozen()`, never from
  the collector's frozen count.

## The Desktop Backend

On Windows, Linux and macOS, `ResponsiveEventLoop` runs on pyglet's
platform loop. Each iteration ticks the installed clock, takes the OS events
and runs the draw callback when a frame was requested. The callback draws
every shown window. A window draws its frame on the GPU path. When that path
is off or fails, the raster path paints a raster image and blits it.

### Structure

The loop decides when a frame is drawn:

```mermaid
flowchart LR
    eventloop["backends/pyglet/<br>event_loop.py"]
    window[the window]
    observable[observable/]
    frameclock["widgeting/<br>frame_clock.py"]
    idle["widgeting/<br>idle_work.py"]
    pacer["runtime/<br>gc_pacing.py"]

    window -- "requests a frame or an iteration" --> eventloop
    eventloop -- "polls its OS events and draws its frame" --> window
    eventloop -- "ticks the installed clock" --> observable
    eventloop -- "each frame's start, end and length" --> frameclock
    eventloop -- "collects around the frames" --> pacer
    eventloop -- "runs the idle work before a wait" --> idle

    classDef endpoint fill:none
    class window,observable,frameclock,idle,pacer endpoint
```

A window draws its frame:

```mermaid
flowchart LR
    eventloop["backends/pyglet/<br>event_loop.py"]
    gpu["backends/pyglet/<br>gpu_frame.py"]
    window[the window]
    pass[The Layout Pass]
    tree[the widget tree]

    eventloop -- "polls its OS events and draws its frame" --> window
    window -- "draws the GPU frame" --> gpu
    gpu -- "runs the frame's layout" --> pass
    gpu -- "paints the root" --> tree
    gpu -- "keeps the window in step with the frame" --> window
    window -- "runs a raster image's layout" --> pass
    window -- "asks whether a child is pending" --> pass
    window -- "paints a raster image" --> tree
    window -- "requests a frame or an iteration" --> eventloop

    classDef endpoint fill:none
    class window,pass,tree endpoint
```

| Module | Role |
| --- | --- |
| `backends/pyglet/event_loop.py` | `ResponsiveEventLoop`: decides each iteration whether a frame is drawn, and how long the loop sleeps |
| `backends/pyglet/gpu_frame.py` | draws a window's frame into the GL framebuffer; its cached frame is in [PAINT_CACHE.md](PAINT_CACHE.md) |
| the window | `runtime/window.py`, `backends/pyglet/runner.py` and pyglet ([APP_WINDOW.md](APP_WINDOW.md)) |
| `observable/` | `observable/runtime.py`, which holds the installed clock ([OBSERVABLE.md](OBSERVABLE.md)) |
| `widgeting/frame_clock.py` | whether a frame is under way and how long a frame is (Overview) |
| `widgeting/idle_work.py` | the tasks run before a wait (Overview) |
| `runtime/gc_pacing.py` | the collector's pacing (Overview) |
| The Layout Pass | the frame's layout (The Layout Pass) |
| the widget tree | the root and the widgets below it ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Sequence

#### An iteration of the loop

```mermaid
sequenceDiagram
    participant W as the window
    participant L as backends/pyglet/event_loop.py
    participant K as observable/
    participant I as widgeting/idle_work.py
    participant G as runtime/gc_pacing.py

    W->>L: requests a frame
    loop each iteration
        L->>K: ticks the installed clock
        L->>W: polls the OS events
        opt a frame is requested, and no frame-rate cap is set or its interval has passed
            L->>W: draws each shown window's frame
        end
        opt the loop is about to wait
            L->>I: runs the idle work, for the wait or a slice of a frame
            L->>G: collects what is due
        end
        L->>W: sleeps until the next due time, polling the OS events
    end
```

#### A window draws its frame

```mermaid
sequenceDiagram
    participant L as backends/pyglet/event_loop.py
    participant W as the window
    participant G as backends/pyglet/gpu_frame.py
    participant C as The Layout Pass
    participant T as the widget tree

    L->>W: draws the window's frame
    alt the GPU path is on and draws
        W->>G: draws the GPU frame
        opt the tree changed, or the cached frame does not fit
            G->>C: runs the frame's layout
            G->>W: settles the focus
            G->>T: paints the root
        end
        G->>W: clears the dirty flags
    else the GPU path is off or failed
        opt the window is dirty or has no raster image, and the tree or the size changed
            W->>C: runs a raster image's layout
            W->>T: paints a raster image
        end
    end
    W->>C: asks whether a child is pending
    opt a child in the window is pending
        W->>L: requests a frame
    end
```

#### The OS drag loop runs an iteration

```mermaid
sequenceDiagram
    participant O as the OS drag loop
    participant W as the window
    participant L as backends/pyglet/event_loop.py
    participant K as observable/
    participant I as widgeting/idle_work.py
    participant G as runtime/gc_pacing.py

    O->>W: the window resized
    W->>L: requests a frame
    W->>L: runs an iteration
    L->>K: ticks the installed clock
    opt a frame is requested, and no frame-rate cap is set or its interval has passed
        L->>W: draws each shown window's frame
    end
    opt the loop is about to wait
        L->>I: runs the idle work
        L->>G: collects what is due
    end
    L->>W: the time until the next iteration
```

### Rules

- A window whose frame raises stops there. The other windows still draw. Of
  a frame's errors, only a `RendererError` ends the loop.
- A frame either path draws fills the whole back buffer before the flip.

## The Layout Pass

`layout_utils.py` runs a frame's layout and paints a container's children at
their rects. Inside a frame, past the deadline, the layout leaves a child
sized by its parent pending. Nothing below the child runs.

### Structure

A frame's layout runs to its deadline:

```mermaid
flowchart LR
    utils["layout/<br>layout_utils.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    backend[The Backend]
    window[the window]
    frameclock["widgeting/<br>frame_clock.py"]
    containers[the containers]

    backend -- "runs the frame's layout" --> utils
    window -- "runs a raster image's layout" --> utils
    window -- "asks whether a child is pending" --> utils
    utils -- "whether a frame is under way, and its length" --> frameclock
    containers -- "lay a child out, or leave one pending" --> utils
    utils -- "expands a provider into its children" --> containers
    utils -- "lays a widget out, now or in a later frame" --> kernel

    classDef endpoint fill:none
    class kernel,backend,window,frameclock,containers endpoint
```

A container paints its children:

```mermaid
flowchart LR
    utils["layout/<br>layout_utils.py"]
    unlaid["widgeting/<br>unlaid_child.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    containers[the containers]
    wrappers[the single-child painters]
    movers[the widgets whose outsets move]
    skia[the Skia canvas]
    replay["widgeting/<br>paint_replay.py"]

    containers -- "paint their children at their rects" --> utils
    utils -- "reads and narrows the clip" --> skia
    utils -- "paints each child at its rect" --> kernel
    utils -- "reads which draws are declared replay-safe" --> replay
    movers -- "outsets changed without a layout" --> kernel
    utils & containers & wrappers -- "warn of a child with no rect" --> unlaid
    unlaid -- "reads each ancestor's rect and layout state" --> kernel

    classDef endpoint fill:none
    class kernel,containers,wrappers,movers,skia,replay endpoint
```

| Module | Role |
| --- | --- |
| `layout/layout_utils.py` | lays the tree out against the frame's deadline and paints a container's children at their rects |
| `widgeting/unlaid_child.py` | warns of a child painted with no rect, naming the parent that never laid it out |
| `widgeting/widget_kernel.py` | `WidgetKernel`, the base each widget's rects, pending state, kept outsets and paint recording live on ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| The Backend | the loop that runs the frames (Overview) |
| the window | `runtime/window.py`, with `backends/pyglet/runner.py` and pyglet on the desktop ([APP_WINDOW.md](APP_WINDOW.md)) |
| `widgeting/frame_clock.py` | whether a frame is under way and how long a frame is (Overview) |
| the containers | the containers of `layout/`, the lazy provider among them ([LAYOUT.md](LAYOUT.md)) |
| the single-child painters | the widgets that paint one child, such as `Box`, `Geometry` and a `ComposableWidget` ([BOX_MODEL.md](BOX_MODEL.md), [GEOMETRY.md](GEOMETRY.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the widgets whose outsets move | the widgets whose `paint_outsets()` change without a layout, such as `TransformBox` and `Box` with its shadows ([MODIFIER.md](MODIFIER.md), [BOX_MODEL.md](BOX_MODEL.md)) |
| the Skia canvas | the canvas and its clip, through `rendering/skia/` |
| `widgeting/paint_replay.py` | `replay_safe`, the declaration that a draw may be replayed ([PAINT_CACHE.md](PAINT_CACHE.md)) |

### Sequence

#### A layout past its deadline leaves a child pending

```mermaid
sequenceDiagram
    participant B as The Backend
    participant U as layout/layout_utils.py
    participant F as widgeting/frame_clock.py
    participant C as the containers
    participant K as widgeting/widget_kernel.py

    B->>U: runs the frame's layout
    U->>F: reads whether a frame is under way, and its length
    opt the root is dirty or resized
        U->>K: lays the root out
    end
    C->>U: lays a child out
    alt the deadline has passed and the child's rect is its parent's
        U->>K: marks the child pending
    else
        U->>K: lays the child out and records its size
    end
    C->>K: places the child at its rect
    opt a lazy container's layout left a placeholder in view at the deadline
        C->>U: leaves the container pending
    end
```

#### A pending child is painted

```mermaid
sequenceDiagram
    participant C as the containers
    participant U as layout/layout_utils.py
    participant S as the Skia canvas
    participant K as widgeting/widget_kernel.py

    C->>U: paints the children at their rects
    opt the pending child has a last layout
        opt the last layout is wider or taller than the rect
            U->>S: narrows the clip at the rect's right or bottom edge, plus the outset there
        end
        U->>K: paints the child at the size of its last layout
    end
    U->>K: gives the child its rect as its last rect
```

#### The next frame lays the pending children out

```mermaid
sequenceDiagram
    participant B as The Backend
    participant U as layout/layout_utils.py
    participant K as widgeting/widget_kernel.py

    B->>U: runs the frame's layout, in the frame after
    opt the root is dirty or resized
        U->>K: lays the root out first
    end
    loop each child still pending, top-down, until the deadline
        U->>K: ends the child's pending state
        U->>K: lays the child out at the rect it kept
    end
```

### Rules

- `_layout_pending` and `_laid_out_size` are written by `layout_utils.py`
  and by the kernel's `layout` only.
- The pending queue holds each child by a weak reference.

## The Measure

`measure.py` keeps a widget's measurements on the widget, keyed on the
maxima. `LayoutEngine` keeps a single-child container's padding, border and
placement arithmetic.

### Structure

```mermaid
flowchart LR
    measure["layout/<br>measure.py"]
    engine["layout/<br>layout_engine.py"]
    containers[the containers]
    box["widgets/<br>box.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    widget["widgeting/<br>widget.py"]
    sizing["rendering/<br>sizing.py"]

    containers -- "measure a child" --> measure
    measure -- "measures the widget, keeping the result on it" --> kernel
    containers & box -- "the padding, border and placement arithmetic" --> engine
    engine -- "measures the child" --> measure
    engine -- "reads the owner's and the child's tokens" --> widget
    widget -- "drops the caches on a layout-parameter change" --> engine
    engine -- "keys a placement on the sizings" --> sizing

    classDef endpoint fill:none
    class containers,box,kernel,widget,sizing endpoint
```

| Module | Role |
| --- | --- |
| `layout/measure.py` | the one path a child's measurement is kept and reused through |
| `layout/layout_engine.py` | `LayoutEngine`, one per single-child container |
| the containers | the containers of `layout/`, the lazy provider among them ([LAYOUT.md](LAYOUT.md)) |
| `widgets/box.py` | `Box` ([BOX_MODEL.md](BOX_MODEL.md)) |
| `widgeting/widget_kernel.py` | `WidgetKernel`, the base every widget measures on ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/widget.py` | `Widget`, which holds the layout cache token ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `rendering/sizing.py` | `Sizing` ([LAYOUT.md](LAYOUT.md)) |

### Rules

- Only `layout/measure.py` stores a measurement in `_measure_cache`.
