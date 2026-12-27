# Accessibility

## Accessibility

Accessibility hands assistive technology each window as a semantics tree,
with an entry for each widget that says something. Assistive technology acts
on a widget through its entry.

### Structure

The roles of accessibility, and who reaches whom.

```mermaid
flowchart LR
    code[the app's code]
    widgets[the widgets]
    window[the window]
    adapter[the AccessKit adapter]
    rest[the rest of the framework]
    subgraph A[accessibility]
        node["widgets/<br>semantics.py"]
        modifier["modifiers/<br>semantics.py"]
        tree["runtime/<br>semantics_tree.py"]
        bridge[the AccessKit bridge]
    end

    modifier --> node
    tree --> node

    code --> A
    widgets <--> A
    window <--> A
    A --> adapter & rest

    classDef endpoint fill:none
    class code,widgets,window,adapter,rest endpoint
```

| Box | Role |
| --- | --- |
| `widgets/semantics.py` | `SemanticsNode`, the one node a widget answers assistive technology with: what the widget says, and the press and the raise or lower it takes |
| `modifiers/semantics.py` | `semantics()`, the modifier through which the app's code names a widget or gives it a role |
| `runtime/semantics_tree.py` | `SemanticsTree`, what a window says at one moment, collected by one walk of its widgets, through which an action finds its widget's node |
| the AccessKit bridge | the hand-over of one window's semantics tree to its OS window's AccessKit adapter: `backends/pyglet/accessibility.py`, and the installers that put the adapter on the OS window, `backends/pyglet/accessibility_windows.py`, `backends/pyglet/accessibility_linux.py` and `backends/pyglet/accessibility_macos.py` (Platforms) |
| the app's code | the app's own code, which names a widget or gives it a role |
| the widgets | the widgets that give their node, such as `widgets/clickable.py`, `widgets/text.py` and a design system's widgets, with the parts every widget has, such as `widgeting/widget_lifecycle.py` and `widgets/interaction.py` ([TYPOGRAPHY.md](TYPOGRAPHY.md), [MATERIAL.md](MATERIAL.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the window | the window, which holds the focus and the Tab walk the semantics tree follows, with the desktop runner and the pyglet OS window it runs in: `runtime/window.py`, `backends/pyglet/runner.py` and pyglet ([APP_WINDOW.md](APP_WINDOW.md)) |
| the AccessKit adapter | AccessKit's adapter for one OS window, which serves the semantics tree to assistive technology through the OS and calls the bridge back: `accesskit` |
| the rest of the framework | the framework's other code that accessibility calls: `runtime/threading.py`, `_interaction/action.py` and `widgeting/shown.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md), [DEV_BRIDGE.md](DEV_BRIDGE.md), [SHOWN_WIDGETS.md](SHOWN_WIDGETS.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| the AccessKit bridge | `backends/pyglet/accessibility_windows.py` | `backends/pyglet/accessibility_linux.py` | `backends/pyglet/accessibility_macos.py` | none: the browser runner hands no semantics tree to assistive technology |

`backends/pyglet/accessibility.py` serves Windows, Linux and macOS alike.

### Rules

- Only the AccessKit bridge's modules import `accesskit`.
- The desktop runner has the AccessKit bridge push the semantics tree after
  each frame the window asked for, one asked for with `content=False`
  included.
- Every bridge to assistive technology, the AccessKit bridge included,
  performs an action only through `Window.perform_semantics_action`.
- Every callback handed to an AccessKit adapter catches every exception.
- No callback handed to an AccessKit adapter pushes an update to it.
- On macOS, no subview of an OS window's content view is an accessibility
  element.
- No `SemanticsNode` id or part id is `ROOT_ID`.
- Only `attach_semantics` writes `Widget._semantics_node`.
