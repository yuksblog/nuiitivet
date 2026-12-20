# Widget Architecture

## Overview

The widget architecture gives each widget its children, its mount, the
`State`s it follows, the subtree its `build()` returns and how far its paint
reaches.

### Structure

The roles of a widget, and who reaches whom.

```mermaid
flowchart LR
    code[a widget's own code]
    states[the State library]
    frame[the frame]
    rest[the rest of the framework]
    subgraph W[a widget]
        kernel[the kernel]
        mount[the mount]
        subs[the subscriptions]
        builder[the builder]
        reach[the paint reach]
    end

    kernel <--> mount & subs & builder
    mount <--> subs
    subs --> builder
    builder --> mount
    reach --> kernel & mount

    code <--> W
    rest <--> W
    frame <--> W
    W <--> states

    classDef endpoint fill:none
    class code,states,frame,rest endpoint
```

| Box | Role |
| --- | --- |
| the kernel | the layout and paint state every widget carries, and the calls that mark it stale: `widgeting/widget.py` and `widgeting/widget_kernel.py` |
| the mount | how a widget enters and leaves the widget tree: `widgeting/widget_lifecycle.py`, `widgeting/widget_children.py` and `widgeting/children_store.py` |
| the subscriptions | a subscription to a `State` that a widget or a `ViewModel` holds, up to what its change invalidates: `widgeting/widget_binding.py` and `widgeting/held_subscription.py` |
| the builder | the subtree a `build()` returns, and the scopes in it: `widgeting/widget_builder.py` |
| the paint reach | where a subtree paints, from the reach each of its widgets measures or declares: `widgeting/paint_reach.py` |
| a widget's own code | the code of each `Widget` subclass, such as `layout/for_each.py`, `modifiers/transform.py` and `widgets/text.py` ([LAYOUT.md](LAYOUT.md), [MODIFIER.md](MODIFIER.md), [TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the State library | the `State`s a widget follows, whose subscriptions start in `observable/protocols.py`: `observable/` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the frame | what brings the widget tree up to date at each frame, or in a pass run in place of one: `runtime/window.py`, `testing/mount.py`, `testing/harness.py`, `_interaction/action.py` and `widgeting/frame_start.py` ([APP_WINDOW.md](APP_WINDOW.md), [TESTING.md](TESTING.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the rest of the framework | the framework's other code, which the widget's parts call or which calls them, such as `widgeting/context_lookup.py`, `theme/dependency.py` and `layout/layout_utils.py` ([APP_WINDOW.md](APP_WINDOW.md), [THEME.md](THEME.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [MODIFIER.md](MODIFIER.md), [CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md), [ERROR_HANDLING.md](ERROR_HANDLING.md), [DEV_BRIDGE.md](DEV_BRIDGE.md), [HOT_RELOAD.md](HOT_RELOAD.md), [VIEW_MODEL.md](VIEW_MODEL.md), [GEOMETRY.md](GEOMETRY.md), [OVERLAY.md](OVERLAY.md), [BOX.md](BOX.md), [MATERIAL.md](MATERIAL.md)) |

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
- After construction, `_layout_rect`, `_last_rect` and `_needs_layout` are
  written through `set_layout_rect`, `set_last_rect`, `clear_last_rect`,
  `mark_needs_layout` and `clear_needs_layout` only.
- `_parent` is written by `ChildrenStore` and the builder only.
- `ChildrenStore` and the builder clear a child's `_parent` only while it
  still points at their owner.
- A part a widget holds links back to the widget weakly or not at all, such
  as a child's parent link, the owner of its `ChildrenStore` and a held
  subscription's method, kept as the plain function.
- A subtree its parent dropped is freed by reference counting.
- The queues of pending rebuilds, pending invalidations and pending
  recompositions hold each widget by a weak reference.
- `_paint_generation` is written by `WidgetKernel._mark_replay_dirty`
  alone.
- A `ComposableWidget` holds the subtree it built when that subtree's
  mount begins.
- Outside `widgeting/`, the built subtree is read as `built_child`.

## The Mount

The mount is how a widget enters and leaves the widget tree: its place among
its parent's children, and its mount.

### Structure

The store of a widget's children, and the mount it runs for a child.

```mermaid
flowchart LR
    subgraph M[the mount]
        store["widgeting/<br>children_store.py"]
        lifecycle["widgeting/<br>widget_lifecycle.py"]
    end

    store -- "mounts a child it has added" --> lifecycle
```

| Box | Role |
| --- | --- |
| `widgeting/children_store.py` | `ChildrenStore`, the children of one widget in order, each linked as it joins and unlinked as it leaves |
| `widgeting/widget_lifecycle.py` | `LifecycleHostMixin`, the mount and the unmount of a widget and of its children |

### Rules

- A child is among its owner's `children` as its mount begins.
