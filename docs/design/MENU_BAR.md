# Menu Bar

## Overview

A window's menu is a model of plain data, given as `Window(menu=...)`. A
surface shows the model and reports the entry a user chooses. Running that
entry is its activation.

### Structure

```mermaid
flowchart LR
    model[The Model]
    controller["menubar/<br>controller.py"]
    surface[The Surface]
    window["runtime/<br>window.py"]
    app["runtime/<br>app.py"]
    tray["platform/<br>tray.py"]

    window -- "the menu" --> controller
    window -- "the window's events" --> controller
    controller -- "the model to show" --> surface
    surface -- "renders" --> model
    surface -- "the chosen entry" --> controller
    controller -- "runs the entry" --> model
    controller -- "runs a standard item's command" --> window
    controller -- "quits" --> app
    tray -- "builds its own menu of entries" --> model

    classDef endpoint fill:none
    class window,app,tray endpoint
```

| Module | Role |
| --- | --- |
| The Model | the menu as data: the entries, the bar root, the style and the palette |
| `menubar/controller.py` | `MenuBarController`, one per window: holds the window's model and runs every activation a surface reports |
| The Surface | the window's menu on screen, one implementation per platform |
| `runtime/window.py` | owns the controller and reports the window's events to it ([APP_WINDOW.md](APP_WINDOW.md)) |
| `runtime/app.py` | exits the application for a quit entry ([APP_WINDOW.md](APP_WINDOW.md)) |
| `platform/tray.py` | the tray icon's menu, a list of entries of its own ([TRAY_ICON.md](TRAY_ICON.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| The Surface | The In-App Bar | The In-App Bar | The Global Bar | The In-App Bar |

A menu shortcut fires through one surface only: the in-app bar's bindings, or
the global bar's key equivalents.

### Rules

- Every surface hands the entry a user chooses to `MenuBarController`.
- Every surface shows each entry inside a menu with its current label,
  enabled state and check.
- A surface disposes its subscriptions to an entry's `State`s when it stops
  showing the entry.
- `MenuBarController` holds its window by a weak reference.
- `menus/` imports nothing from `menubar/`, `platform/` or `material/`.
- Under `menubar/`, only the in-app bar's `bar.py` imports `material/`.

## The Model

The model is one description of a menu that every surface and the tray read
without changing it.

### Structure

```mermaid
flowchart LR
    entry["menus/<br>model.py"]
    menubar["menubar/<br>model.py"]
    mbstyle["menubar/<br>style.py"]
    themedata["menubar/<br>theme_data.py"]
    shortcut["input/<br>shortcut.py"]
    material["material/theme/<br>material_theme.py"]
    plain["theme/<br>plain_theme.py"]

    menubar -- "holds the top-level entries" --> entry
    menubar -- "holds the style" --> mbstyle
    mbstyle -- "overrides the palette" --> themedata
    entry -- "the shortcut gesture" --> shortcut
    material -- "registers the palette" --> themedata
    plain -- "registers the palette" --> themedata

    classDef endpoint fill:none
    class shortcut,material,plain endpoint
```

| Module | Role |
| --- | --- |
| `menus/model.py` | `MenuEntry`, one entry of a menu: an action, a submenu, a separator or a standard item, whose `MenuRole` names the command it runs |
| `menubar/model.py` | `MenuBar`, the root holding a window's top-level entries and its style |
| `menubar/style.py` | `MenuBarStyle`, the in-app bar's geometry and its per-instance colour overrides |
| `menubar/theme_data.py` | `MenuBarThemeData`, the palette of the in-app bar and its popups, registered by a theme |
| `input/shortcut.py` | the gesture and its display form ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| `material/theme/material_theme.py` | registers the Material palette ([STYLE_THEME.md](STYLE_THEME.md)) |
| `theme/plain_theme.py` | registers the plain palette ([STYLE_THEME.md](STYLE_THEME.md)) |

### Rules

- Neither a surface nor the tray stores anything on an entry.

## The In-App Bar

A slot in the window's tree builds the bar widget. A top-level entry opens
its popup through the overlay.

### Structure

```mermaid
flowchart LR
    slots["menubar/<br>slots.py"]
    bar["menubar/<br>bar.py"]
    window["runtime/<br>window.py"]
    controller["menubar/<br>controller.py"]
    model[The Model]
    iw["material/<br>interactive_widget.py"]
    menu["material/<br>menu.py"]
    overlay["overlay/<br>overlay.py"]
    keysc["modifiers/<br>key_shortcut.py"]
    clickable["modifiers/<br>clickable.py"]
    theme["theme/<br>theme.py"]

    window -- "inserts the default slot" --> slots
    slots -- "registers where the bar renders" --> controller
    controller -- "the model and the active slot" --> slots
    slots -- "builds the bar while active" --> bar
    bar -- "renders" --> model
    bar -- "the palette" --> theme
    bar -- "draws each title" --> iw
    bar -- "binds each shortcut" --> keysc
    bar -- "closes the menu on a bar click" --> clickable
    bar -- "builds the popup" --> menu
    menu -- "the popup's outcome" --> bar
    bar -- "shows the popup under its title" --> overlay
    bar -- "the chosen entry" --> controller

    classDef endpoint fill:none
    class window,controller,model,iw,menu,overlay,keysc,clickable,theme endpoint
```

| Module | Role |
| --- | --- |
| `menubar/slots.py` | `DefaultMenuBarSlot` and `MenuBarArea`: a widget that marks where the bar renders, and renders it while it is the active slot |
| `menubar/bar.py` | `MenuBarWidget`: the row of titles, the open popup and the model's shortcut bindings |
| `runtime/window.py` | inserts the default slot below the chrome ([APP_WINDOW.md](APP_WINDOW.md)) |
| `menubar/controller.py` | picks the active slot and runs the activation |
| The Model | the entries, the style and the palette drawn |
| `material/interactive_widget.py` | the clickable base each title is built on ([MATERIAL_INTERACTION.md](MATERIAL_INTERACTION.md)) |
| `material/menu.py` | the popup, with its keyboard traversal and its submenus ([MATERIAL_INTERACTION.md](MATERIAL_INTERACTION.md)) |
| `overlay/overlay.py` | anchors the popup under its title ([OVERLAY.md](OVERLAY.md)) |
| `modifiers/key_shortcut.py` | fires an entry's shortcut while the bar is mounted ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| `modifiers/clickable.py` | takes a click on the bar that no title takes ([MODIFIER.md](MODIFIER.md)) |
| `theme/theme.py` | the theme the palette is read from ([STYLE_THEME.md](STYLE_THEME.md)) |

### Rules

- The in-app bar takes every colour it passes to a widget from
  `MenuBarThemeData` and the style's overrides, never from a Material colour
  role.
- Only a slot's build imports `bar.py`.

## The Global Bar

The model of one window is installed as the application's main menu. The bar
shows the focused window's model, else the main window's.

### Structure

```mermaid
flowchart LR
    focus["menubar/<br>focus.py"]
    bridge["menubar/<br>nsmenu.py"]
    builder["menus/<br>nsmenu.py"]
    controller["menubar/<br>controller.py"]
    app["runtime/<br>app.py"]
    clock[the installed clock]
    appkit[AppKit]
    model[The Model]
    traycocoa["platform/<br>tray_cocoa.py"]

    controller -- "the window's changes" --> focus
    focus -- "the open windows and the main window" --> app
    focus -- "installs the chosen window's model" --> bridge
    focus -- "a reinstall on the next tick" --> clock
    bridge -- "builds each top-level menu" --> builder
    bridge -- "sets the main menu" --> appkit
    builder -- "builds and updates the items" --> appkit
    appkit -- "an item fired" --> builder
    builder -- "follows the entries" --> model
    builder -- "an update on the next tick" --> clock
    builder -- "the chosen entry" --> controller
    traycocoa -- "builds the tray menu" --> builder

    classDef endpoint fill:none
    class controller,app,clock,appkit,model,traycocoa endpoint
```

| Module | Role |
| --- | --- |
| `menubar/focus.py` | `MenuBarFocusCoordinator`, one per app: picks the window whose model the bar shows and holds the bridge that installed it |
| `menubar/nsmenu.py` | `NSMenuBridge`: installs one window's model as the main menu, the application menu first |
| `menus/nsmenu.py` | `NSMenuBuilder`: turns entries into `NSMenu` items for every native menu, the global bar's and the tray's |
| `menubar/controller.py` | attaches its window and runs the activation |
| `runtime/app.py` | holds the coordinator; lists the open windows and the main window ([APP_WINDOW.md](APP_WINDOW.md)) |
| the installed clock | runs a callback on the next tick, on the UI thread (`observable/runtime.py`, [OBSERVABLE.md](OBSERVABLE.md)) |
| AppKit | the main menu and its items |
| The Model | the entries installed |
| `platform/tray_cocoa.py` | the tray menu on macOS ([TRAY_ICON.md](TRAY_ICON.md)) |

### Rules

- Only a bridge that `MenuBarFocusCoordinator` created sets the main menu.
- `MenuBarFocusCoordinator` holds the app and every window by a weak
  reference.
- `NSMenuBuilder` keeps a Python reference to every AppKit object it
  allocates until it is disposed.
- The Python class behind the action target of `NSMenuBuilder` stays
  referenced for the life of the process.
- AppKit is called on the UI thread only.
- `menubar/nsmenu.py` and `menus/nsmenu.py` can be imported on every
  platform. Their AppKit imports sit inside the calls that use AppKit.
