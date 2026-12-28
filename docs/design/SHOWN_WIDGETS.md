# Shown Widgets

## Shown Widgets

A widget that works with no user action, such as a looping indicator, works
only while it is shown. A shortcut of `FOREGROUND` scope runs, an overlay
obstacle counts, and a popup is open, only while its widget is shown.

### Structure

The roles that decide or follow whether a widget is shown, and who reaches
whom.

```mermaid
flowchart LR
    containers[the hiding containers]
    workers[the self-working widgets]
    popups[the popup openers]
    askers[the askers]
    frame[the frame]
    subgraph S[being shown]
        shown["widgeting/<br>shown.py"]
    end

    containers <--> S
    workers <--> S
    popups <--> S
    askers --> S
    frame --> S

    classDef endpoint fill:none
    class containers,workers,popups,askers,frame endpoint
```

| Box | Role |
| --- | --- |
| `widgeting/shown.py` | the one answer to whether a widget is shown, told to a widget that follows it when it changes |
| the hiding containers | the widgets that hide a child, or move it out in a transition: `layout/deck.py`, `layout/collapsible.py`, `layout/slot.py`, `navigation/navigator.py`, `modifiers/visible.py` and `overlay/overlay.py` ([LAYOUT.md](LAYOUT.md), [NAVIGATION.md](NAVIGATION.md), [MODIFIER.md](MODIFIER.md), [OVERLAY.md](OVERLAY.md)) |
| the self-working widgets | the widgets that work with no user action, such as `material/loading_indicator.py`, `material/progress_indicators.py` and `widgets/raster_surface.py` ([MATERIAL.md](MATERIAL.md)) |
| the popup openers | the widgets that show an overlay entry placed at themselves and close it as they are hidden, such as `modifiers/popup.py`, `modifiers/tooltip.py` and `material/menu.py` ([MODIFIER.md](MODIFIER.md), [MATERIAL.md](MATERIAL.md)) |
| the askers | the code that asks whether a widget is shown at the moment it needs the answer, such as `runtime/shortcut_dispatch.py`, `overlay/obstacles.py` and `runtime/semantics_tree.py` ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [OVERLAY.md](OVERLAY.md), [ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the frame | what brings the widget tree up to date at each frame: `runtime/window.py` and `widgeting/frame_start.py` ([APP_WINDOW.md](APP_WINDOW.md)) |

### Rules

- A mounted widget is hidden only on a `Deck` page that is not selected, on
  a navigation route another one covers, under a `visible()` whose condition
  is false, or in a closed `Collapsible`.
- What a transition still moves is shown until the motion ends.
- A widget behind an overlay entry, under `opacity(0)` or scrolled out of
  view is shown.
- Whether a widget is shown is read from the hiding containers above it,
  never from its size or from whether its paint ran. For a modifier's
  wrapper, they are the ones above the widget the modifier was applied to.
- Code that stops while a widget is hidden asks `is_shown`, or `stays_shown`
  for what ends as an exit transition starts, such as a popup, or
  `takes_input` for the pointer, a file drop and the focus, with no walk of
  its own.
- A frame tells the self-working widgets and the popup openers what changed
  before its paint.
- A hidden widget is laid out as a shown one is.
