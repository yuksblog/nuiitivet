# Concurrency Model

## Concurrency Model

Work on the widget tree runs on the UI thread. What another thread hands the
tree reaches it on the UI thread.

### Structure

The roles that keep the widget tree's work on the UI thread, and who reaches
whom.

```mermaid
flowchart LR
    backend[the backend]
    observable[observable/]
    tree[the widget tree]
    slowcalls["dev/<br>slow_calls.py"]
    threads[the framework's threads]
    tasks[the framework's tasks]
    aio[the asyncio loop]
    subgraph U[the UI thread]
        threading["runtime/<br>threading.py"]
    end

    backend & observable & tree & slowcalls & threads --> U
    backend --> observable & aio & tasks & threads
    tree & observable --> tasks
    threads --> observable & aio
    tasks --> aio

    classDef endpoint fill:none
    class backend,observable,tree,slowcalls,threads,tasks,aio endpoint
```

| Box | Role |
| --- | --- |
| `runtime/threading.py` | the one answer to whether code runs on the UI thread |
| the backend | the loop that runs the app on the UI thread: `backends/pyglet/runner.py`, `backends/pyglet/event_loop.py` and pyglet on the desktop, `backends/web/runner.py` in a browser ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| `observable/` | the values a widget follows, and the clock their deferred notifications run on: `observable/runtime.py`, `observable/value.py`, `observable/computed.py`, `observable/batching.py`, `observable/topic.py` and `observable/switched.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the widget tree | the code that works on the widgets an app shows, such as `runtime/window.py`, `widgeting/widget_kernel.py` and `navigation/navigator.py` ([APP_WINDOW.md](APP_WINDOW.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [NAVIGATION.md](NAVIGATION.md)) |
| `dev/slow_calls.py` | the dev bridge's report of a slow call ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the framework's threads | the framework's code outside `observable/` that runs on a thread other than the UI thread, such as `remote/`, `platform/tray_win32.py` and `backends/pyglet/accessibility.py` ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md), [TRAY_ICON.md](TRAY_ICON.md), [ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the framework's tasks | the one place a task of the framework is born, the work waiting for a loop included: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the asyncio loop | asyncio's event loop on the UI thread: run by the pyglet backend on the desktop, always running under Pyodide in a browser |

### Rules

- A backend calls `set_ui_thread()` on the thread that installs its clock
  with `set_clock()`.
- A backend runs its clock's callbacks on the UI thread.
- The asyncio loop that runs the framework's tasks runs on the UI thread.
- Code that decides whether it runs on the UI thread asks `is_ui_thread()`
  or `assert_ui_thread()`.
- While a backend or the test harness has installed its clock with
  `set_clock()`, the framework's threads touch no widget.
- The framework's threads reach the UI thread only through a `State` write,
  a `Topic` publish, a callback on the installed clock, a queue or a flag
  such a callback drains, an event posted to the backend, or the asyncio
  loop.
- Every coroutine the framework runs as a task is handed to `spawn_task()`.
- A backend that runs an asyncio loop calls `start_pending_tasks()` from
  inside it.
- A run that no asyncio loop serves calls `drop_pending_tasks()`: the
  backend's synchronous loop as it starts, and `Window.render_to_png()`
  after its render.
- A backend whose loop ends calls `allow_pending_tasks()` as its run starts
  and `refuse_pending_tasks()` as the last step of its cleanup after the
  loop.
- `App()` calls `allow_pending_tasks()` before it opens its main window.
