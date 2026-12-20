# Rendering Pipeline

## Rendering Pipeline

The rendering pipeline puts a window's tree on screen after it changes.
Each frame stays within its time.

### Structure

The roles of the rendering pipeline, and who reaches whom.

```mermaid
flowchart LR
    window[the window]
    widgets[the widgets]
    devtools[the dev tools]
    rest[the rest of the framework]
    subgraph R[the rendering pipeline]
        eventloop["backends/pyglet/<br>event_loop.py"]
        gpu["backends/pyglet/<br>gpu_frame.py"]
        budget[the frame budget]
        layoutpass[the layout pass]
        measure[the measure]
    end

    eventloop --> budget
    gpu --> layoutpass
    layoutpass --> budget

    window <--> R
    widgets <--> R
    devtools <--> R
    R --> rest

    classDef endpoint fill:none
    class window,widgets,devtools,rest endpoint
```

| Box | Role |
| --- | --- |
| `backends/pyglet/event_loop.py` | `ResponsiveEventLoop`, the frame loop on the desktop, which decides each iteration whether a frame is drawn and how long it sleeps |
| `backends/pyglet/gpu_frame.py` | draws a window's frame on the desktop into the GL framebuffer, from the kept tree image while the tree is unchanged |
| the frame budget | what keeps a frame within its time: when the frame under way began and how long a frame is, the idle work run between frames, and the pacing that keeps the collector out of the frames: `widgeting/frame_clock.py`, `widgeting/idle_work.py` and `runtime/gc_pacing.py` |
| the layout pass | the walk every container's children are laid out and painted through, with the declaration that a draw may be replayed from a recording: `layout/layout_utils.py` and `widgeting/paint_replay.py` |
| the measure | what a layout keeps for a widget that did not change: its measurements, and the padding, border and placement arithmetic of a single-child container: `layout/measure.py` and `layout/layout_engine.py` |
| the window | the window a frame is drawn for, with its app and the runner that runs them: `runtime/window.py`, `runtime/app.py`, `backends/pyglet/runner.py` and pyglet on the desktop, `backends/web/runner.py` in a browser ([APP_WINDOW.md](APP_WINDOW.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the widgets | every widget class, the base they share included, such as `widgeting/widget_kernel.py`, `layout/row.py` and `widgets/box.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [LAYOUT.md](LAYOUT.md), [BOX.md](BOX.md)) |
| the dev tools | the code that drives and inspects a running app from outside its tree, such as `dev/comment_overlay.py`, `_interaction/action.py` and `dev/patcher.py` ([DEV_MODES.md](DEV_MODES.md), [DEV_BRIDGE.md](DEV_BRIDGE.md), [HOT_RELOAD.md](HOT_RELOAD.md)) |
| the rest of the framework | the other code the pipeline calls: Skia and its wrapper `rendering/skia/`, OpenGL, CPython's collector, the colour a theme resolves in `theme/resolver.py`, and asyncio's event loop on the UI thread with the work a mount spawned for it in `widgeting/callbacks.py` ([THEME.md](THEME.md), [CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md), [ERROR_HANDLING.md](ERROR_HANDLING.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| the frame loop | `backends/pyglet/event_loop.py` | `backends/pyglet/event_loop.py` | `backends/pyglet/event_loop.py` | none: `backends/web/runner.py` runs the frames ([WEB_TARGET.md](WEB_TARGET.md)) |
| a frame drawn on the GPU | `backends/pyglet/gpu_frame.py` | `backends/pyglet/gpu_frame.py` | `backends/pyglet/gpu_frame.py` | none: `backends/web/runner.py` draws the frame ([WEB_TARGET.md](WEB_TARGET.md)) |

### Rules

- The frame loop draws a frame only after `request_draw()`,
  `set_draw_fps()` or its own start.
- The frame loop marks each frame's start and its end on
  `widgeting/frame_clock.py`.
- A frame lays its tree out through `layout_frame()` only.
- A frame settles the window's focus after its layout and before its
  paint.
- While a child in a window is pending, each frame the window draws without
  an error asks for the next one, after it cleared the window's dirty flags.
  That next frame paints the tree and never draws from the kept tree image.
- Every frame path lets a `RendererError` through. It alone ends the frame
  loop.
- Every frame drawn on the desktop fills the whole back buffer before the
  window flips it.
- A frame draws from the kept tree image only while `Window._paint_dirty`
  is clear.
- Only a frame that painted the tree clears `Window._paint_dirty`.
- The kept tree image, `_gpu_frame_cache` or `Window._content_image`, holds
  no dev overlay.
- The GPU path's kept tree image is dropped with the GL context it was drawn
  in.
- `backends/pyglet/gpu_frame.py` imports `dev/` only inside a call.
- The frame loop runs the idle work between frames, never inside one.
- No collection runs during a frame's layout or paint.
- While the frame loop runs, the collector runs only where its `GcPacer`
  calls it, or where the hot reload collects before it counts the living
  objects.
- Whether a `GcPacer` froze the heap is read from `heap_frozen()`, never
  from the collector's frozen count.
- Outside the widget base, only `layout/layout_utils.py` writes a widget's
  `_layout_pending`, `_laid_out_size`, `_paint_inside_clip`,
  `_children_outsets`, `_painted_span`, `_replay_dirty`, `_replay_key`,
  `_replay_picture`, `_replay_origin` and `_replay_skip`.
- Outside the widget base, only `layout/measure.py` writes a widget's
  `_measure_cache`, `_width_sizing` and `_height_sizing`.
- `layout/layout_utils.py` holds the children it left pending, and the
  widgets it watches for moved placements, by weak references. A widget the
  tree drops is freed while it is pending or watched.
- A wrapper put over a method declared `replay_safe` is declared
  `replay_safe` too.
