# Widget Architecture

## Overview

A widget is one object composed from mixins, one module per concern: its
children, its mount, the `State`s it follows, its input and its layout.
`Widget` composes them. `ComposableWidget` adds a `build()`: the widget is
the host of the subtree `build()` returns, its built subtree. A subclass
overrides `on_mount` and `on_unmount`. Each override chains through
`super()` down to the base in `LifecycleHostMixin`. A pre-mount hook or an
unmount hook is a function another module adds to run at each mount or
unmount. A held subscription is a `State` subscription made with a method of
the widget. The widget attaches it while mounted.

### Structure

The types:

```mermaid
classDiagram
    BindingHostMixin <|-- Widget
    LifecycleHostMixin <|-- Widget
    InputHubMixin <|-- Widget
    ChildContainerMixin <|-- Widget
    WidgetKernel <|-- Widget
    BuilderHostMixin <|-- ComposableWidget
    Widget <|-- ComposableWidget
    SubscriptionOwner <|-- LifecycleHostMixin
    ChildContainerMixin *-- ChildrenStore
    ChildrenStore *-- Widget : the children
    BuilderHostMixin *-- Widget : the built subtree
    LifecycleHostMixin *-- HeldSubscription
```

| Class | Role |
| --- | --- |
| `Widget` | the base of every widget, composed from the mixins |
| `ComposableWidget` | a widget with a `build()` |
| `BuilderHostMixin` | builds and holds the built subtree (The Builder) |
| `BindingHostMixin` | follows a `State` for the widget; disposes what is bound to the widget |
| `LifecycleHostMixin` | the widget's mount, its hooks and its held subscriptions |
| `InputHubMixin` | the widget's input events ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `ChildContainerMixin` | the widget's children |
| `WidgetKernel` | the parent link, the sizing, the rects, the layout, the paint and the hit test ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `ChildrenStore` | the children of one widget, in order |
| `HeldSubscription` | one held subscription |
| `SubscriptionOwner` | an owner that `StateBase.subscribe` hands a subscription made with its method ([OBSERVABLE.md](OBSERVABLE.md)) |

A mount spreads through the tree:

```mermaid
flowchart LR
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    builder["widgeting/<br>widget_builder.py"]
    binding["widgeting/<br>widget_binding.py"]
    children["widgeting/<br>widget_children.py"]
    store["widgeting/<br>children_store.py"]
    held["widgeting/<br>held_subscription.py"]
    subclass[a Widget subclass]
    window["runtime/<br>window.py"]
    lookup["widgeting/<br>context_lookup.py"]
    geometry["layout/<br>geometry.py"]
    viewmodel["widgeting/<br>view_model.py"]
    snapshot["dev/<br>snapshot.py"]
    pointer["runtime/<br>pointer.py"]
    callbacks["widgeting/<br>callbacks.py"]

    window -- "mounts and unmounts the root" --> lifecycle
    lifecycle -- "mounts and unmounts each child" --> lifecycle
    lifecycle -- "the children to mount" --> children
    store -- "mounts an added child, unmounts a removed one" --> lifecycle
    builder -- "mounts and unmounts the built subtree" --> lifecycle
    lifecycle -- "the mount and unmount overrides" --> subclass
    lifecycle -- "the mount and unmount overrides" --> builder
    lifecycle -- "the unmount override" --> binding
    subclass -- "mount and unmount callbacks" --> lifecycle
    lifecycle -- "attaches and detaches the held subscriptions" --> held
    lookup -- "a pre-mount hook" --> lifecycle
    geometry -- "follows the mount and the unmount" --> lifecycle
    viewmodel -- "a pre-mount hook and an unmount hook" --> lifecycle
    lifecycle -- "forgets the remembered app scope" --> lookup
    snapshot -- "listens for each mount as it begins" --> lifecycle
    lifecycle -- "releases the pointer captures" --> pointer
    lifecycle -- "contains a failing override or callback" --> callbacks

    classDef endpoint fill:none
    class subclass,window,lookup,geometry,viewmodel,snapshot,pointer,callbacks endpoint
```

A widget holds its subscriptions:

```mermaid
flowchart LR
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    binding["widgeting/<br>widget_binding.py"]
    held["widgeting/<br>held_subscription.py"]
    subclass[a Widget subclass]
    observable[observable/]

    subclass -- "subscribes with its own method" --> observable
    observable -- "hands that subscription to the widget" --> lifecycle
    subclass -- "follows a State" --> binding
    binding -- "holds a followed method" --> lifecycle
    subclass -- "binds what ends at the next unmount" --> binding
    binding -- "subscribes a plain callback" --> observable
    binding -- "disposes what is bound" --> observable
    lifecycle -- "attaches while mounted" --> held
    held -- "attaches the method" --> observable
    held -- "the value it missed" --> subclass

    classDef endpoint fill:none
    class subclass,observable endpoint
```

A change reaches the next frame:

```mermaid
flowchart LR
    held["widgeting/<br>held_subscription.py"]
    binding["widgeting/<br>widget_binding.py"]
    widget["widgeting/<br>widget.py"]
    builder["widgeting/<br>widget_builder.py"]
    subclass[a Widget subclass]
    observable[observable/]
    window["runtime/<br>window.py"]
    probe["widgeting/<br>binding_probe.py"]

    observable -- "each new value" --> held
    held -- "delivers the value" --> subclass
    held -- "counts each update" --> probe
    held -- "what the change invalidates" --> binding
    observable -- "a plain callback's change" --> binding
    binding -- "calls the plain callback" --> subclass
    binding -- "what the change invalidates" --> widget
    widget -- "requests a frame" --> window
    widget -- "a dependency or a scope to recompose" --> builder
    builder -- "requests a frame" --> widget
    window -- "flushes the invalidations at the frame's start" --> binding
    window -- "flushes the recompositions at the frame's start" --> builder
    binding -- "flushes the recompositions after its own queue" --> builder

    classDef endpoint fill:none
    class subclass,observable,window,probe endpoint
```

A child is linked to its parent:

```mermaid
flowchart LR
    children["widgeting/<br>widget_children.py"]
    store["widgeting/<br>children_store.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    builder["widgeting/<br>widget_builder.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    widget["widgeting/<br>widget.py"]
    subclass[a Widget subclass]
    layout[layout/]
    window["runtime/<br>window.py"]
    walks[the upward walks]

    subclass -- "adds and removes children" --> children
    children -- "keeps the children" --> store
    layout -- "reconciles the children with its items" --> store
    store -- "sets and clears the parent link" --> kernel
    builder -- "sets and clears the built subtree's parent link" --> kernel
    store -- "mounts an added child, unmounts a removed one" --> lifecycle
    store -- "marks the owner for layout" --> widget
    widget -- "marks the ancestors for layout" --> kernel
    walks -- "follow the parent links" --> kernel
    kernel -- "the children to paint and hit-test" --> children
    window -- "the children Tab descends into" --> children

    classDef endpoint fill:none
    class subclass,layout,window,walks endpoint
```

| Module | Role |
| --- | --- |
| `widgeting/widget.py` | `Widget` and `ComposableWidget`: turns what a change invalidates into a dropped cache, a recomposed scope and a frame request |
| `widgeting/widget_builder.py` | builds, links, mounts and recomposes the built subtree (The Builder) |
| `widgeting/widget_binding.py` | follows a `State` for the widget, queues what its changes invalidate, and disposes what is bound at the next unmount |
| `widgeting/widget_lifecycle.py` | mounts and unmounts a widget and its children, with its overrides, its callbacks, its hooks and its held subscriptions |
| `widgeting/held_subscription.py` | attaches one held subscription while its owner listens, and calls it with the value it missed |
| `widgeting/widget_children.py` | the widget's calls on its children, and the children Tab descends into |
| `widgeting/children_store.py` | keeps the children in order; links and mounts a child as it joins, unmounts and unlinks it as it leaves |
| `widgeting/widget_kernel.py` | holds the parent link, and walks down to the children to paint and hit-test them |
| a Widget subclass | the widget's own code: its overrides, its callbacks, the methods it subscribes with and the children it adds |
| `runtime/window.py` | the window, which owns the root ([APP_WINDOW.md](APP_WINDOW.md)) |
| `observable/` | the `State`s a widget follows ([OBSERVABLE.md](OBSERVABLE.md)) |
| `widgeting/context_lookup.py` | the `.of()` lookups, the remembered `AppScope` and `ContextProxy` ([APP_WINDOW.md](APP_WINDOW.md)) |
| `layout/geometry.py` | `GeometryProxy`, which follows the nearest `Geometry` ([GEOMETRY.md](GEOMETRY.md)) |
| `widgeting/view_model.py` | `ViewModel`, active while its widget is mounted ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| `dev/snapshot.py` | the hot reload's mount listener ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `runtime/pointer.py` | the pointer captures ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `widgeting/callbacks.py` | the containment of a failing callback ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `widgeting/binding_probe.py` | the dev profiler's count of the updates delivered to each widget |
| `layout/` | the containers; `ForEach` (`for_each.py`) reconciles its children ([LAYOUT.md](LAYOUT.md)) |
| the upward walks | the lookups that climb the parent links, such as `context_lookup.py` and `runtime/shortcut_dispatch.py` |

### Sequence

#### A widget mounts

```mermaid
sequenceDiagram
    participant S as children_store.py
    participant L as widget_lifecycle.py
    participant D as dev/snapshot.py
    participant V as view_model.py
    participant H as held_subscription.py
    participant W as a Widget subclass
    participant B as widget_builder.py
    participant C as widget_lifecycle.py of a child

    S->>L: mounts the widget
    opt a mount listener is set
        L->>D: the widget, as its mount begins
    end
    L->>V: runs the pre-mount hooks
    L->>H: attaches the held subscriptions
    L->>W: runs the mount override
    W->>B: chains the mount override
    B->>L: chains to the base
    B->>C: builds the subtree, then mounts it
    L->>W: runs the mount callbacks
    L->>C: mounts each child
```

#### A widget unmounts

```mermaid
sequenceDiagram
    participant S as children_store.py
    participant L as widget_lifecycle.py
    participant H as held_subscription.py
    participant W as a Widget subclass
    participant B as widget_builder.py
    participant Bi as widget_binding.py
    participant C as widget_lifecycle.py of a child
    participant P as runtime/pointer.py
    participant V as view_model.py

    S->>L: unmounts the widget
    L->>H: detaches the held subscriptions
    L->>W: runs the unmount override
    W->>B: chains the unmount override
    B->>C: unmounts the built subtree
    B->>Bi: chains the unmount override
    Bi->>L: disposes what is bound, then chains to the base
    L->>W: runs the unmount and dispose callbacks
    L->>C: unmounts each child
    L->>P: releases the pointer captures
    L->>V: runs the unmount hooks
```

#### A change reaches the next frame

```mermaid
sequenceDiagram
    participant O as observable/
    participant H as held_subscription.py
    participant W as a Widget subclass
    participant Bi as widget_binding.py
    participant Wi as widget.py
    participant Win as runtime/window.py
    participant B as widget_builder.py

    O->>H: a new value
    H->>W: delivers it to the widget's method
    opt the subscription names a dependency or a scope
        H->>Bi: queues what the change invalidates
        Bi->>Wi: requests a frame, at the widget's first entry
        Wi->>Win: requests a frame
        Win->>Bi: flushes the queue at the start of the frame
        Bi->>Wi: the dependency or the scope the change names
        Wi->>B: queues the scopes that read it or that it names
        Bi->>B: flushes the queued recompositions
    end
```

### Rules

- In the bases of `Widget` and `ComposableWidget`, `LifecycleHostMixin`
  follows every mixin that overrides `on_mount` or `on_unmount`.
- No mixin module imports `widget.py` at its top level.
- A pre-mount hook, an unmount hook or a held subscription added above
  `super().__init__()` is kept.
- The rects and `_needs_layout` are written through `set_layout_rect`,
  `set_last_rect`, `clear_last_rect`, `mark_needs_layout` and
  `clear_needs_layout` only.
- `_parent` is written by the children store and the builder only.
- The children store and the builder clear a child's `_parent` only while it
  still points at their owner.
- A child is among its owner's `children` as its mount begins.
- A link back from a widget's part to the widget is weak: the parent link,
  the store's owner, a layout engine's or an interaction node's widget, a
  detached held subscription's method, and a callback the widget handed a
  node of its own.
- The queues of pending invalidations and pending recompositions hold each
  widget by a weak reference.

## The Builder

A `ComposableWidget` is the host of the subtree its `build()` returns.
Inside `build()`, a scope names a part of that subtree. The host keeps each
scope's subtree in a `ScopedFragment`, and an invalidation rebuilds only the
scope it names.

### Structure

A build renders its scopes:

```mermaid
flowchart LR
    host[BuilderHostMixin]
    context[BuildScopeContext]
    scope[RecomposeScope]
    handle[ScopeHandle]
    fragment[ScopedFragment]
    metadata[ScopeMetadata]
    code[the host's code]
    dependency["theme/<br>dependency.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]

    host -- "builds the subtree" --> code
    host -- "marks itself the theme's reader" --> dependency
    host -- "opens the scope tree for one build" --> context
    code -- "renders a scope" --> host
    context -- "enters a named scope" --> scope
    context -- "yields the scope's handle" --> handle
    handle -- "names its scope" --> scope
    host -- "holds each scope's subtree" --> fragment
    fragment -- "builds the scope's subtree" --> code
    host -- "records the dependencies a scope's widget declares" --> metadata
    host -- "links the built subtree to the host" --> kernel
    host -- "mounts and unmounts the built subtree" --> lifecycle

    classDef endpoint fill:none
    class code,dependency,kernel,lifecycle endpoint
```

An invalidation recomposes a scope:

```mermaid
flowchart LR
    host[BuilderHostMixin]
    handle[ScopeHandle]
    fragment[ScopedFragment]
    metadata[ScopeMetadata]
    code[the host's code]
    widget["widgeting/<br>widget.py"]
    binding["widgeting/<br>widget_binding.py"]
    window["runtime/<br>window.py"]
    dependency["theme/<br>dependency.py"]

    code -- "invalidates a scope" --> handle
    handle -- "invalidates its scope" --> host
    code -- "invalidates a scope by its id" --> host
    widget -- "a dependency or a scope a change names" --> host
    host -- "the scopes that read a dependency" --> metadata
    host -- "requests a frame" --> widget
    window -- "flushes the queued recompositions" --> host
    binding -- "flushes the queued recompositions" --> host
    host -- "rebuilds the scope" --> fragment
    fragment -- "builds the scope's subtree" --> code
    dependency -- "rebuilds a host that read the theme" --> host

    classDef endpoint fill:none
    class code,widget,binding,window,dependency endpoint
```

| Class | Role |
| --- | --- |
| `BuilderHostMixin` | the host: builds, holds and rebuilds the built subtree, and queues the scopes to recompose |
| `BuildScopeContext` | the stack of scopes entered while one `build()` runs |
| `RecomposeScope` | one scope, named within its enclosing scope |
| `ScopeHandle` | what `scope()` yields: the scope's id and its invalidation |
| `ScopedFragment` | a `ComposableWidget` that holds one scope's subtree and rebuilds it from the scope's factory |
| `ScopeMetadata` | the layout and paint dependencies that one scope's widget declares |
| the host's code | the subclass's `build()`, its scope factories and its invalidations, such as those of `ForEach` and `Card` |
| `widgeting/widget.py` | requests the frame and routes what a change names to the host (Overview) |
| `widgeting/widget_binding.py` | the queue of invalidations, flushed ahead of the recompositions (Overview) |
| `widgeting/widget_kernel.py` | holds the parent link (Overview) |
| `widgeting/widget_lifecycle.py` | mounts and unmounts a widget (Overview) |
| `runtime/window.py` | the window ([APP_WINDOW.md](APP_WINDOW.md)) |
| `theme/dependency.py` | the record of which host read the theme ([THEME_CONSUMPTION.md](THEME_CONSUMPTION.md)) |

### Sequence

#### A scope recomposes

```mermaid
sequenceDiagram
    participant A as the host's code
    participant Hd as ScopeHandle
    participant Ho as BuilderHostMixin
    participant Wi as widget.py
    participant Win as runtime/window.py
    participant F as ScopedFragment

    A->>Hd: invalidates the scope
    Hd->>Ho: invalidates its scope
    opt the first scope queued for this host
        Ho->>Wi: requests a frame
    end
    Win->>Ho: flushes the queue at the start of the frame
    Ho->>F: rebuilds the scope
    F->>A: builds the scope's subtree
```

### Rules

- A built subtree is linked to its host as soon as it is built.
- A host holds the subtree it built when that subtree's mount begins.
- Outside `widgeting/`, the built subtree is read as `built_child`.
