# Hot Reload

## Hot Reload

The hot reload brings a saved edit into the app running on the desktop,
and the screen keeps its values and its screens. A restart carries the
screen into a new process.

### Structure

The roles of the hot reload, and who reaches whom.

```mermaid
flowchart LR
    code[the app's code]
    app[the app and its windows]
    tools[the dev tools]
    rest[the rest of the framework]
    interp[the interpreter]
    devdir[the dev directory]
    subgraph H[the hot reload]
        runner[the dev runner]
        reload[the reload]
        carry[the carry]
    end

    runner --> reload
    runner --> carry
    reload <--> carry

    H --> code
    app <--> H
    tools <--> H
    H --> rest
    H --> interp
    H --> devdir

    classDef endpoint fill:none
    class code,app,tools,rest,interp,devdir endpoint
```

| Box | Role |
| --- | --- |
| the dev runner | the command `python -m nuiitivet.dev run`, which calls the app's entry function once and drives its loop: `dev/__main__.py`, `dev/loader.py` and `dev/session.py` |
| the reload | what turns each save into rebuilt windows, from the poll on the watcher's thread to the rebuild on the UI thread: `dev/watcher.py`, `dev/controller.py`, `dev/reloader.py`, `dev/patcher.py`, `dev/fold.py`, `dev/startup_calls.py` and `dev/error_overlay.py` |
| the carry | the carry of what the screen holds from the old tree to the new one, or into a new process: `dev/snapshot.py`, `dev/navigation_snapshot.py`, `dev/overlay_snapshot.py` and `dev/restart.py` |
| the app's code | the app's modules, which the dev runner imports and the reload applies each save to: its entry function, its root factory, its classes and its functions |
| the app and its windows | the app on the desktop, which the dev runner drives and the reload rebuilds: `runtime/app.py`, `runtime/window.py`, `backends/pyglet/runner.py` and pyglet's clock ([APP_WINDOW.md](APP_WINDOW.md)) |
| the dev tools | the dev bridge and the dev modes, which ask for a reload, a snapshot or a restart and hear of each reload, such as `dev/bridge.py`, `dev/journal.py` and `dev/layout_edit_mode.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md), [DEV_MODES.md](DEV_MODES.md)) |
| the rest of the framework | the framework's other code that the reload and the carry call or register with, such as `observable/value.py`, `navigation/navigator.py` and `remote/worker.py` ([OBSERVABLE.md](OBSERVABLE.md), [NAVIGATION.md](NAVIGATION.md), [WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the interpreter | CPython's collector, which lists the living objects, and `sys.monitoring`, or `sys.setprofile` where it is missing, which tells of each function that starts |
| the dev directory | the dev runner's directory under the discovery root: `.nuiitivet/` |

### Rules

- Only `dev/__main__.py` calls the entry function, once per process.
- No method of `_StateValue` reads or writes `_value` or `_subs` but
  `__init__`, `value`, `_apply`, `_latest_value`, `_attach` and the methods
  `_apply` calls.
- A framework class the app subclasses has a metaclass in
  `_FOLDABLE_METACLASSES` of `dev/fold.py`.
- A framework class the app subclasses defines no `__init_subclass__`.
- Each search of the heap through `gc` in `dev/` runs inside `_thawed()` of
  `dev/patcher.py`.
- The reload calls `record_edit` of `dev/source.py` for each module it
  gives a new text, before it changes any code of that module.
- When the reload counts the objects of the old classes, no module of
  `dev/` holds an object of the old tree.
- In a start that restores, `dev/__main__.py` starts the bridge only after
  the restore has finished.
