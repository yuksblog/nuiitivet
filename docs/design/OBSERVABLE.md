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
    code[the app's code]
    value["observable/<br>value.py"]
    equality["observable/<br>equality.py"]
    thread[the UI thread]
    clock["observable/<br>runtime.py"]
    notify["observable/<br>_notify.py"]
    subscribers[the subscribers]
    dev[the dev runner]

    code -- "writes a value" --> value
    value -- "asks whether the value is a change" --> equality
    value -- "asks whether the write is on the UI thread" --> thread
    value -- "defers a dispatching write made off the UI thread to its next tick" --> clock
    value -- "reports a write before it lands" --> dev
    value -- "delivers the new value" --> notify
    notify -- "calls each one" --> subscribers

    classDef endpoint fill:none
    class code,thread,subscribers,dev endpoint
```

#### A derivation follows what it reads

A derived value, from the nodes its function reads to the value it delivers.

```mermaid
flowchart LR
    code[the app's code]
    others[the States and the wrappers]
    combine["observable/<br>combine.py"]
    computed["observable/<br>computed.py"]
    equality["observable/<br>equality.py"]
    thread[the UI thread]
    clock["observable/<br>runtime.py"]
    notify["observable/<br>_notify.py"]

    code -- "derives a value from what a function reads" --> computed
    others & computed -- "derive a value from their own" --> computed
    code & others & computed -- "start a derivation over several nodes" --> combine
    combine -- "builds it" --> computed
    others & computed -- "name the running derivation as their reader" --> computed
    computed -- "subscribes weakly to each node its last run read" --> others & computed
    computed -- "asks whether its value changed" --> equality
    computed -- "asks whether it runs on the UI thread" --> thread
    computed -- "defers a dispatching recompute or delivery made off the UI thread to its next tick" --> clock
    computed -- "delivers a changed value" --> notify

    classDef endpoint fill:none
    class code,thread endpoint
```

#### A wrapper reshapes its source

A wrapper, from its source's values to what it emits.

```mermaid
flowchart LR
    others[the States and the derivations]
    wrapper["observable/<br>wrapper.py"]
    timed["observable/<br>timed.py"]
    switched["observable/<br>switched.py"]
    clock["observable/<br>runtime.py"]
    worker[a worker thread]
    asyncwork[the async work]
    notify["observable/<br>_notify.py"]

    others & wrapper -- "wrap their value" --> wrapper
    wrapper -- "subscribes each wrapper weakly to its source" --> others & wrapper
    wrapper -- "delivers what each wrapper emits" --> notify
    timed -- "times its window" --> clock
    switched -- "runs a plain function" --> worker
    switched -- "runs a coroutine function" --> asyncwork
    switched -- "lands the newest result on the UI thread" --> clock

    classDef endpoint fill:none
    class worker,asyncwork endpoint
```

#### A batch holds back the derivations

The writes inside one batch, from the code that opens it to the derivations
the writes reach.

```mermaid
flowchart LR
    input[the input dispatch]
    code[the app's code]
    asyncwork[the async work]
    value["observable/<br>value.py"]
    computed["observable/<br>computed.py"]
    batching["observable/<br>batching.py"]
    thread[the UI thread]
    clock["observable/<br>runtime.py"]

    input -- "runs a widget's handlers inside a batch" --> batching
    code -- "opens a batch" --> batching
    asyncwork -- "runs a handler's task outside its batch" --> batching
    value -- "records a write made in an open batch" --> batching
    computed -- "waits in an open batch" --> batching
    batching -- "recomputes the waiting derivations, the shallowest first" --> computed
    batching -- "asks whether it closes on the UI thread" --> thread
    batching -- "defers a recompute that wants the UI thread to its next tick" --> clock

    classDef endpoint fill:none
    class input,code,asyncwork,thread endpoint
```

#### A subscription goes to its owner

A subscription, from the code that makes it to the object that holds it.

```mermaid
flowchart LR
    code[the app's code]
    widgets[the widgets]
    viewmodels[the ViewModels]
    protocols["observable/<br>protocols.py"]
    nodes[the nodes]

    code -- "subscribes a callback" --> protocols
    widgets -- "subscribe what they follow" --> protocols
    viewmodels -- "mark the subscriptions made while one is constructed" --> protocols
    protocols -- "hands a subscription made with a widget's method to it" --> widgets
    protocols -- "hands a subscription to the ViewModel it belongs to" --> viewmodels
    protocols -- "attaches any other callback" --> nodes
    widgets & viewmodels -- "attach what they hold while they listen" --> nodes

    classDef endpoint fill:none
    class code,widgets,viewmodels endpoint
```

#### A Topic delivers a publish

A published value, from the code that publishes it to the callbacks that
subscribed.

```mermaid
flowchart LR
    code[the app's code]
    topic["observable/<br>topic.py"]
    thread[the UI thread]
    clock["observable/<br>runtime.py"]
    notify["observable/<br>_notify.py"]
    widgets[the widgets]
    viewmodels[the ViewModels]
    subscribers[the subscribers]

    code -- "subscribes a callback" --> topic
    code -- "publishes a value" --> topic
    topic -- "asks whether the publish is on the UI thread" --> thread
    topic -- "defers a publish made off the UI thread to its next tick, for the dispatching subscribers" --> clock
    topic -- "delivers each value in order" --> notify
    notify -- "asks the owner of a method whether it listens" --> widgets & viewmodels
    notify -- "calls each one that may be called" --> subscribers

    classDef endpoint fill:none
    class code,thread,widgets,viewmodels,subscribers endpoint
```

#### The clock is installed

The clock every timer runs on, from the code that installs it to the code
that schedules on it.

```mermaid
flowchart LR
    backend[the backend]
    harness[the test harness]
    code[the app's code]
    dev[the dev runner]
    clock["observable/<br>runtime.py"]
    schedulers[the other schedulers]

    backend -- "installs its loop's clock" --> clock
    harness -- "installs a clock the test advances" --> clock
    code -- "installs a clock in a test" --> clock
    clock -- "hands over what the fallback clock scheduled" --> backend & harness & code
    dev -- "times each callback the clock runs" --> clock
    schedulers -- "schedule their timers" --> clock

    classDef endpoint fill:none
    class backend,harness,code,dev,schedulers endpoint
```

#### The leak check attributes a subscription

A subscription a test leaves open, from its handle to the code that made it.

```mermaid
flowchart LR
    leaks[the leak check]
    protocols["observable/<br>protocols.py"]
    nodes[the nodes]
    topic["observable/<br>topic.py"]

    leaks -- "records each handle as it is made" --> protocols
    leaks -- "attributes each handle left open" --> nodes & topic

    classDef endpoint fill:none
    class leaks endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `observable/value.py` | `State`, the value the app writes |
| `observable/computed.py` | `ComputedState`, a value derived from the nodes its function reads |
| `observable/combine.py` | `CombineBuilder`, which derives one value from several nodes |
| `observable/wrapper.py` | `SourceSubscribingState`, the base every wrapper subscribes and emits through, the `FilteredState` of `observable/filtered.py` and the `ScannedState` of `observable/scanned.py` among them |
| `observable/timed.py` | `DebouncedState` and `ThrottledState`, which republish once their source rests for a window, or at once and then once per window |
| `observable/switched.py` | `SwitchMappedState`, the result of the newest run of a function that takes time to answer |
| `observable/batching.py` | `batch()`, which holds the derivations back until the outermost batch closes |
| `observable/_notify.py` | `notify_all()`, the one loop that hands a value to each subscriber |
| `observable/equality.py` | `values_equal()`, which decides whether a new value is a change |
| `observable/protocols.py` | the bases every node and every subscription handle are built from |
| `observable/topic.py` | `Topic`, which hands each published value to its subscribers |
| `observable/runtime.py` | the installed clock that every timer and every move to the UI thread is scheduled on |
| the nodes | any `State`, derivation or wrapper: `observable/value.py`, `observable/computed.py`, `observable/wrapper.py`, `observable/timed.py` and `observable/switched.py` |
| the States and the wrappers | the nodes a derivation reads, other than the derivations: `observable/value.py`, `observable/wrapper.py`, `observable/timed.py` and `observable/switched.py` |
| the States and the derivations | the nodes a wrapper wraps, other than the wrappers: `observable/value.py` and `observable/computed.py` |
| the app's code | the app's own code: its handlers, its ViewModels, the threads it starts and its tests, which reach the clock through `observable/clocks.py` |
| the subscribers | the callbacks a node or a `Topic` calls: functions of the app's code, and methods of widgets and ViewModels |
| the widgets | a widget, which follows a `State` and holds the subscriptions made with its methods: `widgeting/widget_binding.py`, `widgeting/widget_lifecycle.py` and `widgeting/held_subscription.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the ViewModels | a ViewModel, which holds the subscriptions made with its methods or while it is constructed: `widgeting/view_model.py` ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| the UI thread | the test that tells the UI thread from the others: `runtime/threading.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| the input dispatch | the path a pointer event, a dropped file, a key or a focus change takes to a widget's handler: `runtime/app_events.py`, `runtime/window.py`, `widgets/interaction.py` and `widgeting/widget_input.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [APP_WINDOW.md](APP_WINDOW.md)) |
| the async work | the tasks the framework runs a coroutine as: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| a worker thread | a thread `switch_map` starts for each run of a plain function |
| the backend | the loop that runs the app's frames, and its clock: `backends/pyglet/runner.py` and `backends/pyglet/event_loop.py` on the desktop, `backends/web/runner.py` and `backends/web/clock.py` in a browser ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the test harness | the pytest plugin that runs a test on a clock the test advances: `testing/plugin.py`, `testing/_support.py` and `testing/clock.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md), [VIEW_MODEL.md](VIEW_MODEL.md)) |
| the dev runner | the runner of an app under hot reload, which rolls back the writes of unfinished work and times the clock's callbacks: `dev/restart.py` and `dev/slow_calls.py` ([HOT_RELOAD.md](HOT_RELOAD.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the other schedulers | the modules that schedule a timer on the clock, such as `animation/animatable.py`, `overlay/overlay.py` and `menubar/controller.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md), [OVERLAY.md](OVERLAY.md), [MENU_BAR.md](MENU_BAR.md)) |
| the leak check | the check that reports a subscription a test leaves open after its widget unmounted: `testing/_leaks.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |

### Types

The classes a node, an owner or a clock is built from.

```mermaid
classDiagram
    ReadOnlyStateProtocol <|-- StateProtocol
    ReadOnlyStateProtocol <|.. StateBase
    StateProtocol <|.. MutableStateBase
    StateBase <|-- MutableStateBase
    MutableStateBase <|-- _StateValue
    _StateValue <|-- State
    State *-- _StateValue : one per instance
    StateBase <|-- ComputedState
    CombineBuilder *-- StateBase : its sources
    StateBase <|-- SourceSubscribingState
    SourceSubscribingState <|-- ShapingState
    ShapingState <|-- DebouncedState
    ShapingState <|-- ThrottledState
    ShapingState <|-- FilteredState
    SourceSubscribingState <|-- SwitchMappedState
    SourceSubscribingState <|-- ScannedState
    SwitchMappedState *-- CancelToken : one per run
    StateBase <|-- Animatable
    Listener <|-- SubscriptionOwner
    SubscriptionOwner <|-- LifecycleHostMixin
    SubscriptionOwner <|-- ViewModel
    Disposable <|-- OwnedSubscription
    Clock <|.. HarnessClock
    Clock <|.. BrowserClock
```

| Class | Role |
| --- | --- |
| `ReadOnlyStateProtocol`, `StateProtocol` | what a parameter that takes a `State` is typed by, read-only or writable |
| `StateBase` | the base of every node |
| `MutableStateBase` | the base of a node the app writes |
| `_StateValue` | a writable value |
| `State` | a `_StateValue` that, in a class body, gives each instance a `_StateValue` of its own |
| `ComputedState` | a value derived from the nodes its function reads |
| `CombineBuilder` | the sources a `combine()` derives from |
| `SourceSubscribingState` | the base of a wrapper, whose value may differ in type from its source's |
| `ShapingState` | the base of a wrapper that republishes its source's own values |
| `DebouncedState`, `ThrottledState` | republish once the source rests for a window, or at once and then once per window |
| `FilteredState` | republishes the values a predicate passes |
| `SwitchMappedState`, `CancelToken` | the newest run's result, and the token that tells a run it was superseded |
| `ScannedState` | an accumulator folded over every value its source emits |
| `Animatable` | an animated value read as a node ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| `Listener` | an owner a `Topic` asks before it calls one of the owner's methods |
| `SubscriptionOwner` | an owner `StateBase.subscribe` hands a subscription to |
| `LifecycleHostMixin`, `ViewModel` | the owners: a widget and a ViewModel ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [VIEW_MODEL.md](VIEW_MODEL.md)) |
| `Disposable`, `OwnedSubscription` | the handle that ends a subscription, and the one an owner returns |
| `Clock` | what an installed clock implements |
| `HarnessClock`, `BrowserClock` | the clock a test advances, and the browser's ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md), [WEB_TARGET.md](WEB_TARGET.md)) |

### Sequence

#### A handler's writes reach a derivation

The `State` writes of one pointer handler, through the batch its dispatch
opens.

```mermaid
sequenceDiagram
    participant I as the input dispatch
    participant C as the app's code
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
        N->>D: tells each derivation that read the value
        D->>B: waits in the batch
        V->>B: records the write
    end
    I->>B: closes the batch
    loop until no derivation waits, the shallowest first
        B->>D: recomputes a derivation
        opt its value changed
            D->>N: delivers the new value
            N->>S: calls each one
            N->>D: tells each derivation that read the value
            D->>B: waits in the batch
        end
    end
```

#### The newest run's result lands

Two runs of a `switch_map` over a plain function, from the source's values
to the result that lands.

```mermaid
sequenceDiagram
    participant Src as the States and the derivations
    participant M as observable/<br>switched.py
    participant R1 as a worker thread (run 1)
    participant R2 as a worker thread (run 2)
    participant K as observable/<br>runtime.py
    participant N as observable/<br>_notify.py
    participant S as the subscribers

    Src->>M: a value
    M->>R1: starts run 1 with a token of its own
    Src->>M: a newer value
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
        Src->>M: a newer value, which supersedes run 2
        K->>M: runs the tick, which finds no result
    end
```

### Rules

- Every node and the `Topic` hand a value to their subscribers through
  `notify_all()`.
- A node that compares a new value with the one it holds compares through
  `values_equal()`.
- Every node's `.value` registers the read with the running derivation.
- A node's subscription to another node carries
  `mark_internal_subscription`.
- A node's subscription to another node holds the subscribing node by a weak
  reference.
- Every node's `_attach`, every owner's `_hold_subscription` and
  `Topic.subscribe` return a `Disposable` of `observable/protocols.py`.
- The dispose closure of every node's `_attach`, and of `Topic.subscribe`,
  holds the node, or the `Topic`, as `self`. It holds the callback as `cb`
  or `callback`.
- Each entry of `Topic._subscribers` holds its subscriber under `ref`. That
  `ref` is a `weakref.ref` exactly when the hold is weak.
- `_StateValue`, `ComputedState` and `SourceSubscribingState` define the
  same operators.
- No node's `__del__` calls the clock.
- The input dispatch runs every pointer, file-drop, key and focus handler a
  widget receives inside `batch()`.
- No module imports `clock` from `observable/runtime.py` by name.
- At module top level, `observable/` imports nothing from the framework but
  `common/` and `runtime/threading.py`.
