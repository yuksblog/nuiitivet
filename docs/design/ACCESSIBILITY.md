# Accessibility

## Overview

Assistive technology reads each window as a tree, with an entry for each
widget that says something. It acts on a widget through the widget's entry.

### Structure

#### A widget takes its node

A widget's node, from the widget or the modifier that makes it to the widget
that answers with it.

```mermaid
flowchart LR
    code[the app's code]
    described[the described widgets]
    modifier["modifiers/<br>semantics.py"]
    semantics["widgets/<br>semantics.py"]
    base[the widget base]
    nodes[the interaction nodes]

    described -- "attach a node that asks them what they say" --> semantics
    code -- "names a widget or gives it a role" --> modifier
    modifier -- "reads the node the widget answers with" --> base
    modifier -- "writes the label and the role, attaching a node to a widget that has none" --> semantics
    semantics -- "attaches the node to its widget" --> nodes
    semantics -- "records the node the widget answers with" --> base

    classDef endpoint fill:none
    class code,described,base,nodes endpoint
```

#### A window's tree is built

A window's tree, from the window asked for it to the entries one walk
collects.

```mermaid
flowchart LR
    window[the window]
    tree["runtime/<br>semantics_tree.py"]
    blockers[the blockers]
    base[the widget base]
    semantics["widgets/<br>semantics.py"]
    nodes[the interaction nodes]

    window -- "builds its tree" --> tree
    tree -- "reads the window it describes" --> window
    tree -- "whether a widget hides its subtree" --> blockers
    tree -- "reads each widget's node, rect and parent" --> base
    tree -- "asks each node what it and its parts say" --> semantics
    tree -- "reads the focus each widget can take" --> nodes

    classDef endpoint fill:none
    class window,blockers,base,nodes endpoint
```

#### A node says what its widget is

What one node says, from the tree that asks to the widget and the label it
reads.

```mermaid
flowchart LR
    tree["runtime/<br>semantics_tree.py"]
    semantics["widgets/<br>semantics.py"]
    described[the described widgets]
    observable[observable/]

    tree -- "asks each node what it and its parts say" --> semantics
    semantics -- "asks the widget what it and its parts say now" --> described
    semantics -- "reads a label a State holds" --> observable

    classDef endpoint fill:none
    class described,observable endpoint
```

#### An OS window gets its adapter

An OS window's AccessKit adapter, from the backend that realizes the window
to the bridge that keeps the adapter.

```mermaid
flowchart LR
    backend[the backend]
    bridge["backends/pyglet/<br>accessibility.py"]
    platform[The Platform Module]
    adapter[the AccessKit adapter]

    backend -- "makes a bridge for each OS window" --> bridge
    backend -- "has the adapter installed on an OS window not yet shown" --> platform
    platform -- "creates the adapter with the bridge's callbacks" --> adapter
    platform -- "hands over the adapter" --> bridge

    classDef endpoint fill:none
    class backend,adapter endpoint
```

#### The tree reaches assistive technology

A window's tree, from the first ask or a changed frame to assistive
technology that reads it.

```mermaid
flowchart LR
    at[assistive technology]
    adapter[the AccessKit adapter]
    bridge["backends/pyglet/<br>accessibility.py"]
    backend[the backend]
    devbridge[the dev bridge]
    window[the window]
    semantics["widgets/<br>semantics.py"]
    base[the widget base]
    threading["runtime/<br>threading.py"]

    semantics -- "follows a State label while its widget is mounted" --> base
    semantics -- "asks for a frame when a State label changes" --> window
    window -- "asks for a frame" --> backend
    at -- "asks for the tree" --> adapter
    adapter -- "asks for the whole tree, on any thread" --> bridge
    bridge -- "whether it runs on the UI thread" --> threading
    bridge -- "has a build run on the next loop turn" --> backend
    backend -- "runs the build on the UI thread" --> bridge
    bridge -- "lays out a window never laid out" --> devbridge
    bridge -- "asks for the tree" --> window
    bridge -- "the OS window's pixels per logical pixel" --> backend
    backend -- "has the tree pushed after a frame that changed something" --> bridge
    bridge -- "pushes the tree while assistive technology listens" --> adapter
    adapter -- "serves the tree through the OS" --> at

    classDef endpoint fill:none
    class at,adapter,backend,devbridge,window,base,threading endpoint
```

#### The OS window's focus reaches the bridge

The OS window's focus, as the backend reports it to the bridge.

```mermaid
flowchart LR
    backend[the backend]
    bridge["backends/pyglet/<br>accessibility.py"]

    backend -- "reports whether the OS window holds the focus" --> bridge

    classDef endpoint fill:none
    class backend endpoint
```

#### An action reaches a widget

An action, from assistive technology to the widget it focuses, presses or
steps, and the tree pushed after it.

```mermaid
flowchart LR
    at[assistive technology]
    adapter[the AccessKit adapter]
    bridge["backends/pyglet/<br>accessibility.py"]
    backend[the backend]
    window[the window]
    tree["runtime/<br>semantics_tree.py"]
    nodes[the interaction nodes]
    semantics["widgets/<br>semantics.py"]
    described[the described widgets]

    at -- "requests an action" --> adapter
    adapter -- "hands over the action, on any thread" --> bridge
    bridge -- "has the action run on the next loop turn" --> backend
    backend -- "runs the action on the UI thread" --> bridge
    bridge -- "carries the action to its entry" --> window
    window -- "performs the action" --> tree
    tree -- "marks the input as the keyboard" --> window
    tree -- "focuses the widget, or a part of it" --> nodes
    tree -- "presses the node, or steps it" --> semantics
    semantics -- "runs the press or the step" --> described
    bridge -- "pushes the tree after the action" --> adapter

    classDef endpoint fill:none
    class at,adapter,backend,window,nodes,described endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgets/semantics.py` | `SemanticsNode`, the node a widget answers assistive technology with, and `Semantics`, what one entry says |
| `modifiers/semantics.py` | `semantics()`, the modifier that writes the label and the role a widget is read with |
| `runtime/semantics_tree.py` | `SemanticsTree`, what a window says at one moment, built by one walk of the window, and the path an action takes to its widget |
| `backends/pyglet/accessibility.py` | `AccessKitBridge`, the accessibility bridge of one OS window, which keeps the window's tree in an AccessKit adapter |
| The Platform Module | the module that creates the AccessKit adapter of one OS window with the bridge's callbacks and hands the bridge an adapter that keeps the bridge's calls, one per platform: `backends/pyglet/accessibility_windows.py`, `backends/pyglet/accessibility_linux.py` and `backends/pyglet/accessibility_macos.py` (Platforms) |
| the app's code | the app's own code: its widgets and its handlers |
| the described widgets | the widgets that make the node they answer with and say through it what they are, such as `widgets/clickable.py`, `widgets/text.py`, `widgets/editable_text.py` and a design system's widgets ([TYPOGRAPHY.md](TYPOGRAPHY.md), [TEXT_EDITING.md](TEXT_EDITING.md), [MATERIAL.md](MATERIAL.md)) |
| the widget base | the base every widget shares, which holds the node a widget answers with, its rect, its parent link and the subscriptions it follows while mounted: `widgeting/widget_kernel.py` and `widgeting/widget_lifecycle.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the interaction nodes | the nodes a widget takes input through, the `FocusNode`s and the `FocusScope`s among them: `widgets/interaction.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `observable/` | the `State` a label may be, read through `ReadOnlyStateProtocol` in `observable/protocols.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the window | the holder of the focused `FocusNode` and of the Tab walk, which builds its tree and performs an action on request: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the blockers | the `FocusTraversalBlocker`s, which hide their subtree from Tab at times, such as `Clickable` in `widgets/clickable.py`, `Collapsible` in `layout/collapsible.py` and `modifiers/block_focus_traversal.py` ([LAYOUT.md](LAYOUT.md), [MODIFIER.md](MODIFIER.md)) |
| the backend | the loop that delivers the OS events and runs the frames: `backends/pyglet/runner.py` ([APP_WINDOW.md](APP_WINDOW.md)) and `backends/pyglet/event_loop.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `runtime/threading.py` | the one answer to whether code runs on the UI thread ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| the dev bridge | the actions an agent or a test drives the app with, and the settle that lays a window out after them: `_interaction/action.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the AccessKit adapter | AccessKit's adapter for one OS window, which serves the tree through the OS's accessibility API and calls the bridge back: `accesskit` |
| assistive technology | the clients of the OS's accessibility API, such as Narrator, Orca and VoiceOver |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| The Platform Module | The Windows Module | The Linux Module | The macOS Module | none |

### Sequence

One action, from its request to the tree pushed on a later loop turn than
its callback.

```mermaid
sequenceDiagram
    participant AT as assistive technology
    participant A as the AccessKit adapter
    participant B as backends/pyglet/<br>accessibility.py
    participant L as the backend
    participant W as the window

    AT->>A: requests an action
    A->>B: hands over the action, on any thread
    B->>L: has the action run on the next loop turn
    par
        B->>A: returns, with nothing pushed
    and
        L->>B: runs the action on the UI thread
        B->>W: carries the action to its entry
        B->>A: pushes the tree
    end
    A->>AT: the events the action raised
```

### Rules

- Only `backends/pyglet/accessibility.py` and The Platform Module's modules
  import `accesskit`.
- Every entry id but `ROOT_ID` comes from `_ids` in `widgets/semantics.py`.
- Every callback handed to an AccessKit adapter catches every exception. It
  pushes no update.

## The Windows Module

On Windows, the adapter answers for the OS window's HWND and follows its
focus itself.

### Structure

#### The adapter is installed

The adapter of one OS window, from the backend's install to the bridge that
keeps it.

```mermaid
flowchart LR
    backend[the backend]
    windows["backends/pyglet/<br>accessibility_windows.py"]
    adapter[the AccessKit adapter]
    bridge["backends/pyglet/<br>accessibility.py"]

    backend -- "has the adapter installed on an OS window not yet shown" --> windows
    windows -- "puts the adapter on the HWND, with the bridge's callbacks" --> adapter
    windows -- "hands over the adapter" --> bridge

    classDef endpoint fill:none
    class backend,adapter,bridge endpoint
```

#### The adapter follows the focus

The OS window's focus, from the bridge's report and the HWND to the adapter.

```mermaid
flowchart LR
    bridge["backends/pyglet/<br>accessibility.py"]
    windows["backends/pyglet/<br>accessibility_windows.py"]
    adapter[the AccessKit adapter]
    pyglet[pyglet]

    bridge -- "whether the OS window holds the focus" --> windows
    adapter -- "follows the HWND's focus" --> pyglet

    classDef endpoint fill:none
    class bridge,adapter,pyglet endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `backends/pyglet/accessibility_windows.py` | `install`, which puts AccessKit's Windows adapter on the HWND of one OS window, and takes the bridge's focus report without handing it on |
| the backend | the loop that delivers the OS events (Overview) |
| the AccessKit adapter | AccessKit's Windows adapter, which subclasses the HWND (Overview) |
| pyglet | the OS window: its HWND and the focus messages it gets |
| `backends/pyglet/accessibility.py` | the accessibility bridge (Overview) |

## The Linux Module

On Linux, the adapter serves the window's tree on the AT-SPI bus, beside the
OS window.

### Structure

#### The adapter is installed

The adapter of one OS window, from the backend's install to the bridge that
keeps it.

```mermaid
flowchart LR
    backend[the backend]
    linux["backends/pyglet/<br>accessibility_linux.py"]
    adapter[the AccessKit adapter]
    bridge["backends/pyglet/<br>accessibility.py"]

    backend -- "has the adapter installed on an OS window not yet shown" --> linux
    linux -- "creates the adapter on AT-SPI, with the bridge's callbacks" --> adapter
    linux -- "hands over the adapter" --> bridge

    classDef endpoint fill:none
    class backend,adapter,bridge endpoint
```

#### The adapter follows the OS window

The OS window's place and size, from pyglet to the adapter.

```mermaid
flowchart LR
    linux["backends/pyglet/<br>accessibility_linux.py"]
    adapter[the AccessKit adapter]
    pyglet[pyglet]

    linux -- "follows where the OS window is and its size" --> pyglet
    linux -- "the window's client area" --> adapter

    classDef endpoint fill:none
    class adapter,pyglet endpoint
```

#### The focus reaches the adapter

The OS window's focus, from the bridge's report to the adapter.

```mermaid
flowchart LR
    bridge["backends/pyglet/<br>accessibility.py"]
    linux["backends/pyglet/<br>accessibility_linux.py"]
    adapter[the AccessKit adapter]

    bridge -- "whether the OS window holds the focus" --> linux
    linux -- "the window's focus state" --> adapter

    classDef endpoint fill:none
    class bridge,adapter endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `backends/pyglet/accessibility_linux.py` | `install`, which creates AccessKit's Unix adapter for one OS window and keeps it told of the window's client area and its focus |
| the backend | the loop that delivers the OS events (Overview) |
| the AccessKit adapter | AccessKit's Unix adapter, which calls every callback from a thread of its own (Overview) |
| pyglet | the OS window and its events |
| `backends/pyglet/accessibility.py` | the accessibility bridge (Overview) |

## The macOS Module

On macOS, the OS window's content view is the one element assistive
technology reads the window's tree through.

### Structure

#### The adapter is installed

The adapter of one OS window, from the backend's install to the bridge that
keeps it.

```mermaid
flowchart LR
    backend[the backend]
    macos["backends/pyglet/<br>accessibility_macos.py"]
    adapter[the AccessKit adapter]
    pyglet[pyglet]
    bridge["backends/pyglet/<br>accessibility.py"]

    backend -- "has the adapter installed on an OS window not yet shown" --> macos
    macos -- "puts the adapter on the content view, with the bridge's callbacks" --> adapter
    macos -- "has the OS window's class ask the content view for the focused element" --> adapter
    macos -- "hides the content view's subviews from assistive technology" --> pyglet
    macos -- "hands over the adapter" --> bridge

    classDef endpoint fill:none
    class backend,adapter,pyglet,bridge endpoint
```

#### The focus reaches the adapter

The OS window's focus, from the bridge's report to the adapter.

```mermaid
flowchart LR
    bridge["backends/pyglet/<br>accessibility.py"]
    adapter[the AccessKit adapter]

    bridge -- "whether the OS window holds the focus" --> adapter

    classDef endpoint fill:none
    class bridge,adapter endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `backends/pyglet/accessibility_macos.py` | `install`, which puts AccessKit's macOS adapter on the content view of one OS window |
| the backend | the loop that delivers the OS events (Overview) |
| the AccessKit adapter | AccessKit's macOS module: its adapter, which subclasses the content view, and the focus forwarder it adds to the window's class (Overview) |
| pyglet | the OS window: its `NSWindow`, and the content view with pyglet's text view beneath it |
| `backends/pyglet/accessibility.py` | the accessibility bridge (Overview) |

### Rules

- No subview of an OS window's content view is an accessibility element.
