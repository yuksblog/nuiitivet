# ViewModel

## The ViewModel

A ViewModel holds app state and logic outside the widget that shows it. A
ViewModel created in a widget's constructor is active while that widget is
mounted.

### Structure

#### A ViewModel joins its owner

A ViewModel, from the app's code that creates it to the widget it joins.

```mermaid
flowchart LR
    code[the app's code]
    viewmodel["widgeting/<br>view_model.py"]
    base[the widget base]

    code -- "creates a ViewModel in a widget's constructor" --> viewmodel
    viewmodel -- "joins the widget whose constructor is running" --> base

    classDef endpoint fill:none
    class code,base endpoint
```

#### A State subscription goes to the ViewModel

A `State` subscription, from the app's code that makes it to the ViewModel
that holds it.

```mermaid
flowchart LR
    code[the app's code]
    observable[observable/]
    viewmodel["widgeting/<br>view_model.py"]
    held["widgeting/<br>held_subscription.py"]

    code -- "subscribes a callback to a State" --> observable
    viewmodel -- "marks the ViewModel being constructed" --> observable
    observable -- "hands over the subscriptions that belong to the ViewModel" --> viewmodel
    viewmodel -- "holds each subscription it is handed" --> held

    classDef endpoint fill:none
    class code,observable,held endpoint
```

#### A Topic asks the ViewModel

A published value, from the `Topic` to a method of the ViewModel.

```mermaid
flowchart LR
    code[the app's code]
    observable[observable/]
    viewmodel["widgeting/<br>view_model.py"]

    code -- "subscribes a method of the ViewModel to a Topic" --> observable
    observable -- "asks whether it listens" --> viewmodel
    observable -- "calls the method while the ViewModel listens" --> code

    classDef endpoint fill:none
    class code,observable endpoint
```

#### The owner's mount starts the ViewModel

A start, from the owner's mount to the start functions it runs.

```mermaid
flowchart LR
    base[the widget base]
    code[the app's code]
    viewmodel["widgeting/<br>view_model.py"]
    held["widgeting/<br>held_subscription.py"]
    callbacks["widgeting/<br>callbacks.py"]
    probe["common/<br>call_probe.py"]

    code -- "registers its start functions" --> viewmodel
    base -- "tells it of each mount of the owner" --> viewmodel
    viewmodel -- "attaches the subscriptions it holds" --> held
    viewmodel -- "runs each start function" --> code
    viewmodel -- "runs an async start function as a task" --> callbacks
    viewmodel -- "times each start function in a dev session" --> probe

    classDef endpoint fill:none
    class base,code,held,callbacks,probe endpoint
```

#### The owner's unmount stops the ViewModel

A stop, from the owner's unmount to the undo of each start function.

```mermaid
flowchart LR
    base[the widget base]
    window[the window]
    settle[the settle]
    framestart["widgeting/<br>frame_start.py"]
    harnesses[the harnesses]
    viewmodel["widgeting/<br>view_model.py"]
    held["widgeting/<br>held_subscription.py"]
    code[the app's code]
    callbacks["widgeting/<br>callbacks.py"]

    base -- "tells it of each mount and unmount of the owner" --> viewmodel
    viewmodel -- "asks whether the owner is mounted to a window or a harness" --> base
    viewmodel -- "asks for a frame, outside a frame start" --> window
    viewmodel -- "asks for a frame, outside a frame start" --> harnesses
    window -- "runs a frame start at each frame and in a one-shot render" --> framestart
    settle -- "runs a frame start in each pass" --> framestart
    framestart -- "runs the pending stops after the last rebuild" --> viewmodel
    window -- "runs the pending stops after each unmount of its root" --> viewmodel
    harnesses -- "run the pending stops at their close" --> viewmodel
    viewmodel -- "detaches the subscriptions it holds" --> held
    viewmodel -- "calls the undo of each start function" --> code
    viewmodel -- "cancels the task of an async start function" --> callbacks

    classDef endpoint fill:none
    class base,window,settle,framestart,harnesses,held,code,callbacks endpoint
```

#### A start function or an undo fails

A failure, from the start function or the undo that raised it, to the log
and the report.

```mermaid
flowchart LR
    viewmodel["widgeting/<br>view_model.py"]
    code[the app's code]
    once["common/<br>logging_once.py"]
    report["common/<br>contained.py"]
    callbacks["widgeting/<br>callbacks.py"]

    viewmodel -- "runs a start function or an undo" --> code
    viewmodel -- "logs the failure once" --> once
    viewmodel -- "reports the failure" --> report
    viewmodel -- "hands over an async start function, whose failure it contains" --> callbacks

    classDef endpoint fill:none
    class code,once,report,callbacks endpoint
```

#### A reload's snapshot lists a widget's ViewModels

A reload's snapshot, from a widget to the ViewModels whose values it
carries.

```mermaid
flowchart LR
    snapshot["dev/<br>snapshot.py"]
    viewmodel["widgeting/<br>view_model.py"]

    snapshot -- "lists the ViewModels a widget owns" --> viewmodel

    classDef endpoint fill:none
    class snapshot endpoint
```

#### A reload folds a ViewModel subclass

A ViewModel subclass the reload re-executes, from the fold to the metaclass
it accepts.

```mermaid
flowchart LR
    fold["dev/<br>fold.py"]
    viewmodel["widgeting/<br>view_model.py"]

    fold -- "takes the ViewModel's metaclass as one it folds" --> viewmodel

    classDef endpoint fill:none
    class fold endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgeting/view_model.py` | `ViewModel`, a `SubscriptionOwner` that listens while it is active, with the pending stops its owners' unmounts left |
| the app's code | the app's own code: its widgets, its ViewModels, their start functions and the callbacks they subscribe |
| the widget base | the mount and the unmount every widget shares, which run its pre-mount and unmount hooks, with the rebuilds a frame start runs: `widgeting/widget_lifecycle.py`, `widgeting/widget_builder.py` and `widgeting/widget_binding.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `observable/` | the States and the `Topic` the app subscribes to, with the mark of the ViewModel being constructed: `observable/protocols.py`, `observable/contexts.py`, `observable/topic.py` and `observable/_notify.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `widgeting/held_subscription.py` | `HeldSubscription`, a subscription its owner attaches while it listens ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/callbacks.py` | the run of a callback, an async one as a task, and the containment of its failure ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `common/contained.py` | the report of a contained failure to a test's harness ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `common/logging_once.py` | logs a record once per key its call site names ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the window | the window, which draws each frame and a one-shot render, and unmounts its root: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the settle | the pass a dev bridge action or a test runs to bring the tree up to date outside a frame: `_interaction/action.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `widgeting/frame_start.py` | the frame start, which runs the frame-start queues in one order for a frame, a one-shot render, a settle and a widget with no app |
| the harnesses | what a test queries, settles and waits on, around the tree each one hosts: `testing/mount.py`, `testing/harness.py` and `testing/_support.py` ([TESTING.md](TESTING.md)) |
| `common/call_probe.py` | the slot a dev session's slow-call reporter sits in, `None` in production ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/snapshot.py` | the snapshot that carries the `State` values of a widget and its ViewModels across a reload ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `dev/fold.py` | the fold of a class a reload re-executes into the class the running app holds ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Sequence

An owner that a frame start's rebuild unmounts, from the rebuild to the
pending stops.

```mermaid
sequenceDiagram
    participant F as widgeting/<br>frame_start.py
    participant B as the widget base
    participant V as widgeting/<br>view_model.py
    participant H as widgeting/<br>held_subscription.py
    participant A as the app's code

    F->>B: runs the rebuilds of a frame start
    B->>V: tells it of the owner's unmount
    alt a rebuild of the same frame start mounts the owner again
        B->>V: tells it of the owner's mount
        F->>V: runs the pending stops, after the last rebuild
    else the owner stays out of the tree
        F->>V: runs the pending stops, after the last rebuild
        V->>H: detaches the subscriptions it holds
        V->>A: calls the undo of each start function
    end
```

### Rules

- Each pass that rebuilds the tree, a frame, a one-shot render or a settle,
  runs its rebuilds inside `run_frame_queues()`, which runs the pending stops
  after its last rebuild.
- Code that unmounts the root a window or a harness mounted runs
  `flush_view_model_stops()` before it returns.
- `_ViewModelMeta` adds nothing to a class beyond what `ABCMeta` adds.
