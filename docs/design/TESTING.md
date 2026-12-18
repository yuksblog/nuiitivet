# Testing

## The Test Support

The test support lets an app's tests mount a widget or run a screen with no
window on screen, on the test's own thread. It reports what a test would
otherwise pass over: a callback that raised, a subscription left open, work
the test never waited for.

### Structure

#### A test is isolated

One test, from pytest to what the plugin resets and closes around it.

```mermaid
flowchart LR
    pytest[pytest]
    tests[the app's tests]
    plugin["testing/<br>plugin.py"]
    globals[the process-global state]
    callbacks["widgeting/<br>callbacks.py"]
    report["common/<br>contained.py"]
    aio[the asyncio loop]
    harnesses[the harnesses]

    pytest -- "runs each test" --> plugin
    tests -- "ask for a harness or the clock through a fixture" --> plugin
    plugin -- "marks each test's start" --> report
    plugin -- "resets at both ends of a test" --> globals
    plugin -- "drops the observers and the waiting work a test left, at both ends of a test" --> callbacks
    plugin -- "gives the handler task listener back after a test" --> callbacks
    plugin -- "drops the sinks a test left, at both ends of a test" --> report
    plugin -- "runs an async test on a fresh loop" --> aio
    plugin -- "hands the harnesses the test's configuration" --> harnesses
    plugin -- "scopes each harness to the test" --> harnesses

    classDef endpoint fill:none
    class pytest,tests,globals,callbacks,report,aio endpoint
```

#### A test runs on a clock it pumps

The clock of one test, from the code that installs it to the callbacks it
fires on the test's thread.

```mermaid
flowchart LR
    tests[the app's tests]
    plugin["testing/<br>plugin.py"]
    harnesses[the harnesses]
    observable[observable/]
    clock["testing/<br>clock.py"]
    callers[the clock's callers]

    plugin -- "swaps in an empty clock for each test, and gives the previous one back" --> observable
    harnesses -- "install a clock where no plugin did" --> observable
    observable -- "hands over what the fallback clock armed" --> clock
    observable -- "defers each timer and each cross-thread write" --> clock
    callers -- "schedule a callback, from any thread" --> clock
    tests -- "pump the clock on the test's thread" --> clock
    harnesses -- "pump the callbacks that are due" --> clock
    plugin -- "drops what the test left armed, and reports it" --> clock
    clock -- "runs each callback on the thread that pumps" --> observable & callers

    classDef endpoint fill:none
    class tests,observable,callers endpoint
```

#### A widget is mounted alone

One widget under test, from the test that mounts it to the host that stands
in for its app.

```mermaid
flowchart LR
    tests[the app's tests]
    mount["testing/<br>mount.py"]
    tree[the widget tree]
    app[the app]
    theme[the theme]

    tests -- "mount one widget" --> mount
    mount -- "wraps the widget in the app's scope" --> app
    mount -- "mounts and unmounts the widget" --> tree
    tree -- "asks its app for a frame or an app service" --> mount
    mount -- "serves the test's theme, and pushes its changes" --> theme

    classDef endpoint fill:none
    class tests,tree,app,theme endpoint
```

#### A screen runs in the app

A screen under test, from the test that hands it over to the app built
around it.

```mermaid
flowchart LR
    tests[the app's tests]
    harness["testing/<br>harness.py"]
    app[the app]

    tests -- "hand over a screen at a size" --> harness
    harness -- "hosts the screen in an app it builds, until the harness closes" --> app
    harness -- "reads the screens on the stack and the open overlays" --> app

    classDef endpoint fill:none
    class tests,app endpoint
```

#### A screen is driven

An action of a test, from the verb it calls to the window it acts on.

```mermaid
flowchart LR
    tests[the app's tests]
    harness["testing/<br>harness.py"]
    core[the interaction core]
    app[the app]

    tests -- "act on a target" --> harness
    harness -- "acts through the dev bridge's verbs" --> core
    core -- "dispatches the input to the window" --> app
    harness -- "resizes the window" --> app

    classDef endpoint fill:none
    class tests,core,app endpoint
```

#### A query finds the widgets

A query of a test, from the key or the label it names to the node it reads.

```mermaid
flowchart LR
    tests[the app's tests]
    harnesses[the harnesses]
    node["testing/<br>node.py"]
    core[the interaction core]
    tree[the widget tree]

    tests -- "query the tree" --> harnesses
    harnesses -- "find the targets a query names" --> core
    harnesses -- "hand each match as a node" --> node
    harnesses -- "name the last action, for a stale node" --> node
    tests -- "read a match" --> node
    node -- "asks whether its widget is reachable" --> core
    node -- "asks whether its widget is still mounted" --> tree

    classDef endpoint fill:none
    class tests,core,tree endpoint
```

#### A harness waits for the work

The work a test started, from the wait of the test to the clock it pumps and
the tasks it lets run.

```mermaid
flowchart LR
    tests[the app's tests]
    plugin["testing/<br>plugin.py"]
    harnesses[the harnesses]
    clock["testing/<br>clock.py"]
    core[the interaction core]
    callbacks["widgeting/<br>callbacks.py"]
    aio[the asyncio loop]
    tasks["testing/<br>_tasks.py"]

    tests -- "settle, idle or wait for a condition" --> harnesses
    harnesses -- "settle the tree" --> core
    harnesses -- "pump the callbacks that are due" --> clock
    harnesses -- "register a task observer" --> callbacks
    callbacks -- "refuses async work while a harness observes and no loop runs" --> tests
    callbacks -- "reports each task it creates" --> tasks
    aio -- "reports each task's end" --> tasks
    harnesses -- "let the loop run the tasks in flight" --> aio
    harnesses -- "ask which tasks are still in flight" --> tasks
    plugin -- "asks for the work no wait saw, as an async test ends" --> harnesses

    classDef endpoint fill:none
    class tests,core,callbacks,aio endpoint
```

#### A contained failure reaches the harness

A contained failure, from its report to the failure a harness raises.

```mermaid
flowchart LR
    tests[the app's tests]
    plugin["testing/<br>plugin.py"]
    harnesses[the harnesses]
    contained["testing/<br>_contained.py"]
    report["common/<br>contained.py"]
    callbacks["widgeting/<br>callbacks.py"]
    aio[the asyncio loop]
    tasks["testing/<br>_tasks.py"]

    harnesses -- "install their error sink" --> contained
    contained -- "adds and removes the sink" --> report
    report -- "hands each contained failure to the sinks" --> harnesses
    harnesses -- "claim each failure" --> contained
    harnesses -- "note the owner and the site on the failure they raise" --> contained
    callbacks -- "lets a handler's failure end its task" --> aio
    aio -- "reports each task's end" --> tasks
    tasks -- "claims each failed task" --> contained
    harnesses -- "hold each failure until the test settles, waits or closes" --> tasks
    plugin -- "tells whether the test already failed" --> harnesses
    harnesses -- "raise the first failure at a settle, a wait or the close" --> tests

    classDef endpoint fill:none
    class tests,report,callbacks,aio endpoint
```

#### A subscription left open is reported

The subscriptions of one test, from the tracking the plugin arms to the
report at a harness's close.

```mermaid
flowchart LR
    plugin["testing/<br>plugin.py"]
    harnesses[the harnesses]
    leaks["testing/<br>_leaks.py"]
    observable[observable/]
    viewmodel["widgeting/<br>view_model.py"]
    tree[the widget tree]

    plugin -- "tracks the subscriptions made during the test" --> leaks
    leaks -- "installs the subscription tracker" --> observable
    observable -- "reports each handle it makes" --> leaks
    harnesses -- "unmount the tree they host" --> tree
    harnesses -- "flush the pending ViewModel stops" --> viewmodel
    harnesses -- "run the leak check after the unmount" --> leaks
    plugin -- "tells whether the test already failed" --> harnesses
    leaks -- "reads the State and the callback behind each open handle" --> observable
    leaks -- "asks whether the owner widget is unmounted" --> tree
    leaks -- "reports the leaks it finds to the harness's close" --> harnesses

    classDef endpoint fill:none
    class observable,viewmodel,tree endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `testing/plugin.py` | the pytest plugin, which isolates each test and scopes its harnesses to it |
| the harnesses | what a test queries, settles and waits on, around the tree each one hosts: `testing/mount.py`, `testing/harness.py` and `testing/_support.py` |
| `testing/mount.py` | `mount()` and its `WidgetHost`, the harness that stands in for the app of one widget |
| `testing/harness.py` | `AppHarness`, the harness that runs a screen in the app and drives it with the dev bridge's verbs |
| `testing/node.py` | `Node`, a match of a query as it was when the query ran |
| `testing/clock.py` | `HarnessClock`, the clock that runs its callbacks only when the test pumps it |
| `testing/_tasks.py` | `TaskRegistry`, the tasks a harness saw created and the failures it holds for the test |
| `testing/_contained.py` | the path from a failure the framework contains to the harness that reports it |
| `testing/_leaks.py` | the leak check, which reports a subscription left open after its widget unmounted |
| pytest | the test runner |
| the app's tests | the app's own tests: the test functions and their fixtures |
| the process-global state | the module-level state a test can leave behind, which the plugin resets: such as `widgeting/widget_binding.py`, `theme/dependency.py` and `common/logging_once.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [THEME.md](THEME.md), [ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the asyncio loop | asyncio's event loop, a fresh one for each async test ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| `observable/` | the whole package, whose States defer their work on the installed clock of `observable/runtime.py`, and whose `observable/protocols.py` and `observable/topic.py` make the subscription handles ([OBSERVABLE.md](OBSERVABLE.md)) |
| the clock's callers | the code outside `observable/` that schedules a callback on the installed clock, such as `animation/animatable.py`, `modifiers/tooltip.py` and `remote/writer.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md), [MODIFIER.md](MODIFIER.md), [WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the app | the app a harness builds, with its window, its navigator and its overlay, and the scope a host wraps one widget in: `runtime/app.py`, `runtime/window.py`, `navigation/navigator.py`, `overlay/overlay.py` and a design system's app ([APP_WINDOW.md](APP_WINDOW.md), [NAVIGATION.md](NAVIGATION.md), [OVERLAY.md](OVERLAY.md), [MATERIAL.md](MATERIAL.md)) |
| the interaction core | the verbs, the settle and the queries a harness shares with the dev bridge: `_interaction/action.py` and `_interaction/perception.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the widget tree | the widget under test and the tree it is mounted in: `widgeting/widget.py`, `widgeting/widget_lifecycle.py`, `widgeting/widget_binding.py` and `layout/geometry.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [GEOMETRY.md](GEOMETRY.md)) |
| the theme | the theme a host serves: `theme/manager.py`, `theme/plain_theme.py` and `theme/dependency.py` ([THEME.md](THEME.md)) |
| `widgeting/callbacks.py` | where the framework's tasks are born, with the observers a harness registers ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `common/contained.py` | where the framework's contained failures are reported, with the sinks a harness registers ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `widgeting/view_model.py` | the ViewModel stops a harness flushes before the leak check ([VIEW_MODEL.md](VIEW_MODEL.md)) |

### Sequence

#### A test runs

One test, from the plugin's setup to the checks after the test.

```mermaid
sequenceDiagram
    participant P as pytest
    participant Pl as testing/<br>plugin.py
    participant R as common/<br>contained.py
    participant O as observable/
    participant G as the process-global state
    participant L as testing/<br>_leaks.py
    participant T as the app's tests
    participant A as the asyncio loop
    participant H as the harnesses
    participant C as testing/<br>clock.py

    P->>Pl: sets up the test
    Pl->>R: marks the test's start
    Pl->>O: drops what the previous clock armed
    Pl->>O: installs an empty clock
    Pl->>G: resets the state
    Pl->>L: starts tracking the subscriptions
    alt a sync test
        P->>T: runs the test
    else an async test
        P->>Pl: calls the async test
        Pl->>A: runs the test on a fresh loop
        A->>T: runs the test
        Pl->>H: asks for the work no wait saw
        Pl->>A: cancels the tasks left, and closes the loop
    end
    opt the test failed
        P->>Pl: reports the failure
        Pl->>H: notes that the test failed
    end
    P->>Pl: tears down the harness fixtures
    Pl->>H: closes each harness a fixture built
    H->>L: runs the leak check
    P->>Pl: tears down the test
    Pl->>H: closes each harness the test left open
    H->>L: runs the leak check
    Pl->>L: stops tracking the subscriptions
    Pl->>G: resets the state
    Pl->>O: gives the previous clock back
    Pl->>C: drops what the test left armed, and reports it
```

#### A contained failure raises

One contained failure, from its report to the test's failure.

```mermaid
sequenceDiagram
    participant T as the app's tests
    participant H as the harnesses
    participant R as common/<br>contained.py
    participant Cb as widgeting/<br>callbacks.py
    participant A as the asyncio loop
    participant Tk as testing/<br>_tasks.py
    participant Ct as testing/<br>_contained.py

    T->>H: acts, settles or waits
    alt a sync callback's failure, contained by the framework
        R->>H: hands the failure to the sink
        H->>Ct: claims the failure
        H->>Tk: queues the failure
    else an async handler's failure, in its task
        Cb->>A: lets the failure end the task
        A->>Tk: reports the task's end, with its failure
        Tk->>Ct: claims the task
    end
    H->>Tk: takes the first failure
    H->>Ct: notes the owner and the site on it
    H-->>T: raises it
```

### Rules

- Only `testing/` adds to `_task_observers` in `widgeting/callbacks.py`.
- Only `testing/` adds to `_error_sinks` in `common/contained.py`.
- Each container a framework module keeps at module level, where a test can
  leave a widget, a window or a callback that a later test would reach, is
  cleared by `testing/plugin.py` at both ends of a test without
  `isolate=False`.
- Each hook or switch a framework module keeps at module level, the clock
  aside, and a test can set, is saved by `testing/plugin.py` before a test
  without `isolate=False`, and restored after it.
- No module of `nuiitivet` outside `testing/` imports from `testing/`.
