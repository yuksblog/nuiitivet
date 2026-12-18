# Keyboard Shortcuts

## The Shortcuts

The shortcuts run the app's commands from key gestures, whether or not a
widget holds the focus.

### Structure

#### A gesture is declared

A gesture, from the code that writes it to the bindings and the labels
made from it.

```mermaid
flowchart LR
    app[the app's code]
    menus[the menus]
    keysc["modifiers/<br>key_shortcut.py"]
    shortcut["input/<br>shortcut.py"]
    nodes[the interaction nodes]
    apptarget["common/<br>target.py"]

    app -- "binds a command to a gesture on a widget" --> keysc
    app -- "builds a gesture" --> shortcut
    app -- "gives a menu entry a gesture" --> menus
    menus -- "turns each entry's gesture into a binding" --> shortcut
    menus -- "the label of an entry's gesture" --> shortcut
    shortcut -- "asks whether the host is macOS" --> apptarget
    menus -- "puts each binding on the bar" --> keysc
    keysc -- "parses the gesture into a binding" --> shortcut
    keysc -- "adds the binding to the widget's shortcut node" --> nodes

    classDef endpoint fill:none
    class app,menus,nodes,apptarget endpoint
```

#### A key press fires a binding

A key press, from the code that sends it to the command a binding runs.

```mermaid
flowchart LR
    backend[the backend]
    bridge[the dev bridge]
    window[the window]
    base[the widget base]
    nodes[the interaction nodes]
    shortcut["input/<br>shortcut.py"]
    codes["input/<br>codes.py"]
    dispatch["runtime/<br>shortcut_dispatch.py"]
    app[the app's code]
    menus[the menus]

    backend -- "a key press" --> window
    bridge -- "a synthesized key press" --> window
    window -- "offers the key to the focused chain" --> nodes
    window -- "whether the focused chain takes text" --> nodes
    window -- "whether the key may become text" --> shortcut
    window -- "walks the tree for the shortcut nodes" --> base
    window -- "fires the one binding that matches, narrowest scope first" --> nodes
    window -- "whether a binding's widget is in the foreground" --> dispatch
    nodes -- "matches the key against each gesture" --> shortcut
    shortcut -- "resolves the primary modifier" --> codes
    nodes -- "runs the command" --> app
    nodes -- "activates the entry" --> menus

    classDef endpoint fill:none
    class backend,bridge,window,base,nodes,app,menus endpoint
```

#### A widget is tested for the foreground

The foreground test, from a binding's widget up through its ancestors.

```mermaid
flowchart LR
    window[the window]
    dispatch["runtime/<br>shortcut_dispatch.py"]
    overlay["overlay/<br>overlay.py"]
    base[the widget base]
    blockers[the blockers]
    hitpart["widgeting/<br>hit_participation.py"]
    containers[the hiding containers]

    window -- "whether a binding's widget is in the foreground" --> dispatch
    dispatch -- "whether an entry that traps the keyboard hides the widget" --> overlay
    dispatch -- "climbs the parent links and lists each ancestor's children" --> base
    dispatch -- "whether an ancestor hides its subtree from Tab" --> blockers
    dispatch -- "whether an ancestor lets every point through" --> hitpart
    dispatch -- "the children a narrowing ancestor shows" --> containers

    classDef endpoint fill:none
    class window,overlay,base,blockers,hitpart,containers endpoint
```

#### An input is named in the codes

A modifier key, a button or a text motion, from the code that names it to
the code that reads it or resolves the primary modifier in it.

```mermaid
flowchart LR
    backend[the backend]
    bridge[the dev bridge]
    menus[the menus]
    readers[the code readers]
    shortcut["input/<br>shortcut.py"]
    codes["input/<br>codes.py"]
    apptarget["common/<br>target.py"]

    backend -- "names an OS event in the codes" --> codes
    bridge -- "names a synthesized event's codes" --> codes
    shortcut -- "resolves the primary modifier" --> codes
    menus -- "resolves the primary modifier of a key equivalent" --> codes
    readers -- "read an event's codes" --> codes
    codes -- "asks whether the host is macOS" --> apptarget

    classDef endpoint fill:none
    class backend,bridge,menus,readers,apptarget endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `input/shortcut.py` | `Shortcut`, a key gesture; `ShortcutBinding`, a gesture with its command and its `ShortcutScope`; `produces_text`, whether a key press may become text |
| `input/codes.py` | the backend-agnostic codes of the modifier keys, the pointer buttons and the text motions, with `resolve_modifiers`, which turns `MOD_ACCEL` into the platform's primary modifier |
| `modifiers/key_shortcut.py` | `key_shortcut`, the modifier that puts a binding on a widget |
| `runtime/shortcut_dispatch.py` | `is_foreground`, the test that says whether a binding's widget is on the topmost interactable layer |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the menus | the menu model and its surfaces, whose entries carry a gesture: `menus/model.py`, `menubar/bar.py` and `menus/nsmenu.py` ([MENU_BAR.md](MENU_BAR.md)) |
| the interaction nodes | the nodes a widget takes input through, the `ShortcutNode`s and the focused `FocusNode` among them: `widgets/interaction.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the backend | the loop that delivers the OS events: `backends/pyglet/runner.py` on the desktop, `backends/web/runner.py` and `backends/web/input.py` in the browser ([APP_WINDOW.md](APP_WINDOW.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the dev bridge | the actions an agent or a test drives the app with, and their echo on screen: `_interaction/action.py` and `dev/action_overlay.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the window | the entry of every key press, which offers a key the focused chain declines to the bindings of its tree: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the widget base | the parent link, the children and the built subtree of every widget: `widgeting/widget_kernel.py`, `widgeting/widget_children.py` and `widgeting/widget_builder.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `overlay/overlay.py` | the overlay, the entries a window shows above its content ([OVERLAY.md](OVERLAY.md)) |
| the blockers | the `FocusTraversalBlocker`s, which hide their subtree from Tab at times, such as `Clickable` in `widgets/clickable.py`, `Collapsible` in `layout/collapsible.py` and `modifiers/block_focus_traversal.py` ([LAYOUT.md](LAYOUT.md), [MODIFIER.md](MODIFIER.md)) |
| `widgeting/hit_participation.py` | `HitParticipationBox`, which may let every point through the subtree it wraps ([HIT_TESTING.md](HIT_TESTING.md)) |
| the hiding containers | the containers that show only some of their children and name the ones they show, such as `layout/deck.py` and `navigation/navigator.py` ([LAYOUT.md](LAYOUT.md), [NAVIGATION.md](NAVIGATION.md)) |
| the code readers | the code that reads an event's codes, such as `widgets/interaction.py`, `runtime/app_events.py`, `widgets/text_editing.py`, `layout/scrollable.py`, a design system's slider and the dev modes ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [TEXT_EDITING.md](TEXT_EDITING.md), [LAYOUT.md](LAYOUT.md), [MATERIAL.md](MATERIAL.md), [DEV_MODES.md](DEV_MODES.md)) |
| `common/target.py` | the one answer to whether the host is macOS, a browser's host included ([WEB_TARGET.md](WEB_TARGET.md)) |

### Rules

- A binding fires only from the `ShortcutNode` of a widget in the window's
  tree.
- `is_foreground` is false for a `ShortcutNode`'s owner that
  `_iter_focus_traversal` from `_focus_traversal_roots()` does not reach.
- `input/shortcut.py` and `input/codes.py` import nothing from `widgets/`,
  `modifiers/`, `runtime/` or `backends/`.
