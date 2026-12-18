# Layout

## Overview

Layout sizes and places each widget inside its container.

### Structure

#### A size is written on one axis

A size on one axis, from the code that writes it to the container that reads
it.

```mermaid
flowchart LR
    code[the app's code]
    tree[the widget tree]
    containers[the containers]
    sizing["rendering/<br>sizing.py"]

    code -- "sizes a widget on each axis" --> tree
    tree -- "parses a width or a height" --> sizing
    containers -- "read the room each child asks for" --> tree

    classDef endpoint fill:none
    class code,tree endpoint
```

#### A container's tracks are sized

The tracks of a container, from the sizes the app gives them to their parsed
form.

```mermaid
flowchart LR
    code[the app's code]
    tracked[the containers with tracks]
    sizing["rendering/<br>sizing.py"]

    code -- "sizes the rows and the columns" --> tracked
    tracked -- "parse their track sizes" --> sizing

    classDef endpoint fill:none
    class code endpoint
```

#### An alignment is read in nine points

An alignment, from the code that takes it to its point in a rect.

```mermaid
flowchart LR
    ninepoint[the nine-point containers]
    anchors[the other anchors]
    windows[the window size and place]
    devtools[the dev modes]
    alignment["layout/<br>alignment.py"]

    ninepoint -- "read their alignment" --> alignment
    anchors -- "read an alignment or an anchor" --> alignment
    windows -- "read a window's position" --> alignment
    devtools -- "snap a dragged widget to an alignment" --> alignment

    classDef endpoint fill:none
    class anchors,windows,devtools endpoint
```

#### A child overrides its cross-axis alignment

A child's own cross-axis alignment, from the app's code to the container that
honours it.

```mermaid
flowchart LR
    code[the app's code]
    cross["layout/<br>cross_aligned.py"]
    lines[the line containers]

    code -- "wraps a child in a cross-axis override" --> cross
    lines -- "read a child's cross-axis override" --> cross

    classDef endpoint fill:none
    class code endpoint
```

#### A container follows a State its layout reads

A value a container's layout reads, from the app's `State` to the container.

```mermaid
flowchart LR
    code[the app's code]
    stateful[the State-taking containers]
    observable[observable/]

    code -- "hands it a State its layout reads" --> stateful
    stateful -- "follow it" --> observable

    classDef endpoint fill:none
    class code,observable endpoint
```

#### A container builds its children from items

A container's children, from the app's items to the provider that builds them.

```mermaid
flowchart LR
    code[the app's code]
    builders[the item containers]
    foreach["layout/<br>for_each.py"]

    code -- "hands it items and a builder" --> builders
    builders -- "build a provider of the items" --> foreach

    classDef endpoint fill:none
    class code endpoint
```

#### A provider follows its items

A provider's children, from the app's items to the widgets it keeps.

```mermaid
flowchart LR
    code[the app's code]
    foreach["layout/<br>for_each.py"]
    builder[the builder]
    store[the children store]
    observable[observable/]

    code -- "builds a provider among a container's children" --> foreach
    foreach -- "builds each item in a scope of its own" --> builder
    foreach -- "reconciles its children with the items" --> store
    foreach -- "follows a State of items" --> observable

    classDef endpoint fill:none
    class code,builder,store,observable endpoint
```

#### A container hides the children it does not show

A point or a walk, from the hit test or a walker to the children a container
shows.

```mermaid
flowchart LR
    tree[the widget tree]
    walks[the walks]
    hiding[the hiding containers]

    tree -- "asks for the widget under a point" --> hiding
    walks -- "ask which children are shown and where they are clipped" --> hiding

    classDef endpoint fill:none
    class tree,walks endpoint
```

#### A container animates its size

A container's own size, from the motion the app gives it to the animation that
runs it.

```mermaid
flowchart LR
    code[the app's code]
    animated[the animated containers]
    animation[the animation]

    code -- "hands it a motion" --> animated
    animated -- "animate their size as they open and close" --> animation

    classDef endpoint fill:none
    class code,animation endpoint
```

#### The dev modes read a container's placing

Where and how a container placed its children, from the container to the dev
tools.

```mermaid
flowchart LR
    devtools[the dev modes]
    editable[the editable containers]
    foreach["layout/<br>for_each.py"]

    devtools -- "read how they place and share out their children" --> editable
    devtools -- "see through a provider to its items" --> foreach

    classDef endpoint fill:none
    class devtools endpoint
```

#### A lazy container holds only the items in view

A lazy container, from its items to the viewport that shows them.

```mermaid
flowchart LR
    lazies[the lazy containers]
    foreach["layout/<br>for_each.py"]
    scrolling[The Scrolling]

    lazies -- "lay their items out through it" --> scrolling
    scrolling -- "lays them out and places their items as the view moves" --> lazies
    scrolling -- "sets which items the provider holds and builds" --> foreach
```

#### The participants

| Module | Role |
| --- | --- |
| `rendering/sizing.py` | `Sizing`, how a widget asks for room on one axis: `fixed`, `auto` or `weight` |
| `layout/alignment.py` | the nine-point vocabulary a two-axis alignment is written in, and its point in a rect |
| the containers | the widgets of `layout/` outside The Scrolling that size and place children of their own, such as `layout/row.py`, `layout/flow.py` and `layout/deck.py` |
| the containers with tracks | the containers whose rows and columns the app sizes: `layout/grid.py` |
| the nine-point containers | the containers that align a child by a nine-point alignment, such as `layout/container.py`, `layout/stack.py` and `layout/collapsible.py` |
| the line containers | the containers that share one axis out and let a child override its cross-axis alignment: `layout/row.py` and `layout/column.py` |
| `layout/cross_aligned.py` | `CrossAligned`, the wrapper that carries one child's cross-axis alignment for a line container to read |
| the State-taking containers | the containers with a parameter of their own, beyond the size and the padding every widget takes, that takes a `State` their layout reads, such as `layout/column.py` and `layout/deck.py` |
| the item containers | the containers with a `builder()` or a `lazy()` that builds their children from items, such as `layout/row.py`, `layout/stack.py` and `layout/uniform_flow.py` |
| the hiding containers | the containers that show only some of their children and keep the rest from the hit test and the walks, such as `layout/deck.py` and `layout/collapsible.py` |
| the animated containers | the containers that animate their own size: `layout/collapsible.py` |
| the editable containers | the containers whose order, cells, alignment or gap the layout edit mode rewrites, such as `layout/column.py`, `layout/grid.py` and `layout/stack.py` |
| the lazy containers | the containers a `lazy()` builds, which hold only the items in view, such as `layout/row.py` and `layout/uniform_flow.py` |
| `layout/for_each.py` | `ForEach`, a provider of a container's children, one widget per item, kept by its key |
| The Scrolling | the view onto part of a larger widget, and a long container's items built as they come into view: `layout/scrollable.py`, `widgets/scrollbar.py`, `layout/scroll_viewport.py`, `scrolling/controller.py` and `layout/lazy.py` (The Scrolling) |
| the app's code | the app's own code: its entry point and its widgets |
| the widget tree | the widgets a container holds and the base every widget shares: `widgeting/widget_kernel.py` and `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the other anchors | the code that places a child, a picture or an overlay by the nine points, such as `widgets/box.py`, `modifiers/stick.py` and `overlay/overlay_position.py` ([BOX.md](BOX.md), [MODIFIER.md](MODIFIER.md), [OVERLAY.md](OVERLAY.md)) |
| the window size and place | a window's size and its place on a screen: `runtime/window_sizing.py` and `backends/pyglet/window_placement.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the dev modes | the layout edit mode, which moves, resizes and spaces a dragged widget, such as `dev/align.py`, `dev/reorder.py` and `dev/landing.py` ([DEV_MODES.md](DEV_MODES.md)) |
| the builder | the recompose scopes: `widgeting/widget_builder.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the children store | a widget's children: `widgeting/children_store.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `observable/` | the `State` a provider's items or a container's layout follows, subscribed through `observable/protocols.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the walks | the code that walks the widgets a user or an agent can reach, for Tab, a shortcut, the screen reader and an agent's pick: `runtime/window.py`, `runtime/shortcut_dispatch.py`, `runtime/semantics_tree.py` and `_interaction/perception.py` ([APP_WINDOW.md](APP_WINDOW.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [ACCESSIBILITY.md](ACCESSIBILITY.md), [DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the animation | the value a container's size moves by: `animation/animatable.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |

### Rules

- Nothing in `layout/`, `scrolling/` or `widgets/scrollbar.py` imports
  `material/`, `runtime/` or `backends/` at module top level.

## The Scrolling

Scrolling shows part of a widget larger than the room it has. A long
container costs no more than the items near the view.

### Structure

#### A scroll moves the offset

A wheel, a drag or the app's call, from the input to the offset.

```mermaid
flowchart LR
    code[the app's code]
    input[the pointer input]
    nodes[the interaction nodes]
    scrollable["layout/<br>scrollable.py"]
    scrollbar["widgets/<br>scrollbar.py"]
    controller["scrolling/<br>controller.py"]

    input -- "hands it its pointer events" --> scrollable
    scrollable -- "captures the pointer for a drag" --> input
    nodes -- "hand it a thumb drag or a track press" --> scrollbar
    scrollable -- "passes on the events of a thumb drag" --> scrollbar
    scrollable -- "cancels a thumb drag when the content is pressed" --> scrollbar
    scrollbar -- "cancels a content drag when the bar is pressed" --> scrollable
    code -- "scrolls" --> scrollable & controller
    scrollable -- "scrolls on a wheel, a drag or the app's call" --> controller
    scrollbar -- "scrolls by its thumb and its track" --> controller

    classDef endpoint fill:none
    class code,input,nodes endpoint
```

#### The layout records the lengths

A scrollable's layout, from its rect to the lengths the controller publishes.

```mermaid
flowchart LR
    scrollable["layout/<br>scrollable.py"]
    scrollbar["widgets/<br>scrollbar.py"]
    viewport["layout/<br>scroll_viewport.py"]
    controller["scrolling/<br>controller.py"]
    measure[the measure]
    tree[the widget tree]
    queues[the frame-start queues]
    observable[observable/]

    scrollable -- "takes its size from the viewport's" --> viewport
    scrollable -- "lays the viewport out beside its bar" --> viewport
    scrollable -- "lays the bar out, at no size while it is hidden" --> scrollbar
    scrollable -- "reads whether the content overflows" --> controller
    scrollable -- "follows whether the bar is shown" --> observable
    scrollable -- "asks for a layout when the bar is shown or hidden" --> tree
    viewport -- "measures its content" --> measure
    viewport -- "lays its content out, a weight across the axis filling it" --> tree
    viewport -- "records the content's length and its own" --> controller
    controller -- "publishes the lengths, and the offset clamped to them, at the next frame start" --> queues

    classDef endpoint fill:none
    class measure,tree,queues,observable endpoint
```

#### The offset is followed

A new offset, from the controller to the screen and the code that follow it.

```mermaid
flowchart LR
    code[the app's code]
    bridge[the dev bridge]
    scrollable["layout/<br>scrollable.py"]
    viewport["layout/<br>scroll_viewport.py"]
    scrollbar["widgets/<br>scrollbar.py"]
    controller["scrolling/<br>controller.py"]
    tree[the widget tree]
    theme[the scrollbar theme]

    code -- "follows the offset and the lengths" --> controller
    bridge -- "reads where a wheel left the offset" --> scrollable
    scrollable -- "follows the offset" --> controller
    scrollable -- "asks for a frame on a scroll" --> tree
    scrollable -- "paints the viewport, and the bar over it" --> viewport & scrollbar
    viewport -- "reads the offset" --> controller
    viewport -- "paints its content displaced and clipped" --> tree
    scrollbar -- "follows the offset" --> controller
    scrollbar -- "reads the offset and the lengths as it paints and hit-tests" --> controller
    scrollbar -- "takes its colours" --> theme

    classDef endpoint fill:none
    class code,bridge,tree,theme endpoint
```

#### The bar fades in and out

A bar that hides itself, from a scroll or a hover to its fade.

```mermaid
flowchart LR
    nodes[the interaction nodes]
    scrollbar["widgets/<br>scrollbar.py"]
    controller["scrolling/<br>controller.py"]
    fade[the fade]
    observable[observable/]
    tree[the widget tree]

    nodes -- "hand it a hover" --> scrollbar
    scrollbar -- "follows the offset" --> controller
    scrollbar -- "fades in, and out again" --> fade
    scrollbar -- "hides after a delay on the clock" --> observable
    scrollbar -- "asks for a frame on a scroll, a hover or a fade" --> tree

    classDef endpoint fill:none
    class nodes,fade,observable,tree endpoint
```

#### A viewport displaces its content

A scrolled widget's place, from the viewport's offset to the rect and the point
a reader works in.

```mermaid
flowchart LR
    tree[the widget tree]
    bridge[the dev bridge]
    viewport["layout/<br>scroll_viewport.py"]
    controller["scrolling/<br>controller.py"]

    tree -- "adds a viewport's displacement to a visual rect" --> viewport
    tree -- "asks for the widget under a point" --> viewport
    bridge -- "reads a viewport's displacement and its clip rect" --> viewport
    viewport -- "reads the offset" --> controller

    classDef endpoint fill:none
    class tree,bridge endpoint
```

#### A widget is scrolled on screen

A rect to reveal, from the code that asks to the offset of each viewport
around it.

```mermaid
flowchart LR
    window[the window]
    bridge[the dev bridge]
    lists[the design system's lazy list]
    viewport["layout/<br>scroll_viewport.py"]
    controller["scrolling/<br>controller.py"]
    tree[the widget tree]

    window -- "scrolls the keyboard focus on screen" --> viewport
    bridge -- "scrolls each viewport around a target" --> viewport
    lists -- "scrolls an unbuilt item's slot on screen" --> viewport
    viewport -- "reads where the widget is on screen and how far it paints past its rect" --> tree
    viewport -- "scrolls to the offset that shows the rect" --> controller

    classDef endpoint fill:none
    class window,bridge,lists,tree endpoint
```

#### A lazy container builds what the view shows

The items of a long lazy container, from a scroll to the widgets in view.

```mermaid
flowchart LR
    lazies[the lazy containers]
    lists[the design system's lazy list]
    lazy["layout/<br>lazy.py"]
    foreach["layout/<br>for_each.py"]
    viewport["layout/<br>scroll_viewport.py"]
    controller["scrolling/<br>controller.py"]
    measure[the measure]
    pass[the layout pass]
    idle[the idle work]

    lazies -- "lay their items out through it" --> lazy
    lazy -- "sets which items the provider holds and builds" --> foreach
    lazy -- "reads the span the viewport shows" --> viewport
    lazy -- "follows the offset while the container is mounted" --> controller
    lazy -- "asks for a layout on a scroll or a new extent" --> lazies
    lazy -- "places each item it builds alone" --> lazies
    lazy -- "measures the item extent" --> measure
    lazy -- "leaves the container pending at the layout deadline" --> pass
    lazy -- "builds ahead of the view between frames" --> idle
    viewport -- "lays its content out, and again when its length settles" --> lazies
    lists -- "reads the items in view and their extent" --> lazy

    classDef endpoint fill:none
    class lazies,lists,foreach,measure,pass,idle endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `layout/scrollable.py` | `VerticalScrollable` and `HorizontalScrollable`, a viewport with its bar, scrolled by the wheel and a drag |
| `widgets/scrollbar.py` | `VerticalScrollbar` and `HorizontalScrollbar`, the bar that shows the offset and scrolls by its thumb and its track |
| `layout/scroll_viewport.py` | `ScrollViewport`, its content clipped to its rect and displaced by the offset, and `reveal_widget` and `reveal_rect`, which scroll each viewport around a widget or a rect until it is on screen |
| `scrolling/controller.py` | `ScrollController`, the offset and the lengths of each axis, held as the `State`s of one `ScrollAxisState` per axis |
| `layout/lazy.py` | `LazyItems`, the items a lazy container holds: the view, the built ones within a view's length of it, and the ones built ahead |
| the app's code | the app's own code: its widgets and the `ScrollController` it hands a scrollable |
| the pointer input | every widget's entry for a pointer event and its pointer capture: `widgeting/widget_input.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the interaction nodes | the nodes a host widget takes its input through: `widgets/interaction.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the dev bridge | an agent's scroll, its reveal of a target and its reading of where a widget is on screen: `_interaction/action.py`, `_interaction/perception.py` and `dev/interaction.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the measure | a widget's kept measurements: `layout/measure.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the widget tree | the content, and the base that asks for a frame and adds each viewport's displacement to a visual rect: `widgeting/widget_kernel.py` and `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `observable/` | the `State` that says whether a scrollable shows its bar, followed through `observable/protocols.py`, and the installed clock a bar's hide timer runs on, in `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the frame-start queues | the queued publishes the next frame start runs: `widgeting/widget_size_change.py` ([GEOMETRY.md](GEOMETRY.md)) |
| the window | the window that draws a frame and scrolls the keyboard focus on screen after a layout: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the fade | the value a bar fades in and out by: `animation/animatable.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the scrollbar theme | the bar's colours, from the theme under the bar's own overrides: `scrolling/scrollbar_theme_data.py`, `scrolling/scrollbar_style.py` and `theme/theme.py` ([THEME.md](THEME.md)) |
| the lazy containers | the containers a `lazy()` builds, which hold only the items in view, such as `layout/row.py` and `layout/uniform_flow.py` (Overview) |
| `layout/for_each.py` | `ForEach`, the provider whose held items a lazy container sets (Overview) |
| the design system's lazy list | a design system's lazy list, which moves the focus onto items not built yet ([MATERIAL.md](MATERIAL.md)) |
| the layout pass | the layout deadline and the pending state: `layout/layout_utils.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the idle work | the tasks the backend runs between frames: `widgeting/idle_work.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |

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
    L->>V: reads the span it shows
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
