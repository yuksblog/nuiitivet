# Widget Architecture

## Overview

The widget architecture gives each widget its children, its mount, the
`State`s it follows and how far its paint reaches.

### Structure

#### A mount spreads through the tree

A mount or an unmount, from the window or a parent to each widget below it.

```mermaid
flowchart LR
    window["runtime/<br>window.py"]
    store["widgeting/<br>children_store.py"]
    builder["widgeting/<br>widget_builder.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    children["widgeting/<br>widget_children.py"]

    window -- "mounts and unmounts the root" --> lifecycle
    lifecycle -- "the children to mount" --> children
    store -- "mounts an added child, unmounts a removed one" --> lifecycle
    builder -- "mounts and unmounts the built subtree" --> lifecycle

    classDef endpoint fill:none
    class window endpoint
```

#### A mount runs on one widget

One widget's mount or unmount, from its hooks to its overrides and
callbacks.

```mermaid
flowchart LR
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    builder["widgeting/<br>widget_builder.py"]
    binding["widgeting/<br>widget_binding.py"]
    held["widgeting/<br>held_subscription.py"]
    subclass[a Widget subclass]
    lifecyclemods["modifiers/<br>lifecycle.py"]
    lookup["widgeting/<br>context_lookup.py"]
    geometry["layout/<br>geometry.py"]
    viewmodel["widgeting/<br>view_model.py"]
    snapshot["dev/<br>snapshot.py"]
    pointer["runtime/<br>pointer.py"]
    callbacks["widgeting/<br>callbacks.py"]

    lifecycle -- "the mount and unmount overrides" --> subclass
    lifecycle -- "the mount and unmount overrides" --> builder
    lifecycle -- "the unmount override" --> binding
    subclass & lifecyclemods -- "mount and unmount callbacks" --> lifecycle
    lifecycle -- "attaches and detaches the held subscriptions" --> held
    lookup -- "a pre-mount hook" --> lifecycle
    geometry -- "follows the mount and the unmount" --> lifecycle
    viewmodel -- "a pre-mount hook and an unmount hook" --> lifecycle
    lifecycle -- "forgets the remembered app scope" --> lookup
    snapshot -- "listens for each mount as it begins" --> lifecycle
    lifecycle -- "releases the pointer captures" --> pointer
    lifecycle -- "contains a failing override or callback" --> callbacks

    classDef endpoint fill:none
    class subclass,lifecyclemods,lookup,geometry,viewmodel,snapshot,pointer,callbacks endpoint
```

#### A widget holds its subscriptions

A subscription, from the widget that makes it to the part that keeps it.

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

#### A change invalidates a widget

A `State`'s change, from its new value to the frame that shows it.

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
    held & binding -- "count each update" --> probe
    held -- "what the change invalidates" --> binding
    observable -- "a plain callback's change" --> binding
    binding -- "calls the plain callback" --> subclass
    binding -- "requests a frame" --> widget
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

#### A child is linked and walked

A child, from the code that adds it to the walks that reach it through its
parent or its children.

```mermaid
flowchart LR
    children["widgeting/<br>widget_children.py"]
    store["widgeting/<br>children_store.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    builder["widgeting/<br>widget_builder.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    widget["widgeting/<br>widget.py"]
    reach[the paint reach]
    subclass[a Widget subclass]
    foreach["layout/<br>for_each.py"]
    window["runtime/<br>window.py"]
    walks[the upward walks]

    subclass -- "adds and removes children" --> children
    children -- "keeps the children" --> store
    foreach -- "reconciles the children with its items" --> store
    store -- "sets and clears the parent link" --> kernel
    builder -- "sets and clears the built subtree's parent link" --> kernel
    store -- "mounts an added child, unmounts a removed one" --> lifecycle
    store -- "marks the owner for layout" --> widget
    widget -- "marks the ancestors for layout" --> kernel
    walks -- "find the nearest ancestor of a type" --> widget
    widget -- "climbs the parent links" --> kernel
    walks -- "follow the parent links" --> kernel
    kernel -- "the children to paint and hit-test" --> children
    window -- "the children Tab descends into" --> children
    reach -- "asks each widget for its reach" --> widget
    reach -- "walks the children" --> children
    reach -- "walks the built subtree" --> builder

    classDef endpoint fill:none
    class subclass,foreach,window,walks endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgeting/widget.py` | `Widget`, built on `BindingHostMixin`, `LifecycleHostMixin`, `InputHubMixin`, `ChildContainerMixin` and `WidgetKernel`, and `ComposableWidget`, a `Widget` with a `build()`: the bases every widget derives from |
| `widgeting/widget_builder.py` | `BuilderHostMixin`, the host of the subtree `build()` returns, which builds, links, mounts and recomposes it (The Builder) |
| `widgeting/widget_binding.py` | `BindingHostMixin`, which follows a `State` for the widget, queues what its changes invalidate, and disposes what is bound at the next unmount |
| `widgeting/widget_lifecycle.py` | `LifecycleHostMixin`, a `SubscriptionOwner`, which mounts and unmounts a widget and its children with the overrides chained to its base, the callbacks, the hooks other modules add, and the held subscriptions |
| `widgeting/held_subscription.py` | `HeldSubscription`, a `State` subscription its owner holds, attached while the owner listens and called with the value it missed |
| `widgeting/widget_children.py` | `ChildContainerMixin`, the widget's calls on its children and the children Tab descends into |
| `widgeting/children_store.py` | `ChildrenStore`, the children of one widget in order, each linked and mounted as it joins and unmounted and unlinked as it leaves |
| `widgeting/widget_kernel.py` | `WidgetKernel`, the state every widget carries: its parent link, its rects and what its paint keeps |
| the paint reach | where a subtree paints, and the reach of a rect under a transform: `widgeting/paint_reach.py` and `rendering/visual_bounds.py` (Paint Reach) |
| a Widget subclass | the widget's own code: its overrides, its callbacks, the methods it subscribes with and the children it adds |
| `runtime/window.py` | the window, which owns the root ([APP_WINDOW.md](APP_WINDOW.md)) |
| `observable/` | the `State`s a widget follows ([OBSERVABLE.md](OBSERVABLE.md)) |
| `modifiers/lifecycle.py` | `on_mount` and `on_unmount`, a callback registered on the widget itself ([MODIFIER.md](MODIFIER.md)) |
| `widgeting/context_lookup.py` | the `.of()` lookups, with the remembered `AppScope` and `ContextProxy` ([APP_WINDOW.md](APP_WINDOW.md)) |
| `layout/geometry.py` | `GeometryProxy`, which follows the nearest `Geometry` ([GEOMETRY.md](GEOMETRY.md)) |
| `widgeting/view_model.py` | `ViewModel`, active while its widget is mounted ([VIEW_MODEL.md](VIEW_MODEL.md)) |
| `dev/snapshot.py` | the hot reload's mount listener ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `runtime/pointer.py` | the pointer captures ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `widgeting/callbacks.py` | the containment of a failing callback ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `widgeting/binding_probe.py` | the dev profiler's count of the updates delivered to each widget |
| `layout/for_each.py` | `ForEach`, which reconciles its children with its items ([LAYOUT.md](LAYOUT.md)) |
| the upward walks | the code that climbs the parent links, such as `widgeting/context_lookup.py` and `runtime/shortcut_dispatch.py` ([APP_WINDOW.md](APP_WINDOW.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |

### Sequence

#### A widget mounts

One widget's mount, from the store that mounts it to its children's mounts.

```mermaid
sequenceDiagram
    participant S as widgeting/<br>children_store.py
    participant L as widgeting/<br>widget_lifecycle.py
    participant D as dev/<br>snapshot.py
    participant K as widgeting/<br>context_lookup.py
    participant G as layout/<br>geometry.py
    participant V as widgeting/<br>view_model.py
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
        else a GeometryProxy's
            L->>G: runs the hook
        else a ViewModel's
            L->>V: runs the hook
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

One widget's unmount, from the store that unmounts it to the hooks other
modules added.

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
    participant V as widgeting/<br>view_model.py

    S->>L: unmounts the widget
    L->>H: detaches the held subscriptions
    L->>W: runs the unmount override
    W->>B: chains the unmount override
    B->>C: unmounts the built subtree
    B->>Bi: chains the unmount override
    Bi->>O: disposes what is bound
    Bi->>L: chains to the base
    L->>W: runs the unmount and dispose callbacks
    L->>C: unmounts each child
    L->>P: releases the pointer captures
    L->>V: runs the unmount hooks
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
    participant Win as runtime/<br>window.py
    participant B as widgeting/<br>widget_builder.py

    O->>H: a new value
    H->>W: delivers it to the widget's method
    opt the subscription names a dependency or a scope
        H->>Bi: queues what the change invalidates
        Bi->>Wi: requests a frame, at the widget's first entry
        Wi->>Win: requests a frame
        Win->>Bi: flushes the queue at the start of the frame
        Bi->>Wi: the dependency or the scope the change names
        alt it names a scope, or a dependency a scope reads
            Wi->>B: queues the scopes that read it or that it names
        else
            Wi->>K: drops the caches it names, or all, and marks for layout with the layout cache
        end
        Bi->>B: flushes the queued recompositions
    end
```

### Rules

- In the bases of `Widget` and `ComposableWidget`, `LifecycleHostMixin`
  follows every mixin that overrides `on_mount` or `on_unmount`.
- `widget_binding.py`, `widget_builder.py`, `widget_children.py`,
  `widget_input.py`, `widget_kernel.py` and `widget_lifecycle.py` import
  nothing from `widget.py` at their top level.
- Above `super().__init__()`, a widget reads as unmounted and keeps a
  pre-mount hook, an unmount hook or a held subscription added there.
- After construction, `_layout_rect`, `_last_rect` and `_needs_layout` are
  written through `set_layout_rect`, `set_last_rect`, `clear_last_rect`,
  `mark_needs_layout` and `clear_needs_layout` only.
- `_parent` is written by the children store and the builder only.
- The children store and the builder clear a child's `_parent` only while it
  still points at their owner.
- A child is among its owner's `children` as its mount begins.
- A link back from a widget's part to the widget is weak, such as the parent
  link, the store's owner, a layout engine's or an interaction node's
  widget, a callback the widget handed a node of its own, and a scope's, a
  scope context's or a scope factory's link to its host.
- A held subscription keeps its owner's own method as the plain function.
- The queues of pending invalidations and pending recompositions hold each
  widget by a weak reference.

## Paint Reach

The paint reach tells the code that culls, caches or fades a widget where
its pixels land.

### Structure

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
    class widget,kernel,transformers,movers,cull,paintcache endpoint
```

#### A subtree is faded

A fade, from the widget that fades a subtree to the layer cut to where the
subtree paints.

```mermaid
flowchart LR
    faders[the faders]
    measured[the measured widgets]
    railitems[the design system's rail items]
    reach["widgeting/<br>paint_reach.py"]
    widget["widgeting/<br>widget.py"]
    kernel["widgeting/<br>widget_kernel.py"]
    canvas[the canvas]

    faders -- "ask where a subtree paints" --> reach
    railitems -- "ask where the badge they paint outside their children reaches" --> reach
    reach -- "asks each widget for its reach at its layout rect" --> widget
    measured -- "measure how far they paint past their rect" --> reach
    reach -- "lapses a kept reach the paint generation outran" --> kernel
    widget -- "advances the paint generation at each invalidation" --> kernel
    faders -- "fade the subtree on a layer cut to where it paints" --> canvas

    classDef endpoint fill:none
    class faders,measured,railitems,widget,kernel,canvas endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgeting/paint_reach.py` | `subtree_paint_bounds`, where a subtree paints, and `DrawnReach`, what one paint drew past its rect |
| `rendering/visual_bounds.py` | `transformed_outsets`, the reach of a rect under a transform, from the reach it has before it |
| `widgeting/widget.py` | the widget's reach, and the invalidation that advances the paint generation (Overview) |
| `widgeting/widget_kernel.py` | the paint generation, and the children's largest reach a container keeps (Overview) |
| the transform modifiers | the modifiers that move, scale or fade their child at paint: `modifiers/transform.py` and `modifiers/visible.py` ([MODIFIER.md](MODIFIER.md)) |
| the other widgets whose reach changes without a layout | the widgets whose shadows, focus ring or divider change their reach: `widgets/box.py` and `widgets/clickable.py`, and a design system's list items ([BOX.md](BOX.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [MATERIAL.md](MATERIAL.md)) |
| the cull | the paint of a container's children, which skips a child that lies outside the clip: `layout/layout_utils.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `rendering/skia/paint_cache.py` | `CachedPaintMixin`, a widget's recording sized to its rect and reach ([PAINT_CACHE.md](PAINT_CACHE.md)) |
| the faders | the widgets that fade a subtree on a layer: `modifiers/transform.py` and `modifiers/visible.py`, and a design system's disabled button and page transition ([MODIFIER.md](MODIFIER.md), [MATERIAL.md](MATERIAL.md)) |
| the measured widgets | the widgets whose reach is known once painted: `widgets/text.py`, and a design system's text fields, search bars and date pickers ([TYPOGRAPHY.md](TYPOGRAPHY.md), [MATERIAL.md](MATERIAL.md)) |
| the design system's rail items | the items of a design system's rail, which paint a badge outside their children: [MATERIAL.md](MATERIAL.md) |
| the canvas | the Skia canvas, with the opacity layer a fade is drawn on: `rendering/skia/color.py` |

### Sequence

One faded subtree over two frames, from the paint that keeps a reach to
the fade that reads it.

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
        R->>Wi: asks the widget for its reach
        opt the widget measures its paint
            M->>R: checks the reach its last paint kept
            R->>K: reads the widget's paint generation
        end
        Wi->>R: answers the reach, none when the size or the generation moved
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

- `_paint_generation` is written by `WidgetKernel._mark_replay_dirty`
  alone.
- `widgeting/paint_reach.py` and `rendering/visual_bounds.py` import no
  design system's package.

## The Builder

The builder lets a widget describe its subtree in a `build()`, and rebuilds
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
    context -- "yields the scope's handle" --> handle
    handle -- "names its scope" --> scope
    host -- "holds each scope's subtree" --> fragment
    host -- "drops the scopes a build no longer renders" --> fragment
    fragment -- "builds the scope's subtree" --> code
    host -- "records the dependencies a scope's widget declares" --> metadata
    host -- "links the built subtree to the host" --> kernel
    host -- "mounts and unmounts the built subtree" --> lifecycle

    classDef endpoint fill:none
    class code,dependency,kernel,lifecycle endpoint
```

#### An invalidation recomposes a scope

An invalidation, from the code that names a scope to the scope's rebuild.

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

#### The participants

| Class | Role |
| --- | --- |
| `BuilderHostMixin` | the host: builds, holds and rebuilds the built subtree, and queues the scopes to recompose |
| `BuildScopeContext` | the stack of scopes entered while one `build()` runs |
| `RecomposeScope` | one scope, a part of the subtree named inside `build()` within its enclosing scope |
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

One scope, from its invalidation to its rebuild at the next frame.

```mermaid
sequenceDiagram
    participant A as the host's code
    participant Hd as ScopeHandle
    participant Ho as BuilderHostMixin
    participant Wi as widgeting/<br>widget.py
    participant Win as runtime/<br>window.py
    participant F as ScopedFragment

    A->>Hd: invalidates the scope
    Hd->>Ho: invalidates its scope
    opt the first scope queued for this host
        Ho->>Wi: requests a frame
        Wi->>Win: requests a frame
    end
    Win->>Ho: flushes the queue at the start of the frame
    Ho->>F: rebuilds the scope
    F->>A: builds the scope's subtree
```

### Rules

- A built subtree is linked to its host as soon as it is built.
- A host holds the subtree it built when that subtree's mount begins.
- Outside `widgeting/`, the built subtree is read as `built_child`.
