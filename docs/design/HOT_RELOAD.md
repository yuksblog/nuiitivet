# Hot Reload

A save rebuilds the content tree from the root factory while the process, the
window, the GL context and the app's `State` values survive. A restart carries
the screen into a new process. The dev bridge that drives the reloaded app is
in [DEV_BRIDGE.md](DEV_BRIDGE.md); the layout edit that lands through a reload is in
[DEV_MODES.md](DEV_MODES.md).

## Overview

The modules form groups: the runner that starts the app, the
controller that turns a save into a reload, the reloader that applies the
save to the user's modules, the snapshots that carry state into the new
tree, and the restart that carries it into a new process.

### Structure

```mermaid
flowchart LR
    runner[The Runner]
    controller[The Controller]
    reloader[The Reloader]
    snapshots[The Snapshots]
    restart[The Restart]
    tree[the widget tree]
    comments[dev/comments.py]
    edits[dev/source_edit.py]

    runner -- "the main window<br>the root factory<br>the entry<br>the startup calls" --> controller
    runner -- "started()<br>restoring()<br>relaunch()" --> restart
    restart -- "snapshot_states()<br>restoring_roots_at_mount()<br>restore_states()" --> snapshots
    restart -- "_thawed()" --> reloader
    controller -- "reload · count the old instances" --> reloader
    controller -- "snapshot · restore" --> snapshots
    controller -- "rebuild · commit" --> tree
    snapshots -- "read the old tree · write the new one" --> tree
    controller -- "restore(each window's rebuilt root)" --> comments
    controller -- "after_reload · reload_failed" --> edits
```

| Module | Role |
| --- | --- |
| The Runner | starts the app under the dev session and keeps the root factory |
| The Controller | turns a save into one reload: the rebuild, the commit, the report |
| The Reloader | applies a save to the user's modules; counts the instances of the classes it replaced |
| The Snapshots | copy what the old tree held into the new one |
| The Restart | writes the screen to disk for an agent, and restores it in the process a restart starts |
| the widget tree | what is rebuilt and restored |
| `dev/comments.py` | the comment marks, matched back after a rebuild ([DEV_MODES.md](DEV_MODES.md)) |
| `dev/source_edit.py` | the pending layout edit, checked after a reload ([DEV_MODES.md](DEV_MODES.md)) |

### Promises

- User code carries no dev/prod branch.
- The tree is rebuilt only by re-invoking the root factory.
- The framework's own modules are never reloaded.

## The Runner

The dev runner imports the user's module, calls `main()`, and takes the app
and its root factory from `App.run()`.

### Structure

```mermaid
flowchart LR
    main[dev/__main__.py]
    loader[dev/loader.py]
    session[dev/session.py]
    module[the user module]
    app[runtime/app.py]
    window[runtime/window.py]
    controller[dev/controller.py]
    restart[dev/restart.py]
    startup[dev/startup_calls.py]

    main -- "set_dev_session(DevSession())" --> session
    main -- "load_app_module · resolve_entry" --> loader -- "import under the real name" --> module
    main -- "main()" --> module -- "App(Window(content=factory)).run()" --> app
    app -- "attach(app, root_factory)" --> session
    window -. "_root_factory · _hot_reload_inert" .-> app
    session -- "the app and the factory" --> controller
    main -- "the entry<br>the startup calls" --> controller
    main -- "Restarter<br>HandlerWrites<br>restoring()<br>relaunch()" --> restart
    main -- "StartupCalls<br>at_start()" --> startup
```

| Module | Role |
| --- | --- |
| `dev/__main__.py` | parses the command, sets the app's `sys.argv`, drives the loop; runs `main()` inside a restore when a restart asked for one, settles the snapshot when the loop ends, runs the runner again after a restart |
| `dev/loader.py` | turns the launch target into a real module name, puts the package root on `sys.path`, finds the entry |
| `dev/session.py` | the process-global `DevSession` the app attaches to |
| the user module | the app's own code, with its `main()` |
| `runtime/app.py` | `App.run()` hands the app to the session when one is installed |
| `runtime/window.py` | holds the root factory, or marks the window inert (The Controller) |
| `dev/controller.py` | receives the app, the factory, the entry and the startup calls (The Controller) |
| `dev/restart.py` | restores a snapshot around `main()`, runs the runner again after a restart (The Restart) |
| `dev/startup_calls.py` | records the app's functions that run while `main()` runs, and while a restored start shows its routes and dialogs (The Controller) |

### Sequence

#### The app starts under the runner

```mermaid
sequenceDiagram
    participant R as dev runner
    participant M as user module
    participant A as App.run()
    participant S as dev session
    participant St as dev/startup_calls.py

    R->>S: install
    R->>R: sys.argv = the app's
    R->>M: import under its real name
    R->>St: at_start(), around main()
    R->>M: main(), once
    M->>A: App(Window(content=factory)).run()
    A->>S: attach(app, factory), return without blocking
    R->>R: drive the loop, watch files, reload
```

### Promises

- `main()` runs once per process.
- The user's module is imported under its real name, never `__main__`.
- The app sees its own `sys.argv`. The runner's is never restored.
- A window whose content or overlay is a widget instance is inert to reload.

## The Controller

One save becomes one reload on the UI thread.

### Structure

```mermaid
flowchart LR
    watcher[dev/watcher.py]
    ctrl[dev/controller.py]
    reloader[dev/reloader.py]
    patcher[dev/patcher.py]
    pool[remote/worker.py]
    window[runtime/window.py]
    error[dev/error_overlay.py]
    journal[dev/journal.py]
    snap[dev/snapshot.py]
    navsnap[dev/navigation_snapshot.py]
    ovsnap[dev/overlay_snapshot.py]
    comments[dev/comments.py]
    edits[dev/source_edit.py]
    slow[dev/slow_calls.py]
    startup[dev/startup_calls.py]

    watcher -- "_watched_paths() on each poll · _pending.set()" --> ctrl
    ctrl -- "watch(the functions rewritten) · stop()" --> startup
    ctrl -- "paused() · reset()" --> slow
    ctrl -- "track() · reload(old_factory, before_apply) · last" --> reloader
    ctrl -- "count_instances(the old classes) · LivingObjects(classes) · DeferredEdits(the functions rewritten) · report()" --> patcher
    ctrl -- "retire_pool()" --> pool
    ctrl -- "_rebuild_content_root · _commit_content_root" --> window
    ctrl -- "snapshot_states · restoring_at_mount · restore_states · forward_old_states" --> snap
    ctrl -- "snapshot_navigation · restore_navigation" --> navsnap
    ctrl -- "snapshot_overlay · restore_overlay · end_overlay_carry" --> ovsnap
    ctrl -- "restore(each window's rebuilt root)" --> comments
    ctrl -- "after_reload · reload_failed" --> edits
    ctrl -- "show_reload_error(traceback, hint) · clear_reload_error" --> error
    ctrl -- "record_success · record_error" --> journal
```

| Module | Role |
| --- | --- |
| `dev/watcher.py` | polls the user files' mtimes on a background thread; acknowledges a file the runner wrote |
| `dev/controller.py` | holds the pending event, runs the reload on the UI tick in order |
| `dev/reloader.py`, `dev/patcher.py` | apply the save to the user's modules, count the old instances and find the edits that do not run yet (The Reloader) |
| `remote/worker.py` | the worker pool the reload retires |
| `runtime/window.py` | rebuilds the content root from the factory and commits it in place of the old one |
| `dev/error_overlay.py` | the banner over the still-running UI |
| `dev/journal.py` | records every reload, success or failure |
| `dev/snapshot.py`, `dev/navigation_snapshot.py`, `dev/overlay_snapshot.py` | the three snapshots and their restores (The Snapshots) |
| `dev/comments.py` | the comment marks matched back onto the new tree |
| `dev/source_edit.py` | the pending layout edit checked after the reload |
| `dev/slow_calls.py` | the slow-call reporter, paused for the reload, which then forgets what it reported ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/startup_calls.py` | the app's functions that ran at the start; watches those a save rewrote until the reload ends |

### Sequence

#### A save becomes a reload

```mermaid
sequenceDiagram
    participant F as watcher thread
    participant C as controller (UI tick)
    participant R as reloader
    participant T as patcher
    participant P as worker pool
    participant W as Window
    participant Snap as the snapshot modules
    participant Cm as Comments
    participant L as EditLog
    participant E as error overlay
    participant J as journal
    participant S as slow-call reporter
    participant St as startup calls

    F->>C: _pending.set()
    C->>S: paused(), until the reload ends
    C->>Snap: snapshot States, snapshot navigation
    C->>R: reload(old_factory, before_apply)
    R->>C: before_apply(the classes whose __init__ the save changes), before any change
    C->>T: LivingObjects(those classes)
    R-->>C: the modules patched, the modules re-executed, the old classes replaced, the functions rewritten, the re-fetched factory
    C->>St: watch(the functions rewritten), until the report or the error
    C->>T: DeferredEdits(the functions rewritten, the living objects)
    C->>S: reset()
    C->>P: retire_pool()
    C->>W: _rebuild_content_root(new_factory)
    alt the reload or the rebuild raised
        C->>R: last, as far as the reload got
        C->>T: count_instances(the old classes of the edited modules)
        C->>J: record the error, with the count
        C->>E: show_reload_error(traceback, the count as a hint)
        C->>L: reload_failed(traceback)
    else built
        C->>Snap: snapshot overlay
        C->>Snap: restoring_at_mount(the new root), until the navigation is restored
        C->>W: _commit_content_root: unmount the old tree, stop its ViewModels, clear interaction state, mount the new
        C->>Snap: restore overlay, restore navigation
        C->>Snap: restore States
        C->>Snap: forward the old States
        C->>Snap: end the overlay carry, whether or not a step above raised
        alt the commit, a restore or the forward raised
            C->>R: last
            C->>T: count_instances(the old classes of the edited modules)
            C->>J: record the error, with the count
            C->>E: show_reload_error(traceback, the count as a hint)
            C->>L: reload_failed(traceback)
        else restored
            C->>E: clear the banner
            C->>Cm: restore(each window's rebuilt root)
            C->>L: after_reload(roots)
            C->>C: drop the snapshots
            C->>T: count_instances(the old classes of the re-executed modules)
            C->>St: stop(): the watched functions that did not run
            C->>T: report(those) of the edits that do not run yet
            C->>J: record success, with the count and the edits that do not run yet
        end
    end
```

### Promises

- Only the content tree is rebuilt.
- A reload or a rebuild that raises leaves the previous tree on screen.
- A commit, a restore of a snapshot or the forward of the old `State`s that
  raises is reported like a reload that raised. The new tree stays on screen.
- No reference into the old tree survives the commit.
- The old tree's ViewModels stop ahead of the new tree's mount
  ([VIEW_MODEL.md](VIEW_MODEL.md)).
- The snapshot's mount listener is set only while a reload commits a
  window's tree and restores its overlay and its navigation, or while a
  restored start runs `main()` and shows its routes and dialogs.
- The count of old instances covers the old classes a re-execution
  replaced. A widget is not counted.
- The report of an edit that does not run yet counts only the objects made
  before the save that are alive after the commit. A widget's `__init__`
  is not reported.
- `main()` is reported as ran at start. So is a function that ran at the
  start, when the save that rewrote it did not run it again before the
  report. A widget's method is not.
- A successful reload's count holds no object that only the old tree or a
  snapshot kept.
- A failed reload's count covers only the re-executed modules whose own
  source changed.
- The watcher's thread changes no module and no tree.

## The Reloader

The reloader applies a save to the user's modules.

### Structure

```mermaid
flowchart LR
    ctrl[dev/controller.py]
    reloader[dev/reloader.py]
    patcher[dev/patcher.py]
    fold[dev/fold.py]
    usermod[the user's module]
    pacer[runtime/gc_pacing.py]
    collector[gc]

    ctrl -- "track()<br>reload()<br>last" --> reloader
    reloader -- "before_apply()" --> ctrl
    ctrl -- "count_instances()<br>LivingObjects()<br>DeferredEdits()<br>report()" --> patcher
    reloader -- "patch_bodies()<br>runs_source()<br>changed_constructors()" --> patcher
    reloader -- "reexecute()" --> fold
    fold -- "exec()" --> usermod
    usermod -- "__nuiitivet_fold__()" --> fold
    patcher -- "heap_frozen()" --> pacer
    pacer -- "freeze() · unfreeze()" --> collector
    patcher -- "unfreeze() · collect() · get_objects() · freeze()" --> collector

    classDef endpoint fill:none
    class ctrl,usermod,pacer,collector endpoint
```

| Module | Role |
| --- | --- |
| `dev/controller.py` | asks for the reload and for the count (The Controller) |
| `dev/reloader.py` | decides which modules are the user's, keeps the source each one ran with, has the saved ones patched or re-executed, picks the importers to re-execute, re-fetches the factory |
| `dev/patcher.py` | gives living functions the code of an edited source; counts the living instances of classes; finds the functions whose new code does not run yet |
| `dev/fold.py` | re-executes a module in its namespace; folds each new class and function into the living object that can stand for it |
| the user's module | the code re-executed, which calls the fold after each class and def statement outside a class or function body |
| `runtime/gc_pacing.py` | `GcPacer` freezes the heap after the first frame; `heap_frozen()` says whether it has ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `gc` | the collector's heap |

### Sequence

#### A saved module is patched or re-executed

```mermaid
sequenceDiagram
    participant C as controller
    participant R as reloader
    participant T as patcher
    participant F as fold
    participant P as gc_pacing
    participant G as gc

    C->>R: reload(old_factory, before_apply)
    R->>R: read each user module's file
    R->>T: runs_source(module, its file), for a module with no source on record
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

- A user module lies under the project root, outside the install
  directories, under none of the blacklisted root packages.
- A save is compared against the source each user module last ran with.
- A module imported after startup is on record by the watcher's next poll.
- A saved module that differs from the source on record only inside def
  bodies is patched. Every living function whose def is still in the file
  takes the new code.
- Any other saved module is re-executed. A module the patcher refuses is
  re-executed.
- A user module that may hold an object a re-execution of `m` changed is
  re-executed after `m`: one that binds such an object with
  `from m import NAME`, or one that imports `m` whole. No other module is
  re-executed.
- A class the fold keeps is one object for the statements after its own,
  for every importer and for every living instance.
- A function the fold keeps is one object for every holder, and runs the
  new code.
- The functions rewritten are every living function that took new code,
  patched or kept by the fold, each with the code it ran before.
- The old classes replaced are the ones a new class took the place of. A
  class the fold kept is never among them.
- A module whose functions do not run the source on record is never patched.
- The patcher's walk lists every frozen object, whoever froze it.
- A heap the GC pacer froze is frozen when the patcher returns. No other
  heap is.
- The factory is re-fetched by name from its module. A lambda or a local
  function is kept.

## The Snapshots

The new tree starts with fresh `State`s, a fresh navigator and a fresh
overlay. Each snapshot writes into the new tree what the old one held,
matched by an identity that survives the rebuild. A `State`'s value is
written once: as its holder's widget mounts, or after the new tree is whole
for a `State` the mount did not reach. Work the old tree started, such as an
awaited dialog, still holds the old `State`s. Each old `State` then forwards
to the `State` at its path in the new tree. The path alone decides the
forward. An old `State` that something outside the old tree also holds
forwards too, and that holder then reads and writes the new tree's `State`.
The replay of the route stack is in [NAVIGATION.md](NAVIGATION.md).

### Structure

```mermaid
flowchart LR
    snap[dev/snapshot.py]
    navsnap[dev/navigation_snapshot.py]
    ovsnap[dev/overlay_snapshot.py]
    tree[the widget tree]
    lifecycle[widgeting/widget_lifecycle.py]
    vm[widgeting/view_model.py]
    obs[observable/protocols.py]
    value[observable/value.py]
    navigator[navigation/navigator.py]
    overlay[overlay/overlay.py]

    snap -- "children · built_child · key · _parent" --> tree
    snap -- "set_mount_listener(write)" --> lifecycle
    lifecycle -- "write(widget), as its mount begins" --> snap
    snap -- "view_models_of(widget)" --> vm
    snap -- "MutableStateBase.value, read and written" --> obs
    snap -- "getattr(holder, name), for each State its class body declares<br>__class__" --> value
    snap -- "is a" --> value
    navsnap -- "snapshot_stack() · restore_stack(log)" --> navigator
    ovsnap -- "snapshot_stack() · restore_stack(records) · end_carry(records, on_screen)" --> overlay
```

| Module | Role |
| --- | --- |
| `dev/snapshot.py` | walks the tree by structural path, copies the value of every mutable `State` a widget or a ViewModel of that widget holds, writes it back at the same path, turns each old `State` into one that forwards to the new `State` at its path; for a restored start, writes each window root mounted with no parent by its order of mount and its class name, asking the caller before each write |
| `dev/navigation_snapshot.py` | reads the route log before the swap, replays it after the commit |
| `dev/overlay_snapshot.py` | reads the entry records before the commit, shows them again after it, ends the carry when the reload ends |
| the widget tree | what the walk reads: `children`, `built_child`, `key`, and `_parent` for a widget that is mounting (`widgeting/`) |
| `widgeting/widget_lifecycle.py` | calls the mount listener with each widget as its mount begins ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/view_model.py` | lists the ViewModels a widget owns ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| `observable/protocols.py` | `MutableStateBase`, the value the snapshot copies |
| `observable/value.py` | `State`, which a class body declares and which is created for an instance at its first read; `_StateValue`, whose `value`, `_apply`, `_latest_value` and `_attach` a forwarding `State` overrides ([OBSERVABLE.md](OBSERVABLE.md)) |
| `navigation/navigator.py` | keeps the route log and replays it ([NAVIGATION.md](NAVIGATION.md)) |
| `overlay/overlay.py` | keeps the entry records, replays them, hands the old handle to the new entry ([OVERLAY.md](OVERLAY.md)) |

### Sequence

#### A widget's values are written as its mount begins

```mermaid
sequenceDiagram
    participant C as controller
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
    participant C as controller
    participant OS as dev/overlay_snapshot.py
    participant Old as the overlay before the reload
    participant New as the overlay after the reload
    participant H as the handle the app awaits

    C->>OS: snapshot_overlay()
    OS->>Old: snapshot_stack()
    Note over Old: the returned entries are carried
    C->>OS: restore_overlay(records)
    OS->>New: restore_stack(records), bottom to top
    loop each record
        alt the intent still resolves
            New->>New: replay(overlay, intent) → a new entry
            New->>H: the new entry takes over the outcome
        else the intent no longer resolves
            New->>H: DISPOSED
        end
    end
    C->>OS: end_overlay_carry(records), whether the reload succeeded or failed
    OS->>Old: end_carry(records, the App's overlay)
    loop each record no new entry took over
        alt the old overlay is still the App's and its entry is not dismissed
            Old->>Old: unmark the entry
        else the entry is gone or off screen
            Old->>H: DISPOSED
        end
    end
```

### Promises

- A `State`'s value is copied. The object holding it is not.
- An old `State` forwards to the `State` at its path in the new tree: its
  reads, its writes and its subscriptions.
- A `State` reads and writes its value and takes a subscriber only through
  `value`, `_apply`, `_latest_value` and `_attach`.
- A widget's `key` is its identity for the restore. A keyless widget is
  identified by its position and type.
- A ViewModel is identified by its owner's path, its place among the
  owner's ViewModels and its class name.
- A path with no match in the new tree leaves that `State` at its initial
  value.
- Only a `State` held as an attribute is restored: by a widget in the tree,
  or by a ViewModel such a widget owns.
- A widget's values are written as its mount begins. Its ViewModels' values
  are written ahead of its own. None of its ViewModels has started. Neither
  its `on_mount` nor its `build()` has run.
- A `State` declared in a class body exists when its holder is written at
  a mount.
- A widget is written at its mount only when its parents lead to the new
  root. Each parent lists it among its children, or holds it as its built
  child.
- A `State` written at a mount is not written again. What a start function,
  `on_mount` or `build()` wrote to it afterwards stays.
- A `State` not written at a mount is written after the commit and the two
  restores that mount widgets. The ViewModels' values are written ahead of
  the widgets'.
- An intent is resolved by its qualified name.
- An awaited handle completes once: by its own entry, by the entry that took
  it over, or with `DISPOSED`.
- A carried handle completes by the end of the reload, whether the reload
  succeeded or failed. Only one whose entry is not yet dismissed from the
  App's overlay waits for that entry.
- Only a dialog, a side sheet or a bottom sheet shown from an intent is
  recorded. A loading indicator is not, even one shown from an intent.
- An entry not recorded is removed with the old tree. Its handle completes
  with `DISPOSED`.
- The record lives in the core `Overlay`.
- An entry whose intent no longer resolves does not stop the entries above
  it from being restored.

## The Restart

An agent writes the screen to `.nuiitivet/` with `snapshot`, then calls
`restart`. The bridge calls `App.exit()`. The runner then runs again in a new
process. That process writes the snapshot into the windows `main()` builds.

### Structure

```mermaid
flowchart LR
    agent[the agent]
    client[dev/client.py]
    bridge[dev/bridge.py]
    restart[dev/restart.py]
    main[dev/__main__.py]
    snap[dev/snapshot.py]
    value[observable/value.py]
    callbacks[widgeting/callbacks.py]
    navigator[navigation/navigator.py]
    overlay[overlay/overlay.py]
    patcher[dev/patcher.py]
    runtime[runtime/]
    dir[the dev directory]

    agent -- "snapshot()<br>restart()" --> client
    client -- "/snapshot<br>/restart<br>/restore_report" --> bridge
    client -- "dev-bridge.json" --> dir
    bridge -- "dev-bridge.json<br>.gitignore" --> dir
    bridge -- "snapshot()<br>request()<br>restore_report" --> restart
    bridge -- "exit()" --> runtime
    main -- "started()<br>ended()<br>mounting()<br>show()<br>finish()<br>relaunch()" --> restart
    restart -- "set_write_listener()" --> value
    restart -- "set_handler_task_listener()" --> callbacks
    restart -- "snapshot_states()<br>restoring_roots_at_mount()<br>restore_states()" --> snap
    restart -- "snapshot_stack()<br>restore_stack()" --> navigator
    restart -- "_intent_records()<br>replay()" --> overlay
    restart -- "_thawed()" --> patcher
    restart -- "windows<br>width<br>height" --> runtime
    restart -- "snapshot-*.pickle" --> dir

    classDef endpoint fill:none
    class agent,client,bridge,main,snap,value,callbacks,navigator,overlay,patcher,runtime,dir endpoint
```

| Module | Role |
| --- | --- |
| the agent | asks for a snapshot, then for a restart |
| `dev/client.py` | posts the request, waits for a bridge with another `run` and reads its restore report; stops waiting once a new runner that kept the pid has ended ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/bridge.py` | serves the routes, answers a restart before it exits the app, writes `run` into the discovery file ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/restart.py` | `Restarter`: pickles each value, route intent and dialog alone into the snapshot, keeps the restart request, settles the snapshot when the loop ends; `HandlerWrites`: the value before each running event handler's first write; `_Restore`: decodes, checks and writes the snapshot in the new process; `relaunch`: the new runner |
| `dev/__main__.py` | runs the restore around `main()`, and the new runner (The Runner) |
| `dev/snapshot.py` | the paths, the walk and the mount-time write (The Snapshots) |
| `observable/value.py` | calls the write listener with a `State` that still holds its old value |
| `widgeting/callbacks.py` | tells the handler task listener of each task an async handler runs in, with its kind |
| `navigation/navigator.py` | the route log, read for the snapshot and replayed in the new process ([NAVIGATION.md](NAVIGATION.md)) |
| `overlay/overlay.py` | the intent records of the open entries ([OVERLAY.md](OVERLAY.md)) |
| `dev/patcher.py` | thaws the heap the GC pacer froze, for the scan of a handle's referrers (The Reloader) |
| `runtime/` | `App.exit()` closes every window, then stops the loop; a `Window` holds its size |
| the dev directory | `.nuiitivet/` under the project root: a snapshot per app, the discovery file, a `.gitignore` of `*` |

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
    loop each window open when main() returned
        R->>S: snapshot_states(window.root)
        loop each value
            alt a running event handler wrote it last
                R->>R: the value before that handler's first write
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
    R->>D: the app's snapshot file, replaced whole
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
    M->>R: ended(), the snapshot kept
    M->>R: relaunch(the runner's arguments, the start directory)
    Note over M,R: macOS and Linux replace the process, Windows starts one that waits for the old to end
    Note over M,R: the new process, with the restore request in its environment unless fresh
    M->>R: wait_for_previous()
    M->>R: take_restore_request()
    M->>R: mounting()
    M->>M: main(), each window's values written as its widgets mount
    M->>R: show(app), the routes pushed and the dialogs shown, still inside
    M->>R: finish(app, roots), the values the mount missed and the window sizes
    M->>B: start, dev-bridge.json with a new run
    C->>B: GET /restore_report, once a bridge with another run answers
    B-->>C: the report, after a layout
```

### Promises

- A restart restores unless it is fresh or no snapshot exists. The request
  reaches the new process through the environment. The new process clears
  it.
- The old process leaves through `App.exit()`. The new process runs `main()`
  only after the old one has ended.
- Only the windows open when `main()` returned are written to the snapshot.
  In the new process a window is matched by its order of mount and its root's
  class name.
- A `State` an event handler still running wrote last is written to the
  snapshot with the value no running handler wrote. Only a task
  `schedule_handler` runs for an event handler is tracked.
- The routes and the dialogs are restored inside the mount-time write.
- Each app file has a snapshot of its own. It is deleted when the loop
  ends by a close, an interrupt or `SystemExit`. A restart and a crash keep
  it.
- A requested restart happens whatever ended the loop.
- The new process's bridge starts only after the restore has finished.
