# Observable

A `State` is a value that notifies when it changes. A domain model, a
service or a widget holds one. Every node of the graph is built on one shared
base. Two kinds of node stand on it: a derivation of other nodes, and a
wrapper that reshapes what its source emits. A widget joins the graph through
its value cell. A `Topic` stands beside the graph. It carries events. It
holds no value. The thread the graph runs on is defined in
[CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md).

## What Every Observable Shares

The shared base carries the held value, the notify loop, the batch, the
marshalling of a worker's write onto the UI thread, and the containment of a
callback that raises. The Structure is the whole page: the shared modules,
and the four subjects below as groups.

### Structure

```mermaid
flowchart LR
    handler["UI handler (inside batch)"]
    worker[worker thread]
    subgraph base[the shared base]
        value[_StateValue]
        equality["values_equal()"]
        protocols["StateProtocol · Disposable"]
        notify["notify_all()"]
        batching[BatchContext]
        contexts["_batch_context · _tracking_context"]
        clock[the installed clock]
        threading["is_ui_thread()"]
        input[widget_input.py]
    end
    deriving[Deriving Operators]
    wrapping[Wrapping Operators]
    cell[The Value Cell]
    topic[Topic]

    handler -- ".value = …" --> value
    worker -- ".value = …" --> value
    input -- "batch() around a dispatch" --> batching
    value -- "values_equal(compare, old, new)" --> equality
    value -- "notify_all(subscribers, current)" --> notify
    value -- "schedule_once(flush, 0) off the UI thread" --> clock
    value -- "is_ui_thread()" --> threading
    value -- "record_change" --> batching
    batching -- "get · set" --> contexts
    deriving -- "subscribe to the sources · record_computed · _tracking_context" --> base
    wrapping -- "subscribe to the source · schedule_once · notify_all" --> base
    cell -- "isinstance(StateProtocol) · subscribe" --> base
    topic -- "Disposable · notify_all · schedule_once · is_ui_thread()" --> base
```

| Module | Role |
| --- | --- |
| `_StateValue` | the mutable value node: compares, decides whether a write is marshalled, notifies (`observable/value.py`) |
| `values_equal()` | decides whether a new value is a change, for a value node and a derivation alike (`observable/equality.py`) |
| `StateProtocol`, `Disposable` | the read-only and writable protocols, the subscription handle, the mark for the graph's own edges (`observable/protocols.py`) |
| `notify_all()` | the one loop that delivers a value to every subscriber, surviving one that raises (`observable/_notify.py`) |
| `BatchContext` | records the dirty values and the queued derivations, flushes at the outermost exit (`observable/batching.py`) |
| `_batch_context`, `_tracking_context` | the two `contextvars`: the current batch, the tracking derivation (`observable/contexts.py`) |
| the installed clock | carries every timer and every marshalled notification to the UI thread (`observable/runtime.py`) |
| `is_ui_thread()` | the one definition of the UI thread (`runtime/threading.py`) |
| `widget_input.py` | dispatches pointer, key and focus events, each inside a batch (`widgeting/`) |
| Deriving Operators | compute a value from other nodes and hold no state |
| Wrapping Operators | stay subscribed to a source and reshape what it emits |
| The Value Cell | the cell an input widget keeps its value in, and the bindings that repaint it |
| Topic | hands each published value to its subscribers |

### Sequence

#### A write from a worker thread

```mermaid
sequenceDiagram
    participant W as worker thread
    participant V as _StateValue
    participant C as installed clock
    participant U as UI thread
    participant S as subscribers

    W->>V: .value = v
    alt dispatch and not is_ui_thread()
        V->>V: hold v as the pending value
        V->>C: schedule_once(flush, 0)
        C->>U: next tick
        U->>V: flush the newest pending value
        V->>S: notify_all
    else on the UI thread, or dispatch=False
        V->>S: notify_all
    end
```

#### A handler inside a batch

```mermaid
sequenceDiagram
    participant I as widget_input.py
    participant H as handler
    participant V as _StateValue
    participant B as BatchContext
    participant D as ComputedState
    participant S as subscribers

    I->>B: enter batch()
    I->>H: dispatch the event
    H->>V: .value = v
    V->>S: notify_all (direct subscribers)
    V->>D: the dependency edge fires
    D->>B: record_computed, no recompute
    V->>B: record_change
    H->>V: .value = w
    Note over V,B: the same steps, the same entries
    I->>B: exit the outermost batch
    B->>D: recompute, the shallowest first
    D->>S: notify_all
```

### Promises

- A value node and a derivation compare the new value with the held one
  before notifying. A wrapper does not.
- Both compare by one rule: the node's `compare`, or `==` without one. A
  comparison that raises, or an `==` that returns no `bool`, counts as a
  change and warns.
- A write from a thread other than the UI thread is marshalled onto the UI
  thread. One flush per tick carries the newest value.
- A write on the UI thread applies inline.
- `dispatch=False` keeps a node's notification synchronous on the writing
  thread. Every intermediate value is delivered.
- A derivation, a predicate or a fold runs on the thread that triggered it.
- `batch()` nests. The derivations a batch reaches recompute at the
  outermost exit. A batch exited off the UI thread marshals that flush when
  any dirty value dispatches.
- The flush takes the queued derivations by depth, the shallowest first. A
  derivation recomputes after every queued node it reads.
- A value node's depth is 0. A derivation's depth is one more than the
  deepest node its last run read. A wrapper's depth is its source's.
- A derivation notified after its run recomputes again. A subscriber that
  writes a State the derivation reads, during the flush, notifies it.
- A derivation's depth changes only when it runs. A derivation that starts
  reading a deeper node leaves its readers' depths stale. A stale depth can
  run a reader before a node it reads.
- With every depth current and no write during the flush, each derivation
  recomputes once.
- A flush that keeps recomputing one derivation raises `RuntimeError`.
- A task or a callback scheduled inside a batch outlives it. Its writes after
  the batch's flush returns notify at once. A `batch()` it opens is a new
  batch.
- Pointer, key and focus dispatch run inside `batch()`.
- `_StateValue`, `ComputedState` and `SourceSubscribingState`
  each define the full operator set.
- A derivation, a predicate or a fold that raises is contained where it runs.
  The node keeps the value it held. Nothing is emitted. The failure is logged
  once.
- A subscriber that raises is contained in the notify loop. The subscribers
  after it are still notified. The value is re-read per subscriber.
- The graph's own edges carry `mark_internal_subscription`. An exception on
  one of them re-raises. The leak check in `testing/_leaks.py` exempts them.
- Every node subscribes through `StateBase.subscribe`. It hands a
  subscription that belongs to a `SubscriptionOwner` to that owner, a
  ViewModel ([VIEW_MODEL.md](VIEW_MODEL.md)) or a widget ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)). A node's
  `_attach` adds a callback to its own subscribers.

## Deriving Operators

`map`, `combine` and `compute` answer "what is `.value` now" with a function
of their sources. They hold no state of their own.

### Structure

```mermaid
flowchart LR
    map["map()"]
    builder[CombineBuilder]
    computed[ComputedState]
    tracking[(_tracking_context)]
    sources[(the source nodes)]

    map -- "ComputedState(fn, dispatch, compare)" --> computed
    builder -- "compute(fn, compare)" --> computed
    computed -- "set during the function" --> tracking
    tracking -- "every .value read" --> computed
    computed -- "subscribe, weakly, with the internal mark" --> sources
```

| Module | Role |
| --- | --- |
| `map()` | builds a `ComputedState` over one source; defined on every kind of node |
| `CombineBuilder` | collects several sources for one `compute(fn)` |
| `ComputedState` | runs the function under the tracking context, re-arms its edges, stores the result |
| `_tracking_context` | the derivation currently running, so a read can register itself |
| the source nodes | whatever the function reads |

### Promises

- The `.value` reads during the function are the dependencies. They are
  collected anew on every run, whether the run raised or not.
- An edge from a source to a derivation holds the derivation weakly.
- `map` carries its source's `dispatch` into the derivation it builds.

## Wrapping Operators

`debounce`, `throttle`, `filter`, `switch_map` and `scan` stay subscribed to
their source until they are disposed. The first three reshape when or whether
a source's value is republished. The last two publish values of their own.

### Structure

```mermaid
flowchart TB
    source[(the source node)]
    base["SourceSubscribingState[TIn, TOut]"]
    shaping["ShapingState[T]"]
    debounce[DebouncedState]
    throttle[ThrottledState]
    filter[FilteredState]
    switch[SwitchMappedState]
    scan[ScannedState]
    clock[installed clock]
    thread[daemon thread]
    task[spawn_task]

    base -- "subscribe, weakly" --> source
    shaping -- "is a" --> base
    debounce & throttle & filter -- "is a" --> shaping
    switch & scan -- "is a" --> base
    debounce & throttle -- "schedule_once · unschedule" --> clock
    switch -- "a plain fn" --> thread
    switch -- "a coroutine fn" --> task
    thread & task -- "_deliver(result, token)" --> switch
    switch -- "schedule_once(_flush, 0)" --> clock
```

| Module | Role |
| --- | --- |
| `SourceSubscribingState` | the base of every wrapper: the weak edge to the source, the held value, the teardown |
| `ShapingState` | the base of the wrappers whose output type is the input type |
| `DebouncedState`, `ThrottledState` | republish on the trailing edge, or on the leading edge, of a time window |
| `FilteredState` | republishes only the values the predicate passes |
| `SwitchMappedState`, `CancelToken` | runs `fn` per change and publishes only the newest run's result |
| `ScannedState` | folds every emission into an accumulator |
| the daemon thread | runs a plain `fn` off the UI thread |
| `spawn_task` | runs a coroutine `fn` as a task on the event loop |
| the installed clock | carries a timer or a marshalled result to the UI thread |
| the source node | the node a wrapper subscribes to |

### Sequence

#### A switch_map run superseded by the next change

```mermaid
sequenceDiagram
    participant Src as source
    participant SM as SwitchMappedState
    participant R1 as run 1 (thread or task)
    participant R2 as run 2 (thread or task)
    participant C as installed clock
    participant S as subscribers

    Src->>SM: value a
    SM->>R1: fn(a), token 1
    Src->>SM: value b
    SM->>SM: supersede token 1, drop its stage, cancel its task
    SM->>R2: fn(b), token 2
    R1-->>SM: _deliver(result, token 1)
    Note over SM: token 1 is not the current one: dropped
    R2->>SM: _deliver(result, token 2)
    SM->>SM: stage the result under the lock
    SM->>C: schedule_once(_flush, 0)
    C->>SM: _flush on the UI thread
    SM->>S: notify_all, outside the lock
```

### Promises

- A wrapper subscribes to its source through a weak reference to itself.
- A wrapper is kept alive by its holder, by the `Disposable` its
  `subscribe()` returned, or by a timer it armed until the timer fires.
- `dispose()` drops the source subscription. It unschedules every callback
  the wrapper may have armed.
- `.value` is the value the wrapper last emitted. Before the first emission
  it is the seed. The value is stored before the subscribers are notified.
- `.value` registers the wrapper with the tracking context, never its source.
  The wrapper's own reads, and the callbacks it runs, are untracked.
- A wrapper has no `dispatch` flag. A wrapper that re-publishes on its
  source's notification emits on that thread. A wrapper that emits from a
  timer or a run emits through the installed clock.
- The clock finds the callback to unschedule by equality.
- `debounce` and `throttle` seed from the source's construction-time value.
  Each holds only the latest pending value.
- `filter` tests the source's construction-time value against the predicate.
- `switch_map` and `scan` seed from `initial`, reading nothing from the
  source. `switch_map` starts no run at construction.
- A plain `switch_map` function runs on a thread of its own. A coroutine
  function runs as a task on the event loop.
- A superseded `switch_map` result never lands. `dispose()` supersedes the
  run in flight.
- `scan` emits once per emission in.

## The Value Cell

An input widget stores its value in a cell. A `State` passed to the
constructor becomes that cell.

### Structure

```mermaid
flowchart LR
    caller[(the caller's State)]
    proto[StateProtocol]
    toggle[Toggleable]
    text[EditableText]
    host[BindingHostMixin]
    queue[the invalidation queue]
    window[Window]

    toggle -- "isinstance(value, StateProtocol)" --> proto
    toggle -- "_get_state_obj(): the cell, when writable" --> caller
    text -- "reads · writes back on commit" --> caller
    toggle & text -- "bind(subscribe(...))" --> host
    host -- "_queue_binding_invalidation(widget)" --> queue
    window -- "flush_binding_invalidations(), before paint" --> queue
```

| Module | Role |
| --- | --- |
| the caller's `State` | any writable node the app passed in |
| `StateProtocol` | the writable protocol, told from the read-only one by `set` |
| `Toggleable` | keeps one live cell, the caller's `State` or its own, and reads and writes through it |
| `EditableText` | keeps a richer editing value beside the caller's text and mirrors between them |
| `BindingHostMixin` | holds a widget's subscriptions and disposes them at unmount |
| the invalidation queue | one entry per widget whose bound value changed this frame, drained by `flush_binding_invalidations()` (`widgeting/widget_binding.py`) |
| `Window` | calls the flush before paint |

### Sequence

#### An edit reaches the frame

```mermaid
sequenceDiagram
    participant H as human
    participant Wd as input widget
    participant O as caller's State
    participant Host as BindingHostMixin
    participant Q as the invalidation queue
    participant Win as Window

    H->>Wd: toggles, types
    Wd->>O: .value = v (the cell)
    O->>Host: notify every binding, the widget's own included
    Host->>Q: _queue_binding_invalidation(widget)
    Host->>Wd: invalidate() on the widget's first entry this frame
    Win->>Q: flush_binding_invalidations() before paint
    Q->>Wd: _handle_dependency_invalidation
    Win->>Win: layout, paint
```

### Promises

- The text field's mirror is the one widget that holds a value beside the
  caller's. Its rules are in [TEXT_EDITING.md](TEXT_EDITING.md).
- Writability is decided at runtime, by `isinstance(value,
  StateProtocol)`.
- An operator that returns a read-only view returns a distinct object.
- `bind()` retains a `Disposable`. Unmount disposes every binding.
- A bound value's update invalidates the widget once per frame.

## Topic

A `State` says what a value is now. A `Topic` says that something happened,
once each time it happens. It holds no value. A publish that no subscriber
hears is gone.

### Structure

```mermaid
flowchart LR
    publisher[(the publisher)]
    subscriber[(the subscriber)]
    topic[Topic]
    disposable[Disposable]
    notify["notify_all()"]
    clock[the installed clock]
    threading["is_ui_thread()"]
    listener[Listener]
    lifecycle[LifecycleHostMixin]
    leaks[the leak check]

    publisher -- "publish(value)" --> topic
    subscriber -- "subscribe(cb, dispatch), returns the Disposable" --> topic
    subscriber -- "dispose()" --> disposable
    topic -- "a weak reference to cb" --> subscriber
    topic -- "is_ui_thread()" --> threading
    topic -- "schedule_once(_drain_on_tick, 0) off the UI thread" --> clock
    clock -- "the tick, on the UI thread" --> topic
    topic -- "notify_all(the living subscribers, value, ask_listeners=True)" --> notify
    notify -- "_is_listening(), asked of a bound method's owner" --> listener
    lifecycle -- "is a" --> listener
    notify -- "cb(value)" --> subscriber
    disposable -- "_unsubscribe(callback)" --> topic
    leaks -- "a weak reference, read for self and callback in the dispose closure" --> disposable
    leaks -- "_subscribers, read for how the subscriber is held" --> topic
```

| Module | Role |
| --- | --- |
| `Topic` | keeps the subscribers and the queue of published values, and drains the queue on the UI thread (`observable/topic.py`) |
| `Disposable` | ends one subscription; keeps a subscriber that is not a bound method alive (`observable/protocols.py`) |
| `notify_all()` | hands one value to each subscriber, surviving one that raises; asks a `Listener` first when a `Topic` calls it |
| the installed clock | carries a drain to the UI thread |
| `is_ui_thread()` | tells a publish on the UI thread from one off it |
| `Listener` | answers whether its bound methods may be called now (`observable/protocols.py`) |
| `LifecycleHostMixin` | the `Listener` a widget is; listens while the widget is mounted (`widgeting/widget_lifecycle.py`) |
| the leak check | recovers a subscription's callback and owner from its `Disposable` (`testing/_leaks.py`) |
| the publisher | whatever holds the `Topic` and calls `publish` |
| the subscriber | a callable, most often a bound method of a ViewModel or a widget |

### Sequence

#### A publish from a worker thread

```mermaid
sequenceDiagram
    participant P as the publisher (worker thread)
    participant T as Topic
    participant C as the installed clock
    participant N as notify_all()
    participant S as the subscribers

    P->>T: publish(1)
    T->>T: queue 1
    T->>C: schedule_once(_drain_on_tick, 0)
    T->>N: the dispatch=False subscribers, with 1
    N->>S: cb(1), on the worker thread
    P->>T: publish(2)
    T->>T: queue 2, a drain is already scheduled
    T->>N: the dispatch=False subscribers, with 2
    N->>S: cb(2), on the worker thread
    Note over C: the next tick, on the UI thread
    C->>T: _drain_on_tick
    loop until the queue is empty
        T->>N: the dispatch=True subscribers subscribed now, with the oldest value
        N->>S: cb(value), on the UI thread
    end
```

#### A publish from inside a subscriber

```mermaid
sequenceDiagram
    participant P as the publisher (UI thread)
    participant T as Topic
    participant N as notify_all()
    participant A as subscriber A
    participant B as subscriber B

    P->>T: publish(1)
    T->>T: queue 1, start the drain
    T->>N: A and B, with 1
    N->>A: cb(1)
    A->>T: publish(2)
    T->>T: queue 2, a drain is running
    T-->>A: return
    N->>B: cb(1)
    T->>N: A and B, with 2
    N->>A: cb(2)
    N->>B: cb(2)
    T-->>P: return
```

#### A subscriber unmounts a later one

```mermaid
sequenceDiagram
    participant P as the publisher (UI thread)
    participant T as Topic
    participant N as notify_all()
    participant A as subscriber A (a function)
    participant L as LifecycleHostMixin (the owner of subscriber B)
    participant B as subscriber B

    P->>T: publish(1)
    T->>N: A and B, with 1
    N->>A: cb(1)
    Note over A,L: A takes B's widget out of the tree
    N->>L: _is_listening()
    alt listening
        L-->>N: True
        N->>B: cb(1)
    else not listening
        L-->>N: False
        Note over N,B: B is not called, and 1 is not kept for B
    end
    T-->>P: return
```

### Promises

- A `Topic` is not a `StateProtocol`. No widget parameter accepts one.
- A publish is compared with nothing. Each one is delivered.
- `dispatch` belongs to the subscription, not to the `Topic`.
- A `dispatch=True` subscriber runs on the UI thread. Every such subscriber
  receives the values in the order `publish` accepted them, whichever threads
  published.
- A publish on the UI thread, outside a drain, has reached every
  `dispatch=True` subscriber when `publish` returns. So has every value
  queued before it.
- A publish off the UI thread reaches the `dispatch=True` subscribers no
  later than the next tick.
- A queued value goes to the `dispatch=True` subscribers subscribed when the
  UI thread delivers it, not those subscribed when it was published.
- A value published while no `dispatch=True` subscriber exists never reaches
  one that subscribes later.
- A publish made while a drain runs is delivered by that drain, after the
  value in hand has reached every `dispatch=True` subscriber.
- A `dispatch=False` subscriber runs on the publishing thread, before
  `publish` returns. It takes no part in the queue.
- The `Topic` holds a subscriber weakly wherever the callable takes a weak
  reference. The `Disposable` holds a bound method weakly. It holds any other
  callable strongly.
- The dispose closure holds the `Topic` under the name `self`. It holds the
  subscriber under the name `callback`. The leak check reads both by those
  names. It resolves a `WeakMethod` it finds there.
- A bound method is not called while its owner answers `_is_listening()`
  false. The answer is read per call, not per publish.
- Every promise in this list about reaching a subscriber holds for the
  subscribers that are called.
- A skipped value never reaches that subscriber. The subscription stays.
- Only a bound method whose owner is a `Listener` is asked. A function, a
  lambda and a method of any other object are called unasked.
- A widget answers `_is_listening()` true from the start of `mount()` to the
  end of `unmount()`. A ViewModel answers it true while it is active
  ([VIEW_MODEL.md](VIEW_MODEL.md)).
- The owner of a `dispatch=False` subscriber is asked on the publishing
  thread.
- `notify_all()` asks a `Listener` only when a `Topic` calls it.
- `topic.py`, `_notify.py` and `protocols.py` import nothing from
  `nuiitivet.widgeting`.
- The leak check exempts a `Listener`'s bound method left subscribed to a
  `Topic`.
- The leak check holds a `Topic`'s `Disposable` weakly wherever the `Topic`
  holds the subscriber weakly. It keeps no `Topic` subscriber alive.
- Each entry of `Topic._subscribers` holds its subscriber under `ref`. The
  `ref` is a `weakref.ref` exactly when the hold is weak. The leak check reads
  it there.
- `batch()` does not defer a publish.
