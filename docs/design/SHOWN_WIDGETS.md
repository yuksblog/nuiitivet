# Shown Widgets

## Shown Widgets

A widget that works with no user action, such as a looping indicator, works
only while it is shown.

### Structure

The roles that keep such work to the widgets shown, and who reaches whom.

```mermaid
flowchart LR
    containers[the hiding containers]
    workers[the self-working widgets]
    frame[the frame]
    subgraph S[being shown]
        shown["widgeting/<br>shown.py"]
    end

    containers <--> S
    workers <--> S
    frame --> S

    classDef endpoint fill:none
    class containers,workers,frame endpoint
```

| Box | Role |
| --- | --- |
| `widgeting/shown.py` | the one answer to whether a self-working widget is shown, told to it when it changes |
| the hiding containers | the widgets that hide a child and keep it mounted: `layout/deck.py`, `layout/collapsible.py`, `navigation/navigator.py` and `modifiers/visible.py` ([LAYOUT.md](LAYOUT.md), [NAVIGATION.md](NAVIGATION.md), [MODIFIER.md](MODIFIER.md)) |
| the self-working widgets | the widgets that work with no user action, such as `material/loading_indicator.py`, `material/progress_indicators.py` and `widgets/raster_surface.py` ([MATERIAL.md](MATERIAL.md)) |
| the frame | what brings the widget tree up to date at each frame: `runtime/window.py` and `widgeting/frame_start.py` ([APP_WINDOW.md](APP_WINDOW.md)) |

### Rules

- A mounted widget is hidden only on a `Deck` page that is not selected, on
  a navigation route another one covers, under a `visible()` whose condition
  is false, or in a closed `Collapsible`.
- What a transition still moves is shown until the motion ends.
- A widget behind an overlay entry, under `opacity(0)` or scrolled out of
  view is shown.
- Whether a widget is shown is read from the hiding containers above it,
  never from its size or from whether its paint ran.
- A frame tells the self-working widgets what changed after its layout and
  before its paint.
- A hidden widget is laid out as a shown one is.
