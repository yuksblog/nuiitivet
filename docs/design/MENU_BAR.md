# Menu Bar

## Overview

A window's menu is declared once, as data. The menu bar shows it on every
platform. It runs the entry a user chooses.

### Structure

#### A window's menu reaches a surface

A window's menu, from the window that holds it to the surface that shows
it.

```mermaid
flowchart LR
    window[the window]
    controller["menubar/<br>controller.py"]
    surface[The Surface]
    model[The Model]
    clock[the clock]

    window -- "the menu" --> controller
    window -- "asks after each mount whether a surface shows the menu" --> controller
    controller -- "the model and each change to it" --> surface
    surface -- "renders the entries" --> model
    controller -- "checks on the next tick that a surface shows the menu" --> clock

    classDef endpoint fill:none
    class window,clock endpoint
```

#### An entry is activated

An activation, from the surface a user chooses an entry on to the command
the entry runs.

```mermaid
flowchart LR
    surface[The Surface]
    controller["menubar/<br>controller.py"]
    model[The Model]
    window[the window]
    app[the app]

    surface -- "the chosen entry" --> controller
    controller -- "runs the entry" --> model
    controller -- "runs a standard item's command" --> window
    controller -- "quits" --> app

    classDef endpoint fill:none
    class window,app endpoint
```

#### An entry's gesture is bound

A shortcut, from the entry that declares it to the bindings that fire it.

```mermaid
flowchart LR
    model[The Model]
    surface[The Surface]
    shortcuts[the keyboard shortcuts]

    model -- "parses each entry's gesture" --> shortcuts
    surface -- "binds each entry's gesture" --> shortcuts

    classDef endpoint fill:none
    class shortcuts endpoint
```

#### The tray reads the same entries

The entries a tray icon's menu is made of, outside any window.

```mermaid
flowchart LR
    tray[the tray icon]
    model[The Model]

    tray -- "builds its own menu from the entries" --> model
    tray -- "runs an entry it activates" --> model

    classDef endpoint fill:none
    class tray endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| The Model | the menu as plain data, its entries and the root that holds a window's top-level entries: `menus/model.py` and `menubar/model.py` |
| `menubar/controller.py` | `MenuBarController`, one per window: holds the window's model and is the one path its entries are activated through |
| The Surface | the window's menu on screen, one implementation per platform (The In-App Bar, The Global Bar) |
| the window | the window that owns the controller: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the app | the application a quit entry exits: `runtime/app.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the clock | the installed clock, which runs a callback on the next tick on the UI thread: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the keyboard shortcuts | the gestures and the bindings that fire them: `input/shortcut.py`, `input/codes.py`, `modifiers/key_shortcut.py` and `widgets/interaction.py` ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the tray icon | the tray icon, whose menu is a list of entries of its own: `platform/tray.py`, `platform/tray_cocoa.py`, `platform/tray_win32.py`, `platform/tray_win32_plan.py`, `platform/tray_sni.py` and `platform/tray_sni_plan.py` ([TRAY_ICON.md](TRAY_ICON.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| The Surface | The In-App Bar | The In-App Bar | The Global Bar | The In-App Bar |

A menu shortcut fires through one surface only: the in-app bar's bindings,
or the global bar's key equivalents.

### Rules

- Every surface hands the entry a user chooses to `MenuBarController`.
- A surface disposes its subscriptions to an entry's `State`s when it stops
  showing the entry.
- Neither a surface nor the tray stores anything on an entry.
- `MenuBarController` holds its window by a weak reference.
- `menus/` imports neither `menubar/`, `platform/` nor a design system's
  package.
- Under `menubar/`, only `bar.py` imports a design system's package.
- `bar.py` is imported only inside a call.

## The In-App Bar

The in-app bar draws a window's menu as widgets in the window, on every
platform but macOS.

### Structure

#### Where the bar renders

A bar's place, from the window that inserts the default slot to the slot
that builds the bar.

```mermaid
flowchart LR
    window[the window]
    slots["menubar/<br>slots.py"]
    controller["menubar/<br>controller.py"]
    bar["menubar/<br>bar.py"]

    window -- "inserts the default slot" --> slots
    slots -- "finds its window's controller" --> window
    slots -- "registers where the bar renders" --> controller
    controller -- "the model, and whether the slot renders it" --> slots
    slots -- "builds the bar while it renders the model" --> bar

    classDef endpoint fill:none
    class window,controller endpoint
```

#### The bar shows the model

The titles and the open popup, from the bar to the widgets they are built
from.

```mermaid
flowchart LR
    bar["menubar/<br>bar.py"]
    model[The Model]
    widgets[the design system's widgets]

    bar -- "renders the entries" --> model
    bar -- "builds each title and the open popup" --> widgets

    classDef endpoint fill:none
    class model,widgets endpoint
```

#### A popup opens and closes

The open popup, from the title that opens it to the focus it leaves behind.

```mermaid
flowchart LR
    widgets[the design system's widgets]
    bar["menubar/<br>bar.py"]
    overlay[the overlay]
    clickable[the clickable modifier]
    window[the window]

    widgets -- "drive which popup is open" --> bar
    bar -- "shows and closes the popup under its title" --> overlay
    overlay -- "removes the popup it dismissed" --> bar
    clickable -- "a click on the bar that no title takes" --> bar
    bar -- "gives the focus back to the title" --> window

    classDef endpoint fill:none
    class widgets,overlay,clickable,window endpoint
```

#### The bar takes its colours

A colour of the bar, from the theme that fills the palette to the widget
that draws it.

```mermaid
flowchart LR
    themes[the themes]
    themedata[the palette]
    theme[the theme]
    bar["menubar/<br>bar.py"]
    mbstyle["menubar/<br>style.py"]
    widgets[the design system's widgets]

    themes -- "fill the palette with their tokens" --> themedata
    themes -- "put the palette in a theme" --> theme
    bar -- "reads its palette" --> theme
    bar -- "applies the model's overrides" --> mbstyle
    mbstyle -- "overrides the palette" --> themedata
    bar -- "passes the palette's colours" --> widgets
    widgets -- "resolve the colours, their own roles where the bar passes none" --> theme

    classDef endpoint fill:none
    class themes,themedata,theme,widgets endpoint
```

#### An entry is chosen in the bar

A choice, from the title, the popup or the shortcut that makes it to the
controller.

```mermaid
flowchart LR
    widgets[the design system's widgets]
    shortcuts[the keyboard shortcuts]
    bar["menubar/<br>bar.py"]
    model[The Model]
    window[the window]
    controller["menubar/<br>controller.py"]

    bar -- "binds each entry's shortcut while mounted" --> shortcuts
    shortcuts -- "fire an entry's shortcut" --> bar
    widgets -- "choose an entry" --> bar
    bar -- "checks that the entry is enabled" --> model
    bar -- "finds its window's controller" --> window
    bar -- "the chosen entry" --> controller

    classDef endpoint fill:none
    class widgets,shortcuts,model,window,controller endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `menubar/slots.py` | `DefaultMenuBarSlot` and `MenuBarArea`: a widget that marks where the bar renders, and builds it while it is the active slot |
| `menubar/bar.py` | `MenuBarWidget`: the row of titles, the open popup and the shortcut bindings of a window's menu |
| `menubar/style.py` | `MenuBarStyle`, held by the model's root: the bar's geometry and its per-instance colour overrides |
| the palette | the colours of the bar and its popups, which each theme puts among its extensions: `menubar/theme_data.py` ([THEME.md](THEME.md)) |
| the window | the window the bar renders in, and the lookup that finds it from a widget: `runtime/window.py` and `widgeting/context_lookup.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| `menubar/controller.py` | picks the active slot and runs the activation (Overview) |
| The Model | the entries the bar shows (Overview) |
| the design system's widgets | the widgets the bar builds its titles and its popups from: a design system's control base, text, symbols and menu, with their styles ([MATERIAL.md](MATERIAL.md)) |
| the overlay | the layer that anchors the popup under its title and dismisses it on an outside tap: `overlay/overlay.py`, `overlay/overlay_position.py` and `overlay/overlay_handle.py` ([OVERLAY.md](OVERLAY.md)) |
| the clickable modifier | takes a click on the bar that no title takes: `modifiers/clickable.py` ([MODIFIER.md](MODIFIER.md)) |
| the themes | the themes that fill the palette: `theme/plain_theme.py` and a design system's theme ([THEME.md](THEME.md), [MATERIAL.md](MATERIAL.md)) |
| the theme | the theme above the bar, which resolves a colour token: `theme/theme.py` ([THEME.md](THEME.md)) |
| the keyboard shortcuts | the bindings that fire an entry's shortcut while the bar is mounted: `input/shortcut.py`, `modifiers/key_shortcut.py` and `widgets/interaction.py` ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |

### Sequence

The stages that bring a window's menu into a slot.

```mermaid
sequenceDiagram
    participant W as the window
    participant S as menubar/<br>slots.py
    participant C as menubar/<br>controller.py
    participant B as menubar/<br>bar.py

    opt the window holds a menu as its tree is built
        W->>S: inserts the default slot
    end
    S->>W: finds the window's controller, on mount
    S->>C: registers the slot
    C->>S: the model, and whether each slot renders it
    S->>B: builds the bar, in the slot that renders the model
    opt the platform has a global bar
        W->>C: the OS window exists
        C->>S: no slot renders the model
    end
```

## The Global Bar

The global bar shows the focused window's menu as the macOS main menu.

### Structure

#### The bar follows the focused window

The window whose menu the bar shows, from the window's changes to the
bridge that installs its menu.

```mermaid
flowchart LR
    windows[the windows]
    controller["menubar/<br>controller.py"]
    focus["menubar/<br>focus.py"]
    clock[the clock]
    bridge["menubar/<br>nsmenu.py"]

    windows -- "the window's focus and lifetime" --> controller
    controller -- "asks whether the platform has a global bar" --> bridge
    controller -- "the changes of its window" --> focus
    focus -- "a reinstall on the next tick" --> clock
    focus -- "the open windows, the main window, their menus and controllers" --> windows
    focus -- "installs the chosen window's menu" --> bridge

    classDef endpoint fill:none
    class windows,controller,clock endpoint
```

#### Entries become native menus

A native menu, from the bridge or the tray that asks for it to the AppKit
items that show it.

```mermaid
flowchart LR
    bridge["menubar/<br>nsmenu.py"]
    builder["menus/<br>nsmenu.py"]
    model[The Model]
    shortcuts[the keyboard shortcuts]
    appkit[AppKit]
    clock[the clock]
    tray[the tray icon]

    bridge -- "arranges the menus, the application menu first" --> model
    bridge -- "builds each top-level menu" --> builder
    builder -- "follows the entries" --> model
    builder -- "translates each gesture into a key equivalent" --> shortcuts
    builder -- "builds and updates the items" --> appkit
    builder -- "an item's update on the next tick" --> clock
    bridge -- "sets the main menu" --> appkit
    tray -- "builds the tray menu" --> builder

    classDef endpoint fill:none
    class model,shortcuts,appkit,clock,tray endpoint
```

#### An item fires

A fired item, from AppKit to the code that runs its entry.

```mermaid
flowchart LR
    appkit[AppKit]
    builder["menus/<br>nsmenu.py"]
    controller["menubar/<br>controller.py"]
    tray[the tray icon]

    appkit -- "an item fired" --> builder
    builder -- "a bar item's entry" --> controller
    builder -- "a tray item's entry" --> tray

    classDef endpoint fill:none
    class appkit,controller,tray endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `menubar/focus.py` | `MenuBarFocusCoordinator`, one per app: picks the window whose model the bar shows and holds the bridge that installed it |
| `menubar/nsmenu.py` | `NSMenuBridge`: installs one window's model as the main menu, the application menu first |
| `menus/nsmenu.py` | `NSMenuBuilder`: turns entries into the items of a native menu, the global bar's and the tray's |
| the windows | the app, which holds the coordinator, and its open windows: `runtime/app.py` and `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| `menubar/controller.py` | attaches its window to the coordinator and runs the activation (Overview) |
| the clock | runs a callback on the next tick, on the UI thread: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| The Model | the entries installed (Overview) |
| the keyboard shortcuts | the gesture and its modifier keys: `input/shortcut.py` and `input/codes.py` ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| AppKit | the main menu and its items |
| the tray icon | the tray icon, whose macOS menu the builder builds and which runs the entries the builder hands it: `platform/tray_cocoa.py` and `platform/tray.py` ([TRAY_ICON.md](TRAY_ICON.md)) |

### Sequence

The stages that put the focused window's menu on the bar.

```mermaid
sequenceDiagram
    participant W as the windows
    participant C as menubar/<br>controller.py
    participant F as menubar/<br>focus.py
    participant K as the clock
    participant B as menubar/<br>nsmenu.py
    participant N as menus/<br>nsmenu.py
    participant A as AppKit

    W->>C: the window gained the OS focus
    C->>F: the window's focus changed
    F->>K: an apply on the next tick
    K->>F: the tick
    F->>W: the open windows, the main window, their menus and controllers
    opt the owner or its menu changed
        alt another window owns the bar
            F->>B: a new bridge installs the owner's menu
        else the same window holds a replaced menu
            F->>B: the bridge installs the replaced menu
            B->>N: the old builder drops its subscriptions
        end
        B->>N: builds each top-level menu
        N->>A: builds the items
        B->>A: sets the main menu
        opt another window owned the bar
            F->>B: the old bridge drops its builder
        end
    end
```

### Rules

- Inside the framework, only a bridge that `MenuBarFocusCoordinator`
  created sets the main menu.
- `MenuBarFocusCoordinator` holds the app and every window by a weak
  reference.
- Every AppKit object `NSMenuBridge` or `NSMenuBuilder` allocates is held
  by the builder until the builder is disposed.
- The Python class behind the action target of `NSMenuBuilder` stays
  referenced for the life of the process.
- `NSMenuBridge` and `NSMenuBuilder` call AppKit on the UI thread only.
- `menubar/nsmenu.py` and `menus/nsmenu.py` import AppKit only inside a
  call.
