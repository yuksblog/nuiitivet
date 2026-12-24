# Worker and Server Functions

## Worker and Server Functions

The worker and server functions let the app await a plain function that runs
away from the UI thread. The same call runs on the desktop and in a browser.

### Structure

The roles of the worker and server functions, and who reaches whom.

```mermaid
flowchart LR
    code[the app's code]
    app[the start and the reload]
    web[the web target]
    observable[observable/]
    aio[the asyncio loop]
    subgraph R[the worker and server functions]
        marks[the marks]
        pools[the pools]
        writer["remote/<br>writer.py"]
        scope["remote/<br>scope.py"]
    end

    marks <--> pools
    marks & pools --> writer
    marks --> scope

    code <--> R
    app --> R
    R <--> web
    R --> observable & aio

    classDef endpoint fill:none
    class code,app,web,observable,aio endpoint
```

| Box | Role |
| --- | --- |
| the marks | `@worker` and `@server`, which make a plain function one the app awaits, run where its mark says: `remote/worker.py` and `remote/function.py` |
| the pools | the workers of one kind that run the pooled calls of worker functions, one call at a time each: `remote/pool.py`, which hands a call to a worker, and the desktop's workers, threads in `remote/threads.py` and child processes in `remote/process.py` |
| `remote/writer.py` | `CallWriter`, which carries a call's progress to the caller's `State` |
| `remote/scope.py` | `server_only()`, the record of the app's modules that never leave the server |
| the app's code | the app's own code: the functions it marks and awaits, the modules that call `server_only()`, and in a browser the stand-ins `web/stubs.py` writes in place of a server-only module ([WEB_TARGET.md](WEB_TARGET.md)) |
| the start and the reload | the app's start, which warms the pools, and the hot reload, which retires the desktop's pools and warms them again: `runtime/app.py` and `dev/controller.py` ([APP_WINDOW.md](APP_WINDOW.md), [HOT_RELOAD.md](HOT_RELOAD.md)) |
| the web target | what runs a call while the app is in a browser: the page's Web Workers in `backends/web/static/workers.mjs`, `backends/web/static/worker.mjs` and `backends/web/worker.py`, and the web tools' side of a server call in `web/calls.py` and `web/server.py` ([WEB_TARGET.md](WEB_TARGET.md)) |
| `observable/` | the installed clock a call's progress is written on, the caller's `State` it lands in, and the `CancelToken` set when a call is cancelled: `observable/runtime.py`, `observable/value.py` and `observable/switched.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the asyncio loop | asyncio's event loop on the UI thread, which takes the pools' events and, on the desktop, the result of a call no pool takes |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| the pools | `remote/pool.py` with `remote/threads.py` and `remote/process.py` | `remote/pool.py` with `remote/threads.py` and `remote/process.py` | `remote/pool.py` with `remote/threads.py` and `remote/process.py` | `remote/pool.py` with the transport in `remote/worker.py`, and the page's Web Workers ([WEB_TARGET.md](WEB_TARGET.md)) |

### Rules

- `remote/` imports nothing from `web/`.
- `remote/` imports `js` and `pyodide` only inside a function body that
  runs only in a browser.
- `remote/worker.py` imports `remote/process.py` and `remote/threads.py`
  only inside the function that starts the desktop's pool of each.
