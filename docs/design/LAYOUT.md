# Layout

## Overview

Layout sizes and places each widget inside its container.

### Structure

#### A size is asked for

A size on one axis, from the app's code to its parsed form.

```mermaid
flowchart LR
    code[the app's code]
    tree[the widget tree]
    material[the Material components]
    grid["layout/<br>grid.py"]
    sizing["rendering/<br>sizing.py"]

    code -- "sizes a widget on each axis" --> tree
    tree -- "parses a width or a height" --> sizing
    material -- "parse a length MD3 leaves open" --> sizing
    grid -- "parses its tracks" --> sizing

    classDef endpoint fill:none
    class code,tree,material endpoint
```

#### An alignment is read in nine points

An alignment, from the code that takes it to its point in a rect.

```mermaid
flowchart LR
    single["layout/<br>container.py"]
    stack["layout/<br>stack.py"]
    anchors[the other anchors]
    windows[the window size and place]
    devtools[the dev tools]
    alignment["layout/<br>alignment.py"]

    single & stack -- "read their alignment in the nine points" --> alignment
    anchors -- "read an alignment or an anchor in the nine points" --> alignment
    windows -- "read a window's position in the nine points" --> alignment
    devtools -- "snap a dragged widget to an alignment in the nine points" --> alignment

    classDef endpoint fill:none
    class anchors,windows,devtools endpoint
```

#### A container places its children

A container's children, from the size each asks for to the rect it gets.

```mermaid
flowchart LR
    code[the app's code]
    containers[the containers]
    row["layout/<br>row.py"]
    column["layout/<br>column.py"]
    single["layout/<br>container.py"]
    grid["layout/<br>grid.py"]
    tree[the widget tree]
    measure[the measure]
    pass[the layout pass]

    code -- "nests its widgets in containers" --> containers
    containers -- "read each child's sizing" --> tree
    row & column & single & grid -- "read a child's alignment override" --> tree
    containers -- "measure a child sized by its content" --> measure
    containers -- "lay each child out, or leave it pending" --> pass
    containers -- "place each child at its rect" --> tree

    classDef endpoint fill:none
    class code,tree,measure,pass endpoint
```

#### A provider gives a container its children

A container's children, built from the app's items.

```mermaid
flowchart LR
    code[the app's code]
    row["layout/<br>row.py"]
    column["layout/<br>column.py"]
    stack["layout/<br>stack.py"]
    flowmod["layout/<br>flow.py"]
    uniform["layout/<br>uniform_flow.py"]
    foreach["layout/<br>for_each.py"]
    pass[the layout pass]
    builder[the builder]
    store[the children store]
    observable[observable/]

    code -- "builds a container from items" --> row & column & stack & flowmod & uniform
    row & column & stack & flowmod & uniform -- "hold a provider of their children" --> foreach
    row & column & stack & flowmod & uniform -- "take their children, each provider replaced" --> pass
    pass -- "puts the provider's children in its place" --> foreach
    foreach -- "builds each item in a scope of its own" --> builder
    foreach -- "reconciles its children with the items" --> store
    foreach -- "follows a State of items while mounted" --> observable

    classDef endpoint fill:none
    class code,pass,builder,store,observable endpoint
```

#### A long container holds only the items in view

A lazy container, from its items to the viewport that shows them.

```mermaid
flowchart LR
    row["layout/<br>row.py"]
    column["layout/<br>column.py"]
    uniform["layout/<br>uniform_flow.py"]
    scrolling[The Scrolling]

    row & column & uniform -- "hold only the items in view" --> scrolling
    scrolling -- "lays them out at the length it measures" --> row & column & uniform
    scrolling -- "asks for their layout on a scroll" --> row & column & uniform
```

#### The participants

| Module | Role |
| --- | --- |
| `rendering/sizing.py` | `Sizing`, how a widget asks for room on one axis: `fixed`, `auto` or `weight` |
| `layout/alignment.py` | the nine-point vocabulary a two-axis alignment is written in, and its point in a rect |
| the containers | the widgets that size and place children of their own: `layout/row.py`, `layout/column.py`, `layout/grid.py`, `layout/stack.py`, `layout/container.py`, `layout/deck.py`, `layout/flow.py` and `layout/uniform_flow.py` (Types) |
| `layout/row.py` | `Row`, which shares its width out among its children |
| `layout/column.py` | `Column`, which shares its height out among its children |
| `layout/grid.py` | `Grid`, rows and columns of tracks, and `GridItem`, a child placed in the cells it spans |
| `layout/stack.py` | `Stack`, its children over one another, each aligned in the whole content box |
| `layout/container.py` | `Container`, one child aligned in its content box |
| `layout/flow.py` | `Flow`, its children in lines that wrap |
| `layout/uniform_flow.py` | `UniformFlow`, its children in columns of one width |
| `layout/for_each.py` | `ForEach`, a provider of a container's children, one widget per item, kept by its key |
| The Scrolling | the view onto part of a larger widget, a long container's items built as they come into view (The Scrolling) |
| the app's code | the app's own code: its entry point and its widgets |
| the widget tree | the widgets a container holds: `widgeting/widget_kernel.py` keeps each widget's sizings, alignment overrides and rect, `widgeting/widget.py` derives a `ComposableWidget`'s undeclared ones from its built child, and `layout/cross_aligned.py` sets a child's cross-axis override ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the Material components | the MD3 widgets with a length the app sets, such as `material/slider.py` and `material/icon.py` ([WIDGET_VALUE.md](WIDGET_VALUE.md), [TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the other anchors | `widgets/box.py`, `widgets/image.py`, `layout/collapsible.py`, `modifiers/stick.py`, `modifiers/transform.py` and `overlay/overlay_position.py`, which place a child, a picture or an overlay by the nine points ([BOX_MODEL.md](BOX_MODEL.md), [MODIFIER.md](MODIFIER.md), [OVERLAY.md](OVERLAY.md)) |
| the dev tools | `dev/align.py`, which snaps a widget dragged in the app to its container's alignment ([DEV_MODES.md](DEV_MODES.md)) |
| the window size and place | `runtime/window_sizing.py` and `backends/pyglet/window_placement.py`, a window's size and its place on a screen ([APP_WINDOW.md](APP_WINDOW.md)) |
| the measure | `layout/measure.py`, a child's kept measurements ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the layout pass | `layout/layout_utils.py`, which lays a child out or leaves it pending, and puts a provider's children in its place ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the builder | `widgeting/widget_builder.py`, the recompose scopes ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the children store | `widgeting/children_store.py`, a widget's children ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `observable/` | the `State` of items ([OBSERVABLE.md](OBSERVABLE.md)) |

### Types

The classes an app nests its widgets in.

```mermaid
classDiagram
    Widget <|-- Row
    Widget <|-- Column
    Widget <|-- Grid
    Widget <|-- Stack
    Widget <|-- Container
    Widget <|-- Deck
    Widget <|-- Flow
    Widget <|-- UniformFlow
    Container <|-- GridItem
    Grid *-- GridItem
    Row *-- ForEach
    Column *-- ForEach
    Stack *-- ForEach
    Flow *-- ForEach
    UniformFlow *-- ForEach
    ComposableWidget <|-- ForEach
```

| Class | Role |
| --- | --- |
| `Row`, `Column` | share one axis out among their children, by weight |
| `Container`, `Stack` | align each child in their whole content box |
| `Deck` | lays every child out at its whole content box and shows one |
| `Grid` | places each child in the cells of its tracks |
| `GridItem` | a `Container` that names the cells its child spans |
| `Flow`, `UniformFlow` | fill a line and start the next |
| `ForEach` | the provider a container holds when `builder` or `lazy` builds it from items |
| `Widget`, `ComposableWidget` | the bases ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Rules

- Nothing in `layout/` or `scrolling/` imports `material/`, `runtime/` or
  `backends/` at module top level.

## The Scrolling

Scrolling shows part of a widget larger than the room it has. A long
container costs no more than the items near the view.

### Structure

#### A viewport scrolls its content

A widget larger than its viewport, from the user's scroll to the part on
screen.

```mermaid
flowchart LR
    code[the app's code]
    scrollable["layout/<br>scrollable.py"]
    scrollbar["widgets/<br>scrollbar.py"]
    viewport["layout/<br>scroll_viewport.py"]
    controller["scrolling/<br>controller.py"]
    input[the pointer input]
    nodes[the interaction nodes]
    theme[the scrollbar theme]
    measure[the measure]
    tree[the widget tree]
    queues[the frame-start queues]
    window[the window]
    bridge[the dev bridge]

    code -- "hands a scrollable its controller" --> scrollable
    code -- "scrolls" --> controller
    code -- "follows the offset" --> controller
    scrollable -- "builds a viewport around its child" --> viewport
    scrollable -- "builds a bar beside the viewport" --> scrollbar
    input -- "hands it its pointer events" --> scrollable
    scrollable -- "captures the pointer for a drag" --> input
    scrollable -- "scrolls on the user's input" --> controller
    scrollable -- "repaints on a change of the offset" --> controller
    scrollable -- "cancels a thumb drag when the content is pressed" --> scrollbar
    scrollbar -- "cancels a content drag when the thumb is grabbed" --> scrollable
    scrollbar -- "takes the pointer through its nodes" --> nodes
    scrollbar -- "scrolls on the user's input" --> controller
    scrollbar -- "reads the offset and the lengths" --> controller
    scrollbar -- "takes its colours" --> theme
    viewport -- "measures its content" --> measure
    viewport -- "lays its content out at its measured length" --> tree
    viewport -- "records the content's length and its own" --> controller
    controller -- "publishes the lengths at the next frame start" --> queues
    viewport -- "reads the offset" --> controller
    tree -- "adds a viewport's displacement to a visual rect" --> viewport
    window -- "scrolls a focus the keyboard gave on screen" --> viewport
    bridge -- "scrolls each viewport around a target" --> viewport

    classDef endpoint fill:none
    class code,input,nodes,theme,measure,tree,queues,window,bridge endpoint
```

#### A lazy container builds what the view shows

The items of a long lazy container, from a scroll to the widgets in view.

```mermaid
flowchart LR
    lazies[the lazy containers]
    lists[the Material lists]
    lazy["layout/<br>lazy.py"]
    foreach["layout/<br>for_each.py"]
    viewport["layout/<br>scroll_viewport.py"]
    controller["scrolling/<br>controller.py"]
    measure[the measure]
    pass[the layout pass]
    idle[the idle work]

    lazies -- "own one, attached while mounted" --> lazy
    lazies -- "lay their items out through it" --> lazy
    lazy -- "holds a widget or a placeholder for each item it holds" --> foreach
    lazy -- "reads the span the viewport shows" --> viewport
    lazy -- "follows the offset while attached" --> controller
    lazy -- "asks for a layout on a scroll or a new extent" --> lazies
    lazy -- "places each item it builds alone" --> lazies
    lazy -- "measures the item extent" --> measure
    lazy -- "stops at the layout deadline" --> pass
    lazy -- "builds ahead of the view between frames" --> idle
    viewport -- "lays its content out, and again when its length settles" --> lazies
    lists -- "reads the items in view and their extent" --> lazy
    lists -- "scrolls an unbuilt item's slot on screen" --> viewport

    classDef endpoint fill:none
    class lazies,lists,foreach,measure,pass,idle endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `layout/scrollable.py` | `VerticalScrollable` and `HorizontalScrollable`, a viewport with its bar, scrolled by the wheel and a drag |
| `widgets/scrollbar.py` | `VerticalScrollbar` and `HorizontalScrollbar`, the bar that shows the offset and scrolls by its thumb and its track |
| `layout/scroll_viewport.py` | `ScrollViewport`, its content clipped to its rect and displaced by the offset, and `reveal_widget` and `reveal_rect`, which scroll each viewport around a widget or a rect until it is on screen |
| `scrolling/controller.py` | `ScrollController`, the offset and the lengths of each axis |
| `layout/lazy.py` | `LazyItems`, the items a lazy container holds: the view, the built ones within a view's length of it, and the ones built ahead |
| the app's code | the app's own code: its widgets and the `ScrollController` it hands a scrollable |
| the pointer input | `widgeting/widget_input.py`, every widget's entry for a pointer event and its pointer capture ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the interaction nodes | `widgets/interaction.py`, the nodes a host takes its input through ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the scrollbar theme | `scrolling/scrollbar_theme_data.py`, the bar's colours in the theme ([STYLE_THEME.md](STYLE_THEME.md)) |
| the lazy containers | `Row`, `Column` and `UniformFlow` built by `lazy()`: `layout/row.py`, `layout/column.py` and `layout/uniform_flow.py` (Overview) |
| the Material lists | `material/lists.py`, whose lazy list moves the focus onto items not built yet |
| `layout/for_each.py` | `ForEach`, the provider a lazy container holds its items through (Overview) |
| the measure | `layout/measure.py`, a widget's kept measurements ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the widget tree | the content, and `widgeting/widget_kernel.py`, whose visual rect follows each viewport's displacement ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the frame-start queues | `widgeting/widget_size_change.py`, which runs the queued publishes at the next frame start ([GEOMETRY.md](GEOMETRY.md)) |
| the window | `runtime/window.py`, which settles the focus after each layout ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [APP_WINDOW.md](APP_WINDOW.md)) |
| the dev bridge | `_interaction/action.py`, which scrolls a target into view for an agent ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the layout pass | `layout/layout_utils.py`, the layout deadline and the pending state ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the idle work | `widgeting/idle_work.py`, the tasks the backend runs between frames ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |

### Types

The classes a scrolling widget and a lazy container are built from.

```mermaid
classDiagram
    Widget <|-- ScrollViewport
    Widget <|-- VerticalScrollable
    Widget <|-- HorizontalScrollable
    VerticalScrollable *-- ScrollViewport
    HorizontalScrollable *-- ScrollViewport
    VerticalScrollable *-- VerticalScrollbar
    HorizontalScrollable *-- HorizontalScrollbar
    VerticalScrollable *-- ScrollController
    HorizontalScrollable *-- ScrollController
    ScrollViewport *-- ScrollController
    ScrollController *-- ScrollAxisState : one per axis
    Row *-- LazyItems
    Column *-- LazyItems
    UniformFlow *-- LazyItems
    LazyItems *-- ForEach : the provider
    ComposableWidget <|-- ForEach
```

| Class | Role |
| --- | --- |
| `ScrollViewport` | the view onto one child, clipped and displaced |
| `VerticalScrollable`, `HorizontalScrollable` | a viewport with its bar and its input, scrolling on one axis |
| `VerticalScrollbar`, `HorizontalScrollbar` | the bar of one axis |
| `ScrollController` | the scroll state a viewport, its bar and the app share |
| `ScrollAxisState` | one axis's offset and lengths, each a `State` |
| `LazyItems` | the items a lazy container holds, and the builds ahead of them |
| `Row`, `Column`, `UniformFlow` | the containers that hold a `LazyItems` when `lazy()` builds them (Overview) |
| `ForEach` | the provider whose held range `LazyItems` sets (Overview) |
| `Widget`, `ComposableWidget` | the bases ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Sequence

#### The first layout measures the item extent

A lazy container given no item extent, in its first layout inside a
viewport.

```mermaid
sequenceDiagram
    participant V as layout/<br>scroll_viewport.py
    participant C as the lazy containers
    participant L as layout/<br>lazy.py
    participant F as layout/<br>for_each.py
    participant M as the measure

    V->>C: measures it: the padding alone, no extent being known
    V->>C: lays it out at that length
    C->>L: asks for the item extent
    L->>F: holds item 0, built
    L->>M: measures item 0
    L->>C: asks for a layout, which drops the measurements of the container and its ancestors
    C->>L: holds the items in view, as a scroll does
    V->>C: measures it again: the items and the gaps at the extent
    V->>C: lays it out again at that length
```

#### A scroll moves the held items

One scroll of a lazy container's viewport, from the offset to the items in
view.

```mermaid
sequenceDiagram
    participant S as scrolling/<br>controller.py
    participant L as layout/<br>lazy.py
    participant C as the lazy containers
    participant V as layout/<br>scroll_viewport.py
    participant U as the layout pass
    participant F as layout/<br>for_each.py
    participant I as the idle work

    S->>L: the offset changed
    L->>C: asks for a layout
    V->>C: lays it out at its length
    C->>L: asks for the span the viewport shows
    L->>V: reads the clip rect and the displacement
    C->>L: holds the items in view
    L->>U: reads the deadline
    alt inside a frame
        L->>F: holds the view and the built items within a view's length of it, a placeholder for each item that entered
        loop until the deadline, or no placeholder is left in view
            L->>F: builds a placeholder in view, from the scroll's side
            L->>C: places the item
        end
        opt a placeholder is left in view
            L->>U: leaves the container pending
        end
    else outside a frame
        L->>F: holds the view and the built items within a view's length of it, every item in view built
    end
    opt a placeholder is left, or the items ahead of the view are not all built
        L->>I: asks for idle work
    end
```

### Rules

- A lazy container inside a `ScrollViewport` is laid out at its settled length
  in the same layout that measured its item extent.
