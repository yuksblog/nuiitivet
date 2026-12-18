# Web Target

## Overview

The web target runs the app's unchanged source in a browser. The web tools
serve its page, build the page as a site, and answer its server calls.

### Structure

#### The page is made and served

The page's files and the server functions, from the app's sources to the
browser or a site.

```mermaid
flowchart LR
    tools[The Web Tools]
    code[the app's code]
    cdn[the CDN]
    stand[the page's stand-ins]
    iconfont[the design system's icon font]
    boot[The Boot]
    browser[the browser]
    fileserver[a file server]

    tools -- "reads the app's sources" --> code
    tools -- "imports the modules that hold a server function, before it serves" --> code
    tools -- "downloads the fonts, and for a build the runtimes and the packages" --> cdn
    tools -- "writes a stand-in for each server-only module that holds a server function" --> stand
    tools -- "puts the icon font in the page, and its licence in a build" --> iconfont
    tools -- "configures the page's start" --> boot
    tools -- "serves the page's files" --> browser
    tools -- "writes the page's files as a site" --> fileserver
    fileserver -- "serves the site" --> browser

    classDef endpoint fill:none
    class code,cdn,stand,iconfont,browser,fileserver endpoint
```

#### The page starts

The page, from the browser's load to the app's entry script.

```mermaid
flowchart LR
    browser[the browser]
    boot[The Boot]
    workers[The Page's Web Workers]
    pyodide[Pyodide]
    canvaskit[CanvasKit]
    cdn[the CDN]
    host["backends/web/static/<br>host.mjs"]
    runner["backends/web/<br>runner.py"]
    adapter["backends/web/<br>skia.py"]
    clock["backends/web/<br>clock.py"]
    thread[the UI thread]
    observable[observable/]
    code[the app's code]

    browser -- "loads the page" --> boot
    boot -- "starts the first worker while the page loads" --> workers
    boot -- "loads it with the app's packages and sources" --> pyodide
    boot -- "loads it" --> canvaskit
    boot -- "loads the runtimes and the packages from it under run" --> cdn
    boot -- "installs the host on the canvas, the input element and the text fonts" --> host
    boot -- "prepares the backend" --> runner
    runner -- "installs it as the skia module" --> adapter
    runner -- "installs the UI thread" --> thread
    runner -- "installs the browser clock" --> observable
    observable -- "hands over the timers the fallback clock armed" --> clock
    boot -- "runs the entry script" --> code

    classDef endpoint fill:none
    class browser,pyodide,canvaskit,cdn,thread,observable,code endpoint
```

#### The app's loop starts

The app's loop, from the entry script's run to the main window on the
canvas.

```mermaid
flowchart LR
    code[the app's code]
    app["runtime/<br>app.py"]
    runner["backends/web/<br>runner.py"]
    window["runtime/<br>window.py"]
    host["backends/web/static/<br>host.mjs"]
    browser[the browser]

    code -- "runs it" --> app
    app -- "starts the loop" --> runner
    runner -- "takes the windows to realize" --> app
    app -- "hands over each window that opens while the loop runs" --> runner
    runner -- "installs a badge that shows nothing" --> app
    runner -- "realizes the main window" --> window
    runner -- "keeps the tab's title in step with the window's title" --> browser
    runner -- "sets the favicon to the app's icon" --> host

    classDef endpoint fill:none
    class code,app,window,browser endpoint
```

#### The loop wakes

A wake of the loop, from what asks for one to the callbacks that are due.

```mermaid
flowchart LR
    window["runtime/<br>window.py"]
    host["backends/web/static/<br>host.mjs"]
    schedulers[the schedulers]
    clock["backends/web/<br>clock.py"]
    runner["backends/web/<br>runner.py"]
    browser[the browser]

    window -- "requests a frame" --> runner
    host -- "reports a resize or a new device pixel ratio" --> runner
    schedulers -- "schedule and cancel their timers" --> clock
    clock -- "asks for a frame or a timer" --> runner
    runner -- "asks for an animation frame or a timer" --> browser
    browser -- "runs the animation frame or the timer" --> runner
    runner -- "fires what is due" --> clock
    clock -- "runs each due callback" --> schedulers

    classDef endpoint fill:none
    class window,schedulers,browser endpoint
```

#### A frame is drawn

A frame, from the browser's animation frame to the canvas.

```mermaid
flowchart LR
    browser[the browser]
    runner["backends/web/<br>runner.py"]
    frameclock["widgeting/<br>frame_clock.py"]
    host["backends/web/static/<br>host.mjs"]
    window["runtime/<br>window.py"]
    pass[the layout pass]
    tree[the widget tree]
    adapter["backends/web/<br>skia.py"]
    canvaskit[CanvasKit]

    browser -- "runs the animation frame" --> runner
    runner -- "marks the frame's start and end" --> frameclock
    runner -- "takes the frame's surface, the canvas's size and the device pixel ratio" --> host
    runner -- "keeps the window's scale and size in step" --> window
    runner -- "runs the window's part of each frame" --> window
    runner -- "makes a canvas over the frame's surface" --> adapter
    runner -- "runs the frame's layout" --> pass
    runner -- "paints the root" --> tree
    tree -- "draws through it, as through skia-python" --> adapter
    adapter -- "draws through its helpers, one call a draw" --> host
    adapter -- "reads the page's text fonts" --> host
    adapter -- "makes the fonts, the paths and the pictures" --> canvaskit
    host -- "draws on the frame's surface" --> canvaskit

    classDef endpoint fill:none
    class browser,frameclock,window,pass,tree,canvaskit endpoint
```

#### The collector and the idle work run around the frames

The work beside the frames, from the frame that arms a timer to the
collector and the idle work.

```mermaid
flowchart LR
    runner["backends/web/<br>runner.py"]
    browser[the browser]
    idle["widgeting/<br>idle_work.py"]
    pacer["runtime/<br>gc_pacing.py"]

    runner -- "collects around the frames" --> pacer
    runner -- "arms a timer as each frame ends" --> browser
    browser -- "runs the timer" --> runner
    runner -- "runs the idle work" --> idle

    classDef endpoint fill:none
    class browser,idle,pacer endpoint
```

#### Input reaches the window

The page's input, from the canvas and the input element to the window.

```mermaid
flowchart LR
    browser[the browser]
    host["backends/web/static/<br>host.mjs"]
    runner["backends/web/<br>runner.py"]
    webinput["backends/web/<br>input.py"]
    window["runtime/<br>window.py"]

    browser -- "the page's input events" --> host
    host -- "input events, in logical pixels" --> runner
    runner -- "translates the buttons, the wheel and the keys" --> webinput
    runner -- "input events, in logical pixels" --> window
    runner -- "asks whether Escape goes back" --> window
    host -- "keeps from the browser an event a widget took" --> browser

    classDef endpoint fill:none
    class browser,window endpoint
```

#### The input method composes in the input element

A composition, from the input method in the input element to the window.

```mermaid
flowchart LR
    browser[the browser]
    host["backends/web/static/<br>host.mjs"]
    runner["backends/web/<br>runner.py"]
    window["runtime/<br>window.py"]
    ime["platform/<br>ime.py"]

    browser -- "the input method's composition" --> host
    host -- "the composition, and the text it commits" --> runner
    runner -- "the composition, and the committed text" --> window
    runner -- "reads the caret and whether a caret source exists" --> ime
    runner -- "places the input element at the caret" --> host
    host -- "moves the input element the input method opens at" --> browser

    classDef endpoint fill:none
    class browser,window,ime endpoint
```

#### A paste or a copy crosses the clipboard

A paste or a copy, between the browser's clipboard and the app's.

```mermaid
flowchart LR
    browser[the browser]
    host["backends/web/static/<br>host.mjs"]
    runner["backends/web/<br>runner.py"]
    clipboard[the clipboard]
    window["runtime/<br>window.py"]

    browser -- "a paste" --> host
    host -- "the pasted text" --> runner
    runner -- "hands over the browser's paste" --> clipboard
    runner -- "presses the paste key" --> window
    clipboard -- "hands a copy to the browser" --> host
    host -- "writes the copy to the browser's clipboard" --> browser

    classDef endpoint fill:none
    class browser,clipboard,window endpoint
```

#### The cursor follows the window

The cursor, from the window to the canvas.

```mermaid
flowchart LR
    window["runtime/<br>window.py"]
    runner["backends/web/<br>runner.py"]
    webinput["backends/web/<br>input.py"]
    host["backends/web/static/<br>host.mjs"]

    window -- "shows a cursor" --> runner
    runner -- "names the cursor in CSS" --> webinput
    runner -- "sets the canvas's cursor" --> host

    classDef endpoint fill:none
    class window endpoint
```

#### A file is picked or saved

A file dialog in a browser, from the app's call to the picker or the
download.

```mermaid
flowchart LR
    filedialog["platform/<br>file_dialog.py"]
    picker["platform/<br>file_dialog_browser.py"]
    host["backends/web/static/<br>host.mjs"]
    browser[the browser]
    pyodide[Pyodide]
    tasks[the framework's tasks]

    filedialog -- "opens or saves a file in a browser" --> picker
    picker -- "opens the browser's picker" --> host
    host -- "shows the file picker" --> browser
    picker -- "keeps the picked and the saved files in the page's memory" --> pyodide
    picker -- "waits for the calling task to end" --> tasks
    picker -- "downloads the saved file" --> host
    host -- "downloads a file" --> browser

    classDef endpoint fill:none
    class filedialog,browser,pyodide,tasks endpoint
```

#### A Web Worker starts

A Web Worker, from the page's request to the worker modules imported.

```mermaid
flowchart LR
    remote[the worker and server functions]
    workers[The Page's Web Workers]
    code[the app's code]

    remote -- "asks how many workers the machine runs" --> workers
    remote -- "takes a worker the pool needs" --> workers
    workers -- "import the modules that hold a worker function" --> code
    workers -- "report a worker ready or ended" --> remote

    classDef endpoint fill:none
    class remote,code endpoint
```

#### A worker call runs in a Web Worker

A worker function's call, from the page to a Web Worker and back.

```mermaid
flowchart LR
    remote[the worker and server functions]
    workers[The Page's Web Workers]

    remote -- "posts a call to a worker" --> workers
    workers -- "run the call" --> remote
    workers -- "report each write and the result" --> remote
    remote -- "ends the worker of a cancelled call" --> workers

    classDef endpoint fill:none
    class remote endpoint
```

#### A server call reaches the server

A server function's call, from the page to the server and back.

```mermaid
flowchart LR
    remote[the worker and server functions]
    tools[The Web Tools]
    observable[observable/]

    remote -- "posts a server call" --> tools
    tools -- "runs the call" --> remote
    tools -- "streams each write and the result back" --> remote
    tools -- "sets the call's token as the request closes" --> observable

    classDef endpoint fill:none
    class remote,observable endpoint
```

#### The code asks which target it runs on

The target and its host OS, from the code that asks for them to the
browser that reports the host.

```mermaid
flowchart LR
    forks[the per-target code]
    keys[the keyboard shortcuts]
    apptarget["common/<br>target.py"]
    browser[the browser]

    forks -- "asks whether the app runs in a browser" --> apptarget
    keys -- "ask whether the host is macOS" --> apptarget
    apptarget -- "reads the host's platform, once a page" --> browser

    classDef endpoint fill:none
    class forks,keys,browser endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| The Web Tools | the tools behind `python -m nuiitivet.web`, which make the page from the app's sources, serve it or write it as a site, and answer its server calls: `web/__main__.py`, `web/server.py`, `web/stubs.py`, `web/packages.py`, `web/assets.py` and `web/calls.py` (The Web Tools) |
| The Boot | the page's start, which loads the runtimes, installs the host and runs the app's entry script: `backends/web/static/index.html` and `backends/web/static/boot.mjs` |
| `backends/web/static/host.mjs` | `NV_HOST`, the page's side of the canvas, its surface and the input element, through which the Python side reaches the browser |
| `backends/web/runner.py` | the browser backend: the frame loop on the browser's event loop, which realizes the main window on the canvas and hands it the page's input |
| `backends/web/clock.py` | `BrowserClock`, the installed clock in a browser, which wakes the loop for a due callback |
| `backends/web/input.py` | the translation of the browser's buttons, wheel deltas, keys and cursors into the framework's codes |
| `backends/web/skia.py` | the `skia` module in a browser, with skia-python's shape over CanvasKit |
| `platform/file_dialog_browser.py` | `BrowserFileDialogBackend`, the file dialogs in a browser: the page's file picker, and a download in place of a save dialog |
| `common/target.py` | the one answer to whether the app runs in a browser, and whether macOS hosts it |
| The Page's Web Workers | the Web Workers the page runs the worker functions' calls in, each with a Pyodide of its own: `backends/web/static/workers.mjs`, `backends/web/static/worker.mjs` and `backends/web/worker.py` (The Page's Web Workers) |
| the app's code | the app's own code: its entry script and the other sources in its directory |
| the browser | the browser the page runs in, and the APIs it gives the page |
| the CDN | the hosts Pyodide, CanvasKit, the Pyodide packages and the fonts are downloaded from |
| the page's stand-ins | the modules the web build writes in place of the server-only ones that hold a server function, which mark each server function by its signature ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the design system's icon font | the icon font of a design system's default style, and its licence ([MATERIAL.md](MATERIAL.md)) |
| a file server | any static host a built site is copied to |
| Pyodide | Python in the browser, with the page's memory a picked or saved file lives in |
| CanvasKit | Skia in the browser |
| the UI thread | the one answer to whether code runs on the UI thread: `runtime/threading.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| `observable/` | the installed clock, and the `CancelToken` a server call reads: `observable/runtime.py` and `observable/switched.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the schedulers | the code that schedules a timer on the installed clock, such as `animation/animatable.py`, `overlay/overlay.py` and `remote/writer.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md), [OVERLAY.md](OVERLAY.md), [WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| `runtime/app.py` | `App`, which starts the loop and hands over the windows to realize ([APP_WINDOW.md](APP_WINDOW.md)) |
| `runtime/window.py` | `Window`, which takes the input and its part of each frame ([APP_WINDOW.md](APP_WINDOW.md)) |
| the layout pass | the frame's layout: `layout/layout_utils.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the widget tree | the root and the widgets below it, which paint through `skia`: `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/frame_clock.py` | whether a frame is under way, and when it began ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `widgeting/idle_work.py` | the tasks the backend runs between frames, within a budget ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `runtime/gc_pacing.py` | `GcPacer`, which keeps the collector out of the frames ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `platform/ime.py` | `IMEManager`, the caret of the window's focused field ([TEXT_EDITING.md](TEXT_EDITING.md)) |
| the clipboard | the system clipboard, the browser's among them: `platform/clipboard.py` |
| `platform/file_dialog.py` | `FileDialog`, the file dialogs the app opens ([PUBLIC_ROOT.md](PUBLIC_ROOT.md)) |
| the framework's tasks | the task an async handler runs in: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the worker and server functions | the functions the app awaits that run away from the UI thread: `remote/function.py`, `remote/worker.py` and `remote/pool.py` ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the per-target code | the code that takes another path in a browser, such as `runtime/app.py`, `platform/clipboard.py` and `remote/function.py` ([APP_WINDOW.md](APP_WINDOW.md), [WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the keyboard shortcuts | the primary modifier and a gesture's label, which differ on macOS: `input/codes.py` and `input/shortcut.py` ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |

### Rules

- The page names each file of its site by a URL relative to the page.
- The page asks its server for the site's files and the call route only.
- The modifier bits `host.mjs` sends are the values of `MOD_SHIFT`,
  `MOD_CTRL`, `MOD_ALT` and `MOD_META` in `input/codes.py`.
- Only `common/target.py` reads whether the app runs in a browser, and
  which OS hosts that browser.
- `backends/web/skia.py` has every `skia` name that code drawing in a
  browser uses.
- `host.mjs` is installed before `backends/web/runner.py` or
  `backends/web/skia.py` is imported.
- A function of the entry script answers under `__main__` in a Web Worker
  and on the server.

## The Web Tools

The web tools put an app's page in a browser, and answer its server calls.

### Structure

#### The page's files are made

The page's files, from the app's sources to the page's configuration and
its bundle.

```mermaid
flowchart LR
    server["web/<br>server.py"]
    stubs["web/<br>stubs.py"]
    packages["web/<br>packages.py"]
    assets["web/<br>assets.py"]
    code[the app's code]
    cdn[the CDN]
    stand[the page's stand-ins]
    iconfont[the design system's icon font]
    boot[The Boot]

    server -- "asks for the server-only files, their stand-ins and the worker modules" --> stubs
    server -- "asks for the Pyodide packages the app imports" --> packages
    packages -- "leaves out the server-only files" --> stubs
    stubs -- "reads the marks in the app's sources" --> code
    packages -- "reads the imports in the app's sources" --> code
    server -- "zips the app's sources, the server-only files aside" --> code
    stubs -- "writes a stand-in for each server-only module that holds a server function" --> stand
    server -- "puts the icon font in the page, and its licence in a build" --> iconfont
    server -- "fetches the fonts, and for a build the runtimes, the packages and the licences" --> assets
    assets -- "downloads each file once, checked against its digest" --> cdn
    server -- "configures the page's start" --> boot

    classDef endpoint fill:none
    class code,cdn,stand,iconfont,boot endpoint
```

#### The page is served or built

The page's files and the server functions, from a command to the browser
or a site.

```mermaid
flowchart LR
    main["web/<br>__main__.py"]
    server["web/<br>server.py"]
    stubs["web/<br>stubs.py"]
    browser[the browser]
    fileserver[a file server]
    code[the app's code]

    main -- "serves or builds the app's page" --> server
    main -- "loads the server functions before it serves" --> server
    server -- "lists the modules that hold a server function" --> stubs
    server -- "imports those modules" --> code
    main -- "opens the page under run" --> browser
    server -- "serves the page's files" --> browser
    server -- "writes the page's files as a site" --> fileserver
    fileserver -- "serves the site" --> browser
    server -- "copies the app's sources for serve" --> code

    classDef endpoint fill:none
    class browser,fileserver,code endpoint
```

#### A server call is answered

A server call, from the page's post to the function's thread and back.

```mermaid
flowchart LR
    server["web/<br>server.py"]
    webcalls["web/<br>calls.py"]
    remote[the worker and server functions]
    observable[observable/]

    remote -- "posts a server call" --> server
    server -- "hands over a post to the call route" --> webcalls
    webcalls -- "runs the call on a thread of its own" --> remote
    webcalls -- "streams each write and the result back" --> remote
    webcalls -- "sets the call's token as the request closes" --> observable

    classDef endpoint fill:none
    class remote,observable endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `web/__main__.py` | `python -m nuiitivet.web`, whose `run`, `build` and `serve` serve the source tree, write a site and its server, and serve what was built |
| `web/server.py` | the page's files by their paths, and the HTTP server that serves them and hands a call to `web/calls.py` |
| `web/stubs.py` | the server-only modules and the modules that hold a mark, read from the app's sources, and the stand-in for each server-only module that holds a server function |
| `web/packages.py` | the Pyodide packages the app's imports need, read from its sources |
| `web/assets.py` | the files the web tools download, each pinned by its digest and kept once per machine |
| `web/calls.py` | the server's side of a server call: one post in, the writes and the result streamed back |
| the app's code | the app's own code (Overview) |
| the CDN | the hosts the downloads come from (Overview) |
| the page's stand-ins | the modules written in place of the server-only ones that hold a server function ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the design system's icon font | the icon font of a design system's default style, and its licence ([MATERIAL.md](MATERIAL.md)) |
| The Boot | the page's start (Overview) |
| the browser | the browser the page runs in (Overview) |
| a file server | any static host a built site is copied to |
| the worker and server functions | the functions the app awaits that run away from the UI thread, the page's side and the server's: `remote/function.py` ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| `observable/` | the `CancelToken` a server call reads: `observable/switched.py` ([OBSERVABLE.md](OBSERVABLE.md)) |

### Rules

- `web/stubs.py` names `server_only`, `server`, `worker` and the `stub` of
  `remote/function.py` in text, by the names `remote/` gives them.
- The web tools make the page's files without importing the app's modules.
- `web/server.py` and `web/calls.py` keep nothing for a page between two
  requests.
- A built site carries the licence of each file it redistributes.

## The Page's Web Workers

The page's Web Workers run the worker functions' calls in Pythons of their
own, while the page keeps answering.

### Structure

#### A worker starts

A Web Worker, from the page's request to the worker modules imported.

```mermaid
flowchart LR
    boot[The Boot]
    remote[the worker and server functions]
    workersjs["backends/web/static/<br>workers.mjs"]
    workerjs["backends/web/static/<br>worker.mjs"]
    side["backends/web/<br>worker.py"]
    pyodide[Pyodide]
    cdn[the CDN]
    code[the app's code]

    boot -- "starts the first worker while the page loads" --> workersjs
    remote -- "asks how many workers the machine runs" --> workersjs
    remote -- "takes a worker the pool needs" --> workersjs
    workersjs -- "boots a worker with the worker modules" --> workerjs
    workerjs -- "loads it with the app's packages and sources" --> pyodide
    workerjs -- "loads the runtime and the packages from it under run" --> cdn
    workerjs -- "hands over the worker modules" --> side
    side -- "imports the modules that hold a worker function" --> code
    workerjs -- "reports that it is ready, or why it failed" --> workersjs
    workersjs -- "reports a worker ready or ended" --> remote

    classDef endpoint fill:none
    class boot,remote,pyodide,cdn,code endpoint
```

#### A call runs in a worker

One call, from the page's post to the messages the worker sends back.

```mermaid
flowchart LR
    remote[the worker and server functions]
    workersjs["backends/web/static/<br>workers.mjs"]
    workerjs["backends/web/static/<br>worker.mjs"]
    side["backends/web/<br>worker.py"]

    remote -- "posts a call to a worker" --> workersjs
    workersjs -- "posts the call" --> workerjs
    workerjs -- "hands over the call" --> side
    side -- "runs the call" --> remote
    side -- "posts each write and the result" --> workersjs
    workersjs -- "hands each message on" --> remote
    remote -- "ends the worker of a cancelled call" --> workersjs
    workersjs -- "ends the worker" --> workerjs

    classDef endpoint fill:none
    class remote endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `backends/web/static/workers.mjs` | `NV_WORKERS`, the page's side of its Web Workers, which starts them on request and relays their messages |
| `backends/web/static/worker.mjs` | a Web Worker's start, which loads a Pyodide of its own with the app's sources and hands each call to `backends/web/worker.py` |
| `backends/web/worker.py` | the worker's side of a call: the page's message in, the writes and the result out |
| The Boot | the page's start (Overview) |
| the worker and server functions | the page's pool of Web Workers and the side of a call that runs the function: `remote/pool.py`, `remote/worker.py` and `remote/function.py` ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| Pyodide | Python in the browser (Overview) |
| the CDN | the hosts the downloads come from (Overview) |
| the app's code | the app's own code (Overview) |
