# Web Target

## Web Target

The web target runs the app, written for the desktop, in a browser, on a
page the web tools serve or write as a site.

### Structure

The roles of the web target, and who reaches whom.

```mermaid
flowchart LR
    code[the app's code]
    browser[the browser]
    hosts[the file hosts]
    rest[the rest of the framework]
    subgraph W[the web target]
        tools[the web tools]
        start[the page's start]
        backend[the browser backend]
        workers[the page's Web Workers]
        target["common/<br>target.py"]
    end

    start --> tools & backend & workers
    workers --> tools

    W --> code & hosts
    browser <--> W
    rest <--> W

    classDef endpoint fill:none
    class code,browser,hosts,rest endpoint
```

| Box | Role |
| --- | --- |
| the web tools | the tools that put the app on a page in a browser, served with its server functions or written as a site: `web/__main__.py`, `web/server.py`, `web/stubs.py`, `web/packages.py`, `web/assets.py` and `web/calls.py` |
| the page's start | the start of the page, which loads the runtimes and the app's sources into it and runs the app's entry script: `backends/web/static/index.html` and `backends/web/static/boot.mjs` |
| the browser backend | what gives the app on the page what pyglet, skia-python and the OS give it on the desktop: `backends/web/runner.py`, `backends/web/clock.py`, `backends/web/skia.py`, `platform/file_dialog_browser.py` and `backends/web/static/host.mjs` |
| the page's Web Workers | the Web Workers the page runs the worker functions' calls in, each with a Pyodide of its own: `backends/web/static/workers.mjs`, `backends/web/static/worker.mjs` and `backends/web/worker.py` |
| `common/target.py` | the one answer to whether the app runs in a browser, and whether macOS hosts it |
| the app's code | the app's own code: its entry script, the other sources in its directory, and the stand-ins `web/stubs.py` writes in place of a server-only module |
| the browser | the browser the page runs in, with its APIs, and Pyodide and CanvasKit, which the page loads into it |
| the file hosts | the servers outside the framework that the files of the page come from: the download hosts of Pyodide, CanvasKit, the packages and the fonts, and any file server a built site is copied to |
| the rest of the framework | the framework's other code that the web target calls or that calls it, such as the window in `runtime/window.py`, the worker and server functions in `remote/function.py`, and the installed clock in `observable/runtime.py` ([APP_WINDOW.md](APP_WINDOW.md), [WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md), [OBSERVABLE.md](OBSERVABLE.md)) |

### Rules

- The web tools make the page's files without importing the app's modules.
- `web/stubs.py` spells `server_only`, `server`, `worker` and
  `nuiitivet.remote.function.stub` as text, by the names `remote/` defines.
- `web/calls.py` streams a server call's messages in the form
  `ServerFunction._call_on_web` reads: those `answer` posts, without the
  call's number.
- `web/server.py` and `web/calls.py` keep nothing for a page between two
  requests.
- A built site carries the licence of each file it redistributes.
- `boot.mjs`, `workers.mjs` and `worker.mjs` read `config.json` and
  `bundle.zip` in the shape `web/server.py` writes them.
- `NV_HOST` is installed before `backends/web/runner.py` or
  `backends/web/skia.py` is imported.
- The modifier bits `host.mjs` sends are the values of `MOD_SHIFT`,
  `MOD_CTRL`, `MOD_ALT` and `MOD_META` in `input/codes.py`.
- `backends/web/skia.py` has every `skia` name that code on a path that
  runs in a browser takes from `get_skia()`.
- Outside `backends/web/`, the framework imports `backends/web/` and
  `platform/file_dialog_browser.py` only on a path that runs in a browser.
- `workers.mjs` installs `NV_WORKERS`, with the members `remote/worker.py`
  reads, whenever the app's sources hold a `@worker` function.
- A function of the entry script answers under `__main__` in a Web Worker
  and on the server.
- Only `common/target.py` reads whether the app runs in a browser, and
  whether macOS hosts that browser.
