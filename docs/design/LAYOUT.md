# Layout

## Layout

Layout sizes and places the children of a container, builds them from the
app's items, and shows part of a widget larger than its room.

### Structure

The roles of layout, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    base[the widget base]
    layoutpass[the frame's layout]
    queues[the frame-start queues]
    observable[observable/]
    rest[the rest of the framework]
    subgraph L[layout]
        containers[the containers]
        providers[the item providers]
        scrolling[the scrolling]
    end

    containers --> providers
    providers --> scrolling

    callers <--> L
    L --> base
    L <--> layoutpass
    L --> queues
    L --> observable
    L --> rest

    classDef endpoint fill:none
    class callers,base,layoutpass,queues,observable,rest endpoint
```

| Box | Role |
| --- | --- |
| the containers | the widgets that share out their own rect among their children, such as `layout/row.py`, `layout/grid.py` and `layout/deck.py` |
| the item providers | what builds a container's children from items, one widget per item kept by its key, every item or only the ones near the view: `layout/for_each.py` and `layout/lazy.py` |
| the scrolling | the view onto part of a widget larger than its room, at an offset the wheel, a drag, the bar or the app's code moves: `layout/scrollable.py`, `layout/scroll_viewport.py`, `widgets/scrollbar.py` and `scrolling/controller.py` |
| the callers | the app's own code and the framework's code that builds a tree with the containers, moves a scroll or asks where a scrolled widget is or which children a container shows, and hears when they change, such as `material/lists.py`, `runtime/window.py`, `_interaction/action.py` and `widgeting/shown.py` ([MATERIAL.md](MATERIAL.md), [APP_WINDOW.md](APP_WINDOW.md), [DEV_BRIDGE.md](DEV_BRIDGE.md), [SHOWN_WIDGETS.md](SHOWN_WIDGETS.md)) |
| the widget base | the base every widget shares, which a widget calls on itself and on its children: `widgeting/widget.py`, `widgeting/widget_kernel.py`, `widgeting/widget_children.py`, `widgeting/children_store.py`, `widgeting/widget_binding.py`, `widgeting/widget_builder.py` and `widgeting/widget_input.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the frame's layout | what lays each frame out, from the measurements it keeps to the work it leaves for the time between frames: `layout/layout_utils.py`, `layout/measure.py`, `layout/layout_engine.py` and `widgeting/idle_work.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the frame-start queues | the queues that hold a deferred publish until the next frame start: `widgeting/widget_size_change.py` ([GEOMETRY.md](GEOMETRY.md)) |
| `observable/` | the `State`s a provider's items, a `Deck`'s index and a scroll's offset live in, and the clock a bar's fade-out waits on: `observable/protocols.py`, `observable/value.py` and `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the rest of the framework | the framework's other code the page's widgets call, such as `animation/animatable.py`, `widgets/interaction.py` and `theme/theme.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [THEME.md](THEME.md)) |

### Sequence

#### The first layout measures the item extent

A lazy container given no item extent, in its first layout inside a
viewport.

```mermaid
sequenceDiagram
    participant S as the scrolling
    participant C as the containers
    participant P as the item providers
    participant U as the frame's layout
    participant W as the widget base

    S->>C: measures it: the padding alone, no extent being known
    S->>C: lays it out at that length
    C->>P: asks for the item extent
    P->>U: measures item 0, built for it
    P->>W: marks the container for layout
    S->>C: measures it again: the items and the gaps at the extent
    S->>C: lays it out again at that length
```

### Rules

- Nothing in `layout/`, `scrolling/` or `widgets/scrollbar.py` imports
  `material/`, `runtime/` or `backends/` at module top level.
- A lazy container inside a `ScrollViewport` is laid out at its settled
  length in the same layout that measured its item extent.
