# Keyboard Shortcuts

## Keyboard Shortcuts

A keyboard shortcut is a command a widget binds to a key gesture, run when
the gesture is pressed while the binding's scope holds.

### Structure

The roles of a keyboard shortcut, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    window[the window]
    handlers[the intent handlers]
    nodes[the interaction nodes]
    overlay[the overlay]
    ancestors[the ancestors]
    shown["widgeting/<br>shown.py"]
    subgraph S[a keyboard shortcut]
        keysc["modifiers/<br>key_shortcut.py"]
        dispatch["runtime/<br>shortcut_dispatch.py"]
    end

    callers --> S
    window --> S
    handlers --> S
    S --> nodes & overlay & ancestors & shown

    classDef endpoint fill:none
    class callers,window,handlers,nodes,overlay,ancestors,shown endpoint
```

| Box | Role |
| --- | --- |
| `modifiers/key_shortcut.py` | the modifier that puts a gesture's binding on a widget's `ShortcutNode` |
| `runtime/shortcut_dispatch.py` | the test that says whether a widget is on the topmost interactable layer |
| the callers | the code that binds a gesture to a command on a widget, such as the app's code and `menubar/bar.py` ([MENU_BAR.md](MENU_BAR.md)) |
| the window | the entry of every key press, which offers a key the focused widget declines to the bindings of its tree: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the intent handlers | the lookup of the widget a menu entry's intent goes to, which asks whether a handler's widget is in the foreground: `runtime/intent_dispatch.py` ([MENU_BAR.md](MENU_BAR.md)) |
| the interaction nodes | the nodes a widget takes input through, a binding's `ShortcutNode` among them: `widgets/interaction.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the overlay | the entries a window shows above its content, and those among them the keyboard reaches: `overlay/overlay.py` ([OVERLAY.md](OVERLAY.md)) |
| the ancestors | the widget asked about and the widgets above it, each asked whether it keeps the keyboard out: the children it lets Tab into, in `widgeting/widget_children.py`, and a `FocusTraversalBlocker` such as `layout/collapsible.py` and `modifiers/block_focus_traversal.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [LAYOUT.md](LAYOUT.md), [MODIFIER.md](MODIFIER.md)) |
| `widgeting/shown.py` | the one answer to whether a widget is shown ([SHOWN_WIDGETS.md](SHOWN_WIDGETS.md)) |

### Rules

- `is_foreground` is false for a widget that `_iter_focus_traversal` does
  not reach from `_focus_traversal_roots`.
