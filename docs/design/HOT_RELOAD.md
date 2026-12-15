# Hot Reload

## The Hot Reload

A save brings the edit into the running app without closing its windows.
The screen keeps what it held. A restart carries the screen into a new
process.

### Structure

#### The app starts under the dev runner

The app, from the dev runner's command to the loop it runs.

```mermaid
flowchart LR
    main["dev/<br>__main__.py"]
    session["dev/<br>session.py"]
    loader["dev/<br>loader.py"]
    code[the app's code]
    app[the app]
    controller["dev/<br>controller.py"]
    backend[the backend]

    main -- "installs the session and takes the app the entry function built" --> session
    main -- "imports the app's module and finds its entry function" --> loader
    loader -- "imports the app's module under its real name" --> code
    main -- "calls the entry function once" --> code
    code -- "builds the app and runs it" --> app
    app -- "hands itself and its root factory over" --> session
    main -- "starts the reloads of the app's windows" --> controller
    main -- "runs the desktop loop" --> backend

    classDef endpoint fill:none
    class code,app,backend endpoint
```

#### Code outside the dev runner reaches the session

The session, from the code that reads it or puts it back to the session
the dev runner installed.

```mermaid
flowchart LR
    window[the window]
    bridge[the dev bridge]
    plugin["testing/<br>plugin.py"]
    session["dev/<br>session.py"]

    window -- "asks whether one runs, to warn of a content no reload changes" --> session
    bridge -- "asks whether one runs" --> session
    plugin -- "puts back the session a test changed" --> session

    classDef endpoint fill:none
    class window,bridge,plugin endpoint
```

#### A save asks for a reload

A save, from the app's files to the reload the UI thread runs.

```mermaid
flowchart LR
    code[the app's code]
    watcher["dev/<br>watcher.py"]
    controller["dev/<br>controller.py"]
    reloader["dev/<br>reloader.py"]
    devmodes[the dev modes]
    backend[the backend]

    controller -- "runs the polling thread" --> watcher
    watcher -- "asks for the files to watch, each poll" --> controller
    controller -- "puts each module imported since on record" --> reloader
    watcher -- "polls the modification time of each file" --> code
    watcher -- "signals a change, on its thread" --> controller
    devmodes -- "asks for a reload of a file the layout edit wrote" --> controller
    controller -- "takes a file the dev runner wrote as already seen" --> watcher
    backend -- "drains the pending reload on each tick of the UI thread" --> controller

    classDef endpoint fill:none
    class code,devmodes,backend endpoint
```

#### A reload rebuilds the windows and retires the workers

A reload, from the save to the rebuilt windows and the workers that run
the new code.

```mermaid
flowchart LR
    controller["dev/<br>controller.py"]
    reloader["dev/<br>reloader.py"]
    window[the window]
    code[the app's code]
    pools[the worker pools]

    controller -- "applies the save and re-fetches the root factory" --> reloader
    controller -- "rebuilds each window's content and commits it in place" --> window
    window -- "builds the content and the overlay from their factories" --> code
    controller -- "retires the desktop's pools" --> pools

    classDef endpoint fill:none
    class window,code,pools endpoint
```

#### A save is applied to the app's modules

A save, from the reloader to the living functions and classes of the app.

```mermaid
flowchart LR
    reloader["dev/<br>reloader.py"]
    patcher["dev/<br>patcher.py"]
    fold["dev/<br>fold.py"]
    code[the app's code]
    viewmodel["widgeting/<br>view_model.py"]
    collector[the collector]
    pacer["runtime/<br>gc_pacing.py"]

    reloader -- "compares each module's file with the source it ran" --> code
    reloader -- "patches a module whose def bodies alone changed" --> patcher
    reloader -- "re-executes any other changed module, then its importers" --> fold
    patcher -- "gives each living function its new code" --> code
    fold -- "executes the saved source in the module's namespace" --> code
    code -- "hands each new class and function to the fold" --> fold
    fold -- "takes the ViewModel's metaclass as one it folds" --> viewmodel
    patcher -- "thaws the heap to list the living functions" --> collector
    patcher -- "reads whether the pacer froze the heap" --> pacer

    classDef endpoint fill:none
    class code,viewmodel,collector,pacer endpoint
```

#### A reload finds what still runs the old code

An edit the save left on the old code, from the app's start to the
reload's count.

```mermaid
flowchart LR
    main["dev/<br>__main__.py"]
    startup["dev/<br>startup_calls.py"]
    monitoring[the interpreter's monitoring]
    reloader["dev/<br>reloader.py"]
    controller["dev/<br>controller.py"]
    patcher["dev/<br>patcher.py"]
    collector[the collector]
    pacer["runtime/<br>gc_pacing.py"]

    main -- "records the app's functions the entry function runs" --> startup
    startup -- "listens for each start of an app function" --> monitoring
    reloader -- "finds the classes whose constructor the save changes" --> patcher
    reloader -- "names those classes before it applies the save" --> controller
    controller -- "finds the objects and the functions left on the old code" --> patcher
    controller -- "watches the rewritten functions that ran only at the start" --> startup
    startup -- "asks which class a method belongs to" --> patcher
    patcher -- "thaws the heap and collects before it counts" --> collector
    patcher -- "reads whether the pacer froze the heap" --> pacer

    classDef endpoint fill:none
    class monitoring,collector,pacer endpoint
```

#### A reload is reported

A reload's outcome, from the controller to the reports the agent and the
developer read.

```mermaid
flowchart LR
    controller["dev/<br>controller.py"]
    journal["dev/<br>journal.py"]
    window[the window]
    errorov["dev/<br>error_overlay.py"]
    overlay[the overlay]
    dswidgets[the design system's widgets]
    console[the console]
    slowcalls["dev/<br>slow_calls.py"]

    controller -- "records each reload, success or failure" --> journal
    controller -- "asks which windows no reload changes" --> window
    controller -- "shows a failed reload over the UI until one succeeds" --> errorov
    errorov -- "shows the banner on the window's overlay, and closes it" --> overlay
    errorov -- "builds the banner" --> dswidgets
    controller -- "prints the counts and the edits that do not run yet" --> console
    errorov -- "prints the traceback" --> console
    controller -- "keeps the reload out of the slow-call report" --> slowcalls

    classDef endpoint fill:none
    class journal,window,overlay,dswidgets,console,slowcalls endpoint
```

#### A reload carries the State values

A `State`'s value, from the old tree to the `State` at the same path in the
new one.

```mermaid
flowchart LR
    controller["dev/<br>controller.py"]
    snapshot["dev/<br>snapshot.py"]
    tree[the widget tree]
    viewmodel["widgeting/<br>view_model.py"]
    observable[observable/]

    controller -- "carries each window's values across the commit" --> snapshot
    snapshot -- "walks the tree by structural path" --> tree
    snapshot -- "listens for each mount as it begins" --> tree
    snapshot -- "lists the ViewModels a widget owns" --> viewmodel
    snapshot -- "reads and writes the values of the States" --> observable

    classDef endpoint fill:none
    class tree,viewmodel,observable endpoint
```

#### Work the old tree started reaches the new tree

An old tree's `State`, from the work that still holds it to the `State` at
its path in the new tree.

```mermaid
flowchart LR
    code[the app's code]
    observable[observable/]
    controller["dev/<br>controller.py"]
    snapshot["dev/<br>snapshot.py"]

    code -- "reads, writes and follows an old State from work the old tree started" --> observable
    controller -- "has the old States forward once the new tree is restored" --> snapshot
    snapshot -- "turns each old State into one that forwards to the new tree's" --> observable

    classDef endpoint fill:none
    class code,observable endpoint
```

#### A reload carries the screens

The screens pushed as intents, from the old navigator to the rebuilt one.

```mermaid
flowchart LR
    controller["dev/<br>controller.py"]
    navsnap["dev/<br>navigation_snapshot.py"]
    window[the window]
    navigator[the navigator]

    controller -- "carries the main window's screens across the commit" --> navsnap
    navsnap -- "finds the main window's navigator" --> window
    navsnap -- "reads the screens pushed as intents and replays them" --> navigator

    classDef endpoint fill:none
    class window,navigator endpoint
```

#### A reload carries the entries

The entries shown from an intent, from the old overlay to the rebuilt one.

```mermaid
flowchart LR
    controller["dev/<br>controller.py"]
    ovsnap["dev/<br>overlay_snapshot.py"]
    window[the window]
    overlay[the overlay]

    controller -- "carries the main window's entries across the commit" --> ovsnap
    ovsnap -- "finds the main window's overlay" --> window
    ovsnap -- "carries the recorded entries to the rebuilt overlay" --> overlay

    classDef endpoint fill:none
    class window,overlay endpoint
```

#### The dev modes follow a reload

A dev mode's state, from the old tree to the rebuilt one.

```mermaid
flowchart LR
    controller["dev/<br>controller.py"]
    devmodes[the dev modes]
    snapshot["dev/<br>snapshot.py"]

    controller -- "tells them of each reload, and whether it landed" --> devmodes
    devmodes -- "find a widget again by its structural path" --> snapshot

    classDef endpoint fill:none
    class devmodes endpoint
```

#### A running handler's writes are recorded

A `State` write, from a running event handler to the record a snapshot
rolls it back with.

```mermaid
flowchart LR
    main["dev/<br>__main__.py"]
    tasks[the framework's tasks]
    observable[observable/]
    restart["dev/<br>restart.py"]

    main -- "installs the record for the run" --> restart
    tasks -- "tells it of each task an event handler runs in" --> restart
    observable -- "reports each write before it lands" --> restart

    classDef endpoint fill:none
    class tasks,observable endpoint
```

#### An agent writes a snapshot

The screen, from the agent's request to the snapshot file.

```mermaid
flowchart LR
    agent[the agent]
    bridge[the dev bridge]
    main["dev/<br>__main__.py"]
    restart["dev/<br>restart.py"]
    snapshot["dev/<br>snapshot.py"]
    window[the window]
    navigator[the navigator]
    overlay[the overlay]
    patcher["dev/<br>patcher.py"]
    collector[the collector]
    devdir[the dev runner's directory]

    agent -- "asks for a snapshot" --> bridge
    main -- "names the windows open when the entry function returned" --> restart
    bridge -- "writes the snapshot, on the UI thread" --> restart
    restart -- "takes the values of each window open at the start" --> snapshot
    restart -- "reads each window's size" --> window
    restart -- "reads the main window's screens pushed as intents" --> navigator
    restart -- "reads the main window's entries shown from an intent" --> overlay
    restart -- "lists who holds a handle" --> collector
    restart -- "thaws the heap to find who holds a handle" --> patcher
    restart -- "replaces the app's snapshot file" --> devdir

    classDef endpoint fill:none
    class agent,bridge,window,navigator,overlay,collector,devdir endpoint
```

#### A restart starts a new process

A restart, from the agent's request to the dev runner in a new process.

```mermaid
flowchart LR
    agent[the agent]
    bridge[the dev bridge]
    restart["dev/<br>restart.py"]
    app[the app]
    main["dev/<br>__main__.py"]
    devdir[the dev runner's directory]

    agent -- "asks for a restart" --> bridge
    bridge -- "asks for a restart, fresh or restoring" --> restart
    bridge -- "closes the app" --> app
    main -- "ends the run" --> restart
    restart -- "settles the snapshot file as the loop ends" --> devdir
    restart -- "runs the dev runner again in a new process" --> main
    restart -- "asks whether the process it replaces still runs, on Windows" --> bridge

    classDef endpoint fill:none
    class agent,bridge,app,devdir endpoint
```

#### A new process restores the snapshot

The snapshot, from its file to the windows the entry function builds.

```mermaid
flowchart LR
    main["dev/<br>__main__.py"]
    restart["dev/<br>restart.py"]
    devdir[the dev runner's directory]
    snapshot["dev/<br>snapshot.py"]
    navigator[the navigator]
    dsoverlay[the design system's overlay]
    window[the window]
    bridge[the dev bridge]

    main -- "restores the snapshot around the entry function" --> restart
    restart -- "reads the app's snapshot file" --> devdir
    restart -- "writes each root's values as its widgets mount" --> snapshot
    restart -- "pushes the screens again" --> navigator
    restart -- "replays each entry shown from an intent" --> dsoverlay
    restart -- "gives each window its size" --> window
    bridge -- "reads the restore report" --> restart
    main -- "starts the dev bridge once the restore has finished" --> bridge

    classDef endpoint fill:none
    class devdir,navigator,dsoverlay,window,bridge endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `dev/session.py` | `DevSession`, the handoff of the app from `App.run()` to the dev runner, installed for the process |
| `dev/loader.py` | the import of the app's module, with its entry function, its project root and its discovery root |
| `dev/watcher.py` | `FileWatcher`, which polls the app's files on a thread of its own and signals a change |
| `dev/controller.py` | `HotReloadController`, which turns the saves since the last tick into one reload on the UI thread |
| `dev/reloader.py` | `Reloader`, which keeps the source each of the app's modules ran and applies a save to them |
| `dev/patcher.py` | the new code of an edited def body for each living function, and the search for what still runs the old code |
| `dev/fold.py` | the re-execution of a module, which folds each new class and function into the living one |
| `dev/startup_calls.py` | `StartupCalls`, the app's functions that ran at the start and in no rebuild since |
| `dev/snapshot.py` | the `State` values of a tree by structural path, written into another tree as it mounts, and the forward of an old `State` to the new one |
| `dev/navigation_snapshot.py` | the carry of the main window's screens pushed as intents across a reload |
| `dev/overlay_snapshot.py` | the carry of the main window's entries shown from an intent across a reload |
| `dev/error_overlay.py` | the banner a failed reload shows over the UI still running |
| `dev/restart.py` | `Restarter`, the agent's snapshot and its restore in a new process; `HandlerWrites`, the value each `State` held before a running event handler wrote it |
| `dev/__main__.py` | the command `python -m nuiitivet.dev`, whose `run` starts the app under the dev runner and drives its loop |
| the app's code | the app's own code: its modules, its entry function, its root factory, its widgets and its handlers |
| the app | `App`, which hands itself to an installed session instead of running the loop: `runtime/app.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the window | the holder of a window's tree, which rebuilds its content from its factories and commits it in place: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the backend | the desktop loop and the clock it ticks on the UI thread: `backends/pyglet/runner.py` and pyglet ([APP_WINDOW.md](APP_WINDOW.md)) |
| the dev bridge | the agent's requests to the running app: `dev/bridge.py`, `dev/client.py` and `dev/action_overlay.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `testing/plugin.py` | the pytest plugin, which isolates each test ([TESTING.md](TESTING.md)) |
| the dev modes | the human's gestures in the running app that follow a rebuild: `dev/comments.py`, `dev/layout_edit_mode.py`, `dev/source_edit.py` and `dev/source_jump.py` ([DEV_MODES.md](DEV_MODES.md)) |
| the worker pools | the workers that run the functions marked to run off the UI thread: `remote/worker.py` ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| `dev/slow_calls.py` | the dev bridge's report of a slow call ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `widgeting/view_model.py` | the ViewModel base and its metaclass, with the list of the ViewModels a widget owns ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| the collector | CPython's cyclic garbage collector, with its view of the heap |
| `runtime/gc_pacing.py` | `GcPacer`, which freezes the heap after the first frame; `heap_frozen()` says whether it has ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the interpreter's monitoring | `sys.monitoring`, or `sys.setprofile` where it is missing, which tells of each function that starts |
| `dev/journal.py` | the dev bridge's record of each reload ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the overlay | a window's overlay, its entries and their handles: `overlay/overlay.py`, `overlay/overlay_handle.py` and `overlay/overlay_aware.py` ([OVERLAY.md](OVERLAY.md)) |
| the design system's widgets | the widgets a design system gives, which the banner is built from ([MATERIAL.md](MATERIAL.md)) |
| the console | the dev runner's standard error: the terminal or the debugger's console |
| the widget tree | the root and the widgets below it, mounted, measured and painted through `widgeting/widget.py` and `widgeting/widget_lifecycle.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `observable/` | the `State` a widget or a ViewModel holds, which reports each write before it lands: `observable/value.py` and `observable/protocols.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the navigator | the root navigator of a window, which keeps the screens pushed as intents and replays them: `navigation/navigator.py` ([NAVIGATION.md](NAVIGATION.md)) |
| the framework's tasks | where the framework's tasks are born: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the agent | the coding agent that drives the running app |
| the dev runner's directory | `.nuiitivet/` under the discovery root, with a snapshot file per app |
| the design system's overlay | the `Overlay` subclass a design system adds, whose shortcuts record a modal entry shown from an intent, with its replay ([MATERIAL.md](MATERIAL.md)) |

### Sequence

#### A save reaches the UI thread

A save, from the poll that sees it to the reload on the UI thread.

```mermaid
sequenceDiagram
    participant F as dev/<br>watcher.py
    participant C as dev/<br>controller.py
    participant R as dev/<br>reloader.py
    participant B as the backend

    par on the watcher's thread
        loop each poll
            F->>C: asks for the files to watch
            C->>R: puts each module imported since on record
            opt a file's modification time changed
                F->>C: signals a change
            end
        end
    and on the UI thread
        loop each tick
            B->>C: drains the pending reload
            opt a change was signalled since the last tick
                C->>R: applies every save since
            end
        end
    end
```

#### A restart carries the screen into a new process

A restart, from the agent's request to the restore report of the new
process.

```mermaid
sequenceDiagram
    participant G as the agent
    participant B as the dev bridge
    participant R as dev/<br>restart.py
    participant A as the app
    participant M as dev/<br>__main__.py
    participant S as dev/<br>snapshot.py
    participant N as the navigator
    participant O as the design system's overlay
    participant W as the window

    G->>B: asks for a restart
    B->>R: asks for a restart, fresh or restoring, on the UI thread
    B-->>G: answers whether the new process restores
    B->>A: closes the app, on the UI thread
    A-->>M: the loop ends
    M->>R: ends the run, the snapshot file kept
    alt macOS or Linux
        R->>M: replaces the process with a new dev runner, under the same pid
    else Windows
        R->>M: starts a new dev runner, which waits for the old process to end
    end
    M->>R: takes the restore request from the environment
    opt the restart restores
        M->>R: reads and checks the snapshot file
        M->>R: runs the entry function inside the restore
        R->>S: writes each root's values as its widgets mount
        M->>R: pushes the screens and shows the entries again, still inside the restore
        R->>N: pushes the screens again
        R->>O: replays each entry shown from an intent
        M->>R: finishes the restore
        R->>S: writes the values the mount missed
        R->>W: gives each window its size
    end
    M->>B: starts the bridge of the new process
    G->>B: reads the restore report, once a bridge of a new process answers
```

### Rules

- The entry function runs once per process.
- The app's module is imported under its real name, never as `__main__`.
- `_StateValue` reads and writes its value, and takes a subscriber, only
  through `value`, `_apply`, `_latest_value` and `_attach`.
- Each scan of the heap through `gc` in `dev/` runs inside `_thawed()`.
- When a reload counts the old classes' objects, no module of `dev/` holds
  an object of the old tree.
- A framework class the app subclasses has a metaclass in
  `_FOLDABLE_METACLASSES`.
- A framework class the app subclasses defines no `__init_subclass__`.
- In a restored start, `dev/__main__.py` starts the dev bridge only after
  the restore has finished.
