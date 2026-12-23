# Navigation

## Navigation

Navigation shows the top screen of a stack the app pushes and pops. Each
screen moves in and out with its own transition. A screen, or an overlay
entry, may refuse a back action that would take it away.

### Structure

The roles of navigation, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    window[the window]
    dev[the dev tools]
    dsnav[the design system's navigator]
    kernel[the transition kernel]
    rest[the rest of the framework]
    subgraph N[navigation]
        navigator[the navigator]
        standin[the stand-in]
        guards[the pop guards]
    end

    navigator <--> standin
    navigator <--> guards

    callers --> N
    window --> N
    dev --> N
    N <--> dsnav
    N <--> kernel
    N <--> rest

    classDef endpoint fill:none
    class callers,window,dev,dsnav,kernel,rest endpoint
```

| Box | Role |
| --- | --- |
| the navigator | the widget that keeps a stack of screens, each in a route with the transition it moves with, and shows the top one: `navigation/navigator.py` and `navigation/route.py` |
| the stand-in | the navigator a ViewModel holds with no widget in hand, resolved again at each call: `navigation/proxy.py` |
| the pop guards | the guards that say whether a back action may take a screen or an overlay entry away, each registered while mounted with the navigator or the overlay above the widget that holds it: `widgeting/pop_guard.py` and `modifiers/pop_guard.py` |
| the callers | the app's code, which builds a navigator, finds it from a widget, pushes or pops a screen or asks for the stand-in, gives it the factories of its intents and its composer, and guards a screen or an overlay entry |
| the window | the holder of a window's root navigator, which builds it, adds its top screen before the mount, and asks it whether it takes a back action and to take it: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the dev tools | the code that reads the screens on the stack and whether a navigation is in flight, or carries the intents pushed across a reload or a restart: `testing/harness.py`, `dev/navigation_snapshot.py` and `dev/restart.py` ([TESTING.md](TESTING.md), [HOT_RELOAD.md](HOT_RELOAD.md)) |
| the design system's navigator | the `Navigator` subclass a design system adds, with its default transition and its composer ([MATERIAL.md](MATERIAL.md)) |
| the transition kernel | which routes enter, stay and exit, the motion of each, and the disposal of a route that leaves: `transition/stack.py`, `transition/engine.py` and `transition/spec.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the rest of the framework | the framework's other code that navigation calls, or that asks it, such as `widgeting/widget_children.py`, `widgeting/shown.py` and `overlay/overlay.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [APP_WINDOW.md](APP_WINDOW.md), [ERROR_HANDLING.md](ERROR_HANDLING.md), [SHOWN_WIDGETS.md](SHOWN_WIDGETS.md), [OVERLAY.md](OVERLAY.md)) |

### Rules

- `navigation/` imports no design system's package and nothing from
  `overlay/`.
- `widgeting/pop_guard.py` imports nothing from `navigation/` or
  `overlay/`.
