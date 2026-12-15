# Hot Reload

A save rebuilds each window's content from its factories in the running
process. The window, its OS window and its GL context stay. A `State` the
new tree holds at the same path gets a copy of the old value. A restart
carries the screen into a new process. The dev bridge that drives the app is
in [DEV_BRIDGE.md](DEV_BRIDGE.md). The layout edit that lands through a reload is in
[DEV_MODES.md](DEV_MODES.md).

## Overview

### Structure

```mermaid
flowchart LR
    runner[The Runner]
    controller[The Controller]
    reloader[The Reloader]
    snapshots[The Snapshots]
    restart[The Restart]
    window["runtime/<br>window.py"]
    tree[the widget tree]

    runner -- "HotReloadController()<br>install()<br>shutdown()" --> controller
    runner -- "Restarter()<br>HandlerWrites()" --> restart
    controller -- "track()<br>reload()<br>last<br>LivingObjects()<br>DeferredEdits()<br>report()<br>count_instances()" --> reloader
    controller -- "snapshot_states()<br>restoring_at_mount()<br>restore_states()<br>forward_old_states()<br>snapshot_navigation()<br>restore_navigation()<br>snapshot_overlay()<br>restore_overlay()<br>end_overlay_carry()" --> snapshots
    controller -- "_rebuild_content_root()<br>_commit_content_root()" --> window
    restart -- "snapshot_states()<br>restoring_roots_at_mount()<br>restore_states()" --> snapshots
    restart -- "_thawed()" --> reloader
    restart -- "main_window<br>width<br>height" --> window
    snapshots -- "_navigator<br>_overlay" --> window
    snapshots -- "children<br>built_child<br>key<br>_parent" --> tree

    classDef endpoint fill:none
    class window,tree endpoint
```

| Module | Role |
| --- | --- |
| The Runner | starts the app under the dev session and hands its windows to the controller |
| The Controller | turns a save into one reload: the rebuild, the commit, the report |
| The Reloader | applies a save to the user's modules; counts the instances of the classes it replaced |
| The Snapshots | copy what the old tree held into the new one |
| The Restart | writes the screen to disk for an agent, and restores it in the process a restart starts |
| `runtime/window.py` | builds a window's content root from its factories and commits it in place of the old one ([APP_WINDOW.md](APP_WINDOW.md)) |
| the widget tree | what is rebuilt and restored |

### Promises

- A reload, a snapshot and a restore change the tree only on the UI thread.

## The Runner

The runner imports the user's module, calls its entry function, `main()`
unless `--entry` names another, and takes the app from `App.run()`.

### Structure

```mermaid
flowchart LR
    main["dev/<br>__main__.py"]
    loader["dev/<br>loader.py"]
    session["dev/<br>session.py"]
    module[the user module]
    app["runtime/<br>app.py"]
    window["runtime/<br>window.py"]
    controller["dev/<br>controller.py"]
    startup["dev/<br>startup_calls.py"]
    restart["dev/<br>restart.py"]
    bridge["dev/<br>bridge.py"]

    main -- "set_dev_session()" --> session
    main -- "project_root_of()<br>load_app_module()<br>resolve_entry()<br>find_discovery_root()" --> loader
    loader -- "import" --> module
    main -- "main()" --> module
    module -- "App()<br>run()" --> app
    app -- "attach()" --> session
    app -- "_root_factory" --> window
    main -- "app<br>root_factory" --> session
    main -- "StartupCalls()<br>at_start()" --> startup
    main -- "HotReloadController()<br>install()<br>shutdown()" --> controller
    main -- "Restarter()<br>HandlerWrites()" --> restart
    main -- "DevBridge()<br>install()<br>start()<br>shutdown()" --> bridge

    classDef endpoint fill:none
    class module,app,window,controller,startup,restart,bridge endpoint
```

| Module | Role |
| --- | --- |
| `dev/__main__.py` | parses the command, sets the app's `sys.argv`, calls the entry function once, builds the controller and the bridge, drives the loop |
| `dev/loader.py` | turns the launch target into a real module name, puts the directory above its top package on `sys.path`, finds the entry and the discovery root |
| `dev/session.py` | the process-global `DevSession` the app attaches to |
| the user module | the app's own code, with its entry function |
| `runtime/app.py` | `App.run()` hands the app to the session when one is installed ([APP_WINDOW.md](APP_WINDOW.md)) |
| `runtime/window.py` | holds the root factory ([APP_WINDOW.md](APP_WINDOW.md)) |
| `dev/controller.py` | the reloads (The Controller) |
| `dev/startup_calls.py` | records the app's functions that run while the entry function runs (The Controller) |
| `dev/restart.py` | the snapshot file, its restore and the new runner (The Restart) |
| `dev/bridge.py` | the dev bridge ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |

### Sequence

#### The app starts under the runner

```mermaid
sequenceDiagram
    participant R as dev/__main__.py
    participant Lo as dev/loader.py
    participant M as the user module
    participant A as runtime/app.py
    participant S as dev/session.py
    participant St as dev/startup_calls.py
    participant Rs as dev/restart.py
    participant C as dev/controller.py

    R->>S: set_dev_session(DevSession())
    R->>R: sys.argv = the app's
    R->>Lo: load_app_module(target)
    Lo->>M: import under its real name
    R->>St: at_start(), around the entry function
    R->>M: main(), once
    M->>A: App(Window(content=factory)).run()
    A->>S: attach(app, factory), return without blocking
    R->>Rs: started(app), the windows open now
    R->>C: HotReloadController(main window, factory, entry function, startup calls)
    R->>C: install()
    R->>R: run the loop
```

### Promises

- The entry function runs once per process.
- The user's module is imported under its real name, never `__main__`.
- `sys.argv` is the app's from before the import to the end of the run.
- `App.run()` hands the app to the dev session when one is installed, and
  returns.

## The Controller

A save becomes a reload on the UI thread. Saves that land before the
controller's next UI tick make one reload.

### Structure

```mermaid
flowchart LR
    ctrl["dev/<br>controller.py"]
    watcher["dev/<br>watcher.py"]
    journal["dev/<br>journal.py"]
    error["dev/<br>error_overlay.py"]
    startup["dev/<br>startup_calls.py"]
    reloader["dev/<br>reloader.py"]
    patcher["dev/<br>patcher.py"]
    pool["remote/<br>worker.py"]
    window["runtime/<br>window.py"]
    snap["dev/<br>snapshot.py"]
    navsnap["dev/<br>navigation_snapshot.py"]
    ovsnap["dev/<br>overlay_snapshot.py"]
    comments["dev/<br>comments.py"]
    edits["dev/<br>source_edit.py"]
    jump["dev/<br>source_jump.py"]
    slow["dev/<br>slow_calls.py"]

    ctrl -- "start()<br>stop()<br>acknowledge()" --> watcher
    watcher -- "_watched_paths()<br>_request_reload()" --> ctrl
    ctrl -- "record_success()<br>record_error()" --> journal
    ctrl -- "show_reload_error()<br>clear_reload_error()" --> error
    ctrl -- "watch()<br>stop()" --> startup
    ctrl -- "track()<br>reload()<br>last" --> reloader
    ctrl -- "LivingObjects()<br>DeferredEdits()<br>report()<br>count_instances()" --> patcher
    ctrl -- "retire_pool()" --> pool
    ctrl -- "_rebuild_content_root()<br>_commit_content_root()<br>invalidate()<br>_hot_reload_inert<br>app" --> window
    ctrl -- "snapshot_states()<br>restoring_at_mount()<br>restore_states()<br>forward_old_states()" --> snap
    ctrl -- "snapshot_navigation()<br>restore_navigation()" --> navsnap
    ctrl -- "snapshot_overlay()<br>restore_overlay()<br>end_overlay_carry()" --> ovsnap
    ctrl -- "note_widgets()<br>restore()" --> comments
    ctrl -- "after_reload()<br>reload_failed()" --> edits
    ctrl -- "on_reload()" --> jump
    ctrl -- "paused()<br>reset()" --> slow

    classDef endpoint fill:none
    class reloader,patcher,pool,window,snap,navsnap,ovsnap,comments,edits,jump,slow endpoint
```

| Module | Role |
| --- | --- |
| `dev/controller.py` | holds the pending reload, runs it on the UI tick in order, reports it |
| `dev/watcher.py` | polls the user files' modification times on a background thread; takes a file the runner wrote itself as already seen |
| `dev/journal.py` | records every reload, success or failure |
| `dev/error_overlay.py` | the banner over the UI still running |
| `dev/startup_calls.py` | the app's functions that ran at the start; watches those a save rewrote until the reload ends |
| `dev/reloader.py` | applies the save to the user's modules (The Reloader) |
| `dev/patcher.py` | counts the old instances, finds the edits that do not run yet (The Reloader) |
| `remote/worker.py` | the worker pool the reload retires ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| `runtime/window.py` | rebuilds a window's content root from its factories and commits it ([APP_WINDOW.md](APP_WINDOW.md)) |
| `dev/snapshot.py` | the `State` values (The Snapshots) |
| `dev/navigation_snapshot.py` | the routes pushed as intents (The Snapshots) |
| `dev/overlay_snapshot.py` | the entries shown from an intent (The Snapshots) |
| `dev/comments.py` | the comment marks, matched back after a rebuild ([DEV_MODES.md](DEV_MODES.md)) |
| `dev/source_edit.py` | the pending layout edit, checked after a reload ([DEV_MODES.md](DEV_MODES.md)) |
| `dev/source_jump.py` | the source-jump list, closed after a rebuild ([DEV_MODES.md](DEV_MODES.md)) |
| `dev/slow_calls.py` | the slow-call reporter, paused for the reload, which then forgets what it reported ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |

### Sequence

#### A save becomes a reload

```mermaid
sequenceDiagram
    participant F as dev/watcher.py
    participant C as dev/controller.py
    participant Sl as dev/slow_calls.py
    participant Cm as dev/comments.py
    participant Sn as dev/snapshot.py
    participant N as dev/navigation_snapshot.py
    participant R as dev/reloader.py
    participant T as dev/patcher.py
    participant St as dev/startup_calls.py
    participant W as runtime/window.py
    participant O as dev/overlay_snapshot.py
    participant P as remote/worker.py
    participant L as dev/source_edit.py
    participant Sj as dev/source_jump.py
    participant E as dev/error_overlay.py
    participant J as dev/journal.py

    F->>C: _request_reload(), on the watcher thread
    C->>Sl: paused(), until the reload ends
    C->>Cm: note_widgets()
    C->>Sn: snapshot_states(the root)
    C->>N: snapshot_navigation()
    C->>R: reload(old_factory, before_apply)
    R->>C: before_apply(the classes whose __init__ the save changes)
    C->>T: LivingObjects(those classes)
    R-->>C: the modules patched and re-executed, the old classes replaced, the functions rewritten, the factory
    C->>St: watch(the functions rewritten), until the reload ends
    C->>T: DeferredEdits(the functions rewritten, the living objects)
    C->>Sl: reset()
    C->>P: retire_pool()
    C->>W: _rebuild_content_root(factory)
    alt the reload or the rebuild raised
        C->>T: count_instances(the old classes of the edited modules)
        C->>J: record_error(traceback, the count)
        C->>E: show_reload_error(traceback, the count as a hint)
        C->>L: reload_failed(traceback)
    else built
        C->>O: snapshot_overlay()
        C->>Sn: restoring_at_mount(the new root), until the navigation is restored
        C->>W: _commit_content_root: unmount the old tree, stop its ViewModels, mount the new
        C->>O: restore_overlay()
        C->>N: restore_navigation()
        C->>Sn: restore_states(), then forward_old_states()
        C->>O: end_overlay_carry(), whether or not a step above raised
        alt a step above raised
            C->>T: count_instances(the old classes of the edited modules)
            C->>J: record_error(traceback, the count)
            C->>E: show_reload_error(traceback, the count as a hint)
            C->>L: reload_failed(traceback)
        else restored
            C->>E: clear_reload_error()
            C->>W: each other window: snapshot, rebuild and commit from its own factory, restore
            C->>Cm: restore(each window's rebuilt root)
            C->>L: after_reload(roots)
            C->>Sj: on_reload(window), each window
            C->>C: drop the snapshots
            C->>T: count_instances(the old classes of the re-executed modules)
            C->>St: stop(): the watched functions that did not run
            C->>T: report(those) of the edits that do not run yet
            C->>J: record_success(the count, the edits that do not run yet)
        end
    end
    C->>St: stop(), when an error left it running
```

### Promises

- A reload rebuilds each window's content root from its root factory and its
  overlay factory. The window object stays.
- After the main window's commit and restores succeed, each other open
  window is rebuilt from its own root factory. A window whose rebuild raises
  keeps its tree. The other windows are still rebuilt.
- A window whose content or overlay is an instance is inert to a reload. The
  journal names it.
- A reload or a rebuild that raises leaves the previous tree on screen.
- An error from the commit, a restore or the forward that reaches the
  controller is reported like a reload that raised. The tree on screen is the
  one the commit left.
- The old tree's ViewModels stop ahead of the new tree's mount
  ([VIEW_MODEL.md](VIEW_MODEL.md)).
- The count of old instances covers the old classes a re-execution
  replaced. A widget is not counted.
- A successful reload's count holds no object that only the old tree or a
  snapshot kept.
- A failed reload's count covers only the re-executed modules whose own
  source changed.
- The report of an edit that does not run yet counts only the objects made
  before the save that are alive after the commit. A widget's `__init__`
  is not reported.
- An edited entry function is reported as ran at start. So is a function
  that ran at the start, when the save that rewrote it did not run it again
  before the report. A widget's method is not.
- The watcher's thread changes no module and no tree.

## The Reloader

The reloader applies a save to the user's modules.

### Structure

```mermaid
flowchart LR
    reloader["dev/<br>reloader.py"]
    patcher["dev/<br>patcher.py"]
    fold["dev/<br>fold.py"]
    ctrl["dev/<br>controller.py"]
    usermod[the user's module]
    pacer["runtime/<br>gc_pacing.py"]
    collector[gc]

    ctrl -- "track()<br>reload()<br>last" --> reloader
    reloader -- "before_apply()" --> ctrl
    ctrl -- "count_instances()<br>LivingObjects()<br>DeferredEdits()<br>report()" --> patcher
    reloader -- "patch_bodies()<br>runs_source()<br>changed_constructors()" --> patcher
    patcher -- "__code__" --> usermod
    reloader -- "reexecute()" --> fold
    fold -- "exec()" --> usermod
    usermod -- "__nuiitivet_fold__()" --> fold
    patcher -- "heap_frozen()" --> pacer
    pacer -- "freeze()<br>unfreeze()" --> collector
    patcher -- "unfreeze()<br>collect()<br>get_objects()<br>freeze()" --> collector

    classDef endpoint fill:none
    class ctrl,usermod,pacer,collector endpoint
```

| Module | Role |
| --- | --- |
| `dev/reloader.py` | decides which modules are the user's, keeps the source each one ran with, has the saved ones patched or re-executed, picks the importers to re-execute, re-fetches the factory |
| `dev/patcher.py` | gives living functions the code of an edited source; counts the living instances of classes; finds the functions whose new code does not run yet |
| `dev/fold.py` | re-executes a module in its namespace; folds each new class and function into the living object that can stand for it |
| `dev/controller.py` | asks for the reload and for the count (The Controller) |
| the user's module | the code patched or re-executed, which calls the fold after each class and def statement outside a class or function body |
| `runtime/gc_pacing.py` | `GcPacer` freezes the heap after the first frame; `heap_frozen()` says whether it has ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `gc` | the collector's heap |

### Sequence

#### A saved module is patched or re-executed

```mermaid
sequenceDiagram
    participant C as dev/controller.py
    participant R as dev/reloader.py
    participant T as dev/patcher.py
    participant F as dev/fold.py
    participant P as runtime/gc_pacing.py
    participant G as gc

    C->>R: reload(old_factory, before_apply)
    R->>R: read each user module's file
    R->>T: runs_source(module, its file), for a module with no source on record
    R->>R: compile each changed user module
    R->>T: changed_constructors(each changed module)
    R->>C: before_apply(the classes whose __init__ changes)
    loop each changed module that differs only inside def bodies
        R->>T: patch_bodies(module, the source it ran with, the saved source)
        T->>P: heap_frozen()
        T->>G: unfreeze(), get_objects(), then freeze() when the GC pacer had frozen the heap
        alt every living function fits its new code
            T-->>R: the functions took the new code
        else refused
            T-->>R: Unpatchable, no function changed
        end
    end
    loop the other changed modules and the refused ones, with each importer that may hold a changed object, each after the modules it imports
        R->>F: reexecute(module, the source it ran with, the saved source, replaced)
        F-->>R: the names whose object changed, the old classes replaced, the functions rewritten
    end
    R-->>C: patched, re-executed, the old classes replaced, the functions rewritten, the factory
```

### Promises

- Only the user's modules are patched or re-executed. The framework's own
  modules never are.
- A save whose file does not compile changes no module.
- A module imported after startup is on record by the watcher's next poll.
  Its file is the source on record only when the module runs that file.
- A saved module that differs from the source on record only inside def
  bodies is patched. Every living function whose def keeps its name, and its
  order among the defs of that name in the same enclosing def, takes the new
  code.
- A module whose functions do not run the source on record is never patched.
- Any other saved module is re-executed. A module the patcher refuses is
  re-executed.
- A user module that may hold an object a re-execution of `m` changed is
  re-executed after `m`: one that binds such an object with
  `from m import NAME`, one that binds it with `from m import *` when a
  public name changed, or one that imports `m` whole. No other module is
  re-executed.
- A class the fold keeps is one object for the statements after its own,
  for every importer and for every living instance.
- A function the fold keeps is one object for every holder, and runs the
  new code.
- The functions rewritten are every living function that took new code,
  patched or kept by the fold, each with the code it ran before.
- The old classes replaced are the ones a new class took the place of. A
  class the fold kept is never among them.
- When the patcher returns, the heap is frozen exactly when the GC pacer had
  frozen it.
- The factory is re-fetched by name from its module. A lambda or a local
  function is kept.

## The Snapshots

The new tree starts with fresh `State`s, a fresh navigator and a fresh
overlay. The snapshots carry into it what the old tree held: the `State`
values by structural path, the routes pushed as intents, and the overlay
entries shown from an intent. Work the old tree started, such as an awaited
dialog, still holds the old `State`s and the old handles. The replay of the
routes is in [NAVIGATION.md](NAVIGATION.md).

### Structure

```mermaid
flowchart LR
    snap["dev/<br>snapshot.py"]
    navsnap["dev/<br>navigation_snapshot.py"]
    ovsnap["dev/<br>overlay_snapshot.py"]
    ctrl["dev/<br>controller.py"]
    window["runtime/<br>window.py"]
    tree[the widget tree]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    vm["widgeting/<br>view_model.py"]
    value["observable/<br>value.py"]
    navigator["navigation/<br>navigator.py"]
    overlay["overlay/<br>overlay.py"]
    moverlay["material/<br>overlay.py"]

    ctrl -- "snapshot_states()<br>restoring_at_mount()<br>restore_states()<br>forward_old_states()" --> snap
    ctrl -- "snapshot_navigation()<br>restore_navigation()" --> navsnap
    ctrl -- "snapshot_overlay()<br>restore_overlay()<br>end_overlay_carry()" --> ovsnap
    snap -- "children<br>built_child<br>key<br>_parent" --> tree
    snap -- "set_mount_listener()" --> lifecycle
    lifecycle -- "write()" --> snap
    snap -- "view_models_of()" --> vm
    snap -- "value<br>_value<br>_storage_name()<br>_attach()<br>_subs<br>_notify_subs()<br>__class__<br>__dict__" --> value
    navsnap -- "_navigator" --> window
    ovsnap -- "_overlay" --> window
    navsnap -- "snapshot_stack()<br>restore_stack()" --> navigator
    ovsnap -- "snapshot_stack()<br>restore_stack()<br>end_carry()" --> overlay
    moverlay -- "_record_for_restore()" --> overlay
    overlay -- "replay()" --> moverlay

    classDef endpoint fill:none
    class ctrl,window,tree,lifecycle,vm,value,navigator,overlay,moverlay endpoint
```

| Module | Role |
| --- | --- |
| `dev/snapshot.py` | walks the tree by structural path, copies the value of every mutable `State` a widget or a ViewModel of that widget holds, writes it back at the same path, turns each old `State` into one that forwards to the new `State` at its path; for a restored start, writes each root mounted with no parent by its order of mount and its class name, asking the caller before each write |
| `dev/navigation_snapshot.py` | reads the route log before the reload, replays it after the commit |
| `dev/overlay_snapshot.py` | reads the entry records after the rebuild, shows them again after the commit, ends the carry when the reload ends |
| `dev/controller.py` | takes and restores the snapshots (The Controller) |
| `runtime/window.py` | holds the window's navigator and overlay ([APP_WINDOW.md](APP_WINDOW.md)) |
| the widget tree | what the walk reads: `children`, `built_child`, `key`, and `_parent` for a widget that is mounting (`widgeting/`) |
| `widgeting/widget_lifecycle.py` | calls the mount listener with each widget as its mount begins ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/view_model.py` | lists the ViewModels a widget owns ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| `observable/value.py` | `State`, which a class body declares and which is created for an instance at its first read; `_StateValue`, whose `value`, `_apply`, `_latest_value` and `_attach` a forwarding `State` overrides ([OBSERVABLE.md](OBSERVABLE.md)) |
| `navigation/navigator.py` | keeps the route log and replays it ([NAVIGATION.md](NAVIGATION.md)) |
| `overlay/overlay.py` | keeps the entry records, replays them, hands the old handle to the new entry ([OVERLAY.md](OVERLAY.md)) |
| `material/overlay.py` | records the overlay entries its shortcuts show from an intent, and shows them again on a replay ([OVERLAY.md](OVERLAY.md)) |

### Sequence

#### A widget's values are written as its mount begins

```mermaid
sequenceDiagram
    participant C as dev/controller.py
    participant S as dev/snapshot.py
    participant L as widgeting/widget_lifecycle.py
    participant V as widgeting/view_model.py
    participant T as the widget tree

    C->>S: restoring_at_mount(the new root, the snapshot)
    S->>L: set_mount_listener(write)
    Note over C,T: the commit mounts the new tree, the restores mount each overlay entry and each route
    loop each widget, as its mount begins
        L->>S: write(widget)
        S->>T: the path, up the parents to the new root
        alt the path is found
            S->>V: view_models_of(widget)
            S->>T: create the States their class bodies declare
            S->>T: the ViewModels' values, then the widget's
        else the parents do not lead to the new root
            Note over S: nothing is written
        end
        Note over L,T: the pre-mount hooks start the ViewModels, then on_mount and build() run
    end
    C->>S: the block ends
    S->>L: set_mount_listener(the listener it replaced)
    C->>S: restore_states(the root, the snapshot, what was written)
    S->>T: the ViewModels' values, then the widgets', but for a State written at a mount
```

#### An awaited entry survives a reload

```mermaid
sequenceDiagram
    participant C as dev/controller.py
    participant OS as dev/overlay_snapshot.py
    participant O as overlay/overlay.py
    participant W as runtime/window.py

    C->>OS: snapshot_overlay()
    OS->>O: snapshot_stack(), on the old overlay
    Note over O: the returned entries are carried
    C->>W: _commit_content_root, which unmounts the old overlay
    Note over O: a carried entry settles nothing as it goes
    C->>OS: restore_overlay(records)
    OS->>O: restore_stack(records), on the new overlay, bottom to top
    loop each record
        alt the intent still resolves
            O->>O: replay(overlay, intent), a new entry that takes over the old handle's outcome
        else the intent no longer resolves
            O->>O: the old handle completes with DISPOSED
        end
    end
    C->>OS: end_overlay_carry(records), whether the reload succeeded or failed
    OS->>O: end_carry(records, the window's overlay)
    loop each record no new entry took over
        alt its overlay is the window's and its entry is still open
            O->>O: unmark the entry
        else
            O->>O: the handle completes with DISPOSED
        end
    end
```

### Promises

- A `State`'s value is copied into the `State` at the same path. The `State`
  object is not carried.
- An old `State` the new tree does not hold forwards to the `State` at its
  path in the new tree, when that path has a match: its reads, its writes
  and its subscriptions. Whoever holds the old `State` reaches the new one.
- A `State` reads and writes its value and takes a subscriber only through
  `value`, `_apply`, `_latest_value` and `_attach`.
- A widget's `key` and its type identify it for the restore. A keyless
  widget is identified by its position and its type.
- A ViewModel is identified by its owner's path, its place among the
  owner's ViewModels and its class name.
- A path with no match in the new tree leaves that `State` at its initial
  value.
- Only a mutable `State` held as an instance attribute is restored: by a
  widget in the tree, or by a ViewModel such a widget owns.
- The snapshot's mount listener is set only while a reload commits a
  window's tree and restores its overlay and its navigation, or while a
  restored start runs the entry function and shows its routes and dialogs.
- A widget's values are written as its mount begins. Its ViewModels' values
  are written ahead of its own. None of its ViewModels has started. Neither
  its `on_mount` nor its `build()` has run.
- When the snapshot holds a value at its path, a `State` declared in a
  class body is created before its holder is written at a mount.
- A widget is written at its mount only when its parents lead to the new
  root. Each parent lists it among its children, or holds it as its built
  child.
- A `State` written at a mount is not written again. What a ViewModel's
  start, `on_mount` or `build()` wrote to it afterwards stays.
- A `State` not written at a mount is written after the commit and the
  restores that mount widgets. The ViewModels' values are written ahead of
  the widgets'.
- A route's intent is matched by its type's module and qualified name. An
  overlay entry's intent is matched by its type, then by that name.
- An awaited handle completes once: by its own entry, by the entry that took
  it over, or with `DISPOSED`.
- When a reload ends, a carried handle is taken over by a new overlay entry,
  left to its overlay entry still open on the window's overlay, or completed
  with `DISPOSED`. This holds whether the reload succeeded or failed.
- Only an overlay entry `dialog`, `side_sheet` or `bottom_sheet` showed from
  an intent is carried. An overlay entry not carried is removed with the old
  tree, and its handle completes with `DISPOSED`.

## The Restart

An agent writes the screen to a snapshot file with `snapshot`, then calls
`restart`. The bridge calls `App.exit()`. The runner then runs again in a new
process. On macOS and Linux that process replaces the old one under the same
pid. It writes the snapshot file into the windows the entry function builds.

### Structure

```mermaid
flowchart LR
    restart["dev/<br>restart.py"]
    agent[the agent]
    client["dev/<br>client.py"]
    bridge["dev/<br>bridge.py"]
    main["dev/<br>__main__.py"]
    snap["dev/<br>snapshot.py"]
    value["observable/<br>value.py"]
    callbacks["widgeting/<br>callbacks.py"]
    navigator["navigation/<br>navigator.py"]
    overlay["overlay/<br>overlay.py"]
    moverlay["material/<br>overlay.py"]
    patcher["dev/<br>patcher.py"]
    runtime["runtime/"]
    dir[the dev directory]

    agent -- "snapshot()<br>restart()" --> client
    client -- "/snapshot<br>/restart<br>/restore_report" --> bridge
    client -- "dev-bridge.json" --> dir
    bridge -- "dev-bridge.json<br>.gitignore" --> dir
    bridge -- "snapshot()<br>request()<br>restore_report" --> restart
    bridge -- "exit()" --> runtime
    main -- "wait_for_previous()<br>take_restore_request()<br>HandlerWrites()<br>install()<br>shutdown()<br>Restarter()<br>restoring()<br>mounting()<br>show()<br>finish()<br>report_lines()<br>started()<br>ended()<br>relaunch()" --> restart
    restart -- "set_write_listener()" --> value
    restart -- "set_handler_task_listener()" --> callbacks
    restart -- "snapshot_states()<br>restoring_roots_at_mount()<br>restore_states()" --> snap
    restart -- "snapshot_stack()<br>restore_stack()" --> navigator
    restart -- "_intent_records()" --> overlay
    restart -- "replay()" --> moverlay
    restart -- "_thawed()" --> patcher
    restart -- "windows<br>main_window<br>root<br>_navigator<br>_overlay<br>width<br>height" --> runtime
    restart -- "snapshot-*.pickle" --> dir

    classDef endpoint fill:none
    class agent,client,bridge,main,snap,value,callbacks,navigator,overlay,moverlay,patcher,runtime,dir endpoint
```

| Module | Role |
| --- | --- |
| `dev/restart.py` | `Restarter`: pickles each value, route intent and dialog alone into the snapshot file, keeps the restart request, settles the snapshot file when the loop ends; `HandlerWrites`: the value before each running event handler's first write; `_Restore`: decodes, checks and writes the snapshot file in the new process; `relaunch`: the new runner |
| the agent | asks for a snapshot, then for a restart |
| `dev/client.py` | posts the request, waits for a bridge with another `run` and reads its restore report; stops waiting once a new runner that kept the pid has ended ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/bridge.py` | serves the routes, answers a restart before it exits the app, writes `run` into the discovery file ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/__main__.py` | runs the restore around the entry function, and the new runner (The Runner) |
| `dev/snapshot.py` | the paths, the walk and the mount-time write (The Snapshots) |
| `observable/value.py` | calls the write listener with a `State` that still holds its old value ([OBSERVABLE.md](OBSERVABLE.md)) |
| `widgeting/callbacks.py` | tells the handler task listener of each task an async handler runs in, with its kind |
| `navigation/navigator.py` | the route log, read for the snapshot and replayed in the new process ([NAVIGATION.md](NAVIGATION.md)) |
| `overlay/overlay.py` | the intent records of the open overlay entries ([OVERLAY.md](OVERLAY.md)) |
| `material/overlay.py` | the shortcut a dialog's record replays ([OVERLAY.md](OVERLAY.md)) |
| `dev/patcher.py` | thaws the heap the GC pacer froze, for the scan of a handle's referrers (The Reloader) |
| `runtime/` | `App.exit()` closes every window, then stops the loop; a `Window` holds its size ([APP_WINDOW.md](APP_WINDOW.md)) |
| the dev directory | `.nuiitivet/` under the discovery root, the nearest folder above the app that holds `.git` or `pyproject.toml`: a snapshot file per launch target, the discovery file, a `.gitignore` of `*` |

### Sequence

#### A snapshot is written

```mermaid
sequenceDiagram
    participant B as dev/bridge.py
    participant R as dev/restart.py
    participant S as dev/snapshot.py
    participant N as navigation/navigator.py
    participant O as overlay/overlay.py
    participant D as the dev directory

    B->>R: snapshot(app), on the UI thread
    loop each window open when the entry function returned
        R->>S: snapshot_states(window.root)
        loop each value
            alt a running event handler wrote it last
                R->>R: the value no running handler wrote
            end
            R->>R: pickle the value alone
        end
    end
    R->>N: snapshot_stack(), on the main window
    R->>R: pickle each intent, up to the first widget route
    R->>O: _intent_records(), on the main window
    loop each record
        alt its result is awaited, or something besides its record and its content holds the handle
            R->>R: report the intent's type
        else
            R->>R: pickle the intent and the replay
        end
    end
    R->>D: the launch target's snapshot file, replaced whole
```

#### A restart restores in a new process

```mermaid
sequenceDiagram
    participant C as dev/client.py
    participant B as dev/bridge.py
    participant A as runtime/
    participant M as dev/__main__.py
    participant R as dev/restart.py

    C->>B: POST /restart
    B->>R: request(fresh), on the UI thread
    B-->>C: restarting, and whether it restores
    B->>A: exit(), on the UI thread
    A-->>M: the loop ends
    M->>R: ended(), the snapshot file kept
    M->>R: relaunch(the runner's arguments, the start directory)
    Note over M,R: macOS and Linux replace the process, Windows starts one that waits for the old to end
    Note over M,R: the new process, with the restore request in its environment unless fresh
    M->>R: wait_for_previous()
    M->>R: take_restore_request()
    M->>R: restoring(), the snapshot file decoded and checked
    M->>R: mounting()
    M->>M: the entry function, each window's values written as its widgets mount
    M->>R: show(app), the routes pushed and the dialogs shown, still inside
    M->>R: finish(app, roots), the values the mount missed and the window sizes
    M->>B: start, dev-bridge.json with a new run
    C->>B: GET /restore_report, once a bridge with another run answers
    B-->>C: the report, after a layout
```

### Promises

- A restart restores unless it is fresh or no snapshot file exists. The
  request reaches the new process through the environment. The new process
  clears it.
- The old process leaves through `App.exit()`. The new process runs the
  entry function only after the old one has ended.
- Only the windows open when the entry function returned are written to the
  snapshot file. In the new process a window's values go to the root
  mounted at its place in that order, when the root's class name matches. A
  window's size goes to the window at its place in the app's window list.
- A `State` an event handler still running wrote last is written to the
  snapshot file with the value no running handler wrote. Only a task
  `schedule_handler` runs for an event handler is tracked.
- The routes and the dialogs are restored inside the mount-time write.
- Each launch target has a snapshot file of its own.
- The new process's bridge starts only after the restore has finished.
