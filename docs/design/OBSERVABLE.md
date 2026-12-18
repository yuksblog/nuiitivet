# Observable

## States and Topics

A `State` lets the code that shows a value follow it as it changes. A
`Topic` tells its subscribers each time something happens.

### Structure

#### A write reaches the subscribers

A `State` write, from the code that makes it to the callbacks that follow
the `State`.

```mermaid
flowchart LR
    callers[the callers]
    value["observable/<br>value.py"]
    equality["observable/<br>equality.py"]
    thread[the UI thread]
    clock["observable/<br>runtime.py"]
    notify["observable/<br>_notify.py"]
    subscribers[the subscribers]

    callers -- "writes a value" --> value
    value -- "asks whether the value is a change" --> equality
    value -- "asks whether the write is on the UI thread" --> thread
    value -- "defers a dispatching off-thread write to its next tick" --> clock
    value -- "delivers the new value" --> notify
    notify -- "calls each one" --> subscribers

    classDef endpoint fill:none
    class callers,thread,subscribers endpoint
```

#### A State is built from others

A State made from others, from the code that asks for it to the module that
builds it.

```mermaid
flowchart LR
    callers[the callers]
    value["observable/<br>value.py"]
    computed["observable/<br>computed.py"]
    operators[the operators]
    combine["observable/<br>combine.py"]

    callers -- "asks a State for the next one" --> value & computed & operators
    callers -- "derives a value from what a function reads" --> computed
    callers -- "combines several States" --> combine
    value & operators -- "build a derivation" --> computed
    value & computed & operators -- "start a combine with themselves first" --> combine
    combine -- "takes its dispatch from its sources" --> value & computed
    combine -- "builds the derivation" --> computed
    value & computed -- "build an operator over themselves" --> operators

    classDef endpoint fill:none
    class callers endpoint
```

#### A derivation follows what it reads

A derived value, from the States its function reads to the value it delivers.

```mermaid
flowchart LR
    value["observable/<br>value.py"]
    operators[the operators]
    computed["observable/<br>computed.py"]
    notify["observable/<br>_notify.py"]
    equality["observable/<br>equality.py"]
    contexts["observable/<br>contexts.py"]
    thread[the UI thread]
    clock["observable/<br>runtime.py"]

    computed -- "names itself the running derivation for its run" --> contexts
    value & operators -- "name the running derivation as their reader" --> computed
    operators -- "hide their own reads from the running derivation" --> contexts
    computed -- "subscribes weakly to each State its last run read" --> value & operators
    notify -- "hands a new value to each derivation that read it" --> computed
    computed -- "asks whether its value changed" --> equality
    computed -- "asks whether it runs on the UI thread" --> thread
    computed -- "defers a dispatching off-thread recompute or delivery to its next tick" --> clock
    computed -- "delivers a changed value" --> notify

    classDef endpoint fill:none
    class contexts,thread endpoint
```

#### An operator reshapes its source

An operator, from its source's values to what it emits.

```mermaid
flowchart LR
    value["observable/<br>value.py"]
    computed["observable/<br>computed.py"]
    notify["observable/<br>_notify.py"]
    operators[the operators]

    operators -- "subscribe weakly to their source" --> value & computed
    notify -- "hands each new value of a source to its operators" --> operators
    operators -- "deliver what they emit" --> notify
```

#### A window holds back the emissions

The window of a debounce or a throttle, from the operator to the clock that
times it.

```mermaid
flowchart LR
    timed["observable/<br>timed.py"]
    clock["observable/<br>runtime.py"]

    timed -- "arms and disarms its window" --> clock
```

#### A newer run supersedes the last

The runs of a `switch_map`, from the operator that starts them to the result
that lands.

```mermaid
flowchart LR
    switched["observable/<br>switched.py"]
    worker[a worker thread]
    callbacks["widgeting/<br>callbacks.py"]
    clock["observable/<br>runtime.py"]

    switched -- "runs a plain function" --> worker
    switched -- "runs a coroutine function as a task" --> callbacks
    worker -- "hands back a run's result" --> switched
    switched -- "supersedes a run no longer wanted" --> worker & callbacks
    switched -- "lands the newest result on the UI thread" --> clock

    classDef endpoint fill:none
    class worker,callbacks endpoint
```

#### A derived State is disposed

A derivation's or an operator's dispose, from the State to the subscriptions
it ends.

```mermaid
flowchart LR
    value["observable/<br>value.py"]
    computed["observable/<br>computed.py"]
    operators[the operators]

    computed -- "ends its subscriptions to the States it read" --> value & operators
    operators -- "end their subscription to their source" --> value & computed
```

#### A call's token is set

A worker or server function's `CancelToken`, from the code that sets it to
the function that reads it.

```mermaid
flowchart LR
    functions[the worker and server functions]
    switched["observable/<br>switched.py"]
    callers[the callers]

    functions -- "set a call's token when the call is no longer wanted" --> switched
    callers -- "read whether the call they run is still wanted" --> switched

    classDef endpoint fill:none
    class functions,callers endpoint
```

#### A batch holds back the derivations

A batch, from the code that opens or drops it to the derivations its writes
reach.

```mermaid
flowchart LR
    input[the input dispatch]
    callers[the callers]
    callbacks["widgeting/<br>callbacks.py"]
    harness[the test harness]
    value["observable/<br>value.py"]
    computed["observable/<br>computed.py"]
    operators[the operators]
    batching["observable/<br>batching.py"]
    contexts["observable/<br>contexts.py"]
    thread[the UI thread]
    clock["observable/<br>runtime.py"]

    input -- "runs a widget's handlers inside a batch" --> batching
    callers -- "open a batch" --> batching
    callbacks -- "runs a handler's task outside its batch" --> batching
    batching -- "keeps the open batch" --> contexts
    harness -- "drops a batch a test left open" --> contexts
    value -- "records a write made in an open batch" --> batching
    batching -- "asks whether a write it recorded dispatches" --> value
    computed -- "waits in an open batch" --> batching
    batching -- "recomputes the waiting derivations, the shallowest first" --> computed
    computed -- "ranks itself below the States its last run read" --> value & operators
    operators -- "rank themselves with their source" --> value & computed
    batching -- "asks whether it closes on the UI thread" --> thread
    batching -- "defers a recompute that wants the UI thread to its next tick" --> clock

    classDef endpoint fill:none
    class input,callers,callbacks,harness,contexts,thread endpoint
```

#### A subscription goes to its owner

A `State` subscription, from the code that makes it to the object that
holds it.

```mermaid
flowchart LR
    callers[the callers]
    widgets[the widgets]
    viewmodels[the ViewModels]
    protocols["observable/<br>protocols.py"]
    contexts["observable/<br>contexts.py"]
    held["widgeting/<br>held_subscription.py"]
    value["observable/<br>value.py"]
    computed["observable/<br>computed.py"]
    operators[the operators]
    leaks[the leak check]

    callers & widgets -- "subscribe a callback" --> protocols
    viewmodels -- "marks the ViewModel being constructed" --> contexts
    protocols -- "hands over a subscription made with a widget's method" --> widgets
    protocols -- "hands over the subscriptions that belong to a ViewModel" --> viewmodels
    widgets & viewmodels -- "keep each subscription they hold" --> held
    protocols -- "attaches any other callback" --> value & computed & operators
    leaks -- "installs a tracker during a test" --> protocols
    protocols -- "reports each handle it makes" --> leaks

    classDef endpoint fill:none
    class callers,widgets,viewmodels,contexts,held,leaks endpoint
```

#### A held subscription catches up

A held subscription, from the owner that starts listening to the callback
that gets the value it missed.

```mermaid
flowchart LR
    widgets[the widgets]
    viewmodels[the ViewModels]
    held["widgeting/<br>held_subscription.py"]
    value["observable/<br>value.py"]
    computed["observable/<br>computed.py"]
    operators[the operators]
    contexts["observable/<br>contexts.py"]
    equality["observable/<br>equality.py"]
    notify["observable/<br>_notify.py"]
    subscribers[the subscribers]

    widgets & viewmodels -- "attach what they hold while they listen" --> held
    held -- "attaches its callback" --> value & computed & operators
    held -- "takes the State's own compare" --> value & computed
    held -- "hides its reads from the running derivation" --> contexts
    held -- "asks whether the value changed while it was detached" --> equality
    held -- "delivers the value its callback missed" --> notify
    notify -- "calls the callback" --> subscribers

    classDef endpoint fill:none
    class widgets,viewmodels,held,contexts,subscribers endpoint
```

#### A Topic delivers a publish

A published value, from the code that publishes it to the callbacks that
subscribed.

```mermaid
flowchart LR
    callers[the callers]
    topic["observable/<br>topic.py"]
    thread[the UI thread]
    clock["observable/<br>runtime.py"]
    notify["observable/<br>_notify.py"]
    widgets[the widgets]
    viewmodels[the ViewModels]
    subscribers[the subscribers]

    callers -- "subscribes a callback" --> topic
    callers -- "publishes a value" --> topic
    topic -- "asks whether the publish is on the UI thread" --> thread
    topic -- "defers an off-thread publish to its next tick" --> clock
    topic -- "delivers each value in order" --> notify
    notify -- "asks the owner of a method whether it listens" --> widgets & viewmodels
    notify -- "calls each one that may be called" --> subscribers

    classDef endpoint fill:none
    class callers,thread,widgets,viewmodels,subscribers endpoint
```

#### The clock is installed

The clock every timer runs on, from the code that installs it to the clock
that takes over the fallback clock's timers.

```mermaid
flowchart LR
    backend[the backend]
    harness[the test harness]
    callers[the callers]
    clock["observable/<br>runtime.py"]

    backend -- "installs its loop's clock" --> clock
    harness -- "installs a clock the test pumps, in place of one it empties" --> clock
    callers -- "install a clock in a test" --> clock
    clock -- "hands what the fallback clock armed to the clock installed" --> backend & harness & callers

    classDef endpoint fill:none
    class backend,harness,callers endpoint
```

#### A timer is scheduled

A timer, from the module that schedules it to the reporter that times its
callback.

```mermaid
flowchart LR
    schedulers[the other schedulers]
    clock["observable/<br>runtime.py"]
    dev[the dev runner]

    schedulers -- "schedule and cancel their timers" --> clock
    dev -- "wraps the clock while it times calls" --> clock
    clock -- "runs each callback through the reporter" --> dev

    classDef endpoint fill:none
    class schedulers,dev endpoint
```

#### The dev runner carries the values over

A `State`'s value, from the running app to the tree a reload or a restart
builds.

```mermaid
flowchart LR
    value["observable/<br>value.py"]
    dev[the dev runner]

    value -- "reports each write before it lands" --> dev
    dev -- "forwards an old tree's State to the new tree's" --> value

    classDef endpoint fill:none
    class dev endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `observable/value.py` | `State` and the `_StateValue` it gives each instance: the value the app writes |
| `observable/computed.py` | `ComputedState`, a value derived from the States its function reads |
| `observable/combine.py` | `CombineBuilder`, which derives one value from several States |
| the operators | the States an operator method builds over one source, each a `SourceSubscribingState` that emits what it makes of its source's values: `observable/wrapper.py`, the base, and the operator modules built on it, such as `observable/filtered.py`, `observable/scanned.py` and `observable/switched.py` |
| `observable/timed.py` | `DebouncedState` and `ThrottledState`, the operators that hold their emissions to a time window |
| `observable/switched.py` | `SwitchMappedState`, the operator whose newest run of a slow function supersedes the run before, and `CancelToken`, which tells a run or a call it is no longer wanted |
| `observable/batching.py` | `batch()`, which holds the derivations back until the outermost batch closes |
| `observable/_notify.py` | `notify_all()`, the one loop that hands a value to each subscriber |
| `observable/equality.py` | `values_equal()`, which decides whether a new value is a change |
| `observable/protocols.py` | `StateBase`, the base of every State, with the bases of an owner and a subscription handle and the one `subscribe` that decides who holds a subscription |
| `observable/topic.py` | `Topic`, which hands each published value to its subscribers |
| `observable/runtime.py` | the installed clock every timer and every move to the UI thread is scheduled on, with the fallback clock that runs until one is installed |
| the callers | the code that uses the observables: the app's own code, `observable/clocks.py`, and the framework's modules outside `widgeting/` that keep or follow a `State`, such as `scrolling/controller.py` and `modifiers/visible.py` ([LAYOUT.md](LAYOUT.md), [MODIFIER.md](MODIFIER.md)) |
| the subscribers | the callbacks a State or a `Topic` calls: the callers' functions and methods |
| the widgets | a widget, a `SubscriptionOwner` that follows a `State` and listens while it is mounted: `widgeting/widget_lifecycle.py` and `widgeting/widget_binding.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the ViewModels | a ViewModel, a `SubscriptionOwner` that listens while it is active: `widgeting/view_model.py` ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| `widgeting/held_subscription.py` | `HeldSubscription`, a subscription its owner attaches while it listens ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the UI thread | the one answer to whether code runs on the UI thread: `runtime/threading.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| the input dispatch | the path an input event takes into a widget's handlers: `widgeting/widget_input.py` for a pointer event or a dropped file, `runtime/window.py` for a key, a text or a focus change ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [APP_WINDOW.md](APP_WINDOW.md)) |
| `widgeting/callbacks.py` | where the framework's tasks are born ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `observable/contexts.py` | what the running code carries: the open batch and the running derivation in its context, and the ViewModel being constructed on its thread |
| a worker thread | a thread `switch_map` starts for each run of a plain function |
| the worker and server functions | the functions the app awaits that run away from the UI thread: `remote/function.py`, `remote/threads.py` and `web/calls.py` ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the backend | the loop that runs the app's frames, and its clock: `backends/pyglet/runner.py` and `backends/pyglet/event_loop.py` on the desktop, `backends/web/runner.py` and `backends/web/clock.py` in a browser ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the test harness | the pytest plugin and the harnesses, which run a test on a clock the test pumps: `testing/plugin.py`, `testing/_support.py` and `testing/clock.py` ([TESTING.md](TESTING.md)) |
| the dev runner | the runner of an app under hot reload: `dev/restart.py`, `dev/snapshot.py`, `dev/slow_calls.py` and `common/call_probe.py` ([HOT_RELOAD.md](HOT_RELOAD.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the other schedulers | the modules outside `observable/` that schedule a timer on the clock, such as `animation/animatable.py`, `overlay/overlay.py` and `remote/writer.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md), [OVERLAY.md](OVERLAY.md), [WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the leak check | the check that reports a subscription a test leaves open after its widget unmounted: `testing/_leaks.py` ([TESTING.md](TESTING.md)) |

### Sequence

#### A handler's writes reach a derivation

The `State` writes of one pointer handler, through the batch its dispatch
opens.

```mermaid
sequenceDiagram
    participant I as the input dispatch
    participant C as the callers
    participant V as observable/<br>value.py
    participant N as observable/<br>_notify.py
    participant S as the subscribers
    participant D as observable/<br>computed.py
    participant B as observable/<br>batching.py

    I->>B: opens a batch
    I->>C: runs the widget's handler
    loop each write the handler makes
        C->>V: writes a value
        V->>N: delivers the new value
        N->>S: calls each one
        N->>D: hands it to each derivation that read it
        D->>B: waits in the batch
        V->>B: records the write
    end
    I->>B: closes the batch
    loop until no derivation waits, the shallowest first
        B->>D: recomputes a derivation
        opt its value changed
            D->>N: delivers the new value
            N->>S: calls each one
            N->>D: hands it to each derivation that read it
            D->>B: waits in the batch
        end
    end
```

#### The newest run's result lands

The runs of a `switch_map` over a plain function, from a `State`'s values to
the result that lands.

```mermaid
sequenceDiagram
    participant V as observable/<br>value.py
    participant N as observable/<br>_notify.py
    participant M as observable/<br>switched.py
    participant R1 as a worker thread (run 1)
    participant R2 as a worker thread (run 2)
    participant K as observable/<br>runtime.py
    participant S as the subscribers

    V->>N: delivers a value
    N->>M: hands it to the operator
    M->>R1: starts run 1 with a token of its own
    V->>N: delivers a newer value
    N->>M: hands it to the operator
    M->>R1: marks its token superseded
    M->>R2: starts run 2 with a token of its own
    R1->>M: hands back a result, with a token no longer current
    R2->>M: hands back a result, with the current token
    M->>K: asks for a tick on the UI thread
    alt no newer value arrived before the tick
        K->>M: runs the tick
        M->>N: delivers the result of run 2
        N->>S: calls each one
    else a newer value arrived before the tick
        V->>N: delivers a newer value
        N->>M: hands it over, which supersedes run 2 and starts run 3
        K->>M: runs the tick, which finds no result
    end
```

### Rules

- Every State and the `Topic` hand a value to their subscribers through
  `notify_all()`.
- A State that compares a new value with the one it holds compares through
  `values_equal()`.
- A State's subscription to another State carries
  `mark_internal_subscription`.
- A State's subscription to another State holds the subscribing State by a weak
  reference.
- The dispose closure of each `Disposable` that a State's `_attach` or
  `Topic.subscribe` returns holds a State or the `Topic` as `self`. It holds
  the callback, or a weak reference to it, as `cb` or `callback`.
- Each entry of `Topic._subscribers` holds its subscriber under `ref`. That
  `ref` is a `weakref.ref` exactly when the hold is weak.
- `_StateValue` and `ComputedState` keep their `dispatch` under
  `_dispatch_to_ui`, the name `batch()` and `combine()` read.
- `_StateValue`, `ComputedState` and `SourceSubscribingState` define the
  same operators.
- No State's `__del__` calls the clock.
- Every pointer event, file drop, key and text the backend delivers, and
  every focus change, reaches a widget's handlers inside `batch()`.
- No module imports `clock` from `observable/runtime.py` by name.
- Outside a function body and a `TYPE_CHECKING` block, `observable/` imports
  nothing from outside itself but `common/` and `runtime/threading.py`.
- `observable/topic.py`, `observable/_notify.py` and
  `observable/protocols.py` import nothing from `widgeting/`, not even
  inside a function.
