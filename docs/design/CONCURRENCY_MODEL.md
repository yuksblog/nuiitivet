# Concurrency Model

## The UI Thread

Work on the widget tree runs on the UI thread. What another thread hands the
tree reaches it on the UI thread.

### Structure

#### The backend installs the UI thread

The thread the app runs on, from the backend to the one answer that names
it and the clock that runs on it.

```mermaid
flowchart LR
    backend[the backend]
    threading["runtime/<br>threading.py"]
    observable[observable/]

    backend -- "installs the thread that installs its clock as the UI thread" --> threading
    backend -- "installs its clock" --> observable

    classDef endpoint fill:none
    class backend,observable endpoint
```

#### Code asks whether it runs on the UI thread

A check of the calling thread, from the code that makes it to the one
answer.

```mermaid
flowchart LR
    tree[the widget tree]
    observable[observable/]
    slowcalls["dev/<br>slow_calls.py"]
    threading["runtime/<br>threading.py"]

    tree -- "asserts its thread, in a debug run" --> threading
    observable -- "asks whether a change is made on it" --> threading
    slowcalls -- "asks whether a call runs on it" --> threading

    classDef endpoint fill:none
    class tree,observable,slowcalls endpoint
```

#### Another thread hands work to the UI thread

A value or a callback from another thread, from the thread that hands it
over to the code that takes it up on the UI thread.

```mermaid
flowchart LR
    code[the app's code]
    threads[the framework's threads]
    remote[remote/]
    observable[observable/]
    backend[the backend]
    tree[the widget tree]

    code -- "writes a State or publishes to a Topic from another thread" --> observable
    threads -- "schedule a callback on the installed clock" --> observable
    threads -- "hand work to the loop or its clock" --> backend
    remote -- "writes the newest progress value on the UI thread" --> observable
    backend -- "ticks the installed clock on the UI thread" --> observable
    observable -- "notifies the widgets that follow it, on the UI thread" --> tree
    observable -- "runs the scheduled callback on the UI thread" --> threads
    backend -- "runs the handed work on the UI thread" --> threads

    classDef endpoint fill:none
    class code,threads,remote,observable,backend,tree endpoint
```

#### An awaited call resumes on the UI thread

A call the app awaits, from the await to the line after it.

```mermaid
flowchart LR
    code[the app's code]
    remote[remote/]
    aio[the asyncio loop]
    backend[the backend]

    code -- "awaits a worker or server function" --> remote
    code -- "awaits a function run on another thread" --> aio
    remote -- "hands a call's messages and its result to the UI thread" --> aio
    backend -- "runs the loop on the UI thread, on the desktop" --> aio
    aio -- "resumes the awaiting code on the UI thread" --> code

    classDef endpoint fill:none
    class code,remote,aio,backend endpoint
```

#### Async work runs as a task

An async handler or a coroutine, from the code that hands it over to the
task on the UI thread's loop.

```mermaid
flowchart LR
    callers[the async callers]
    tasks[the framework's tasks]
    aio[the asyncio loop]
    code[the app's code]
    backend[the backend]

    callers -- "hand over an async handler or a coroutine" --> tasks
    tasks -- "creates a task" --> aio
    backend -- "runs the loop on the UI thread, on the desktop" --> aio
    aio -- "runs an async handler on the UI thread" --> code

    classDef endpoint fill:none
    class callers,tasks,aio,code,backend endpoint
```

#### The waiting work starts or is dropped

The work handed over while no asyncio loop runs, from the code that starts
or drops it to the code that holds it.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    tasks[the framework's tasks]

    backend -- "starts or drops the waiting work" --> tasks
    window -- "drops the waiting work after a render to a file" --> tasks

    classDef endpoint fill:none
    class backend,window,tasks endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `runtime/threading.py` | the one answer to whether code runs on the UI thread |
| the backend | the loop that runs the app on the UI thread: `backends/pyglet/runner.py` and `backends/pyglet/event_loop.py` on the desktop, `backends/web/runner.py` in a browser ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| `observable/` | the `State`, the `Topic` and the installed clock: `observable/value.py`, `observable/computed.py`, `observable/batching.py`, `observable/topic.py` and `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the widget tree | the widgets an app shows: `widgeting/widget_lifecycle.py`, `widgeting/widget_kernel.py`, `widgeting/widget_binding.py`, `widgeting/held_subscription.py` and `layout/scrollable.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [LAYOUT.md](LAYOUT.md)) |
| `dev/slow_calls.py` | the dev bridge's report of a slow call ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the app's code | the app's own code: its handlers and the threads it starts |
| the framework's threads | the framework's code outside `observable/` and `remote/` that runs on a thread other than the UI thread, such as `platform/tray_win32.py`, `platform/tray_sni.py` and `backends/pyglet/accessibility.py` ([TRAY_ICON.md](TRAY_ICON.md), [ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| `remote/` | the worker and server functions, which run away from the UI thread: `remote/function.py`, `remote/pool.py` and `remote/writer.py` ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the asyncio loop | asyncio's event loop on the UI thread, run by the pyglet backend on the desktop and always running under Pyodide in a browser |
| the async callers | the code that hands an async handler or a coroutine over to run, such as `widgets/interaction.py`, `navigation/navigator.py` and a design system's widgets ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [NAVIGATION.md](NAVIGATION.md), [MATERIAL.md](MATERIAL.md)) |
| the framework's tasks | where the framework's tasks are born, the waiting work included: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the window | the holder of a window's tree, whose render to a file runs no loop: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |

### Sequence

Async work handed over while no asyncio loop runs, from the hand-over to the
task or the drop.

```mermaid
sequenceDiagram
    participant Ca as the async callers
    participant T as the framework's tasks
    participant B as the backend
    participant A as the asyncio loop
    participant R as the window

    Ca->>T: hand over a coroutine before any loop runs
    T-->>Ca: a handle to the waiting work
    alt the backend runs its asyncio loop
        B->>A: runs the loop on the UI thread
        B->>T: starts the waiting work
        T->>A: creates a task for each, in the order they were handed over
        B->>T: drops the work handed over after the loop ends
    else the backend runs the synchronous loop
        B->>T: drops the waiting work as the loop starts
        B->>T: drops the work handed over during the loop, after it ends
    else a render to a file
        R->>T: drops the waiting work after the render
    end
```

### Rules

- A backend installs the UI thread with `set_ui_thread()` on the thread that
  installs its clock.
- A backend runs its clock's callbacks on that thread.
- A backend runs its asyncio loop on that thread.
- Code that decides whether it runs on the UI thread asks `is_ui_thread()`
  or `assert_ui_thread()`.
- While a backend or the test harness runs, the framework's own code on
  another thread touches no widget.
- The framework's own code on another thread reaches the UI thread only
  through a `State` write, a `Topic` publish, a callback on the installed
  clock, a queue or a flag such a callback drains, an event posted to the
  backend's loop, or the asyncio loop.
- Every coroutine the framework runs as a task is handed to `spawn_task()`.
- The waiting work is started once the backend's asyncio loop runs. It is
  dropped where no loop will run it. Work handed over after the loop ends is
  dropped too.
