# Geometry

## The Measured Size

What a layout measures reaches the code that reads it once the layout is
over. A widget reads its own size through `on_size_changed`. It reads an
ancestor's size through `Geometry`.

### Structure

#### A size or a publish is queued

A measured size or a publish, from the code that queues it to the queue.

```mermaid
flowchart LR
    base[the widget base]
    geometry["layout/<br>geometry.py"]
    publishers[the deferred publishers]
    sizechange["widgeting/<br>widget_size_change.py"]

    base -- "queues a widget's size as it is placed" --> sizechange
    geometry -- "queues its own size from its layout" --> sizechange
    publishers -- "queue a publish for the next frame start" --> sizechange
    sizechange -- "asks for a frame through the widget" --> base

    classDef endpoint fill:none
    class base,publishers endpoint
```

#### The queue runs

A frame start, from the queue to the publishes and the size callbacks it
runs.

```mermaid
flowchart LR
    starts[the frame starts]
    sizechange["widgeting/<br>widget_size_change.py"]
    publishers[the deferred publishers]
    base[the widget base]
    callbacks["widgeting/<br>callbacks.py"]
    code[the app's code]
    geometry["layout/<br>geometry.py"]
    observable[observable/]

    starts -- "runs the queue" --> sizechange
    sizechange -- "runs each queued publish" --> publishers
    sizechange -- "hands each widget its last queued size" --> base
    base -- "runs each size callback through it" --> sizechange
    sizechange -- "runs a size callback, contained" --> callbacks
    callbacks -- "calls the app's size callback" --> code
    callbacks -- "hands a Geometry its new size" --> geometry
    geometry -- "publishes its new size" --> observable

    classDef endpoint fill:none
    class starts,publishers,base,callbacks,code,observable endpoint
```

#### A size callback is registered

A size callback, from the code that registers it to the widget that holds
it, and to its first run on a widget laid out already.

```mermaid
flowchart LR
    code[the app's code]
    sizechanged["modifiers/<br>size_changed.py"]
    geometry["layout/<br>geometry.py"]
    base[the widget base]
    sizechange["widgeting/<br>widget_size_change.py"]
    callbacks["widgeting/<br>callbacks.py"]

    code -- "applies the size modifier to a widget" --> sizechanged
    sizechanged -- "registers the callback on the widget" --> base
    geometry -- "registers its size publish as a size callback" --> base
    base -- "runs it at once on a widget laid out already" --> sizechange
    sizechange -- "runs a size callback, contained" --> callbacks
    callbacks -- "calls the app's size callback" --> code

    classDef endpoint fill:none
    class code,base,callbacks endpoint
```

#### A Geometry is placed

A `Geometry`, from the code that puts one above a tree or around a pane.

```mermaid
flowchart LR
    hosts[the hosts]
    code[the app's code]
    geometry["layout/<br>geometry.py"]

    hosts -- "put a root Geometry above the tree they mount" --> geometry
    code -- "wraps a pane in a Geometry" --> geometry

    classDef endpoint fill:none
    class hosts,code endpoint
```

#### A widget reads an ancestor's size

A read of a `Geometry`'s size, from the widget that reads it to the nearest
`Geometry` above it.

```mermaid
flowchart LR
    code[the app's code]
    geometry["layout/<br>geometry.py"]
    lookup["widgeting/<br>context_lookup.py"]
    base[the widget base]
    observable[observable/]

    code -- "reads the nearest Geometry's size" --> geometry
    code -- "follows the size" --> observable
    geometry -- "finds the nearest Geometry above the reader" --> lookup
    geometry -- "follows the reader's mounts and unmounts" --> base
    geometry -- "follows the nearest Geometry's size" --> observable

    classDef endpoint fill:none
    class code,lookup,base,observable endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgeting/widget_size_change.py` | the queue that holds until the next frame start a publish of framework state, and a widget's measured size for its size callbacks |
| `layout/geometry.py` | `Geometry`, a widget around one child that publishes its own size to the widgets below it, and `GeometryProxy`, which a widget takes in its `__init__` and which follows the nearest `Geometry` from the mount |
| `modifiers/size_changed.py` | `on_size_changed`, the modifier that registers a size callback on the widget it is applied to |
| the widget base | the base every widget shares, which holds a widget's size callbacks, asks the window for a frame and runs its mount and unmount hooks: `widgeting/widget_kernel.py`, `widgeting/widget_lifecycle.py` and `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the deferred publishers | the code that queues a `State` write no layout may make, or work for the next frame start, such as `scrolling/controller.py` and `widgets/raster_surface.py` ([LAYOUT.md](LAYOUT.md)) |
| the frame starts | the code that runs the queue at each frame start, and in the passes a one-shot render and a settle run in its place: `runtime/window.py`, `_interaction/action.py` and `widgeting/frame_start.py` ([APP_WINDOW.md](APP_WINDOW.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `widgeting/callbacks.py` | the run of an app's event handler, an async one as a task ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the app's code | the app's own code: its widgets, the panes it wraps in a `Geometry` and its size callbacks |
| `observable/` | the `State`s that hold a `Geometry`'s size and a `GeometryProxy`'s copy of it, in `observable/value.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the hosts | the code that puts a root `Geometry` above a tree it mounts: `runtime/window.py` and `testing/mount.py` ([APP_WINDOW.md](APP_WINDOW.md), [TESTING.md](TESTING.md)) |
| `widgeting/context_lookup.py` | the walk up from a widget to the nearest provider of a class ([APP_WINDOW.md](APP_WINDOW.md)) |

### Sequence

A widget's size, from the layout that measured it to its size callbacks at
the next frame start.

```mermaid
sequenceDiagram
    participant T as the widget base
    participant Q as widgeting/<br>widget_size_change.py
    participant F as the frame starts
    participant H as widgeting/<br>callbacks.py
    participant C as the app's code

    T->>Q: queues the widget's size as its parent places it
    Q->>T: asks for a frame, on the widget's first entry
    F->>Q: runs the queue, at the next frame start
    Q->>T: hands the widget its last queued size, unless it was dropped or unmounted
    opt the size differs from the last one reported
        T->>Q: runs each size callback through it
        Q->>H: runs the callback, its failure contained
        H->>C: calls the size callback
    end
```

### Rules

- No `layout()` writes a `State`, and no framework code it calls does,
  apart from the mounts a lazy container runs. That code queues the write in
  `widgeting/widget_size_change.py`.
