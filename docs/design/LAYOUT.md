# Layout

## Layout

Layout sizes and places the children of a container, builds them from the
app's items, draws a child entering or leaving with a transition, and
shows part of a widget larger than its room.

### Structure

The roles of layout, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    base[the widget base]
    frame[the frame]
    observable[observable/]
    rest[the rest of the framework]
    subgraph L[layout]
        containers[the containers]
        transitions[the child transitions]
        providers[the item providers]
        scrolling[the scrolling]
    end

    containers --> transitions
    containers --> providers
    providers --> scrolling

    callers <--> L
    L --> base
    L <--> frame
    L --> observable
    L --> rest

    classDef endpoint fill:none
    class callers,base,frame,observable,rest endpoint
```

| Box | Role |
| --- | --- |
| the containers | the widgets that share out their own rect among their children, such as `layout/row.py`, `layout/grid.py` and `layout/deck.py` |
| the child transitions | a child's look part-way through a transition in or out, from its progress to its paint: `layout/child_transition.py` |
| the item providers | what builds a container's children from items, one widget per item kept by its key, every item or only the ones near the view: `layout/for_each.py` and `layout/lazy.py` |
| the scrolling | the view onto part of a widget larger than its room, at an offset the wheel, a drag, the bar or the app's code moves: `layout/scrollable.py`, `layout/scroll_viewport.py`, `widgets/scrollbar.py` and `scrolling/controller.py` |
| the callers | the app's own code and the framework's code that builds a tree with the containers, moves a scroll, asks where a scrolled widget is or which children a container shows and hears when they change, or draws a child at a transition's progress, such as `material/lists.py`, `runtime/window.py`, `_interaction/action.py`, `widgeting/shown.py` and `modifiers/visible.py` ([MATERIAL.md](MATERIAL.md), [APP_WINDOW.md](APP_WINDOW.md), [DEV_BRIDGE.md](DEV_BRIDGE.md), [SHOWN_WIDGETS.md](SHOWN_WIDGETS.md), [MODIFIER.md](MODIFIER.md)) |
| the widget base | the base every widget shares, which a widget calls on itself and on its children: `widgeting/widget.py`, `widgeting/widget_kernel.py`, `widgeting/widget_children.py`, `widgeting/children_store.py`, `widgeting/widget_binding.py`, `widgeting/widget_builder.py`, `widgeting/widget_input.py` and `widgeting/paint_reach.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the frame | what each frame runs for the page's widgets: the layout, from the measurements it keeps to the work it leaves for the time between frames, and the queues that hold a deferred publish until the next frame start: `layout/layout_utils.py`, `layout/measure.py`, `layout/layout_engine.py`, `widgeting/idle_work.py` and `widgeting/widget_size_change.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [GEOMETRY.md](GEOMETRY.md)) |
| `observable/` | the `State`s a provider's items, a `Deck`'s index, a `Slot`'s value and a scroll's offset live in, the equality a `Slot` compares two values by, and the clock a bar's fade-out waits on: `observable/protocols.py`, `observable/value.py`, `observable/equality.py` and `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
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
    participant U as the frame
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
