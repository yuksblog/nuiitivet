# Concurrency Model

## Overview

The concurrency model keeps every widget on the UI thread while slow work
runs away from it.

### Structure

#### The UI thread is named

The thread the UI runs on, from the backend that names it to the code that
asks for it.

```mermaid
flowchart LR
    backend[the backend]
    threading["runtime/<br>threading.py"]
    observable[observable/]
    tree[the widget tree]
    slowcalls["dev/<br>slow_calls.py"]

    backend -- "names the thread that installs its clock" --> threading
    backend -- "installs its clock" --> observable
    observable -- "asks whether a change is made on the UI thread" --> threading
    tree -- "asserts that a mount, an unmount, a layout or a paint runs on it" --> threading
    slowcalls -- "asks whether a call runs on it" --> threading

    classDef endpoint fill:none
    class backend,observable,tree,slowcalls endpoint
```

#### Work comes back to the UI thread

A value made away from the UI thread, from the code that makes it to the
clock or the loop that hands it to the UI thread.

```mermaid
flowchart LR
    code[the app's code]
    threads[the framework's threads]
    remote[The Worker Functions]
    observable[observable/]
    aio[the asyncio loop]
    backend[the backend]

    code -- "writes a State or publishes to a Topic from another thread" --> observable
    threads -- "schedule a callback on the installed clock" --> observable
    code -- "awaits a worker or server function" --> remote
    remote -- "hands each message of a worker to the UI thread" --> aio
    remote -- "lands each progress value on the UI thread" --> observable
    backend -- "ticks the installed clock on the UI thread" --> observable
    backend -- "keeps the loop on the UI thread" --> aio

    classDef endpoint fill:none
    class code,threads,observable,aio,backend endpoint
```

#### Async work runs as a task

An async handler or a coroutine, from the code that runs it to the task on
the UI thread's loop.

```mermaid
flowchart LR
    callers[the async callers]
    callbacks["widgeting/<br>callbacks.py"]
    aio[the asyncio loop]
    code[the app's code]
    backend[the backend]
    render["runtime/<br>window.py"]

    callers -- "hand over an async handler or a coroutine" --> callbacks
    callbacks -- "creates a task" --> aio
    aio -- "runs an async handler on the UI thread" --> code
    backend -- "keeps the loop on the UI thread" --> aio
    backend -- "starts or drops the waiting work" --> callbacks
    render -- "drops the waiting work after a headless render" --> callbacks

    classDef endpoint fill:none
    class callers,callbacks,aio,code,backend,render endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `runtime/threading.py` | the one answer to whether code runs on the UI thread |
| The Worker Functions | `@worker` and `@server`, the functions the app awaits that run away from the UI thread: `remote/function.py`, `remote/worker.py`, `remote/pool.py`, `remote/threads.py`, `remote/process.py`, `remote/codec.py` and `remote/writer.py` |
| the backend | the loop that runs the app on the UI thread: `backends/pyglet/runner.py` and `backends/pyglet/event_loop.py` on the desktop, `backends/web/runner.py` in a browser ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| `observable/` | the `State`, the `Topic` and the installed clock: `observable/value.py`, `observable/computed.py`, `observable/batching.py`, `observable/topic.py` and `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the widget tree | the mount, the unmount, the layout and the paint, which assert that they run on the UI thread: `widgeting/widget_lifecycle.py`, `widgeting/widget_kernel.py` and `layout/scrollable.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [LAYOUT.md](LAYOUT.md)) |
| `dev/slow_calls.py` | the dev bridge's report of a slow call, which times calls on the UI thread only ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the app's code | the app's own code: its handlers and the threads it starts |
| the framework's threads | the threads the framework starts for its own work, such as those of `platform/tray_win32.py`, `platform/tray_sni.py` and `widgets/raster_surface.py` ([TRAY_ICON.md](TRAY_ICON.md)) |
| the asyncio loop | asyncio's event loop on the UI thread, run by the pyglet backend on the desktop, by Pyodide in a browser, and by the plugin in a test |
| the async callers | the code that runs an async handler or a coroutine, such as `widgets/interaction.py`, `widgeting/widget_lifecycle.py`, `navigation/navigator.py`, `overlay/overlay.py`, `observable/switched.py` and a design system's widgets ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [NAVIGATION.md](NAVIGATION.md), [OVERLAY.md](OVERLAY.md), [OBSERVABLE.md](OBSERVABLE.md), [MATERIAL.md](MATERIAL.md)) |
| `widgeting/callbacks.py` | where the framework's tasks are born, the work spawned before a loop runs included ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `runtime/window.py` | the window, whose headless render runs no loop ([APP_WINDOW.md](APP_WINDOW.md)) |

### Sequence

Async work handed over while no asyncio loop runs, from the hand-over to the
task or the drop.

```mermaid
sequenceDiagram
    participant Ca as the async callers
    participant W as widgeting/<br>callbacks.py
    participant B as the backend
    participant A as the asyncio loop
    participant R as runtime/<br>window.py

    Ca->>W: hand over a coroutine before any loop runs
    W-->>Ca: a handle to the waiting work
    alt the backend runs its asyncio loop
        B->>A: runs the loop on the UI thread
        B->>W: starts the waiting work
        W->>A: creates a task for each, in the order they were handed over
    else the backend runs the synchronous loop
        B->>W: drops the waiting work
    else a headless render, with no loop
        R->>W: drops the waiting work
    end
    B->>W: drops the work handed over after the loop ends
```

### Rules

- A backend calls `set_ui_thread()` on the thread that installs its clock.
- A backend runs its clock's callbacks and its asyncio loop on that thread.
- While a backend or a harness runs, the framework's own code on another
  thread touches no widget.
- The framework's own code on another thread reaches the UI thread only
  through a `State` write, a `Topic` publish, a callback on the installed
  clock, a queue such a callback drains, an event posted to the backend's
  loop, or the asyncio loop.
- Every coroutine the framework runs as a task is handed to `spawn_task()`.
- Work spawned before a loop runs is started once the backend's asyncio loop
  runs. It is dropped where no loop will run it, and after the loop ends.

## The Worker Functions

The worker functions let the app await a plain function that runs away from
the UI thread, on the desktop and in a browser.

### Structure

#### A call runs away from the UI thread

A call, from the await that makes it to the Python that runs the function.

```mermaid
flowchart LR
    code[the app's code]
    function["remote/<br>function.py"]
    worker["remote/<br>worker.py"]
    threads["remote/<br>threads.py"]
    process["remote/<br>process.py"]
    codec["remote/<br>codec.py"]
    pool["remote/<br>pool.py"]
    webworkers[the page's Web Workers]
    server[the server]
    aio[the asyncio loop]
    observable[observable/]
    scope["remote/<br>scope.py"]

    code -- "awaits a worker or server function" --> function
    function -- "copies the arguments and the result" --> codec
    function -- "hands a worker call over" --> worker
    worker -- "hands a pooled call" --> pool
    pool -- "drives the workers" --> threads & process & worker
    worker -- "drives the page's workers" --> webworkers
    threads & process & webworkers -- "run the call" --> function
    function -- "runs an unpooled call on a thread of its executor" --> aio
    function -- "posts a server call from a browser" --> server
    server -- "runs the call" --> function
    function -- "tells a cancelled call to stop" --> observable
    threads -- "tells the running call to stop as the thread ends" --> observable
    function & worker -- "ask whether a module stays on the server" --> scope

    classDef endpoint fill:none
    class code,webworkers,server,aio,observable,scope endpoint
```

#### A pool starts and ends its workers

The workers of a pool, from the app's start and a hot reload to each
worker's report that it started or stopped.

```mermaid
flowchart LR
    apprun["runtime/<br>app.py"]
    controller["dev/<br>controller.py"]
    worker["remote/<br>worker.py"]
    function["remote/<br>function.py"]
    pool["remote/<br>pool.py"]
    threads["remote/<br>threads.py"]
    process["remote/<br>process.py"]
    webworkers[the page's Web Workers]
    aio[the asyncio loop]

    apprun -- "warms the pools" --> worker
    controller -- "retires the pools" --> worker
    worker -- "sizes the pools by the marked functions" --> function
    worker -- "warms its target's pool" --> pool
    worker -- "retires the desktop's pools" --> pool
    pool -- "starts or ends the workers" --> threads & process & worker
    pool -- "asks how many workers the machine runs" --> threads & process & worker
    worker -- "starts or ends the page's workers" --> webworkers
    threads -- "reports that it started" --> pool
    process & webworkers & worker -- "report that they started or stopped" --> pool
    pool -- "hands each worker's report to the UI thread" --> aio

    classDef endpoint fill:none
    class apprun,controller,webworkers,aio endpoint
```

#### A call reports back

A call's messages, from the Python that runs the function to the caller on
the UI thread.

```mermaid
flowchart LR
    workers[the workers]
    function["remote/<br>function.py"]
    pool["remote/<br>pool.py"]
    writer["remote/<br>writer.py"]
    codec["remote/<br>codec.py"]
    aio[the asyncio loop]
    observable[observable/]

    server[the server]

    workers -- "report each message of the call" --> pool
    server -- "streams each message of the call" --> function
    pool -- "hands each message to the UI thread" --> aio
    pool -- "reads the result out of the last message" --> function
    pool -- "hands each progress write" --> writer
    function -- "hands each progress write of a call no pool runs" --> writer
    function -- "ends the progress with the call" --> writer
    writer -- "decodes each progress value" --> codec
    writer -- "writes the newest value on the UI thread" --> observable

    classDef endpoint fill:none
    class server,aio,observable endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `remote/function.py` | `RemoteFunction`, the part both marks share: the declared types, the call on the caller's side and the run on the function's side, with `@server` |
| `remote/worker.py` | `@worker`, a `RemoteFunction` subclass whose options place each call in a pool of its target, with the transport to the page's workers |
| `remote/threads.py` | the desktop's pooled threads, each running one call at a time |
| `remote/process.py` | the desktop's child processes, and the child's side of a call |
| `remote/codec.py` | the copy of a value of a declared type through its wire form |
| `remote/pool.py` | `Pool`, the workers of one kind and the calls waiting for them |
| `remote/writer.py` | `CallWriter`, which lands a call's progress on the caller's `State` |
| the workers | the threads, processes and Web Workers that run a pooled call and report its messages: `remote/threads.py`, `remote/process.py` and the page's Web Workers ([WEB_TARGET.md](WEB_TARGET.md)) |
| the page's Web Workers | the Pythons that run a worker call in a browser: `workers.mjs`, `worker.mjs` and `backends/web/worker.py` ([WEB_TARGET.md](WEB_TARGET.md)) |
| the server | the server's side of a server call: `web/calls.py` ([WEB_TARGET.md](WEB_TARGET.md)) |
| the asyncio loop | asyncio's event loop on the UI thread, whose executor runs an unpooled call (Overview) |
| `observable/` | the `CancelToken` a call reads and the caller's `State` its progress lands on: `observable/switched.py`, `observable/value.py` and `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `remote/scope.py` | `server_only()`, which keeps a module out of the browser ([WEB_TARGET.md](WEB_TARGET.md)) |
| `runtime/app.py` | the app, which warms the pools as it starts ([APP_WINDOW.md](APP_WINDOW.md)) |
| `dev/controller.py` | the hot reload, which retires the pools on a reload ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the app's code | the app's own code (Overview) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| Runs a worker call | `remote/threads.py`, `remote/process.py` or the loop's executor | `remote/threads.py`, `remote/process.py` or the loop's executor | `remote/threads.py`, `remote/process.py` or the loop's executor | the page's Web Workers ([WEB_TARGET.md](WEB_TARGET.md)) |
| Runs a server call | `remote/function.py`, on the loop's executor | `remote/function.py`, on the loop's executor | `remote/function.py`, on the loop's executor | the server ([WEB_TARGET.md](WEB_TARGET.md)) |

### Sequence

A worker call marked `parallel` without `process`, from the await to the
result.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant F as remote/<br>function.py
    participant Cd as remote/<br>codec.py
    participant Wk as remote/<br>worker.py
    participant P as remote/<br>pool.py
    participant T as remote/<br>threads.py
    participant A as the asyncio loop
    participant Wr as remote/<br>writer.py
    participant O as observable/

    C->>F: awaits a worker function
    F->>Cd: encodes the arguments
    F->>Wk: hands over the call
    Wk->>P: hands the call to the thread pool
    opt no thread is idle, and the ceilings allow another
        P->>T: starts a thread
        T->>P: reports it is ready
        P->>A: hands the event to the UI thread
        A->>P: handles the event on the UI thread
    end
    P->>T: posts the call
    T->>F: runs the call on its thread
    loop each progress write
        F->>T: hands over the write, on the thread
        T->>P: reports the write
        P->>A: hands the message to the UI thread
        A->>P: handles the message on the UI thread
        P->>Wr: hands the progress write
        Wr->>O: writes the newest value on the next tick
    end
    F->>T: hands over the result, on the thread
    T->>P: reports the result
    P->>A: hands the message to the UI thread
    A->>P: handles the message on the UI thread
    P->>F: reads the result out of the last message
    P-->>Wk: the encoded result
    Wk-->>F: the encoded result
    F->>Wr: ends the progress
    F->>Cd: decodes the result
    F-->>C: the result
```
