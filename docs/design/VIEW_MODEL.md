# ViewModel

## ViewModel

A ViewModel holds an app's state and logic outside the widget that shows it.
A ViewModel created in a widget's constructor is active while that widget is
mounted.

### Structure

The roles around a ViewModel, and who reaches whom.

```mermaid
flowchart LR
    code[the app's code]
    states[observable/]
    frame[the frame]
    reload[the hot reload]
    mount[the mount]
    subs[the subscriptions]
    tasks[the task start]
    dev[the dev session]
    subgraph V[a ViewModel]
        viewmodel["widgeting/<br>view_model.py"]
    end

    code --> V
    states <--> V
    frame <--> V
    reload --> V
    V --> mount & subs & tasks & dev

    classDef endpoint fill:none
    class code,states,frame,reload,mount,subs,tasks,dev endpoint
```

| Box | Role |
| --- | --- |
| `widgeting/view_model.py` | `ViewModel`, a `SubscriptionOwner` that listens while it is active, with the stops its owner's unmount left pending |
| the app's code | the app's own code, which creates its ViewModels in its widgets' constructors and gives them their start functions |
| `observable/` | the `State`s and the `Topic`s the app subscribes to, which hand a ViewModel each subscription made with its method or while its constructor runs, and ask it whether it listens: `observable/protocols.py`, `observable/_notify.py` and `observable/contexts.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the frame | what hosts the widget tree and brings it up to date at each frame, or in a pass run in place of one: `runtime/window.py`, `testing/mount.py`, `testing/harness.py`, `testing/_support.py`, `_interaction/action.py` and `widgeting/frame_start.py` ([APP_WINDOW.md](APP_WINDOW.md), [TESTING.md](TESTING.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the hot reload | the reload that brings a widget's ViewModels to the re-executed code, copying their `State` values and folding their classes: `dev/snapshot.py` and `dev/fold.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the mount | how the owner enters and leaves the widget tree, which runs the hooks a ViewModel registers on it: `widgeting/widget_lifecycle.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the subscriptions | a subscription the ViewModel holds, attached while it listens: `widgeting/held_subscription.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the task start | the one place the framework starts an app's coroutine as a task, its failure contained: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the dev session | the slot a dev session's slow-call reporter sits in, which times each start function: `common/call_probe.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |

### Rules

- Code that unmounts the root a window or a harness mounted runs
  `flush_view_model_stops()` before it returns.
- A ViewModel holds its owner by a weak reference.
- `_ViewModelMeta` writes nothing into a class it creates beyond what
  `ABCMeta` writes.
- `_constructing.owner` of `observable/contexts.py` is written by
  `_ViewModelMeta` alone.
