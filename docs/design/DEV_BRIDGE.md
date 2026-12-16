# Dev Bridge

## The Dev Bridge

The dev bridge lets a coding agent read and drive a running app, and read
what happened in it between the agent's turns. A test drives the app with the
same verbs and queries.

### Structure

#### The bridge opens

The bridge, from the dev runner that opens it to the address a client finds.

```mermaid
flowchart LR
    runner[the dev runner]
    bridge["dev/<br>bridge.py"]
    session[the dev session]
    dir[the dev directory]
    backend[the backend]

    runner -- "opens the bridge before the loop, and closes it after" --> bridge
    bridge -- "asks whether a dev session is active" --> session
    bridge -- "writes its address and its run into the discovery file, until it closes" --> dir
    bridge -- "schedules the drain of its jobs on the clock, until it closes" --> backend

    classDef endpoint fill:none
    class runner,session,dir,backend endpoint
```

#### A request reaches the app

A request, from the coding agent's tool call or subcommand to the app that
holds the window it names.

```mermaid
flowchart LR
    agent[the coding agent]
    cli[the CLI]
    sdk[the mcp SDK]
    mcp["dev/<br>mcp_server.py"]
    client["dev/<br>client.py"]
    dir[the dev directory]
    bridge["dev/<br>bridge.py"]
    backend[the backend]
    app["runtime/<br>app.py"]

    agent -- "calls a tool, over stdio" --> sdk
    sdk -- "runs the tool" --> mcp
    agent -- "runs a subcommand" --> cli
    mcp -- "forwards each call to a client discovered for it" --> client
    cli -- "forwards the subcommand to a client" --> client
    client -- "finds the discovery file of a running app, removing a stale one" --> dir
    client -- "sends the request over HTTP" --> bridge
    backend -- "runs the queued jobs on the UI thread" --> bridge
    bridge -- "finds the window a request names" --> app

    classDef endpoint fill:none
    class agent,cli,sdk,dir,backend,app endpoint
```

#### The agent asks for the status

The status, from the bridge to the signals it rolls up.

```mermaid
flowchart LR
    bridge["dev/<br>bridge.py"]
    app["runtime/<br>app.py"]
    window[the window]
    reload["dev/<br>journal.py"]
    runtime["dev/<br>runtime_journal.py"]
    comments["dev/<br>comments.py"]

    bridge -- "lists the open windows" --> app
    bridge -- "reads the main window's title, and whether its frame is blank" --> window
    bridge -- "reads the last reload" --> reload
    bridge -- "counts the errors it holds" --> runtime
    bridge -- "reads how many comments the human sent" --> comments

    classDef endpoint fill:none
    class app,window,comments endpoint
```

#### The agent reads the tree

A window's tree, from the bridge to the widgets and the `State`s it
describes.

```mermaid
flowchart LR
    bridge["dev/<br>bridge.py"]
    perception["_interaction/<br>perception.py"]
    tree[the widget tree]
    observable[observable/]
    animatable["animation/<br>animatable.py"]

    bridge -- "describes the window's tree, or the State values behind it" --> perception
    perception -- "reads what each widget publishes, and where it is laid out" --> tree
    perception -- "reads the value of each State a widget holds" --> observable
    perception -- "leaves the animated values out, unless asked for them" --> animatable

    classDef endpoint fill:none
    class tree,observable,animatable endpoint
```

#### The agent takes a screenshot

A screenshot, from the bridge to the image the window renders.

```mermaid
flowchart LR
    bridge["dev/<br>bridge.py"]
    action["_interaction/<br>action.py"]
    perception["_interaction/<br>perception.py"]
    window[the window]

    bridge -- "resolves the region a widget covers" --> action
    action -- "finds the widget on screen" --> perception
    bridge -- "renders the window, or a region of it, to an image" --> window

    classDef endpoint fill:none
    class window endpoint
```

#### A widget is found on screen

A lookup, from the code that names a widget or a point to the widget on
screen.

```mermaid
flowchart LR
    action["_interaction/<br>action.py"]
    harnesses[the harnesses]
    modes[the dev modes]
    perception["_interaction/<br>perception.py"]
    hiding[the hiding containers]
    overlay["overlay/<br>overlay.py"]
    clipping[the clipping widgets]
    tree[the widget tree]

    action -- "finds the target, and checks that its point reaches it" --> perception
    harnesses -- "find the widgets a query names on screen" --> perception
    modes -- "pick the widget under a point, and read where it is on screen" --> perception
    perception -- "asks which children are shown" --> hiding
    perception -- "asks whether the overlay draws anything" --> overlay
    perception -- "reads the displacement and the clip each gives its children" --> clipping
    perception -- "reads each widget's layout rect" --> tree
    perception -- "asks the root for the widget under a point" --> tree

    classDef endpoint fill:none
    class harnesses,modes,hiding,overlay,clipping,tree endpoint
```

#### An action reaches the tree

An action, from the code that drives the app to the input the window
dispatches.

```mermaid
flowchart LR
    bridge["dev/<br>bridge.py"]
    devaction["dev/<br>action.py"]
    harnesses[the harnesses]
    action["_interaction/<br>action.py"]
    perception["_interaction/<br>perception.py"]
    window[the window]
    input[input/]
    regions[the scroll regions]

    bridge -- "runs a verb" --> devaction
    devaction -- "runs the verb with the action overlay's observer" --> action
    harnesses -- "act through the verbs" --> action
    action -- "finds the target, and checks that its point reaches it" --> perception
    action -- "dispatches the input, unless a modal child blocks the window" --> window
    action -- "names a synthesized key's codes and its text motion" --> input
    action -- "reads where a wheel left the offset" --> regions
    action -- "scrolls each region around a target" --> regions

    classDef endpoint fill:none
    class harnesses,window,input,regions endpoint
```

#### An action is marked on screen

An action the bridge drives, from the verb that reports it to the marker
painted over the frame.

```mermaid
flowchart LR
    devaction["dev/<br>action.py"]
    action["_interaction/<br>action.py"]
    observer["dev/<br>action_observer.py"]
    overlay["dev/<br>action_overlay.py"]
    session[the dev session]
    observable[observable/]
    input[input/]
    window[the window]

    devaction -- "runs the verb with the action overlay's observer" --> action
    action -- "tells what each verb did" --> observer
    observer -- "reads where the focused widget is" --> window
    observer -- "records a marker for each action" --> overlay
    overlay -- "asks whether a dev session is active" --> session
    overlay -- "ticks on the installed clock while a marker lives" --> observable
    overlay -- "asks for a frame on each tick" --> window
    overlay -- "names the modifiers of a captioned key" --> input
    window -- "paints the markers over each frame on screen" --> overlay

    classDef endpoint fill:none
    class session,observable,input,window endpoint
```

#### The tree settles outside a frame

A settle, from the code that needs the tree up to date to the work a frame
would have run.

```mermaid
flowchart LR
    bridge["dev/<br>bridge.py"]
    harnesses[the harnesses]
    a11y[the accessibility bridge]
    action["_interaction/<br>action.py"]
    queues[the frame-start queues]
    probe["common/<br>call_probe.py"]
    pass[the layout pass]
    window[the window]

    bridge -- "settles a window before it reads it" --> action
    harnesses -- "settle the tree" --> action
    a11y -- "lays out a window never laid out" --> action
    action -- "runs the frame-start queues in each pass" --> queues
    queues -- "run each frame start through the probe" --> probe
    action -- "lays the tree out" --> pass
    action -- "scrolls the keyboard focus on screen after each layout" --> window
    action -- "asks for a frame" --> window

    classDef endpoint fill:none
    class harnesses,a11y,queues,pass,window endpoint
```

#### The agent waits for a condition

A wait, from the bridge's polls to the widgets on screen each poll matches.

```mermaid
flowchart LR
    bridge["dev/<br>bridge.py"]
    action["_interaction/<br>action.py"]
    perception["_interaction/<br>perception.py"]

    bridge -- "checks the condition once per poll, after a settle" --> action
    action -- "matches the condition against what is on screen" --> perception
```

#### A reload is recorded

A reload's outcome, from the controller that records it to the bridge that
serves it.

```mermaid
flowchart LR
    controller["dev/<br>controller.py"]
    reload["dev/<br>journal.py"]
    bridge["dev/<br>bridge.py"]

    controller -- "records each reload's outcome" --> reload
    bridge -- "serves the recent reloads" --> reload

    classDef endpoint fill:none
    class controller endpoint
```

#### The human's input is recorded

The human's input, from the backend's input handlers to the bridge that
serves the entries.

```mermaid
flowchart LR
    runner[the dev runner]
    backend[the backend]
    comment["dev/<br>comment_mode.py"]
    interaction["dev/<br>interaction.py"]
    tree[the widget tree]
    perception["_interaction/<br>perception.py"]
    regions[the scroll regions]
    input[input/]
    bridge["dev/<br>bridge.py"]

    runner -- "gives each window a recorder" --> interaction
    runner -- "records each window as it opens and closes" --> interaction
    backend -- "reports the human's input that no dev input layer took" --> interaction
    comment -- "records that the human made a comment" --> interaction
    interaction -- "asks the root for the widget under a press" --> tree
    interaction -- "reads the caption a keyless widget shows" --> perception
    interaction -- "reads where a gesture left the offset" --> regions
    interaction -- "reads the modifiers of a key press" --> input
    bridge -- "serves the recent entries" --> interaction

    classDef endpoint fill:none
    class runner,backend,comment,tree,regions,input endpoint
```

#### A dev mode names a widget

A widget a dev mode marks or edits, from the mode to the name a recorded
click gives it.

```mermaid
flowchart LR
    modes[the dev modes]
    interaction["dev/<br>interaction.py"]
    tree[the widget tree]

    modes -- "name a widget as a recorded click names it" --> interaction
    interaction -- "walks up from the widget to the one with a key" --> tree

    classDef endpoint fill:none
    class modes,tree endpoint
```

#### The runtime log is recorded

A log record or an uncaught exception, from the standard library to the
bridge that serves the entries.

```mermaid
flowchart LR
    runner[the dev runner]
    capture["dev/<br>runtime_capture.py"]
    stdlib[the standard library]
    runtime["dev/<br>runtime_journal.py"]
    once["common/<br>logging_once.py"]
    bridge["dev/<br>bridge.py"]

    runner -- "installs the taps for the run" --> capture
    capture -- "chains a tap to the log record factory and to each exception hook" --> stdlib
    stdlib -- "hands over each log record and each uncaught exception" --> capture
    capture -- "records each record at WARNING and above, and each uncaught exception" --> runtime
    bridge -- "turns the verbose runtime log on and off" --> capture
    capture -- "turns the de-duplication off for a verbose log, and on again" --> once
    bridge -- "serves the recent entries" --> runtime

    classDef endpoint fill:none
    class runner,stdlib,once endpoint
```

#### A slow call is reported

App code the framework calls on the UI thread, from its call site to the
WARNING the reporter logs.

```mermaid
flowchart LR
    runner[the dev runner]
    slow["dev/<br>slow_calls.py"]
    probe["common/<br>call_probe.py"]
    observable[observable/]
    callers[the calls of app code]
    queues[the frame-start queues]
    controller["dev/<br>controller.py"]
    frameclock["widgeting/<br>frame_clock.py"]
    threading["runtime/<br>threading.py"]
    once["common/<br>logging_once.py"]
    stdlib[the standard library]

    runner -- "installs the reporter for the run" --> slow
    slow -- "sits in the slot" --> probe
    slow -- "wraps the installed clock" --> observable
    callers -- "run the app's code through the probe" --> probe
    observable -- "runs each scheduled callback through the probe" --> probe
    queues -- "run each frame start through the probe" --> probe
    probe -- "hands each call and each frame start to the reporter" --> slow
    controller -- "holds the reporter around a reload" --> slow
    slow -- "reads a frame's length" --> frameclock
    slow -- "asks whether a call runs on the UI thread" --> threading
    slow -- "asks whether the de-duplication is on" --> once
    slow -- "logs a WARNING for a slow call or a slow frame start" --> stdlib

    classDef endpoint fill:none
    class runner,observable,callers,queues,controller,frameclock,threading,once,stdlib endpoint
```

#### A profiling session records the work of the frames

A profiling session, from the bridge that starts it to the report it
returns at its stop.

```mermaid
flowchart LR
    bridge["dev/<br>bridge.py"]
    profiling["dev/<br>profiling.py"]
    base[the widget base]
    replay["widgeting/<br>paint_replay.py"]
    window[the window]

    bridge -- "starts and stops a profiling session, on the UI thread" --> profiling
    profiling -- "installs its counters while it records" --> base
    base -- "counts each paint, rebuild and update" --> profiling
    profiling -- "keeps a wrapped paint declared safe to replay" --> replay
    window -- "records how long each painted frame took" --> profiling

    classDef endpoint fill:none
    class base,replay,window endpoint
```

#### The agent reads and answers the comments

The human's comments, from the bridge that serves them to the marks the
agent answers on.

```mermaid
flowchart LR
    bridge["dev/<br>bridge.py"]
    comments["dev/<br>comments.py"]
    window[the window]

    bridge -- "serves the human's comments, on the UI thread" --> comments
    bridge -- "writes the agent's answers on their marks, on the UI thread" --> comments
    bridge -- "waits on its HTTP thread for the human's send, or its own close" --> comments
    bridge -- "asks for a frame after an answer" --> window

    classDef endpoint fill:none
    class comments,window endpoint
```

#### The agent restarts the app

A restart, from the client that asks for it to the report of the new
process.

```mermaid
flowchart LR
    client["dev/<br>client.py"]
    bridge["dev/<br>bridge.py"]
    restart["dev/<br>restart.py"]
    app["runtime/<br>app.py"]
    dir[the dev directory]
    action["_interaction/<br>action.py"]

    client -- "asks for a snapshot or a restart" --> bridge
    bridge -- "serves the restarter's requests on the UI thread" --> restart
    bridge -- "closes the app once it answers a restart" --> app
    bridge -- "writes its address and its run into the discovery file, until it closes" --> dir
    client -- "waits for a discovery file with another run" --> dir
    client -- "reads the restore report of the new process" --> bridge
    bridge -- "settles each window before it reads the report" --> action
    restart -- "asks whether the previous runner's process is alive" --> client

    classDef endpoint fill:none
    class restart,app,dir endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `dev/bridge.py` | `DevBridge`, the localhost HTTP server of one running app, which runs the work a request does on the tree on the UI thread |
| `dev/client.py` | `BridgeClient`, the HTTP client that finds a running app through its discovery file |
| `dev/mcp_server.py` | the MCP server, whose tools each forward to a client discovered for that call |
| `_interaction/perception.py` | the queries a driver reads a mounted tree with |
| `_interaction/action.py` | the verbs a driver acts on the app with, and the settle, which brings the tree up to date outside a frame |
| `dev/action.py` | the verbs the bridge runs, each with the action overlay's observer |
| `dev/action_observer.py` | `OverlayActionObserver`, which hands each verb's action to the action overlay |
| `dev/action_overlay.py` | the action overlay, the short-lived markers of the agent's actions over a frame on screen |
| `dev/journal.py` | `ReloadJournal`, the record of each reload's outcome |
| `dev/interaction.py` | `InteractionJournal`, the record of what the human did in the app, with `InteractionRecorder`, which writes it from the backend's input handlers |
| `dev/runtime_journal.py` | `RuntimeJournal`, the record of the log records at WARNING and above and of the uncaught exceptions |
| `dev/runtime_capture.py` | `RuntimeLogCapture`, the taps that feed the runtime journal, with the verbose switch |
| `dev/slow_calls.py` | `SlowCallReporter`, which times the app code the framework calls on the UI thread and logs a WARNING for a slow call |
| `common/call_probe.py` | the slot a dev session's slow-call reporter sits in, `None` in production |
| `dev/profiling.py` | the profiling session, which counts and times the work of the frames between its start and its stop |
| the coding agent | the agent that reads and drives the app in turns |
| the dev runner | the runner of an app under hot reload, which opens the bridge and installs the taps, the reporter and the recorders around the loop: `dev/__main__.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the CLI | the one-shot subcommands of `python -m nuiitivet.dev`: `dev/__main__.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the mcp SDK | the optional `mcp` package, 1.x or 2.x, which serves the MCP server's tools over stdio |
| the dev session | the answer to whether a dev session is active: `dev/session.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the dev directory | the dev runner's directory under the discovery root, which holds the discovery file: `.nuiitivet/` |
| the backend | the loop that delivers the OS events and runs the app on the UI thread, with its clock: `backends/pyglet/runner.py` and pyglet ([APP_WINDOW.md](APP_WINDOW.md)) |
| `runtime/app.py` | the app, which holds the open windows and closes them all ([APP_WINDOW.md](APP_WINDOW.md)) |
| the window | the window, which takes every input event, paints each frame on screen and renders its tree offscreen on request: `runtime/window.py` and `backends/pyglet/gpu_frame.py` ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the widget tree | the root and the widgets below it, which name themselves, publish their state and keep their rects: `widgeting/widget_kernel.py` and `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the widget base | the base every widget class derives from, which paints, rebuilds a subtree and delivers a `State`'s update, with the slots that count them: `widgeting/widget_kernel.py`, `widgeting/widget_builder.py` and `widgeting/binding_probe.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `observable/` | the `State`s a widget holds and the installed clock: `observable/protocols.py` and `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `animation/animatable.py` | `Animatable`, a `State` whose value moves every frame ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the harnesses | what a test queries, settles and waits on, around the tree each one hosts: `testing/harness.py`, `testing/_support.py` and `testing/node.py` ([TESTING.md](TESTING.md)) |
| the dev modes | the modes the human points at a widget with and the code they share, such as `dev/comment_mode.py`, `dev/comments.py` and `dev/gesture.py` ([DEV_MODES.md](DEV_MODES.md)) |
| `dev/comment_mode.py` | comment mode, which marks widgets for the agent ([DEV_MODES.md](DEV_MODES.md)) |
| `dev/comments.py` | the comment buffer the human writes in and the agent answers on ([DEV_MODES.md](DEV_MODES.md)) |
| the hiding containers | the containers that show only some of their children and name the ones they show, such as `layout/deck.py` and `navigation/navigator.py` ([LAYOUT.md](LAYOUT.md), [NAVIGATION.md](NAVIGATION.md)) |
| `overlay/overlay.py` | the overlay of a window, which says whether it draws anything ([OVERLAY.md](OVERLAY.md)) |
| the clipping widgets | the widgets that paint their children displaced or clipped, such as `layout/scroll_viewport.py`, `widgets/box.py` and `layout/collapsible.py` ([LAYOUT.md](LAYOUT.md), [BOX.md](BOX.md)) |
| the scroll regions | the widgets a wheel scrolls, which report their offset and scroll a rect into view: `layout/scrollable.py` and `layout/scroll_viewport.py` ([LAYOUT.md](LAYOUT.md)) |
| `input/` | the codes of the modifier keys and the text motions, and the key names: `input/codes.py` and `input/shortcut.py` ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| the accessibility bridge | the bridge of an OS window to assistive technology: `backends/pyglet/accessibility.py` ([ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the frame-start queues | the size callbacks, the rebuilds and the ViewModel stops a frame runs first, and the function that runs them: `widgeting/frame_start.py`, `widgeting/widget_size_change.py`, `widgeting/widget_binding.py`, `widgeting/widget_builder.py` and `widgeting/view_model.py` ([GEOMETRY.md](GEOMETRY.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [VIEW_MODEL.md](VIEW_MODEL.md)) |
| the layout pass | the frame's layout: `layout/layout_utils.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `dev/controller.py` | the hot reload controller, which runs each reload ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the standard library | Python's `logging` with its log record factory, and the exception hooks of `threading` and `sys` |
| `common/logging_once.py` | the de-duplication at the emit sites, with its global switch ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the calls of app code | the code that calls an app's event handler, size-change callback, build, ViewModel start function or draw function: `widgeting/callbacks.py`, `widgeting/widget_builder.py`, `widgeting/view_model.py` and `widgets/raster_surface.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [VIEW_MODEL.md](VIEW_MODEL.md)) |
| `widgeting/frame_clock.py` | the length of a frame ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `runtime/threading.py` | the one answer to whether code runs on the UI thread ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| `widgeting/paint_replay.py` | the declaration that a draw is safe to replay ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `dev/restart.py` | the restarter, which writes the snapshot, keeps a restart request and reports the restore in the new process ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Sequence

#### A request waits for the UI thread

One request, from the client that sends it to the job the UI thread runs for
it.

```mermaid
sequenceDiagram
    participant C as dev/<br>client.py
    participant B as dev/<br>bridge.py
    participant L as the backend
    participant A as dev/<br>action.py

    C->>B: sends a click over HTTP
    alt the backend drains the queue within the timeout
        L->>B: runs the queued jobs on the UI thread
        B->>A: runs the click
        A->>B: returns the result, or raises
        B->>C: answers with the result, or an error status
    else the timeout passes first
        B->>C: answers that the UI thread did not run the job
    end
```

#### A restart is answered before the app closes

One restart, from the request to the report of the new process.

```mermaid
sequenceDiagram
    participant C as dev/<br>client.py
    participant B as dev/<br>bridge.py
    participant R as dev/<br>restart.py
    participant P as runtime/<br>app.py
    participant D as the dev directory
    participant N as dev/<br>bridge.py (new process)

    C->>B: asks for a restart
    B->>R: hands over the restart request, on the UI thread
    B->>C: answers the request
    B->>P: closes the app, on the UI thread
    N->>D: writes its address and another run into the discovery file
    C->>D: finds the discovery file with another run
    C->>N: asks for the restore report
    N->>C: answers with the report, after a settle
```

### Rules

- `_interaction/` and `common/call_probe.py` import nothing from `dev/`.
- `_interaction/` calls a widget's hooks by name, never through its class:
  which children it shows, where it moves and clips them, where it is
  scrolled, whether it draws anything, and `scroll_rect_into_view()`.
- A verb dispatches its input through the window's `_dispatch_*` methods,
  below the backend's input handlers.
- No synthesized input reaches the interaction recorder.
- A verb that dispatches input refuses a window a modal child blocks.
- A verb aimed at a widget checks that its point reaches the widget before it
  dispatches.
- Every verb settles the tree before it returns.
- A frame, a one-shot render and each pass of the settle run the frame-start
  queues through `run_frame_queues()`.
- Each pass of the settle runs the window's focus upkeep, `_finish_layout()`,
  after its layout, where a frame runs it.
- Perception and the verbs read a widget's rect from its layout, never from
  `last_rect`.
- The bridge listens on the loopback address only.
- The screenshot the bridge serves is rendered from the tree alone, with no
  dev overlay.
- The action overlay keeps its markers outside the widget tree.
- The bridge answers a restart before it closes the app.
- A journal the bridge serves takes its lock on each write and each read.
- Every journal entry carries a `seq` that grows over the app's run.
- The interaction journal holds nothing the human typed.
- An interaction entry never names its target by a point.
- `dev/client.py`, with all it imports, loads no third-party package.
