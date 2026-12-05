# Widget Architecture

`Widget` and `ComposableWidget` stack one mixin module per responsibility.

## Overview

`widget.py` composes `Widget` from the binding, lifecycle, input and children
mixins over the base class `WidgetKernel`. `ComposableWidget` puts
`BuilderHostMixin` on top of `Widget`. A call chains down the method
resolution order.

### Structure

```mermaid
flowchart TB
    widget["widgeting/<br>widget.py"]
    builder["widgeting/<br>widget_builder.py"]
    binding["widgeting/<br>widget_binding.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    input["widgeting/<br>widget_input.py"]
    children["widgeting/<br>widget_children.py"]
    kernel["widgeting/<br>widget_kernel.py"]

    widget -- "ComposableWidget is a" --> builder
    builder -- "super(), into Widget" --> widget
    widget -- "Widget is a, in this order" --> binding
    binding -- "super()" --> lifecycle
    lifecycle -- "super()" --> input
    input -- "super()" --> children
    children -- "super()" --> kernel
```

On one widget, the mixins call each other:

```mermaid
flowchart LR
    widget["widgeting/<br>widget.py"]
    builder["widgeting/<br>widget_builder.py"]
    binding["widgeting/<br>widget_binding.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    input["widgeting/<br>widget_input.py"]
    children["widgeting/<br>widget_children.py"]
    kernel["widgeting/<br>widget_kernel.py"]

    lifecycle -- "on_mount()<br>on_unmount()" --> builder
    lifecycle -- "on_unmount()" --> binding
    builder -- "super().on_mount()<br>built.mount()<br>built.unmount()" --> lifecycle
    builder -- "super().on_unmount()" --> binding
    binding -- "super().on_unmount()<br>_hold()<br>_app" --> lifecycle
    lifecycle -- "children_snapshot()" --> children
    children -- "_app<br>child.mount()" --> lifecycle
    input -- "_app" --> lifecycle
    kernel -- "children" --> children
    builder -- "built._parent<br>super().layout()<br>super().paint()<br>super().hit_test()" --> kernel
    builder -- "invalidate()<br>mark_needs_layout()" --> widget
    binding -- "invalidate()<br>_handle_dependency_invalidation()" --> widget
    widget -- "_handle_scope_dependency()<br>_handle_scope_invalidation()" --> builder
    widget -- "_built" --> builder
```

| Module | Role |
| --- | --- |
| `widgeting/widget.py` | composes `Widget`, the leaf-friendly base, and `ComposableWidget`, a widget with a `build()`; declares the layout and paint dependencies |
| `widgeting/widget_builder.py` | `BuilderHostMixin`: builds a subtree in `build()`, holds it, and recomposes its scopes |
| `widgeting/widget_binding.py` | `BindingHostMixin`: disposes what is bound to the widget at its next unmount; follows a `State` into the widget's own state |
| `widgeting/widget_lifecycle.py` | `LifecycleHostMixin`: mounts and unmounts the widget and its children; attaches the subscriptions made with the widget's own methods while it is mounted |
| `widgeting/widget_input.py` | `InputHubMixin`: receives the pointer, key, focus, scroll and file-drop events ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `widgeting/widget_children.py` | `ChildContainerMixin`: keeps the child list in a `ChildrenStore` |
| `widgeting/widget_kernel.py` | `WidgetKernel`: sizes, lays out, paints and hit-tests the widget, and keeps its rects ([LAYOUT.md](LAYOUT.md)) |

### Promises

- The rects and `_needs_layout` are written through `set_layout_rect`,
  `set_last_rect`, `clear_last_rect`, `mark_needs_layout` and
  `clear_needs_layout`.
- Outside `widgeting/`, the built subtree is read as `built_child`.
- `_parent` is written by the children store and the builder only.
- The children store and the builder clear a child's `_parent` only while it
  still points at their owner.
- A child's link to its parent does not keep the parent alive. Neither does a
  link the framework keeps from a widget's part back to the widget, such as
  its children store, its layout engine or its interaction node, nor a
  callback the widget handed a node of its own. With no link back from app
  code, a subtree its parent dropped is freed by reference counting.

## The Builder

A `ComposableWidget`, the host, assembles the built subtree in `build()`.
A scope of the built subtree recomposes alone.

### Structure

```mermaid
flowchart LR
    builder["widgeting/<br>widget_builder.py"]
    widget["widgeting/<br>widget.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    dependency["theme/<br>dependency.py"]
    window["runtime/<br>window.py"]
    layout[layout/]
    app[app code]

    builder -- "build()<br>factory()" --> app
    app -- "render_scope()<br>scope()<br>render_scope_with_handle()<br>handle.invalidate()" --> builder
    builder -- "push_theme_reader()<br>pop_theme_reader()" --> dependency
    dependency -- "rebuild()" --> builder
    builder -- "built._parent" --> kernel
    builder -- "built.mount()<br>built.unmount()" --> lifecycle
    builder -- "super().layout()<br>super().paint()<br>super().hit_test()<br>super().preferred_size()" --> kernel
    builder -- "invalidate()<br>mark_needs_layout()" --> widget
    widget -- "_built" --> builder
    window -- "flush_scope_recompositions()" --> builder
    layout -- "invalidate_scope_id()" --> builder

    classDef endpoint fill:none
    class widget,lifecycle,kernel,dependency,window,layout,app endpoint
```

| Module | Role |
| --- | --- |
| `widgeting/widget_builder.py` | `BuilderHostMixin`: builds, holds and rebuilds the subtree; queues the scopes to recompose. `flush_scope_recompositions` flushes the queue. `RecomposeScope` names a scope, `ScopeHandle` invalidates it, and `ScopedFragment` holds its subtree |
| `widgeting/widget.py` | asks the app for a frame; marks the host and its ancestors for layout; reads the built subtree's layout metadata where the host declares none (Overview) |
| `widgeting/widget_lifecycle.py` | mounts and unmounts the built subtree (The Lifecycle) |
| `widgeting/widget_kernel.py` | holds the parent link; lays out, paints, hit-tests and measures the host where its overrides chain to the base (Overview) |
| `theme/dependency.py` | attributes a theme read inside `build()` to the host, and rebuilds the host when the theme changes ([THEME_CONSUMPTION.md](THEME_CONSUMPTION.md)) |
| `runtime/window.py` | flushes the recompositions at the start of a frame ([GEOMETRY.md](GEOMETRY.md)) |
| `layout/` | `ForEach` (`for_each.py`), a host that invalidates a scope itself ([LAYOUT.md](LAYOUT.md)) |
| app code | the widget's `build()` and the scopes it renders |

### Sequence

#### A scope recomposes

```mermaid
sequenceDiagram
    participant A as app code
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

- A built subtree is parented to its host as soon as it is built.
- A host holds the subtree it built when that subtree's mount begins.
- A re-entry of a host's `build()` rebuilds only a scope that is new,
  invalidated or holds no subtree. The caller that changed a scope's inputs
  invalidates the scope.
- An invalidation of a scope that holds a subtree calls the host's
  `invalidate()` once until the next flush. An invalidation on a host with
  no app flushes the queue at once.

## The Bindings

A widget binds a `Disposable` to its next unmount. `_observe` and `_follow`
carry a `State` into the widget's own state. `_observe` with a dependency or
a scope id names what a change invalidates.

### Structure

```mermaid
flowchart LR
    binding["widgeting/<br>widget_binding.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    held["widgeting/<br>held_subscription.py"]
    probe["widgeting/<br>binding_probe.py"]
    widget["widgeting/<br>widget.py"]
    builder["widgeting/<br>widget_builder.py"]
    observable[observable/]
    window["runtime/<br>window.py"]
    app[app code]
    framework[a widget of the framework]

    app -- "bind()" --> binding
    framework -- "_observe()<br>_follow()" --> binding
    binding -- "_hold()" --> lifecycle
    binding -- "subscribe()<br>dispose()" --> observable
    observable -- "_on_change()" --> binding
    binding -- "callback()" --> framework
    binding -- "notify_binding_probe()" --> probe
    held -- "after_deliver()" --> binding
    binding -- "invalidate()" --> widget
    window -- "flush_binding_invalidations()" --> binding
    binding -- "_handle_dependency_invalidation()" --> widget
    widget -- "_handle_scope_dependency()<br>_handle_scope_invalidation()" --> builder
    binding -- "flush_scope_recompositions()" --> builder

    classDef endpoint fill:none
    class lifecycle,held,probe,widget,builder,observable,window,app,framework endpoint
```

| Module | Role |
| --- | --- |
| `widgeting/widget_binding.py` | `BindingHostMixin`: disposes the bound `Disposable`s at the next unmount; follows a `State` into the widget's own state; queues the invalidations a change names and flushes the queue |
| `widgeting/widget_lifecycle.py` | holds a widget's method that `_observe` hands over (The Lifecycle) |
| `widgeting/held_subscription.py` | delivers a value to a held method, then calls `after_deliver` (The Lifecycle) |
| `widgeting/binding_probe.py` | counts the updates delivered to each widget for the dev profiler (The Lifecycle) |
| `widgeting/widget.py` | routes a named dependency or a scope id to the builder; drops the cache a dependency names when no scope takes it (Overview) |
| `widgeting/widget_builder.py` | recomposes the scopes that read a dependency, or the scope an id names (The Builder) |
| `observable/` | `State` and `ComputedState` (`value.py`, `computed.py`) call `_on_change` for a callback that is no method of the widget ([OBSERVABLE.md](OBSERVABLE.md)) |
| `runtime/window.py` | flushes the queue at the start of a frame, before and after the scope flush ([GEOMETRY.md](GEOMETRY.md)) |
| app code | binds what ends at the widget's next unmount |
| a widget of the framework | follows a `State` passed to it, with `_observe`, or with `_follow` from a property setter |

### Sequence

#### A State fires into a widget

```mermaid
sequenceDiagram
    participant O as observable/
    participant H as held_subscription.py
    participant B as widget_binding.py
    participant F as a widget of the framework
    participant W as widget.py
    participant Bu as widget_builder.py
    participant Win as runtime/window.py

    alt the callback is a method of the widget
        opt _observe named a dependency or a scope
            H->>B: after_deliver(widget), once the method has the value
        end
    else any other callable
        O->>B: _on_change(value)
        B->>F: the callback(value)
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
        opt a named dependency on a ComposableWidget
            W->>Bu: _handle_scope_dependency(dependency)
        end
        opt no dependency is named, or no scope reads it
            W->>W: drop the layout cache, the paint cache, or both
        end
        B->>Bu: flush_scope_recompositions()
    end
```

### Promises

- A change that names a dependency or a scope calls the widget's
  `invalidate()` once until the next flush. A change on a widget with no app
  flushes the queue at once.

## The Lifecycle

`mount` and `unmount` run the hooks, the callbacks and the children. A
widget holds the `State` subscriptions made with its own methods: a mount
attaches them, an unmount detaches them.

### Structure

```mermaid
flowchart LR
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    lookup["widgeting/<br>context_lookup.py"]
    geometry["layout/<br>geometry.py"]
    callbacks["widgeting/<br>callbacks.py"]
    binding["widgeting/<br>widget_binding.py"]
    builder["widgeting/<br>widget_builder.py"]
    store["widgeting/<br>children_store.py"]
    pointer["runtime/<br>pointer.py"]
    window["runtime/<br>window.py"]
    viewmodel["widgeting/<br>view_model.py"]
    snapshot["dev/<br>snapshot.py"]
    held["widgeting/<br>held_subscription.py"]
    observable[observable/]
    probe["widgeting/<br>binding_probe.py"]
    app[app code]

    window -- "root.mount()<br>root.unmount()" --> lifecycle
    lifecycle -- "child.mount()<br>child.unmount()" --> lifecycle
    store -- "child.mount()<br>child.unmount()" --> lifecycle
    builder -- "built.mount()<br>built.unmount()" --> lifecycle
    lifecycle -- "forget_app_scope()" --> lookup
    lookup -- "_add_pre_mount_hook()" --> lifecycle
    geometry -- "_add_pre_mount_hook()<br>add_unmount_callback()" --> lifecycle
    viewmodel -- "_add_pre_mount_hook()<br>_add_unmount_hook()" --> lifecycle
    snapshot -- "set_mount_listener()" --> lifecycle
    lifecycle -- "write()" --> snapshot
    lifecycle -- "report_contained()<br>invoke_event_handler()" --> callbacks
    lifecycle -- "on_mount()<br>on_unmount()<br>callback()" --> app
    app -- "super().on_mount()<br>super().on_unmount()" --> builder
    app -- "super().on_unmount()" --> binding
    builder -- "super().on_mount()" --> lifecycle
    builder -- "super().on_unmount()" --> binding
    binding -- "super().on_unmount()" --> lifecycle
    lifecycle -- "cancel_all_for()" --> pointer
    app -- "add_mount_callback()<br>add_unmount_callback()<br>on_dispose()<br>super().on_mount()" --> lifecycle
    app -- "state.subscribe()" --> observable
    observable -- "_hold_subscription()" --> lifecycle
    binding -- "_hold()" --> lifecycle
    lifecycle -- "hold()<br>attach()<br>detach_all()" --> held
    held -- "_attach()<br>dispose()" --> observable
    observable -- "value" --> held
    held -- "method()" --> app
    held -- "notify_binding_probe()" --> probe
    held -- "after_deliver()" --> binding

    classDef endpoint fill:none
    class lookup,geometry,callbacks,binding,builder,store,pointer,window,viewmodel,snapshot,observable,app endpoint
```

| Module | Role |
| --- | --- |
| `widgeting/widget_lifecycle.py` | `LifecycleHostMixin`, a `SubscriptionOwner`: links the widget to its app; runs the hooks and the callbacks at each mount and unmount; holds the subscriptions made with the widget's methods; checks that the overrides chained |
| `widgeting/context_lookup.py` | forgets the remembered `AppScope` at a mount or unmount ([THEME_CONSUMPTION.md](THEME_CONSUMPTION.md)); `ContextProxy`, the base of a service proxy; for `AppProxy` and `WindowProxy`, a hook that remembers the app or the window at each mount ([APP_WINDOW.md](APP_WINDOW.md)) |
| `layout/geometry.py` | `GeometryProxy`, whose hook follows the nearest `Geometry` at each mount ([GEOMETRY.md](GEOMETRY.md)) |
| `widgeting/callbacks.py` | `report_contained`, which hands a contained hook exception to the listening sinks; `invoke_event_handler`, which contains a mount or unmount callback ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `widgeting/widget_binding.py` | disposes the bound `Disposable`s in the unmount chain; hands the lifecycle a widget's method that `_observe` follows, with what a change invalidates (The Bindings) |
| `widgeting/widget_builder.py` | builds the subtree in the mount chain and mounts it; unmounts it in the unmount chain (The Builder) |
| `widgeting/children_store.py` | mounts a child added to a mounted owner and unmounts a child it removes (The Children) |
| `runtime/pointer.py` | releases a widget's pointer captures when it unmounts ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `runtime/window.py` | mounts and unmounts the root ([APP_WINDOW.md](APP_WINDOW.md)) |
| `widgeting/view_model.py` | `ViewModel`, whose hooks start it at its owner's mount, or take its queued stop back, and at the unmount queue its stop, or stop it when the owner has no app ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| `dev/snapshot.py` | a reload's mount listener, which writes the `State` values of a widget's ViewModels and of the widget as its mount begins ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `widgeting/held_subscription.py` | `HeldSubscription`: attaches one held subscription while its widget is mounted; keeps its method as the plain function; calls it with a value it missed |
| `observable/` | `State` and `ComputedState` (`value.py`, `computed.py`) attach a held method and deliver its value; `StateBase.subscribe` (`protocols.py`) hands a subscription made with a widget's method to the widget ([OBSERVABLE.md](OBSERVABLE.md)) |
| `widgeting/binding_probe.py` | counts the updates delivered to each widget for the dev profiler |
| app code | the widget's overrides, callbacks and subscribed methods |

### Sequence

#### A widget mounts

```mermaid
sequenceDiagram
    participant S as children_store.py
    participant L as widget_lifecycle.py
    participant A as app code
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
    alt the override ran clean and a ComposableWidget never chained
        L->>L: raise RuntimeError naming the widget and the hook
    end
```

#### A widget unmounts

```mermaid
sequenceDiagram
    participant S as children_store.py
    participant L as widget_lifecycle.py
    participant A as app code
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
    participant A as app code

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
- A pre-mount hook runs at each mount, ahead of `on_mount`. One added to a
  mounted widget runs at once.
- An unmount hook runs at each unmount, once the children have unmounted.
  The widget still has its app while the hook runs.
- A hook added above `super().__init__()` is kept.
- The base `on_mount` and `on_unmount` end the chains. In a debug run, an
  override that ran clean but never reached them raises after the mount or
  the unmount. The `on_mount` check covers a `ComposableWidget` only. The
  window, the children store, the builder and a parent's `mount` or
  `unmount` contain the error.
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

## The Children

A widget's children live in a `ChildrenStore`. The store links each child to
its owner.

### Structure

```mermaid
flowchart LR
    children["widgeting/<br>widget_children.py"]
    store["widgeting/<br>children_store.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    widget["widgeting/<br>widget.py"]
    layout[layout/]
    window["runtime/<br>window.py"]
    app[app code]

    app -- "add_child()<br>remove_child()<br>clear_children()" --> children
    children -- "add()<br>remove()<br>clear()<br>snapshot()<br>view()" --> store
    store -- "child._parent" --> kernel
    store -- "child.mount()<br>child.unmount()" --> lifecycle
    store -- "owner.mark_needs_layout()" --> widget
    layout -- "children_snapshot()" --> children
    layout -- "reconcile()" --> store
    window -- "focus_traversal_children()" --> children

    classDef endpoint fill:none
    class lifecycle,kernel,widget,layout,window,app endpoint
```

| Module | Role |
| --- | --- |
| `widgeting/widget_children.py` | `ChildContainerMixin`: adds, removes and lists the children through the store; names the children keyboard traversal descends into |
| `widgeting/children_store.py` | `ChildrenStore`: keeps the children in order, applies the capacity and the overflow policy, sets and clears the parent link |
| `widgeting/widget_lifecycle.py` | mounts and unmounts a child (The Lifecycle) |
| `widgeting/widget_kernel.py` | holds the parent link (Overview) |
| `widgeting/widget.py` | marks the owner and its ancestors for layout (Overview) |
| `layout/` | the containers that lay the children out; `ForEach` (`for_each.py`) reconciles the store with its items ([LAYOUT.md](LAYOUT.md)) |
| `runtime/window.py` | the Tab traversal ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| app code | adds and removes children |

### Promises

- A child added to a mounted owner is mounted at once. A child removed is
  unmounted.
- A child is among its owner's `children` when its mount begins.
