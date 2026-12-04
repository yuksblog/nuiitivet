# Widget Architecture

`Widget` is composed from mixins by cooperative multiple inheritance, one
module per responsibility. `ComposableWidget` adds `BuilderHostMixin`.

## Overview

Six mixin modules and the module that composes them make up a widget. A call
chains down the method resolution order.

### Structure

```mermaid
flowchart TB
    widget[widgeting/widget.py]
    builder[widgeting/widget_builder.py]
    binding[widgeting/widget_binding.py]
    lifecycle[widgeting/widget_lifecycle.py]
    input[widgeting/widget_input.py]
    children[widgeting/widget_children.py]
    kernel[widgeting/widget_kernel.py]

    widget -- "ComposableWidget is a" --> builder
    builder -- "super(), into Widget" --> widget
    widget -- "Widget is a, in this order" --> binding
    binding -- "super()" --> lifecycle
    lifecycle -- "super()" --> input
    input -- "super()" --> children
    children -- "super()" --> kernel
```

| Module | Role |
| --- | --- |
| `widgeting/widget.py` | `Widget`, the leaf-friendly base; `ComposableWidget`, a widget with a `build()`; the layout and paint dependency declarations |
| `widgeting/widget_builder.py` | `BuilderHostMixin`: `build()`, the built subtree, the recompose scopes |
| `widgeting/widget_binding.py` | `BindingHostMixin`: the subscriptions bound until the next unmount, the `State`s followed into the widget's own state |
| `widgeting/widget_lifecycle.py` | `LifecycleHostMixin`: `mount`, `unmount` and their hooks; the subscriptions made with the widget's own methods |
| `widgeting/widget_input.py` | `InputHubMixin`: the pointer, key, focus and scroll entry points ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `widgeting/widget_children.py` | `ChildContainerMixin`: the child list, backed by a `ChildrenStore` |
| `widgeting/widget_kernel.py` | `WidgetKernel`: the sizing, the padding, the rects, `layout`, `paint`, `hit_test` ([LAYOUT.md](LAYOUT.md)) |

### Promises

- `Widget` never assumes a `build()`.
- The rects and the layout flag are written through `set_layout_rect`,
  `set_last_rect`, `clear_last_rect`, `mark_needs_layout` and
  `clear_needs_layout`. Outside `widgeting/`, the built subtree is read as
  `built_child`.
- `_parent` is written by the children store and the builder only.

## The Lifecycle

`mount` and `unmount` run the hooks, the callbacks and the children. Each
checks that an override chained to its base. A widget holds the `State`
subscriptions made with its own methods: a mount attaches them, an unmount
detaches them.

### Structure

```mermaid
flowchart LR
    lifecycle[widgeting/widget_lifecycle.py]
    lookup[widgeting/context_lookup.py]
    geometry[layout/geometry.py]
    callbacks[widgeting/callbacks.py]
    binding[widgeting/widget_binding.py]
    builder[widgeting/widget_builder.py]
    store[widgeting/children_store.py]
    pointer[runtime/pointer.py]
    window[runtime/window.py]
    viewmodel[widgeting/view_model.py]
    snapshot[dev/snapshot.py]
    held[widgeting/held_subscription.py]
    observable[observable/]
    probe[widgeting/binding_probe.py]
    app[the app]

    window -- "root.mount(window) · root.unmount()" --> lifecycle
    lifecycle -- "child.mount(app) · child.unmount(), down the tree" --> lifecycle
    store -- "mount(app) · unmount()" --> lifecycle
    lifecycle -- "forget_app_scope(widget)" --> lookup
    lookup -- "_add_pre_mount_hook(_keep)" --> lifecycle
    geometry -- "_add_pre_mount_hook(_follow) · add_unmount_callback(_release)" --> lifecycle
    viewmodel -- "_add_pre_mount_hook(start, or take the queued stop back) · _add_unmount_hook(queue the stop, or stop)" --> lifecycle
    snapshot -- "set_mount_listener(write)" --> lifecycle
    lifecycle -- "write(widget), as its mount begins" --> snapshot
    lifecycle -- "report_contained(exc, owner, site) · invoke_event_handler(callback)" --> callbacks
    binding -- "on_unmount(): _dispose_bindings()" --> lifecycle
    builder -- "on_mount(): evaluate_build() · on_unmount(): _unmount_built()" --> lifecycle
    lifecycle -- "cancel_all_for(widget)" --> pointer
    app -- "on_mount() · on_unmount() overrides · add_mount_callback · add_unmount_callback · on_dispose" --> lifecycle
    app -- "state.subscribe(method)" --> observable
    observable -- "_hold_subscription(state, method)" --> lifecycle
    binding -- "_hold(state, method, after_deliver)" --> lifecycle
    lifecycle -- "hold() · attach(widget) · detach_all()" --> held
    held -- "_attach(the method, bound to the widget) · dispose()" --> observable
    observable -- "the value" --> held
    held -- "the method(value)" --> app
    held -- "notify_binding_probe(widget)" --> probe
    held -- "after_deliver(widget)" --> binding
```

| Module | Role |
| --- | --- |
| `widgeting/widget_lifecycle.py` | `LifecycleHostMixin`, a `SubscriptionOwner`: the app link, the mounted flags, the pre-mount hooks and the unmount hooks, the held subscriptions, the mount and unmount callbacks, the dispose callbacks, the chain checks |
| `widgeting/context_lookup.py` | the remembered `AppScope` a mount or unmount forgets ([THEME_CONSUMPTION.md](THEME_CONSUMPTION.md)); `ContextProxy`, the base of a service proxy, whose hook remembers the app or the window at each mount ([APP_WINDOW.md](APP_WINDOW.md)) |
| `layout/geometry.py` | `GeometryProxy`, whose hook follows the nearest `Geometry` at each mount ([GEOMETRY.md](GEOMETRY.md)) |
| `widgeting/callbacks.py` | `report_contained`, which hands a contained hook exception to the listening sinks; `invoke_event_handler`, which contains a mount or unmount callback ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `widgeting/widget_binding.py` | its `on_unmount`; `_observe`, which hands a widget's method over with what a change invalidates (The Bindings) |
| `widgeting/widget_builder.py` | its `on_mount` and `on_unmount` (The Builder) |
| `widgeting/children_store.py` | mounts a child added to a mounted owner and unmounts a child it removes (The Children) |
| `runtime/pointer.py` | the pointer captures released when a widget unmounts ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `runtime/window.py` | mounts and unmounts the root ([APP_WINDOW.md](APP_WINDOW.md)) |
| `widgeting/view_model.py` | `ViewModel`, whose hooks start it at its owner's mount, or take its queued stop back, and at the unmount queue its stop, or stop it when the owner has no app ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| `dev/snapshot.py` | a reload's mount listener, which writes the `State` values of a widget and of its ViewModels as the widget's mount begins ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `widgeting/held_subscription.py` | `HeldSubscription`: one held subscription, its method kept as the plain function, and the value it last saw; `hold` and `detach_all` |
| `observable/` | the source; `StateBase.subscribe`, which hands a subscription made with a widget's method to the widget ([OBSERVABLE.md](OBSERVABLE.md)) |
| `widgeting/binding_probe.py` | the dev profiler's count of the updates delivered to each widget |
| the app | the widget's overrides, callbacks and subscribed methods |

### Sequence

#### A widget mounts

```mermaid
sequenceDiagram
    participant S as children_store.py
    participant L as widget_lifecycle.py
    participant A as the app
    participant B as widget_builder.py
    participant D as dev/snapshot.py

    S->>L: mount(app)
    opt a mount listener is set
        L->>D: write(widget)
    end
    L->>L: _mounted = True, _app = app, forget_app_scope
    L->>L: the pre-mount hooks
    L->>L: attach the held subscriptions
    L->>L: _mounting = True
    L->>A: on_mount(), contained
    A->>B: super().on_mount()
    B->>L: super().on_mount(), down the MRO, sets _on_mount_chained
    opt the host holds no built subtree
        B->>B: evaluate_build()
    end
    B->>B: _mount_built(built), unless build() returned the host
    L->>L: the mount callbacks
    L->>L: _mounting = False
    L->>L: mount(app) on each child
    alt the override ran clean and a build host never chained
        L->>L: raise RuntimeError naming the widget and the hook
    end
```

#### A widget unmounts

```mermaid
sequenceDiagram
    participant S as children_store.py
    participant L as widget_lifecycle.py
    participant A as the app
    participant B as widget_builder.py
    participant Bi as widget_binding.py

    S->>L: unmount()
    L->>L: _unmounting = True, detach the held subscriptions
    L->>A: on_unmount(), contained
    A->>B: super().on_unmount()
    B->>B: _unmount_built()
    B->>Bi: super().on_unmount()
    Bi->>Bi: _dispose_bindings()
    Bi->>L: super().on_unmount(), sets _on_unmount_chained
    L->>L: the unmount callbacks, the dispose callbacks, cancel the mount tasks
    L->>L: unmount() on each child, cancel the pointer captures
    L->>L: the unmount hooks
    L->>L: _app = None, forget_app_scope, _unmounting = False
    alt the override ran clean and never chained
        L->>L: raise RuntimeError naming the widget and the hook
    end
```

#### A widget mounts again

```mermaid
sequenceDiagram
    participant L as widget_lifecycle.py
    participant H as held_subscription.py
    participant O as observable/
    participant A as the app

    Note over L: unmount()
    L->>H: detach_all(the held subscriptions)
    H->>O: dispose() each attachment
    H->>H: keep the value each one saw
    H->>H: drop the ones made in on_mount or a mount callback
    Note over O: a writer changes the State
    Note over L: mount(app)
    L->>H: attach(widget), each one, after the pre-mount hooks
    H->>O: _attach(the method, bound to the widget)
    opt the value differs from the one it saw
        H->>A: the method(the current value)
    end
    L->>A: on_mount(), with _mounting set
    A->>O: state.subscribe(method)
    O->>L: _hold_subscription(state, method)
    L->>H: hold(), dropped at the next unmount
```

### Promises

- A second `mount(app)` on a widget mounted to the same app returns at once.
- The mount listener is called with a widget as its mount begins, ahead of
  the mounted flag and of every pre-mount hook. A mount that returns at once
  does not call it.
- A pre-mount hook runs at each mount, ahead of `on_mount` and so ahead of
  any build `on_mount` runs. One added to a mounted widget runs at once.
- An unmount hook runs at each unmount, once the children have unmounted.
  The widget still has its app while the hook runs.
- A hook added above `super().__init__()` is kept.
- The base `on_mount` and `on_unmount` end the chains. In a debug run, an
  override that ran clean but never reached them raises after the mount or
  the unmount. The `on_mount` check covers build hosts only.
- Inside the app, the caller of `mount` or `unmount` contains that error.
- `StateBase.subscribe` hands a subscription made with a widget's own method
  to that widget. So does `_observe`.
- A held subscription is attached only while its widget is mounted.
- A mount attaches the held subscriptions ahead of `on_mount`. One whose
  value changed while it was detached calls its method once, with the
  current value.
- An unmount detaches the held subscriptions ahead of `on_unmount`.
- A held subscription made in its widget's `on_mount` or in a mount callback
  is dropped at the next unmount.
- A held subscription made during an unmount is attached at the next mount.
- A detached held subscription holds no reference to its widget.

## The Bindings

A widget binds a `Disposable` to its next unmount. `_observe` and `_follow`
carry a `State` into the widget's own state. `_observe` with a dependency or
a scope id names what a change invalidates.

### Structure

```mermaid
flowchart LR
    binding[widgeting/widget_binding.py]
    lifecycle[widgeting/widget_lifecycle.py]
    held[widgeting/held_subscription.py]
    probe[widgeting/binding_probe.py]
    widget[widgeting/widget.py]
    builder[widgeting/widget_builder.py]
    observable[observable/]
    window[runtime/window.py]
    app[the app]
    framework[a widget of the framework]

    app -- "bind(disposable)" --> binding
    framework -- "_observe(state, callback, dependency, scope_id) · _follow(key, value, apply)" --> binding
    binding -- "_hold(state, method, after_deliver), for a method of the widget" --> lifecycle
    binding -- "subscribe(_on_change), for any other callable · dispose()" --> observable
    observable -- "_on_change(value)" --> binding
    binding -- "the callback(value)" --> app & framework
    binding -- "notify_binding_probe(widget)" --> probe
    held -- "after_deliver(widget)" --> binding
    binding -- "invalidate(), on the first entry" --> widget
    window -- "flush_binding_invalidations()" --> binding
    binding -- "_handle_dependency_invalidation(dependency or scope_id)" --> widget
    widget -- "_handle_scope_invalidation(scope_id) · _handle_scope_dependency(dependency)" --> builder
    binding -- "flush_scope_recompositions(), at the end of a flush" --> builder
```

| Module | Role |
| --- | --- |
| `widgeting/widget_binding.py` | `BindingHostMixin`: the `Disposable`s bound until the next unmount; `_observe` and `_follow`; the queue of pending invalidations and its flush |
| `widgeting/widget_lifecycle.py` | holds a widget's method that `_observe` hands over (The Lifecycle) |
| `widgeting/held_subscription.py` | delivers a value to a held method, then calls `after_deliver` (The Lifecycle) |
| `widgeting/binding_probe.py` | the dev profiler's count of the updates delivered to each widget (The Lifecycle) |
| `widgeting/widget.py` | drops the cache a dependency names |
| `widgeting/widget_builder.py` | routes a dependency to the scopes that read it (The Builder) |
| `observable/` | the source of a callable that is no method of the widget ([OBSERVABLE.md](OBSERVABLE.md)) |
| `runtime/window.py` | flushes the queue at the start of a frame, before and after the scope flush ([GEOMETRY.md](GEOMETRY.md)) |
| the app | binds what ends with the widget's mount |
| a widget of the framework | follows a `State` passed to it, with `_observe`, or with `_follow` from a property setter |

### Sequence

#### A State fires into a widget

```mermaid
sequenceDiagram
    participant O as observable/
    participant H as held_subscription.py
    participant B as widget_binding.py
    participant A as the app
    participant W as widget.py
    participant Bu as widget_builder.py
    participant Win as runtime/window.py

    alt the callback is a method of the widget
        opt _observe named a dependency or a scope
            H->>B: after_deliver(widget), once the method has the value
        end
    else any other callable
        O->>B: _on_change(value)
        B->>A: the callback(value)
    end
    opt a dependency or a scope is named
        B->>B: queue (widget, dependency, scope_id)
        opt the first entry for this widget
            B->>W: invalidate()
        end
        alt the widget has an app
            Note over Win: the next frame starts
            Win->>B: flush_binding_invalidations()
        else the widget has no app
            B->>B: flush_binding_invalidations(), at once
        end
        B->>W: _handle_dependency_invalidation(scope_id), each scope
        W->>Bu: _handle_scope_invalidation(scope_id)
        B->>W: _handle_dependency_invalidation(dependency, or None when none is named), when no scope took it
        W->>Bu: _handle_scope_dependency(dependency)
        alt no scope reads the dependency
            W->>W: drop the layout cache, the paint cache, or both
        end
        B->>Bu: flush_scope_recompositions()
    end
```

### Promises

- A bound `Disposable` is disposed in the widget's `on_unmount`.
- The changes that name a dependency or a scope call the widget's
  `invalidate()` once until the next flush. A change on a widget with no app
  flushes the queue at once.

## The Builder

A `ComposableWidget` assembles a subtree in `build()`. A scope of it
recomposes alone.

### Structure

```mermaid
flowchart LR
    builder[widgeting/widget_builder.py]
    widget[widgeting/widget.py]
    lifecycle[widgeting/widget_lifecycle.py]
    kernel[widgeting/widget_kernel.py]
    dependency[theme/dependency.py]
    window[runtime/window.py]
    foreach[layout/for_each.py]
    app[the app]

    app -- "build() · render_scope(name, factory) · handle.invalidate()" --> builder
    builder -- "push_theme_reader(host) · pop_theme_reader(), around build()" --> dependency
    dependency -- "rebuild(), on a theme change" --> builder
    builder -- "built._parent = host" --> kernel
    builder -- "built.mount(app) · built.unmount()" --> lifecycle
    builder -- "super(): layout · paint · hit_test · preferred_size" --> kernel
    builder -- "invalidate(), on the first entry · mark_needs_layout(), after a rebuild" --> widget
    window -- "flush_scope_recompositions()" --> builder
    foreach -- "invalidate_scope_id(scope_id), for an item whose value changed" --> builder
```

| Module | Role |
| --- | --- |
| `widgeting/widget_builder.py` | `BuilderHostMixin`: `evaluate_build`, the built subtree, `rebuild`; `RecomposeScope` and `ScopeHandle`; the dirty scopes and the queue of pending recompositions |
| `widgeting/widget.py` | `invalidate`, `mark_needs_layout` (Overview) |
| `widgeting/widget_lifecycle.py` | `mount` and `unmount`, which the builder calls on the built subtree (The Lifecycle) |
| `widgeting/widget_kernel.py` | the parent link; the base `layout`, `paint`, `hit_test` and `preferred_size` that the host's overrides chain to around the built subtree |
| `theme/dependency.py` | attributes a theme read inside `build()` to the host, and rebuilds the host when the theme changes ([THEME_CONSUMPTION.md](THEME_CONSUMPTION.md)) |
| `runtime/window.py` | flushes the recompositions at the start of a frame ([GEOMETRY.md](GEOMETRY.md)) |
| `layout/for_each.py` | a host that invalidates a scope itself ([LAYOUT.md](LAYOUT.md)) |
| the app | the widget's `build()` and the scopes it renders |

### Sequence

#### A scope recomposes

```mermaid
sequenceDiagram
    participant A as the app
    participant B as widget_builder.py
    participant W as widget.py
    participant Win as runtime/window.py

    A->>B: handle.invalidate()
    B->>B: _schedule_scope_recomposition(scope_id): dirty, queued
    opt the first entry for this host
        B->>W: invalidate()
    end
    alt the host has an app
        Note over Win: the next frame starts
        Win->>B: flush_scope_recompositions()
    else the host has no app
        B->>B: flush_scope_recompositions(), at once
    end
    B->>B: _process_scope_recompositions(scope_ids)
    B->>B: fragment.rebuild(), the scope alone
```

### Promises

- A build result is parented to its host as soon as it is built.
- A host holds the subtree it built when that subtree's mount begins.
- A subtree that `rebuild()` built before its host mounts is the subtree
  that mounts. `on_mount` builds only a host that holds none.
  `preferred_size` on an unmounted host measures the subtree it builds and
  keeps only that subtree's scopes.
- A re-entry of a host's `build()` rebuilds only a scope that is new,
  invalidated or holds no subtree. The caller that changed a scope's inputs
  invalidates the scope. `rebuild()` on a host whose `build()` returns
  another widget discards that subtree with its scopes.
- Rendering a scope of a host while one of that host's scope factories runs
  raises. Another host built inside the factory renders its own scopes.
- `preferred_size` never calls `build()` on a host mounted with an app.

## The Children

A widget's children live in a `ChildrenStore`. The store links each child to
its owner.

### Structure

```mermaid
flowchart LR
    children[widgeting/widget_children.py]
    store[widgeting/children_store.py]
    lifecycle[widgeting/widget_lifecycle.py]
    kernel[widgeting/widget_kernel.py]
    layout[layout/]
    window[runtime/window.py]
    app[the app]

    app -- "add_child(widget) · remove_child(widget) · clear_children()" --> children
    children -- "add(w) · remove(w) · clear() · snapshot() · view()" --> store
    store -- "w._parent = owner · child._parent = None" --> kernel
    store -- "mount(owner._app) · unmount()" --> lifecycle
    layout -- "children_snapshot()" --> children
    layout -- "reconcile(children), from ForEach" --> store
    window -- "focus_traversal_children()" --> children
```

| Module | Role |
| --- | --- |
| `widgeting/widget_children.py` | `ChildContainerMixin`: `children`, the snapshot, the children keyboard traversal descends into |
| `widgeting/children_store.py` | `ChildrenStore`: the ordered children, the capacity and overflow policy, the parent link |
| `widgeting/widget_lifecycle.py` | mounts and unmounts a child (The Lifecycle) |
| `widgeting/widget_kernel.py` | holds the parent link |
| `layout/` | the containers that lay the children out ([LAYOUT.md](LAYOUT.md)) |
| `runtime/window.py` | the Tab traversal ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the app | adds and removes children |

### Promises

- A child added to a mounted owner is mounted at once. A child removed is
  unmounted.
- A child is among its owner's `children` when its mount begins. A
  reconcile of a store with no capacity puts the children in the wanted
  order ahead of mounting the arrivals.
- The store clears a child's `_parent` only while it still points at the
  store's owner.
- A child's link to its parent does not keep the parent alive. Neither does
  the link from a widget's store, engine, renderer or interaction node back
  to the widget, nor a callback the widget handed a node of its own. A
  subtree its parent dropped is freed by reference counting, with no cycle
  left for the collector.
