# Geometry

## Geometry

Geometry hands the size a layout measured to the code that reads it, once
the layout is over: a widget's own size to its size callbacks, and a pane's
size to the widgets below it. It also holds a `State` write a layout
defers, and other work queued for the next frame start.

### Structure

The roles of geometry, and who reaches whom.

```mermaid
flowchart LR
    code[the app's code]
    publishers[the deferred publishers]
    frame[the frame]
    base[the widget base]
    rest[the rest of the framework]
    subgraph G[geometry]
        queues[the frame-start queues]
        provider[the size provider]
        sizemod[the size modifier]
    end

    provider --> queues

    code --> G
    publishers --> G
    frame --> G
    G <--> base
    G --> rest

    classDef endpoint fill:none
    class code,publishers,frame,base,rest endpoint
```

| Box | Role |
| --- | --- |
| the frame-start queues | the queues that hold what waits for the next frame start, a widget's measured size or a deferred publish: `widgeting/widget_size_change.py` |
| the size provider | the size a `Geometry` publishes to the widgets below it, which they read through `Geometry.of` or a `GeometryProxy`: `layout/geometry.py` |
| the size modifier | `on_size_changed`, which registers a size callback on the widget it is applied to: `modifiers/size_changed.py` |
| the app's code | the app's own code: the panes it wraps in a `Geometry`, the widgets that read a `Geometry`'s size, and its size callbacks |
| the deferred publishers | the framework code that queues a `State` write, or work for the next frame start, such as `scrolling/controller.py` and `widgets/raster_surface.py` ([LAYOUT.md](LAYOUT.md)) |
| the frame | what hosts the widget tree and brings it up to date at each frame, or in a pass run in place of one: `runtime/window.py`, `testing/mount.py`, `_interaction/action.py` and `widgeting/frame_start.py` ([APP_WINDOW.md](APP_WINDOW.md), [TESTING.md](TESTING.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the widget base | the base every widget shares, which holds a widget's size callbacks, asks for a frame and runs its mount: `widgeting/widget.py`, `widgeting/widget_kernel.py`, `widgeting/widget_children.py` and `widgeting/widget_lifecycle.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the rest of the framework | the framework's other code that the frame-start queues and the size provider call, such as `widgeting/callbacks.py`, `widgeting/context_lookup.py` and `observable/` ([ERROR_HANDLING.md](ERROR_HANDLING.md), [APP_WINDOW.md](APP_WINDOW.md), [OBSERVABLE.md](OBSERVABLE.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |

### Rules

- No `layout()` writes a `State`, and no framework code it calls does,
  apart from the mounts a lazy container runs.
- Framework code a `layout()` calls queues its `State` write in
  `widgeting/widget_size_change.py`.
- `widgeting/widget_size_change.py` holds each widget whose size it queued
  by a weak reference.
- A host that mounts a tree under an `AppScope` puts a root `Geometry`
  above the app's widgets.
