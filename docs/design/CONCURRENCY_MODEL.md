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

#### A test runs on the harness

A test, from the code that drives it to the clock and the loop the harness
installs.

```mermaid
flowchart LR
    code[the app's code]
    testing[The Test Harness]
    observable[observable/]
    aio[the asyncio loop]
    callbacks["widgeting/<br>callbacks.py"]

    code -- "drives the app in a test" --> testing
    testing -- "installs a clock the test pumps" --> observable
    testing -- "runs an async test on a loop of its own" --> aio
    testing -- "clears the observers, the sinks and the waiting work at both ends of a test" --> callbacks
    testing -- "registers its task observer and error sink" --> callbacks
    callbacks -- "reports each task it creates" --> testing

    classDef endpoint fill:none
    class code,observable,aio,callbacks endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `runtime/threading.py` | the one answer to whether code runs on the UI thread |
| The Worker Functions | `@worker` and `@server`, the functions the app awaits that run away from the UI thread: `remote/function.py`, `remote/worker.py`, `remote/pool.py`, `remote/threads.py`, `remote/process.py`, `remote/codec.py` and `remote/writer.py` |
| The Test Harness | the code that runs a test on the UI thread with a clock the test pumps: `testing/plugin.py`, `testing/harness.py`, `testing/mount.py`, `testing/_support.py`, `testing/clock.py`, `testing/_tasks.py`, `testing/_contained.py` and `testing/_leaks.py` |
| the backend | the loop that runs the app on the UI thread: `backends/pyglet/runner.py` and `backends/pyglet/event_loop.py` on the desktop, `backends/web/runner.py` in a browser ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| `observable/` | the `State`, the `Topic` and the installed clock: `observable/value.py`, `observable/computed.py`, `observable/batching.py`, `observable/topic.py` and `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the widget tree | the mount, the unmount, the layout and the paint, which assert that they run on the UI thread: `widgeting/widget_lifecycle.py`, `widgeting/widget_kernel.py` and `layout/scrollable.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [LAYOUT.md](LAYOUT.md)) |
| `dev/slow_calls.py` | the dev bridge's report of a slow call, which times calls on the UI thread only ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the app's code | the app's own code: its handlers, the threads it starts and its tests |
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

## The Test Harness

The test harness lets a test drive the app deterministically and wait for
the work it started.

### Structure

#### A test is isolated

One test, from pytest to the state the plugin resets around it.

```mermaid
flowchart LR
    pytest[pytest]
    plugin["testing/<br>plugin.py"]
    harness["testing/<br>harness.py"]
    mount["testing/<br>mount.py"]
    support["testing/<br>_support.py"]
    clock["testing/<br>clock.py"]
    leaks["testing/<br>_leaks.py"]
    observable[observable/]
    callbacks["widgeting/<br>callbacks.py"]
    queues[the framework's queues]
    aio[the asyncio loop]

    pytest -- "runs each test" --> plugin
    plugin -- "installs a fresh clock and restores the previous one" --> observable
    plugin -- "drops what the test left armed" --> clock
    plugin -- "clears the observers, the sinks and the waiting work at both ends of a test" --> callbacks
    plugin -- "clears the queues at both ends of a test" --> queues
    plugin -- "tracks the subscriptions made during the test" --> leaks
    leaks -- "installs the subscription tracker" --> observable
    plugin -- "runs an async test on a fresh loop" --> aio
    plugin -- "builds the harnesses a test asks for" --> harness
    plugin -- "builds the hosts a test asks for" --> mount
    plugin -- "scopes each test's harnesses to the test" --> support

    classDef endpoint fill:none
    class pytest,observable,callbacks,queues,aio endpoint
```

#### A test drives the app

The app or the widget under test, from the test to the code that builds,
drives and queries it.

```mermaid
flowchart LR
    code[the app's code]
    harness["testing/<br>harness.py"]
    mount["testing/<br>mount.py"]
    support["testing/<br>_support.py"]
    app[the app]
    tree[the widget tree]
    theme[the theme]
    core[the dev bridge's interaction core]

    code -- "drives a screen" --> harness
    code -- "mounts one widget" --> mount
    code -- "queries the tree" --> support
    harness -- "builds and unmounts the app around the screen" --> app
    harness -- "acts on a target" --> core
    mount -- "mounts and unmounts the widget" --> tree
    mount -- "wraps the widget in the app's scope" --> app
    mount -- "serves the test's theme" --> theme
    tree -- "asks its host for a frame" --> mount
    support -- "finds the targets a query names" --> core

    classDef endpoint fill:none
    class code,app,tree,theme,core endpoint
```

#### A harness waits for the work

The work a test started, from the harness that waits to the clock it pumps
and the tasks and errors it collects.

```mermaid
flowchart LR
    code[the app's code]
    support["testing/<br>_support.py"]
    clock["testing/<br>clock.py"]
    tasks["testing/<br>_tasks.py"]
    contained["testing/<br>_contained.py"]
    core[the dev bridge's interaction core]
    observable[observable/]
    callbacks["widgeting/<br>callbacks.py"]
    aio[the asyncio loop]

    code -- "waits for the app" --> support
    support -- "settles the tree" --> core
    support -- "installs a clock outside the plugin" --> observable
    observable -- "schedules each timer and each move to the UI thread" --> clock
    support -- "pumps the callbacks that are due" --> clock
    support -- "registers a task observer" --> callbacks
    support -- "lets the loop run the tasks in flight" --> aio
    callbacks -- "creates each task" --> aio
    callbacks -- "reports each task it creates" --> tasks
    aio -- "reports each task's end" --> tasks
    support -- "installs its error sink and claims each error" --> contained
    contained -- "adds and removes the error sink" --> callbacks
    callbacks -- "reports each contained error" --> support
    support -- "queues each contained error" --> tasks
    support -- "reads the tasks in flight and the failures" --> tasks

    classDef endpoint fill:none
    class code,core,observable,callbacks,aio endpoint
```

#### A harness closes

A harness's teardown, from the plugin that closes it to the checks that run
against the unmounted tree.

```mermaid
flowchart LR
    plugin["testing/<br>plugin.py"]
    support["testing/<br>_support.py"]
    leaks["testing/<br>_leaks.py"]
    contained["testing/<br>_contained.py"]
    viewmodel["widgeting/<br>view_model.py"]
    observable[observable/]

    plugin -- "scopes each test's harnesses to the test" --> support
    support -- "flushes the pending ViewModel stops" --> viewmodel
    support -- "runs the leak check" --> leaks
    observable -- "reports each subscription handle it creates" --> leaks
    support -- "reports the contained errors left over" --> contained

    classDef endpoint fill:none
    class viewmodel,observable endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `testing/plugin.py` | the pytest plugin, which isolates each test and runs an async test on a loop of its own |
| `testing/harness.py` | `AppHarness`, a real app around a screen, driven by the dev bridge's verbs |
| `testing/mount.py` | `mount()` and its `WidgetHost`, the minimal app one widget is mounted on |
| `testing/_support.py` | `_HarnessBase`, the querying, the settling, the waiting and the teardown `AppHarness` and `WidgetHost` share |
| `testing/clock.py` | `HarnessClock`, the clock that runs its callbacks only when the test pumps it |
| `testing/_tasks.py` | `TaskRegistry`, the tasks a harness saw created and the failures it holds for the test |
| `testing/_contained.py` | the path from an error the framework contains to the harness that reports it |
| `testing/_leaks.py` | the leak check, which reports a subscription a test left open |
| pytest | the test runner |
| `observable/` | the installed clock and the subscription handles: `observable/runtime.py` and `observable/protocols.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `widgeting/callbacks.py` | where the framework's tasks are born, with the observers and the sinks a harness registers ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the framework's queues | the process-global queues a test can fill, such as those of `widgeting/widget_binding.py`, `widgeting/widget_builder.py` and `widgeting/widget_size_change.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [GEOMETRY.md](GEOMETRY.md)) |
| the asyncio loop | the event loop a task runs on, a fresh one for each async test (Overview) |
| the app's code | the app's tests and handlers (Overview) |
| the app | the app a harness builds: `runtime/app.py`, `runtime/window.py` and a design system's app ([APP_WINDOW.md](APP_WINDOW.md), [MATERIAL.md](MATERIAL.md)) |
| the widget tree | the widget a host mounts, under a `Geometry`: `widgeting/widget.py`, `widgeting/widget_lifecycle.py` and `layout/geometry.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [GEOMETRY.md](GEOMETRY.md)) |
| the theme | the theme a host serves: `theme/manager.py`, `theme/plain_theme.py` and `theme/dependency.py` ([THEME.md](THEME.md)) |
| the dev bridge's interaction core | the verbs, the settle and the queries a harness shares with the dev bridge: `_interaction/action.py` and `_interaction/perception.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `widgeting/view_model.py` | the ViewModel stops a harness flushes before its checks ([VIEW_MODEL.md](VIEW_MODEL.md)) |

### Sequence

An async handler that raises while a harness observes, from its task to the
test's wait.

```mermaid
sequenceDiagram
    participant W as widgeting/<br>callbacks.py
    participant A as the asyncio loop
    participant Tk as testing/<br>_tasks.py
    participant C as the app's code
    participant Bs as testing/<br>_support.py

    W->>A: creates the handler's task
    W->>Tk: reports the task
    C->>Bs: waits for the app
    Bs->>A: lets the loop run the tasks in flight
    A->>W: runs the task
    W->>C: awaits the app's handler
    C-->>W: raises
    W->>A: lets the error end the task
    A->>Tk: reports the task done, with its error
    Bs->>Tk: takes the first failure
    Bs-->>C: raises it
```

### Rules

- Only the test harness adds to `_task_observers` and `_error_sinks` in
  `widgeting/callbacks.py`.
