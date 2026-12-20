# Observable

## Overview

The observables let code follow what changes: a value in a `State`, or an
event in a `Topic`.

### Structure

The roles of the observables, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    owners[the subscription owners]
    runners[the runners]
    tasks[the task start]
    thread[the UI thread]
    subgraph O[the observables]
        nodes[the States and the Topic]
        batching["observable/<br>batching.py"]
        clock[the clock]
    end

    nodes <--> batching
    nodes & batching --> clock

    callers --> O
    owners & runners & tasks <--> O
    O --> thread

    classDef endpoint fill:none
    class callers,owners,runners,tasks,thread endpoint
```

| Box | Role |
| --- | --- |
| the States and the Topic | a value or an event that hands each value or event to the callbacks subscribed to it: the `State` in `observable/value.py`, the derivations in `observable/computed.py` and `observable/combine.py`, the operators in `observable/wrapper.py`, `observable/filtered.py`, `observable/scanned.py`, `observable/timed.py` and `observable/switched.py`, the `Topic` in `observable/topic.py`, and the subscription, the delivery and the compare they share in `observable/protocols.py`, `observable/_notify.py` and `observable/equality.py` |
| `observable/batching.py` | `batch()`, which holds back the derivations the `State` writes inside it reach until the outermost batch exits |
| the clock | the installed clock every timer and every move to the UI thread is scheduled on: `observable/runtime.py` and `observable/clocks.py` |
| the callers | the app's own code and the framework's code that reads, writes or subscribes to a `State`, publishes to a `Topic`, opens a batch, schedules on the clock or sets a `CancelToken`, such as `runtime/window.py`, `animation/animatable.py` and `remote/function.py` ([APP_WINDOW.md](APP_WINDOW.md), [ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md), [WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the subscription owners | a widget or a ViewModel, which takes over a subscription made with its method, and the `HeldSubscription` it attaches while it listens: `widgeting/widget_lifecycle.py`, `widgeting/view_model.py` and `widgeting/held_subscription.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [VIEW_MODEL.md](VIEW_MODEL.md)) |
| the runners | what installs, or is installed as, the clock, the leak tracker, the call probe or the write listener the observables call while the app, a test or a dev session runs: `backends/pyglet/runner.py`, `backends/pyglet/event_loop.py`, `backends/web/runner.py`, `backends/web/clock.py`, `testing/plugin.py`, `testing/_support.py`, `testing/clock.py`, `testing/_leaks.py`, `dev/restart.py`, `dev/slow_calls.py` and `common/call_probe.py` ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WEB_TARGET.md](WEB_TARGET.md), [TESTING.md](TESTING.md), [HOT_RELOAD.md](HOT_RELOAD.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the task start | the one place a task of the framework is born: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the UI thread | the one answer to whether code runs on the UI thread: `runtime/threading.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |

### Rules

- No module imports `clock` from `observable/runtime.py` by name.
- No State's `__del__` calls the clock.
- `_StateValue`, `ComputedState` and `SourceSubscribingState` define the
  same operators.
- The dispose closure of each `Disposable` that a State's `_attach` or
  `Topic.subscribe` returns holds the State or the `Topic` as `self`.
- That closure holds the callback, or a weak reference to it, as `cb` or
  `callback`.
- Outside a function body and a `TYPE_CHECKING` block, `observable/`
  imports nothing from outside itself but `common/` and
  `runtime/threading.py`.
- `observable/topic.py`, `observable/_notify.py` and
  `observable/protocols.py` import nothing from `widgeting/`, not even
  inside a function.

## The States and the Topic

The States and the Topic hand each value or event to the callbacks
subscribed to them.

### Structure

The modules of the States and the Topic that the rules bind, and what
passes between them.

```mermaid
flowchart LR
    owners[the subscription owners]
    subgraph N[the States and the Topic]
        value["observable/<br>value.py"]
        computed["observable/<br>computed.py"]
        wrapper["observable/<br>wrapper.py"]
        topic["observable/<br>topic.py"]
        notify["observable/<br>_notify.py"]
        equality["observable/<br>equality.py"]
    end

    value & computed & wrapper & topic -- "hand on each value or event" --> notify
    value & computed -- "ask whether a value is a change" --> equality
    computed -- "subscribes, held weakly, to what its run read" --> value & wrapper
    wrapper -- "subscribes, held weakly, to its source" --> value & computed
    owners -- "hand on a value missed while detached, if it changed" --> N

    classDef endpoint fill:none
    class owners endpoint
```

| Box | Role |
| --- | --- |
| `observable/value.py` | `State`, the value the app writes, and the `_StateValue` it gives each instance |
| `observable/computed.py` | `ComputedState`, a value derived from the States its function reads |
| `observable/wrapper.py` | `SourceSubscribingState`, the base of every operator, a State that emits what it makes of one source's values |
| `observable/topic.py` | `Topic`, which hands each published event to its subscribers |
| `observable/_notify.py` | `notify_all()`, the one loop that hands a value to each subscriber |
| `observable/equality.py` | `values_equal()`, which decides whether a new value is a change |
| the subscription owners | a widget or a ViewModel, which takes over a subscription made with its method, and the `HeldSubscription` it attaches while it listens (Overview) |

### Rules

- Every State, the `Topic` and `HeldSubscription` hand a value to a
  subscriber through `notify_all()`.
- A State or a `HeldSubscription` that compares two values of a State
  compares them through `values_equal()`.
- The subscription of a `ComputedState` or a `SourceSubscribingState` to a
  State it follows carries `mark_internal_subscription`.
- That subscription holds the `ComputedState` or the
  `SourceSubscribingState` by a weak reference.
