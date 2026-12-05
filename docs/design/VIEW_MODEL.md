# ViewModel

## The ViewModel

A ViewModel is app state and logic kept outside the widget that shows it.
The widget whose `__init__` creates a ViewModel is its owner. The ViewModel
is active from the owner's mount to the stop that follows the owner's
unmount. While it is not active, a `State` calls neither its methods nor a
callable subscribed while its `__init__` ran. A `Topic` calls none of its
methods. What its start functions acquired has been given back, and their
tasks cancelled.

### Structure

```mermaid
flowchart LR
    app[app code]
    vm[widgeting/view_model.py]
    held[widgeting/held_subscription.py]
    lifecycle[widgeting/widget_lifecycle.py]
    callbacks[widgeting/callbacks.py]
    protocols[observable/protocols.py]
    contexts[observable/contexts.py]
    topic[observable/topic.py]
    notify[observable/_notify.py]
    nodes[observable/value.py · observable/computed.py · observable/equality.py]
    probe[common/call_probe.py]
    window[runtime/window.py]
    action[_interaction/action.py]
    support[testing/_support.py]
    leaks[testing/_leaks.py]
    snapshot[dev/snapshot.py]

    app -- "ViewModel(), in a widget's __init__ · while_active(start)" --> vm
    app -- "state.subscribe(callback)" --> protocols
    app -- "topic.subscribe(method)" --> topic
    vm -- "__init__() · start() · the undo it returned" --> app
    vm -- "a weak reference · _add_pre_mount_hook · _add_unmount_hook · _app · itself, onto a list it keeps on the owner" --> lifecycle
    lifecycle -- "the pre-mount hook · the unmount hook, at each mount and each unmount" --> vm
    vm -- "the mark, set around __init__" --> contexts
    protocols -- "the mark, read in subscribe" --> contexts
    protocols -- "_hold_subscription(state, callback)" --> vm
    protocols -- "_hold_subscription(state, method), for a widget's method" --> lifecycle
    vm -- "hold() · attach(vm) · detach()" --> held
    held -- "_attach(callback) · dispose() · OwnedSubscription" --> protocols
    held -- "notify_all(the callback, the current value)" --> notify
    topic -- "notify_all(the subscribers, value, ask_listeners=True)" --> notify
    notify -- "_is_listening()" --> vm
    notify -- "the callback(value)" --> app
    held -- "_compare · values_equal(compare, seen, current)" --> nodes
    vm -- "schedule_handler(start, coroutine) · report_contained(exc)" --> callbacks
    vm -- "call_probe(), around start()" --> probe
    window -- "flush_view_model_stops()" --> vm
    action -- "flush_view_model_stops()" --> vm
    support -- "flush_view_model_stops()" --> vm
    support -- "the teardown hooks, after the flush" --> leaks
    leaks -- "isinstance(disposable, OwnedSubscription)" --> protocols
    snapshot -- "view_models_of(widget)" --> vm

    classDef endpoint fill:none
    class app,held,lifecycle,callbacks,protocols,contexts,topic,notify,nodes,probe,window,action,support,leaks,snapshot endpoint
```

| Module | Role |
| --- | --- |
| app code | subclasses `ViewModel`, creates it in a widget's `__init__`, registers start functions, subscribes to a `State` or a `Topic` |
| `widgeting/view_model.py` | `ViewModel`: finds the owner, keeps the start functions and the held subscriptions, starts and stops; queues the stop of an unmounted owner and flushes the queue; lists a widget's ViewModels |
| `widgeting/held_subscription.py` | `HeldSubscription`: one held subscription, attached and detached, called with the value it missed; a widget holds its own the same way ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/widget_lifecycle.py` | `LifecycleHostMixin`, the base of the owner: runs its pre-mount hooks and unmount hooks; carries its `_app` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/callbacks.py` | starts a coroutine as a task; hands a contained exception to the listening sinks ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `observable/protocols.py` | `StateBase.subscribe` hands a subscription to a `SubscriptionOwner`, what a `ViewModel` and a widget are to the observable graph; defines `OwnedSubscription`, the handle of a held subscription, and `Listener`, the owner a `Topic` asks through `_is_listening()` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `observable/contexts.py` | keeps the mark: the ViewModel whose `__init__` is running on the thread |
| `observable/topic.py` | `Topic`, which delivers a publish through `notify_all()` |
| `observable/_notify.py` | `notify_all()`: asks a `Listener` before a `Topic` calls its method; carries the value a held subscription missed to its callback |
| `observable/value.py`, `observable/computed.py`, `observable/equality.py` | `State` and `ComputedState`, each with its `compare`; `values_equal()`, which decides by a `compare` or by `==` whether a value is a change |
| `common/call_probe.py` | holds the probe a dev session times a start function through ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `runtime/window.py` | flushes the pending stops as the last step of a frame start, and after it unmounts a root ([APP_WINDOW.md](APP_WINDOW.md)) |
| `_interaction/action.py` | `settle`: flushes the pending stops in each pass that stands in for a frame start ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `testing/_support.py` | flushes the pending stops when a harness closes, then runs the teardown hooks |
| `testing/_leaks.py` | the leak check, run as a teardown hook: counts no `OwnedSubscription` as a leak |
| `dev/snapshot.py` | copies the `State` values of a widget's ViewModels into the tree a reload builds ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Sequence

#### A ViewModel is created

```mermaid
sequenceDiagram
    participant A as app code
    participant V as widgeting/view_model.py
    participant H as widgeting/held_subscription.py
    participant L as widgeting/widget_lifecycle.py
    participant C as observable/contexts.py
    participant P as observable/protocols.py

    A->>V: ViewModel()
    V->>V: walk the call stack to the nearest widget __init__, or to a mount
    alt a widget's __init__ came first
        V->>L: _add_pre_mount_hook · _add_unmount_hook
        Note over V: owned, not active
    else a mount came first, or neither is on the stack
        Note over V: no owner, active
    end
    V->>C: the mark = this ViewModel
    V->>A: __init__()
    A->>P: state.subscribe(callback)
    alt the callback is a bound method of a ViewModel
        P->>V: _hold_subscription(state, callback), on that ViewModel
    else the callback is a bound method of a widget
        P->>L: _hold_subscription(state, callback), on that widget
    else any other callable
        P->>C: read the mark
        alt the mark is set and the callback is none of the observable graph's own edges
            P->>V: _hold_subscription(state, callback), on the marked ViewModel
        else the mark is unset, or the callback is one of those edges
            P->>P: _attach(callback)
        end
    end
    opt a ViewModel took the subscription
        V->>H: hold()
        opt the ViewModel is active
            H->>P: _attach(callback)
        end
        H-->>V: OwnedSubscription
        V-->>P: OwnedSubscription
    end
    P-->>A: the handle
    V->>C: the mark = what it was
```

#### The owner mounts and unmounts

```mermaid
sequenceDiagram
    participant L as widgeting/widget_lifecycle.py
    participant V as widgeting/view_model.py
    participant H as widgeting/held_subscription.py
    participant P as observable/protocols.py
    participant N as observable/_notify.py
    participant A as app code
    participant W as runtime/window.py

    L->>V: the pre-mount hook, ahead of on_mount
    Note over V: active
    loop each held subscription
        V->>H: attach(vm)
        H->>P: _attach(callback)
        opt the value differs from the one the callback last saw
            H->>N: notify_all(the callback, the current value)
            N->>A: callback(the current value)
        end
    end
    V->>A: start(), each in the order registered
    A-->>V: the undo
    Note over L: on_mount, build(), the children mount
    L->>V: the unmount hook, once the children have unmounted
    alt the owner has an _app
        V->>V: queue the stop
        W->>V: flush_view_model_stops(), the last step of a frame start
    else the owner has no _app
        Note over V: the stop runs in the hook
    end
    Note over V: not active
    V->>H: detach(), each held subscription
    H->>P: dispose()
    V->>A: each undo, the last first
```

#### A rebuild takes the owner out and puts it back

```mermaid
sequenceDiagram
    participant W as runtime/window.py
    participant L as widgeting/widget_lifecycle.py
    participant V as widgeting/view_model.py

    Note over W,L: a frame start runs a parent's rebuild
    L->>V: the unmount hook
    V->>V: queue the stop
    Note over L: the same rebuild mounts the owner again
    L->>V: the pre-mount hook
    V->>V: take the stop out of the queue
    W->>V: flush_view_model_stops(), the last step of the frame start
    Note over V: nothing queued, active throughout
```

### Promises

- The owner is the widget whose `__init__` is nearest on the call stack when
  the ViewModel is created, with no `mount` nearer.
- Any other ViewModel has no owner.
- The owner holds the ViewModel through its pre-mount hook, its unmount
  hook and its list of ViewModels. The ViewModel holds the owner weakly.
- The owner's list holds its ViewModels in the order they were created.
- A ViewModel with an owner becomes active in the owner's `mount`, ahead of
  `on_mount`.
- An unmount of an owner that has an `_app` queues the stop. The ViewModel
  stays active until the flush runs it.
- An owner mounted again ahead of the flush takes the stop out of the queue.
  No start and no stop run.
- An owner with no `_app` stops its ViewModel in the unmount hook.
- The flush follows every rebuild of each frame start, and of each `settle`
  pass that stands in for one. It is the last step of a frame start.
- No ViewModel with an owner in a closed window's tree, or in a one-shot
  render's tree, is active once the close or the render returns.
- No ViewModel with an owner in a reload's old tree is active when the new
  tree mounts.
- No ViewModel with an owner in a harness's tree is active when its teardown
  hooks run.
- A ViewModel that is not active answers `_is_listening()` false.
- No held subscription of a ViewModel that is not active is attached to its
  `State`.
- `StateBase.subscribe` hands over a subscription whose callback is a bound
  method of a `SubscriptionOwner`. It hands any other one made while the mark
  is set to the marked ViewModel, unless the callback is one of the observable
  graph's own edges. It attaches every other subscription at once.
- The mark is set on the thread that runs a ViewModel's `__init__`, for the
  length of the `__init__`. A task started meanwhile does not carry it.
- `Topic.subscribe` does not read the mark. A `Topic` asks a `Listener`
  before it calls one of the `Listener`'s bound methods. It calls any other
  callable without asking.
- When a held subscription is attached, its callback is called once if the
  `State`'s value differs from the value at the detach, or at the `subscribe`
  for a first attach. The comparison is the `State`'s `compare`, or `==`
  without one.
- A start function that raises when it is called, or an undo that raises, is
  reported through `report_contained`.
- The leak check counts no `OwnedSubscription`.
- `observable/` reaches a ViewModel as a `SubscriptionOwner` and as a
  `Listener`, never as a `ViewModel`.
