# Interaction Architecture

## Input and Focus

Input and focus carry what the user does with the pointer and the keys to
the widget it is meant for. They decide which widget the keys drive.

### Structure

#### A widget becomes a host

A widget, from its construction or a modifier, to the interaction nodes it
takes its input through.

```mermaid
flowchart LR
    interaction["widgets/<br>interaction.py"]
    clickable["widgets/<br>clickable.py"]
    hosts[the host widgets]
    modifiers[the interaction modifiers]

    clickable -- "builds its nodes at construction" --> interaction
    hosts -- "build their nodes at construction" --> interaction
    modifiers -- "add a node, in one region around the widget" --> interaction

    classDef endpoint fill:none
    class hosts,modifiers endpoint
```

#### A pointer event reaches a node

A pointer event, from the backend to the node that takes it.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    events["runtime/<br>app_events.py"]
    hit[the hit test]
    input["widgeting/<br>widget_input.py"]
    interaction["widgets/<br>interaction.py"]
    capture["runtime/<br>pointer.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    scrollable[the scrollable]
    batching[observable/]

    backend -- "pointer events" --> window
    window -- "delivers each pointer event" --> events
    events -- "the widget under the pointer" --> hit
    hit -- "whether a widget handles pointer input" --> input
    events -- "offers the event up from its target" --> input
    input -- "batches the State writes of one event" --> batching
    input -- "hands the event to its own handler" --> scrollable
    scrollable -- "captures and cancels the pointer" --> input
    events -- "the owner of the pointer" --> capture
    events -- "records the widget under the pointer" --> window
    events -- "clears the focus a press left" --> window
    events -- "asks for a frame" --> window
    input -- "hands the event to the host's nodes" --> interaction
    interaction -- "captures the pointer" --> input
    input -- "records the owner" --> capture
    interaction -- "focuses the pressed host" --> window
    window -- "the owner of the pointer" --> capture
    window -- "a held-key change, up from the owner, else the widget under the pointer" --> interaction
    lifecycle -- "cancels an unmounting widget's captures" --> capture
    capture -- "a cancelled capture" --> window
    window -- "a cancel event to the owner" --> input

    classDef endpoint fill:none
    class backend,window,hit,lifecycle,scrollable,batching endpoint
```

#### The cursor follows the pointer

The mouse cursor, from a widget's answer to the OS window.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    events["runtime/<br>app_events.py"]
    interaction["widgets/<br>interaction.py"]
    clickable["widgets/<br>clickable.py"]
    capture["runtime/<br>pointer.py"]
    hosts[the host widgets]
    modifiers[the interaction modifiers]

    modifiers -- "a cursor, or a State of one" --> interaction
    interaction -- "asks the host's own answer" --> clickable
    interaction -- "asks the host's own answer" --> hosts
    clickable -- "its own answer changed" --> interaction
    hosts -- "its own answer changed" --> interaction
    interaction -- "a host's answer changed" --> window
    window -- "resolves the cursor again" --> events
    events -- "the owner of the pointer" --> capture
    events -- "asks each widget up from the target" --> interaction
    events -- "the cursor to show" --> window
    window -- "shows a changed cursor" --> backend

    classDef endpoint fill:none
    class backend,window,hosts,modifiers endpoint
```

#### A key reaches a handler

A key or text event, from the backend to the handler that takes it.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    interaction["widgets/<br>interaction.py"]
    shortcuts["runtime/<br>shortcut_dispatch.py"]
    overlay[the overlay]
    navigator[the navigator]

    backend -- "key and text events" --> window
    window -- "keys and text along the focused chain" --> interaction
    window -- "a key no node takes, to the shortcut bindings" --> interaction
    window -- "whether a binding's widget is in the foreground" --> shortcuts
    window -- "asks the focused chain for a back claimant" --> interaction
    window -- "closes the topmost entry" --> overlay
    window -- "pops a route" --> navigator

    classDef endpoint fill:none
    class backend,window,shortcuts,overlay,navigator endpoint
```

#### The focus moves

The focus, from whoever asks for it to the node that takes it.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    events["runtime/<br>app_events.py"]
    interaction["widgets/<br>interaction.py"]
    clickable["widgets/<br>clickable.py"]
    overlay[the overlay]
    blockers[the blockers]
    containers[the containers]
    roving[the roving widgets]
    assistive[assistive technology]
    viewport[the scroll viewports]

    backend -- "key events" --> window
    window -- "the open input-blocking entry" --> overlay
    window -- "whether a subtree is hidden" --> blockers
    window -- "whether a disabled control hides its subtree" --> clickable
    window -- "the children the walk descends into" --> containers
    window -- "finds the stops" --> interaction
    window -- "moves the focus" --> interaction
    interaction -- "requests the focus" --> window
    interaction -- "the members of a stop group" --> window
    events -- "clears the focus a press left" --> window
    roving -- "a scope and its policy, or a stop group" --> interaction
    roving -- "reads how the user drives the app" --> window
    roving -- "clears its focus" --> window
    roving -- "scrolls an unbuilt item's slot on screen" --> viewport
    assistive -- "marks the input as the keyboard" --> window
    assistive -- "focuses a widget, or a part of it" --> interaction

    classDef endpoint fill:none
    class backend,window,overlay,blockers,containers,roving,assistive,viewport endpoint
```

#### The focus settles each frame

The window's check of the focus after each frame's layout.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    interaction["widgets/<br>interaction.py"]
    clickable["widgets/<br>clickable.py"]
    overlay[the overlay]
    blockers[the blockers]
    containers[the containers]
    viewport[the scroll viewports]

    backend -- "settles the focus after the layout" --> window
    window -- "the open input-blocking entry" --> overlay
    window -- "whether a subtree is hidden" --> blockers
    window -- "whether a disabled control hides its subtree" --> clickable
    window -- "the children the walk descends into" --> containers
    window -- "finds the stops" --> interaction
    window -- "moves the focus" --> interaction
    window -- "scrolls a focus the keyboard gave on screen" --> viewport

    classDef endpoint fill:none
    class backend,window,overlay,blockers,containers,viewport endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgets/interaction.py` | the interaction nodes, the hosts that carry them, and the focus scopes with their policies |
| `widgets/clickable.py` | `Clickable`, the host every control inherits |
| `runtime/app_events.py` | the window's pointer dispatch: the target of each pointer event, and the cursor over it |
| `runtime/pointer.py` | `PointerCaptureManager`, the owner of each pointer, one per window |
| `widgeting/widget_input.py` | `InputHubMixin`, every widget's entry for a pointer event and its calls to capture the pointer |
| the backend | the loop that delivers the OS events and runs the frames: `backends/pyglet/runner.py`, `backends/pyglet/gpu_frame.py` and pyglet on the desktop, `backends/web/runner.py` in the browser ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the window | `runtime/window.py`, the one holder of the focused `FocusNode` and the entry of every input event ([APP_WINDOW.md](APP_WINDOW.md)) |
| the hit test | `Widget.hit_test` in `widgeting/widget_kernel.py` and `widgeting/hit_participation.py`: the widget under a point ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [HIT_TESTING.md](HIT_TESTING.md)) |
| `widgeting/widget_lifecycle.py` | the unmount of a widget ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the scrollable | `layout/scrollable.py`, which takes its pointer events in its own handler, without nodes |
| `observable/` | `observable/batching.py`, which defers what a State write notifies until the batch ends ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| the interaction modifiers | the modifiers that give a widget input, such as `focusable()`, `clickable()` and `cursor()`: `modifiers/focus.py`, `modifiers/clickable.py`, `modifiers/hover.py`, `modifiers/pointer_input.py`, `modifiers/drop_target.py`, `modifiers/cursor.py`, `modifiers/key_shortcut.py`, `modifiers/context_menu.py` and `modifiers/tooltip.py` ([MODIFIER.md](MODIFIER.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| the host widgets | the widgets that inherit `InteractionHostMixin` directly: `widgets/editable_text.py`, `widgets/text_field.py`, `widgets/scrollbar.py`, `material/lists.py`, `material/navigation_rail.py`, `material/button_group.py` and `matplotlib/figure.py` ([TEXT_EDITING.md](TEXT_EDITING.md), [MATERIAL_INTERACTION.md](MATERIAL_INTERACTION.md)) |
| `runtime/shortcut_dispatch.py` | says whether a widget is in the foreground, for a shortcut binding ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| the overlay | `overlay/overlay.py`, which answers the overlay entry that blocks input and closes the topmost entry ([OVERLAY.md](OVERLAY.md)) |
| the navigator | `navigation/navigator.py`, the routes of a window ([NAVIGATION.md](NAVIGATION.md)) |
| the blockers | the widgets that hide their subtree from Tab at times: `Collapsible` in `layout/collapsible.py`, and `modifiers/block_focus_traversal.py`, which `modifiers/visible.py` uses ([MODIFIER.md](MODIFIER.md)) |
| the containers | `focus_traversal_children()` in `widgeting/widget_children.py`, narrowed in `layout/deck.py` and `navigation/navigator.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [LAYOUT.md](LAYOUT.md), [NAVIGATION.md](NAVIGATION.md)) |
| the roving widgets | the widgets that move the focus among their parts: `material/menu.py`, `material/navigation_rail.py`, `material/button_group.py`, `material/slider.py`, `material/selection_controls.py` and `material/lists.py` ([MATERIAL_INTERACTION.md](MATERIAL_INTERACTION.md), [WIDGET_VALUE.md](WIDGET_VALUE.md)) |
| assistive technology | `runtime/semantics_tree.py`, which carries an action to a widget ([ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the scroll viewports | `layout/scroll_viewport.py`, which scrolls each viewport around a widget or a rect until it is on screen ([LAYOUT.md](LAYOUT.md)) |

### Types

The classes a widget inherits to take input, and the nodes and policies it
holds.

```mermaid
classDiagram
    InteractionHostMixin <|-- InteractionRegion
    Widget <|-- InteractionRegion
    InteractionHostMixin <|-- Clickable
    FocusTraversalBlocker <|-- Clickable
    Box <|-- Clickable
    InteractionHostMixin *-- InteractionState
    InteractionHostMixin *-- InteractionNode : its nodes
    InteractionNode <|-- PointerInputNode
    InteractionNode <|-- PointerListenerNode
    InteractionNode <|-- DraggableNode
    InteractionNode <|-- FileDropNode
    InteractionNode <|-- FocusNode
    InteractionNode <|-- FocusScope
    InteractionNode <|-- ShortcutNode
    FocusScope *-- FocusTraversalPolicy
    FocusTraversalPolicy <|-- FocusNodePolicy
    FocusTraversalPolicy <|-- VirtualStopPolicy
```

| Class | Role |
| --- | --- |
| `InteractionHostMixin` | a widget that carries nodes and hands them its pointer events |
| `InteractionRegion` | the host a modifier wraps around a widget |
| `Clickable` | the host every control inherits, out of the walk while disabled |
| `FocusTraversalBlocker` | a widget that hides its subtree from the walk while `blocks_focus_traversal` answers True |
| `InteractionState` | the one set of flags the nodes write and the host paints from |
| `InteractionNode` | one kind of input on a host |
| `PointerInputNode` | hover, press and click |
| `PointerListenerNode` | each pointer event as it comes, for `pointer_input()` |
| `DraggableNode` | a drag, from its start to its end |
| `FileDropNode` | files dropped from the OS, for `drop_target()` |
| `FocusNode` | holds the focus and passes on the keys and the text it does not take |
| `FocusScope` | makes its host one stop and moves the focus among its members |
| `ShortcutNode` | a widget's shortcut bindings ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| `FocusTraversalPolicy` | a scope's members, the current one, where Tab enters and what Tab does past the last |
| `FocusNodePolicy` | a policy whose members are real focus nodes |
| `VirtualStopPolicy` | a policy whose members are stops the host keeps itself |
| `Widget`, `Box` | the bases ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [BOX_MODEL.md](BOX_MODEL.md)) |

### Sequence

#### A pointer press

A pointer press, from the backend to the node that takes it.

```mermaid
sequenceDiagram
    participant B as the backend
    participant W as the window
    participant E as runtime/<br>app_events.py
    participant H as the hit test
    participant I as widgeting/<br>widget_input.py
    participant N as widgets/<br>interaction.py
    participant C as runtime/<br>pointer.py

    B->>W: a pointer press
    W->>E: delivers the press
    E->>H: finds the widget under the pointer
    loop each widget up from the target, until one takes the press
        E->>I: offers the press
        I->>N: hands the press to the host's nodes
    end
    opt a node starts a click on a host with a focus node
        N->>W: requests the focus, as the pointer
    end
    opt a node keeps the pointer until the release
        N->>I: captures the pointer
        I->>C: records the owner
    end
    opt a widget took the press
        E->>W: asks for a frame
        E->>C: records the widget that took the press as the owner
    end
    opt a primary press moved no focus, missed the focused widget, and no widget around it took the press
        E->>W: clears the focus
    end
    E->>W: the cursor to show
```

#### A Tab press

A Tab press, from the backend to the node it focuses.

```mermaid
sequenceDiagram
    participant B as the backend
    participant W as the window
    participant I as widgets/<br>interaction.py
    participant R as the roving widgets
    participant O as the overlay
    participant K as the blockers
    participant L as widgets/<br>clickable.py
    participant C as the containers

    B->>W: a Tab press
    opt a scope encloses the focused node
        W->>I: offers the Tab to the innermost scope around the focus
        I->>R: moves to the next member, or meets the boundary
    end
    alt the scope moved, or its policy took the Tab at the boundary
        W-->>B: consumed
    else the Tab leaves the scope, or no scope encloses the focused node
        W->>O: the open input-blocking entry, where the walk starts
        W->>K: whether each subtree is hidden
        W->>L: whether a disabled control hides its subtree
        W->>C: the children to descend into
        W->>I: focuses the stop after the focused node or its scope's host, as the keyboard
        opt a scope encloses the next stop
            W->>I: enters the innermost scope around the next stop
            I->>R: makes the policy's entry member current
        end
    end
```

#### A focus settle

The window's check of the focus, between a frame's layout and its paint.

```mermaid
sequenceDiagram
    participant B as the backend
    participant W as the window
    participant O as the overlay
    participant K as the blockers
    participant L as widgets/<br>clickable.py
    participant C as the containers
    participant N as widgets/<br>interaction.py
    participant V as the scroll viewports

    B->>W: settles the focus, after the layout
    W->>O: asks for the open input-blocking entry
    W->>K: whether each subtree is hidden
    W->>L: whether a disabled control hides its subtree
    W->>C: the children to descend into
    opt an entry opened after the last settle
        W->>N: focuses the entry's first stop, with the input source
    end
    opt an entry closed after the last settle
        W->>N: returns the focus to the node that held it as the entry opened, or clears it when the walk no longer reaches that node
    end
    opt the walk no longer reaches the focused node
        W->>N: clears the focus
    end
    opt a focus the keyboard gave waits to be shown, and its node is still focused
        W->>V: scrolls each viewport around the node's widget
    end
```

### Rules

- `widgeting/widget_lifecycle.py` cancels a widget's pointer captures at its
  unmount.
- A release goes to the widget `PointerCaptureManager` records as the
  pointer's owner, while it records one.
- `PointerCaptureManager` holds each widget by a weak reference.
- The OS cursor changes only through the window's `_mouse_cursor_sink`. Only
  `_apply_mouse_cursor` calls it.
- Only `Window.request_focus` gives a `FocusNode` the focus while its owner
  is in a window.
- `_last_input_source` is written by the window's pointer press dispatch,
  its key press dispatch and an action of assistive technology only.
- The Tab stops, the members of a `stop_group` and whether `_focused_node`
  is reachable all come from `_iter_focus_traversal`, from
  `_focus_traversal_root()`.
- `_iter_focus_traversal` asks the blockers and the containers on every
  call. It caches no answer.
- A Tab press reaches the innermost `FocusScope` around `_focused_node`
  before the Tab stops are collected.
- A `_focused_node` that `_iter_focus_traversal` no longer reaches is
  dropped at the next `_finish_layout`.
- Every backend hands its pointer, key and text events to the window's
  dispatch methods, never to a widget.
- `widgets/interaction.py` imports nothing from `runtime/`.
