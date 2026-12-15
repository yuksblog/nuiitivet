# Worker and Server Functions

## The Worker and Server Functions

The worker and server functions let the app await a plain function that runs
away from the UI thread. The same call runs on the desktop and in a browser.

### Structure

#### A function is marked

A definition, from the marks the app puts on a function and its module to
the record of the function by name.

```mermaid
flowchart LR
    code[the app's code]
    stand[the page's stand-ins]
    function["remote/<br>function.py"]
    worker["remote/<br>worker.py"]
    codec["remote/<br>codec.py"]
    scope["remote/<br>scope.py"]

    code -- "declares a module server-only" --> scope
    code -- "marks a worker function" --> worker
    code -- "marks a server function" --> function
    stand -- "mark each server function by its signature" --> function
    worker -- "records the worker function by name" --> function
    function -- "builds a codec for each declared type" --> codec
    function & worker -- "ask whether a module stays on the server" --> scope

    classDef endpoint fill:none
    class code,stand endpoint
```

#### A call runs away from the UI thread

A call, from the await that makes it to the app's function that runs it.

```mermaid
flowchart LR
    code[the app's code]
    function["remote/<br>function.py"]
    codec["remote/<br>codec.py"]
    worker["remote/<br>worker.py"]
    pool["remote/<br>pool.py"]
    workers[the workers]
    aio[the asyncio loop]
    server[the server]

    code -- "awaits a worker or server function" --> function
    function -- "copies the arguments and the result" --> codec
    function -- "hands a worker call over" --> worker
    worker -- "hands a pooled call to the pool of its kind" --> pool
    pool -- "posts the call to a worker" --> workers
    function -- "runs a call no pool takes, on the desktop" --> aio
    function -- "posts a server call, in a browser" --> server
    workers & aio & server -- "run the call" --> function
    function -- "calls the app's function" --> code

    classDef endpoint fill:none
    class code,aio,server endpoint
```

#### A pool runs a call

A pooled call, from the pool that takes it to the result read out of the
call's last message.

```mermaid
flowchart LR
    worker["remote/<br>worker.py"]
    function["remote/<br>function.py"]
    pool["remote/<br>pool.py"]
    workers[the workers]
    aio[the asyncio loop]

    worker -- "hands a pooled call to the pool of its kind" --> pool
    pool -- "reads the largest ceiling of its functions" --> worker
    worker -- "reads the marked functions" --> function
    pool -- "asks how many workers the machine runs" --> workers
    pool -- "starts a worker a waiting call needs" --> workers
    pool -- "posts the call to an idle worker" --> workers
    workers -- "report their events" --> pool
    pool -- "hands each event to the UI thread" --> aio
    pool -- "reads the result out of the call's last message" --> function

    classDef endpoint fill:none
    class aio endpoint
```

#### Progress reaches the caller

A write to a progress parameter, from the app's function to the caller's
`State`.

```mermaid
flowchart LR
    code[the app's code]
    function["remote/<br>function.py"]
    codec["remote/<br>codec.py"]
    workers[the workers]
    server[the server]
    pool["remote/<br>pool.py"]
    writer["remote/<br>writer.py"]
    observable[observable/]

    code -- "writes a progress value" --> function
    function -- "encodes each write" --> codec
    function -- "hands each write to the worker or the server that runs the call" --> workers & server
    workers -- "report each write" --> pool
    server -- "streams each write back" --> function
    pool -- "hands each write" --> writer
    function -- "hands each write of a call no pool takes" --> writer
    function -- "ends the progress with the call" --> writer
    writer -- "decodes each write" --> codec
    writer -- "writes the newest value to the caller's State" --> observable

    classDef endpoint fill:none
    class code,server,observable endpoint
```

#### A cancelled call stops

A call its caller gives up, from the cancelled await to the function that
stops.

```mermaid
flowchart LR
    code[the app's code]
    function["remote/<br>function.py"]
    writer["remote/<br>writer.py"]
    pool["remote/<br>pool.py"]
    threads["remote/<br>threads.py"]
    others[the other workers]
    server[the server]
    observable[observable/]

    code -- "cancels the task that awaits a call" --> function & pool
    function -- "drops the progress still waiting" --> writer
    function -- "sets the token of a call no pool takes, on the desktop" --> observable
    function -- "aborts the request of a server call, in a browser" --> server
    server -- "sets the call's token as the request closes" --> observable
    pool -- "ends the worker that runs the call" --> threads & others
    threads -- "sets the running call's token as it is ended" --> observable
    code -- "reads whether its call is still wanted" --> observable

    classDef endpoint fill:none
    class code,server,observable endpoint
```

#### A child process finds the functions

A child process, from the modules it is given to the names it answers calls
by.

```mermaid
flowchart LR
    process["remote/<br>process.py"]
    worker["remote/<br>worker.py"]
    code[the app's code]
    function["remote/<br>function.py"]

    process -- "reads the modules a child imports" --> worker
    process -- "imports those modules in the child" --> code
    process -- "names the entry script's functions as the parent does" --> function

    classDef endpoint fill:none
    class code endpoint
```

#### The pools are warmed and retired

The workers of a pool, from the app's start and a hot reload to the workers
started or ended.

```mermaid
flowchart LR
    apprun["runtime/<br>app.py"]
    controller["dev/<br>controller.py"]
    worker["remote/<br>worker.py"]
    function["remote/<br>function.py"]
    pool["remote/<br>pool.py"]
    workers[the workers]

    apprun -- "warms a pool as the app starts" --> worker
    controller -- "retires the desktop's pools on a hot reload" --> worker
    worker -- "reads the marked functions" --> function
    worker -- "warms or retires a pool" --> pool
    pool -- "starts or ends workers" --> workers

    classDef endpoint fill:none
    class apprun,controller endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `remote/function.py` | `RemoteFunction`, the part both marks share: a function's declared types and both sides of its call, with `@server` and the record of the marked functions by name |
| `remote/worker.py` | `WorkerFunction`, the `RemoteFunction` of `@worker`, whose options choose where a call runs, with the pool of each kind and the transport to the page's Web Workers |
| `remote/codec.py` | the copy of a value of a declared type through its JSON form |
| `remote/writer.py` | `CallWriter`, which lands a call's progress on the caller's `State`, with `WriteOnlyState`, the type of a progress parameter |
| `remote/scope.py` | `server_only()`, the record of the modules that never leave the server |
| `remote/pool.py` | `Pool`, the workers of one kind and the calls waiting for them, with the rule that hands a call to a worker |
| the workers | the Pythons a pool hands its calls to, one call at a time each: `remote/threads.py` and `remote/process.py` on the desktop, the page's Web Workers in a browser ([WEB_TARGET.md](WEB_TARGET.md)) |
| `remote/threads.py` | the desktop's pooled threads, in the app's own process |
| `remote/process.py` | the desktop's child processes, and the child's side of a call |
| the other workers | the workers whose end stops the Python that runs a call: `remote/process.py` and the page's Web Workers ([WEB_TARGET.md](WEB_TARGET.md)) |
| the app's code | the app's own code: the functions it marks, the code that awaits them and the modules that call `server_only()` |
| the page's stand-ins | the modules the web build writes in place of the server-only ones, which mark each server function by its signature: written by `web/stubs.py` ([WEB_TARGET.md](WEB_TARGET.md)) |
| the asyncio loop | asyncio's event loop on the UI thread, which handles a pool's events and whose executor runs a call no pool takes on the desktop ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| the server | the server's side of a server call from a browser: `web/calls.py` ([WEB_TARGET.md](WEB_TARGET.md)) |
| `observable/` | the `CancelToken` a call reads and the caller's `State` its progress lands on through the installed clock: `observable/switched.py`, `observable/value.py` and `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `runtime/app.py` | the app, which warms a pool as it starts ([APP_WINDOW.md](APP_WINDOW.md)) |
| `dev/controller.py` | the hot reload, which retires the desktop's pools ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| the workers | `remote/threads.py` or `remote/process.py` | `remote/threads.py` or `remote/process.py` | `remote/threads.py` or `remote/process.py` | the page's Web Workers, through the transport in `remote/worker.py`: `backends/web/static/workers.mjs`, `backends/web/static/worker.mjs` and `backends/web/worker.py` ([WEB_TARGET.md](WEB_TARGET.md)) |

### Sequence

One pooled call, from the await to the result.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant F as remote/<br>function.py
    participant Wk as remote/<br>worker.py
    participant P as remote/<br>pool.py
    participant W as the workers
    participant A as the asyncio loop
    participant Wr as remote/<br>writer.py
    participant O as observable/

    C->>F: awaits a worker function
    F->>Wk: hands over the encoded call
    Wk->>P: hands the call to the pool of its kind
    opt no worker is idle, and the pool's limit allows another
        P->>W: starts a worker
        W->>P: reports that it is ready
        P->>A: hands the event to the UI thread
        A->>P: handles the event on the UI thread
    end
    P->>W: posts the call
    W->>F: runs the call, in the worker
    F->>C: calls the app's function, in the worker
    loop each progress write
        C->>F: writes a progress value, in the worker
        F->>W: hands over the write, in the worker
        W->>P: reports the write
        P->>A: hands the event to the UI thread
        A->>P: handles the event on the UI thread
        P->>Wr: hands the write
        Wr->>O: writes the newest value through the clock
    end
    F->>W: hands over the result, in the worker
    W->>P: reports the result
    P->>A: hands the event to the UI thread
    A->>P: handles the event on the UI thread
    P->>F: reads the result out of the last message
    P-->>Wk: the encoded result
    Wk-->>F: the encoded result
    F->>Wr: ends the progress
    F-->>C: the decoded result
```

### Rules

- `remote/` imports nothing from `web/`.
- `remote/` imports `js` and `pyodide` only inside the code that runs in a
  browser.
