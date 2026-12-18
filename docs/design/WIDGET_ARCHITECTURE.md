# Widget Architecture

## Overview

The widget architecture gives each widget its children, its mount, the
`State`s it follows, the subtree its `build()` returns and how far its paint
reaches.

### Structure

#### A mount spreads through the tree

A mount or an unmount, from the window, a harness or a parent to each widget
below it.

```mermaid
flowchart LR
    window[the window]
    harnesses[the harnesses]
    entries[the overlay's entries]
    store["widgeting/<br>children_store.py"]
    builder["widgeting/<br>widget_builder.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    children["widgeting/<br>widget_children.py"]

    window -- "mounts and unmounts the root" --> lifecycle
    harnesses -- "mount and unmount the root they host" --> lifecycle
    lifecycle -- "the children to mount and unmount" --> children
    store -- "mounts an added child, unmounts a removed one" --> lifecycle
    builder -- "mounts and unmounts the built subtree" --> lifecycle
    entries -- "unmount the widget of a disposed entry" --> lifecycle

    classDef endpoint fill:none
    class window,harnesses,entries endpoint
```

#### A mount runs on one widget

One widget's mount or unmount, from its lifecycle to the code each step
runs.

```mermaid
flowchart LR
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    builder["widgeting/<br>widget_builder.py"]
    binding["widgeting/<br>widget_binding.py"]
    held["widgeting/<br>held_subscription.py"]
    subclass[a Widget subclass]
    lifecyclemods["modifiers/<br>lifecycle.py"]
    lookup["widgeting/<br>context_lookup.py"]
    started[the objects the mount starts]
    snapshot["dev/<br>snapshot.py"]
    pointer["runtime/<br>pointer.py"]
    callbacks["widgeting/<br>callbacks.py"]
    report["common/<br>contained.py"]
    observable[observable/]

    lifecycle -- "the mount and unmount overrides" --> subclass
    lifecycle -- "the mount and unmount overrides" --> builder
    lifecycle -- "the unmount override" --> binding
    binding -- "disposes what is bound" --> observable
    subclass & lifecyclemods -- "mount and unmount callbacks" --> lifecycle
    lifecycle -- "attaches and detaches the held subscriptions" --> held
    lookup -- "a hook for each mount" --> lifecycle
    lifecycle -- "forgets the remembered app scope" --> lookup
    started -- "what runs at each mount and each unmount" --> lifecycle
    snapshot -- "listens for each mount as it begins" --> lifecycle
    lifecycle -- "releases the pointer captures" --> pointer
    lifecycle -- "runs the callbacks and contains a failure" --> callbacks
    lifecycle -- "reports a failing override, hook or dispose callback" --> report

    classDef endpoint fill:none
    class subclass,lifecyclemods,lookup,started,snapshot,pointer,callbacks,report,observable endpoint
```

#### An owner holds its subscriptions

A subscription, from the widget or the `ViewModel` that makes it to the part
that keeps it.

```mermaid
flowchart LR
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    binding["widgeting/<br>widget_binding.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    held["widgeting/<br>held_subscription.py"]
    subclass[a Widget subclass]
    viewmodel["widgeting/<br>view_model.py"]
    observable[observable/]

    subclass -- "subscribes with its own method" --> observable
    observable -- "hands that subscription to the widget" --> lifecycle
    subclass -- "follows a State" --> binding
    kernel -- "follows the State a size or the padding is given as" --> binding
    binding -- "holds a followed method" --> lifecycle
    subclass -- "binds what ends at the next unmount" --> binding
    binding -- "subscribes a plain callback" --> observable
    lifecycle -- "attaches while mounted" --> held
    viewmodel -- "holds its own subscriptions while it is active" --> held
    held -- "attaches the method" --> observable
    held -- "the value it missed" --> subclass

    classDef endpoint fill:none
    class subclass,viewmodel,observable endpoint
```

#### A change invalidates a widget

A `State`'s change, from its new value to the flush at the next frame's
start.

```mermaid
flowchart LR
    held["widgeting/<br>held_subscription.py"]
    binding["widgeting/<br>widget_binding.py"]
    widget["widgeting/<br>widget.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    builder["widgeting/<br>widget_builder.py"]
    subclass[a Widget subclass]
    observable[observable/]
    window[the window]
    harnesses[the harnesses]
    settle[the settle]
    framestart["widgeting/<br>frame_start.py"]
    profiler[the dev profiler]
    engine["layout/<br>layout_engine.py"]
    report["common/<br>contained.py"]

    observable -- "each new value" --> held
    held -- "delivers the value" --> subclass
    held & binding -- "count each update" --> profiler
    held -- "what the change invalidates" --> binding
    observable -- "a plain callback's change" --> binding
    binding -- "calls the plain callback" --> subclass
    binding -- "requests a frame" --> widget
    binding -- "what the change invalidates" --> widget
    widget -- "marks the widget for layout and paint" --> kernel
    widget -- "drops the paint cache a change names" --> subclass
    widget -- "drops the cache of the widget's layout" --> engine
    widget -- "requests a frame" --> window
    widget -- "requests a frame" --> harnesses
    widget -- "a dependency or a scope to recompose" --> builder
    builder -- "requests a frame" --> widget
    window -- "runs a frame start at each frame" --> framestart
    settle -- "runs a frame start before its layout" --> framestart
    binding & builder -- "run a frame start of their own for a widget with no app" --> framestart
    framestart -- "flushes the queues, or one widget's alone" --> binding & builder
    binding -- "flushes the recompositions after its own queue" --> builder
    builder -- "counts each recomposition" --> profiler
    binding & builder -- "report a failing invalidation or rebuild" --> report

    classDef endpoint fill:none
    class subclass,observable,window,harnesses,settle,framestart,profiler,engine,report endpoint
```

#### A child joins its parent

A child, from the code that adds it to its parent link and its mount.

```mermaid
flowchart LR
    children["widgeting/<br>widget_children.py"]
    store["widgeting/<br>children_store.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    builder["widgeting/<br>widget_builder.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    widget["widgeting/<br>widget.py"]
    subclass[a Widget subclass]
    foreach["layout/<br>for_each.py"]

    subclass -- "adds and removes children" --> children
    children -- "keeps the children" --> store
    foreach -- "reconciles the children with its items" --> store
    store -- "sets and clears the parent link" --> kernel
    builder -- "sets and clears the built subtree's parent link" --> kernel
    store -- "mounts an added child, unmounts a removed one" --> lifecycle
    builder -- "mounts and unmounts the built subtree" --> lifecycle
    store -- "marks the owner for layout" --> widget

    classDef endpoint fill:none
    class subclass,foreach endpoint
```

#### A walk climbs the parent links

A walk, from a widget up through its ancestors.

```mermaid
flowchart LR
    widget["widgeting/<br>widget.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    walks[the upward walks]

    walks -- "find the nearest ancestor of a type" --> widget
    walks -- "follow the parent links" --> kernel
    widget -- "climbs the parent links" --> kernel

    classDef endpoint fill:none
    class walks endpoint
```

#### A walk descends into the children

A walk, from a widget down through its children and its built subtree.

```mermaid
flowchart LR
    children["widgeting/<br>widget_children.py"]
    builder["widgeting/<br>widget_builder.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    walks[the downward walks]

    kernel -- "the children to paint and hit-test" --> children
    walks -- "the children a walk descends into" --> children
    walks -- "the built subtree a walk descends into" --> builder

    classDef endpoint fill:none
    class walks endpoint
```

#### A reach is reported

A widget's reach, from the widget that knows it to the code that reads it.

```mermaid
flowchart LR
    bounds["rendering/<br>visual_bounds.py"]
    widget["widgeting/<br>widget.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    transformers[the transform modifiers]
    movers[the other widgets whose reach changes without a layout]
    cull[the cull]
    paintcache["rendering/skia/<br>paint_cache.py"]

    transformers -- "measure their child's reach under the transform" --> bounds
    movers & transformers -- "tell the containers above that their reach changed" --> kernel
    cull -- "skips a child whose rect and reach lie outside the clip" --> widget
    cull -- "keeps the children's largest reach on their container" --> kernel
    paintcache -- "sizes a recording to its widget's rect and reach" --> widget

    classDef endpoint fill:none
    class transformers,movers,cull,paintcache endpoint
```

#### A subtree is faded

A fade, from the widget that fades a subtree to the layer cut to where the
subtree paints.

```mermaid
flowchart LR
    reach["widgeting/<br>paint_reach.py"]
    widget["widgeting/<br>widget.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    children["widgeting/<br>widget_children.py"]
    builder["widgeting/<br>widget_builder.py"]
    faders[the faders]
    measured[the measured widgets]
    canvas[the canvas]

    faders -- "ask where a subtree paints" --> reach
    reach -- "asks each widget for its reach at its layout rect" --> widget
    reach -- "walks the children" --> children
    reach -- "walks the built subtree" --> builder
    measured -- "measure how far they paint past their rect" --> reach
    reach -- "lapses a kept reach the paint generation outran" --> kernel
    widget -- "advances the paint generation at each invalidation" --> kernel
    faders -- "fade the subtree on a layer cut to where it paints" --> canvas

    classDef endpoint fill:none
    class faders,measured,canvas endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgeting/widget.py` | `Widget` and `ComposableWidget`, a `Widget` with a `build()`: the bases every widget derives from |
| `widgeting/widget_builder.py` | `BuilderHostMixin`, the host of the subtree `build()` returns and of the scopes in it (The Builder) |
| `widgeting/widget_binding.py` | `BindingHostMixin`: the `State`s a widget follows, and the queue of what their changes invalidate |
| `widgeting/widget_lifecycle.py` | `LifecycleHostMixin`, a `SubscriptionOwner`: the one path a widget and its children are mounted and unmounted through |
| `widgeting/held_subscription.py` | `HeldSubscription`, a `State` subscription its owner holds, attached while the owner listens and called with the value it missed |
| `widgeting/widget_children.py` | `ChildContainerMixin`: the widget's calls on its children, and the children a walk descends into |
| `widgeting/children_store.py` | `ChildrenStore`, the children of one widget in order, each linked and mounted as it joins and unmounted and unlinked as it leaves |
| `widgeting/widget_kernel.py` | `WidgetKernel`, the state every widget carries, such as its parent link, its rects, its paint generation and its children's largest reach |
| `widgeting/paint_reach.py` | `subtree_paint_bounds`, where a subtree paints, and `DrawnReach`, what one paint drew past its rect |
| `rendering/visual_bounds.py` | `transformed_outsets`, the reach of a rect under a transform, from the reach it has before it |
| a Widget subclass | the widget's own code: its overrides, the callbacks registered on it, the methods it subscribes with and the children it adds |
| the window | the window, which owns the root and runs each frame: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the harnesses | what a test mounts a tree on and settles: `testing/mount.py` and `testing/harness.py` ([TESTING.md](TESTING.md)) |
| the overlay's entries | the entries an overlay shows, each of which unmounts its widget as it is disposed: `overlay/overlay_entry.py` ([OVERLAY.md](OVERLAY.md)) |
| `observable/` | the `State`s a widget follows, whose subscriptions land on `StateBase` in `observable/protocols.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `modifiers/lifecycle.py` | `on_mount` and `on_unmount`, a callback registered on the widget itself ([MODIFIER.md](MODIFIER.md)) |
| `widgeting/context_lookup.py` | the `.of()` lookups, with the remembered `AppScope` and `ContextProxy` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the objects the mount starts | the objects a widget holds whose start runs at the widget's mount and whose stop follows its unmount: `GeometryProxy` in `layout/geometry.py`, `ViewModel` in `widgeting/view_model.py` and an obstacle's mark in `overlay/obstacles.py` ([GEOMETRY.md](GEOMETRY.md), [VIEW_MODEL.md](VIEW_MODEL.md), [OVERLAY.md](OVERLAY.md)) |
| `widgeting/view_model.py` | `ViewModel`, a `SubscriptionOwner` that listens while it is active ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| `dev/snapshot.py` | the hot reload's mount listener ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `runtime/pointer.py` | the pointer captures ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `widgeting/callbacks.py` | the run of a callback, an async one as a task, and the containment of its failure ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `common/contained.py` | the report of a contained failure to a test's harness ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the dev profiler | the count of the updates delivered to each widget and of each recomposition: `widgeting/binding_probe.py` and `dev/profiling.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the settle | the pass a dev bridge action or a test runs to bring the tree up to date outside a frame: `_interaction/action.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `widgeting/frame_start.py` | the frame start, which runs the frame-start queues in one order for a frame, a one-shot render, a settle and a widget with no app |
| `layout/layout_engine.py` | the layout engine a container lays its children out with, and its cache ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `layout/for_each.py` | `ForEach`, which reconciles its children with its items ([LAYOUT.md](LAYOUT.md)) |
| the upward walks | the code that climbs the parent links, such as `widgeting/context_lookup.py`, `runtime/shortcut_dispatch.py` and a design system's menus ([APP_WINDOW.md](APP_WINDOW.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [MATERIAL.md](MATERIAL.md)) |
| the downward walks | the code that descends through a widget's children and its built subtree, such as the Tab traversal in `runtime/window.py`, `theme/dependency.py` and `layout/layout_utils.py` ([APP_WINDOW.md](APP_WINDOW.md), [THEME.md](THEME.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the transform modifiers | the modifiers that move, scale or fade their child at paint: `modifiers/transform.py` and `modifiers/visible.py` ([MODIFIER.md](MODIFIER.md)) |
| the other widgets whose reach changes without a layout | the widgets whose shadows, focus ring or divider change their reach: `widgets/box.py`, `widgets/clickable.py` and a design system's list items ([BOX.md](BOX.md), [MATERIAL.md](MATERIAL.md)) |
| the cull | the paint of a container's children, which skips a child that lies outside the clip: `layout/layout_utils.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `rendering/skia/paint_cache.py` | `CachedPaintMixin`, a widget's recording sized to its rect and reach ([BOX.md](BOX.md)) |
| the faders | the widgets that fade a subtree on a layer: `modifiers/transform.py` and `modifiers/visible.py`, and a design system's disabled button and page transition ([MODIFIER.md](MODIFIER.md), [MATERIAL.md](MATERIAL.md)) |
| the measured widgets | the widgets whose reach is known once painted: `widgets/text.py`, and a design system's text fields, search bars and date pickers ([TYPOGRAPHY.md](TYPOGRAPHY.md), [MATERIAL.md](MATERIAL.md)) |
| the canvas | the Skia canvas, with the opacity layer a fade is drawn on: `rendering/skia/color.py` |

### Sequence

#### A widget mounts

One widget's mount, from the store that mounts it to its children's mounts.

```mermaid
sequenceDiagram
    participant S as widgeting/<br>children_store.py
    participant L as widgeting/<br>widget_lifecycle.py
    participant D as dev/<br>snapshot.py
    participant K as widgeting/<br>context_lookup.py
    participant F as the objects the mount starts
    participant H as widgeting/<br>held_subscription.py
    participant W as a Widget subclass
    participant B as widgeting/<br>widget_builder.py
    participant C as widgeting/<br>widget_lifecycle.py (child)

    S->>L: mounts the widget
    opt a mount listener is set
        L->>D: reports the widget as its mount begins
    end
    L->>K: forgets the remembered app scope
    loop each pre-mount hook, in the order it was added
        alt a ContextProxy's
            L->>K: runs the hook
        else a GeometryProxy's, a ViewModel's or an obstacle's mark
            L->>F: runs the hook
        end
    end
    L->>H: attaches the held subscriptions
    L->>W: runs the mount override
    W->>B: chains the mount override
    B->>L: chains to the base
    opt the host holds no subtree
        B->>W: builds the subtree
    end
    B->>C: mounts the subtree it holds
    L->>W: runs the mount callbacks
    L->>C: mounts each child
```

#### A widget unmounts

One widget's unmount, from the store that unmounts it to the app scope it
forgets.

```mermaid
sequenceDiagram
    participant S as widgeting/<br>children_store.py
    participant L as widgeting/<br>widget_lifecycle.py
    participant H as widgeting/<br>held_subscription.py
    participant W as a Widget subclass
    participant B as widgeting/<br>widget_builder.py
    participant Bi as widgeting/<br>widget_binding.py
    participant O as observable/
    participant C as widgeting/<br>widget_lifecycle.py (child)
    participant P as runtime/<br>pointer.py
    participant F as the objects the mount starts
    participant K as widgeting/<br>context_lookup.py

    S->>L: unmounts the widget
    L->>H: detaches the held subscriptions
    L->>W: runs the unmount override
    W->>B: chains the unmount override
    B->>C: unmounts the built subtree
    B->>Bi: chains the unmount override
    Bi->>O: disposes what is bound
    Bi->>L: chains to the base
    loop each unmount callback, in the order it was added
        alt a GeometryProxy's
            L->>F: runs the callback
        else
            L->>W: runs the callback
        end
    end
    L->>W: runs the dispose callbacks
    L->>W: cancels the mount callbacks still running
    L->>C: unmounts each child
    L->>P: releases the pointer captures
    L->>F: runs the unmount hooks
    L->>K: forgets the remembered app scope
```

#### A change reaches the next frame

One change of a held `State`, from its new value to the recomposed scopes.

```mermaid
sequenceDiagram
    participant O as observable/
    participant H as widgeting/<br>held_subscription.py
    participant W as a Widget subclass
    participant Bi as widgeting/<br>widget_binding.py
    participant Wi as widgeting/<br>widget.py
    participant K as widgeting/<br>widget_kernel.py
    participant Win as the window
    participant FS as widgeting/<br>frame_start.py
    participant B as widgeting/<br>widget_builder.py

    O->>H: a new value
    H->>W: delivers it to the widget's method
    opt the subscription names a dependency or a scope
        H->>Bi: queues what the change invalidates
        Bi->>Wi: requests a frame, at the widget's first entry
        Wi->>Win: requests a frame
        Win->>FS: runs the frame start
        FS->>Bi: flushes the queue
        Bi->>Wi: the dependency or the scope the change names
        alt it names a scope, or a dependency a scope reads
            Wi->>B: queues the scopes that read it or that it names
        else
            Wi->>K: marks the widget for layout, unless only its paint is named
            Wi->>W: drops its paint cache, unless only its layout is named
        end
        Bi->>B: flushes the queued recompositions
    end
```

#### A faded subtree over two frames

One faded subtree over two frames, from the paint that keeps a reach to the
fade that reads it.

```mermaid
sequenceDiagram
    participant M as the measured widgets
    participant R as widgeting/<br>paint_reach.py
    participant Wi as widgeting/<br>widget.py
    participant K as widgeting/<br>widget_kernel.py
    participant F as the faders
    participant C as the canvas

    M->>R: measures how far this paint draws past its rect
    opt a change after that paint
        Wi->>K: advances the paint generation of the changed widget and each ancestor
    end
    F->>R: asks where the subtree paints
    loop each widget of the subtree, at its layout rect
        alt the widget measures its paint
            R->>M: asks the widget for its reach
            M->>R: checks the reach its last paint kept
            R->>K: reads the widget's paint generation
            M->>R: answers the reach, none when the size or the generation moved
        else
            R->>Wi: asks the widget for its reach
            Wi->>R: answers the reach
        end
    end
    alt every reach is known
        R->>F: the bounds
        F->>C: saves a layer cut to the bounds
    else
        R->>F: no bounds
        F->>C: saves a layer over the whole clip
    end
    F->>Wi: paints the subtree on the layer
    opt a widget of the subtree measures its paint
        M->>R: measures how far this paint draws past its rect, for the next frame
    end
    F->>C: restores the layer
```

### Rules

- In the bases of `Widget` and `ComposableWidget`, `LifecycleHostMixin`
  follows every mixin that overrides `on_mount` or `on_unmount`.
- A module that `widget.py` imports, directly or through another, imports
  from `widget.py` only inside a function or under `TYPE_CHECKING`.
- `widget_binding.py` and `widget_builder.py` import from `frame_start.py`
  only inside a function.
- `widget_builder.py` imports from `theme/` only inside a function.
- `widgeting/` and `rendering/visual_bounds.py` import no design system's
  package.
- Above `super().__init__()`, `_mounted` is `False`.
- A pre-mount hook, an unmount hook or a held subscription added above
  `super().__init__()` is kept.
- After construction, `_layout_rect`, `_last_rect` and `_needs_layout` are
  written through `set_layout_rect`, `set_last_rect`, `clear_last_rect`,
  `mark_needs_layout` and `clear_needs_layout` only.
- `_parent` is written by the children store and the builder only.
- The children store and the builder clear a child's `_parent` only while it
  still points at their owner.
- A child is among its owner's `children` as its mount begins.
- A part a widget holds links back to the widget weakly or not at all, such
  as a child's parent link, the store's owner and a held subscription's
  method, kept as the plain function.
- A subtree its parent dropped is freed by reference counting.
- The queues of pending rebuilds, pending invalidations and pending
  recompositions hold each widget by a weak reference.
- `_paint_generation` is written by `WidgetKernel._mark_replay_dirty`
  alone.

## The Builder

The builder lets a widget describe its subtree in a `build()`. It rebuilds
only the part a change touches.

### Structure

#### A build renders its scopes

One build, from the host to the subtrees of its scopes.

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
    context -- "registers each scope it enters" --> host
    context -- "yields the scope's handle" --> handle
    host -- "rebuilds a scope's fragment when it is new or invalidated" --> fragment
    host -- "unmounts the fragment of a scope the build left out" --> fragment
    fragment -- "builds the scope's subtree" --> code
    host -- "records the dependencies a scope's widget declares" --> metadata
    host -- "links the built subtree to the host" --> kernel
    host -- "mounts the built subtree" --> lifecycle

    classDef endpoint fill:none
    class code,dependency,kernel,lifecycle endpoint
```

#### A rebuild is asked for

A rebuild, from the code, the change or the theme that asks for it to the
subtree built again.

```mermaid
flowchart LR
    host[BuilderHostMixin]
    handle[ScopeHandle]
    fragment[ScopedFragment]
    code[the host's code]
    widget["widgeting/<br>widget.py"]
    flushes[the flushes]
    dependency["theme/<br>dependency.py"]

    code -- "invalidates a scope" --> handle
    handle -- "invalidates its scope" --> host
    code -- "invalidates a scope by its id" --> host
    code -- "rebuilds the whole subtree" --> host
    widget -- "a dependency or a scope a change names" --> host
    host -- "requests a frame" --> widget
    flushes -- "flush the queued rebuilds and recompositions" --> host
    host -- "rebuilds the scope" --> fragment
    fragment -- "builds the scope's subtree" --> code
    dependency -- "queues a rebuild of a host that read the theme" --> host

    classDef endpoint fill:none
    class code,widget,flushes,dependency endpoint
```

#### The participants

| Class | Role |
| --- | --- |
| `BuilderHostMixin` | the host of the built subtree and of the scopes in it |
| `BuildScopeContext` | the stack of scopes entered while one `build()` runs |
| `RecomposeScope` | one scope, a part of the subtree named inside `build()` within its enclosing scope |
| `ScopeHandle` | what `scope()` yields: the scope's id and its invalidation |
| `ScopedFragment` | a `ComposableWidget` that holds one scope's subtree and rebuilds it from the scope's factory |
| `ScopeMetadata` | the layout and paint dependencies that one scope's widget declares |
| the host's code | the subclass's `build()`, its scope factories, its invalidations and its rebuilds, such as those of `ForEach` and a design system's card |
| `widgeting/widget.py` | requests the frame and routes what a change names to the host (Overview) |
| `widgeting/widget_kernel.py` | holds the parent link (Overview) |
| `widgeting/widget_lifecycle.py` | mounts and unmounts a widget (Overview) |
| the flushes | the code that flushes the queued rebuilds and recompositions: `widgeting/frame_start.py` and `widgeting/widget_binding.py` (Overview) |
| `theme/dependency.py` | the record of which host read the theme ([THEME.md](THEME.md)) |

### Sequence

One scope, from its invalidation to its rebuild at the next frame.

```mermaid
sequenceDiagram
    participant A as the host's code
    participant Hd as ScopeHandle
    participant Ho as BuilderHostMixin
    participant Wi as widgeting/<br>widget.py
    participant Fl as the flushes
    participant F as ScopedFragment

    A->>Hd: invalidates the scope
    Hd->>Ho: invalidates its scope
    opt the first scope queued for this host
        Ho->>Wi: requests a frame
    end
    Fl->>Ho: flushes the queued recompositions
    Ho->>F: rebuilds the scope
    F->>A: builds the scope's subtree
```

### Rules

- A host holds the subtree it built when that subtree's mount begins.
- Outside `widgeting/`, the built subtree is read as `built_child`.
