# Menu Bar

## Overview

The menu bar shows a window's menu, declared once as data, on every
platform. It runs the entry a user chooses.

### Structure

The roles of the menu bar, and who reaches whom.

```mermaid
flowchart LR
    code[the app's code]
    window[the window]
    tray[the tray icon]
    appkit[AppKit]
    rest[the rest of the framework]
    subgraph M[the menu bar]
        model[the menu model]
        controller["menubar/<br>controller.py"]
        surface[the surface]
        native["menus/<br>nsmenu.py"]
    end

    surface <--> controller
    surface --> native
    controller & surface & native --> model

    code --> M
    window <--> M
    tray --> M
    M --> appkit & rest

    classDef endpoint fill:none
    class code,window,tray,appkit,rest endpoint
```

| Box | Role |
| --- | --- |
| the menu model | the menu as plain data, its entries and the root that holds a window's top-level entries: `menus/model.py` and `menubar/model.py` |
| `menubar/controller.py` | `MenuBarController`, the menu of one window, which the surface shows and activates its entries through |
| the surface | the window's menu on screen, the in-app bar or the macOS global bar: `menubar/slots.py`, `menubar/bar.py`, `menubar/focus.py` and `menubar/nsmenu.py` |
| `menus/nsmenu.py` | `NSMenuBuilder`, which builds an AppKit menu from a list of entries, follows their `State`s and hands back the entry whose item fired |
| the app's code | the app's own code, which declares the menu and places a `MenuBarArea` where the in-app bar renders |
| the window | the window and its app, which hold a window's menu and run a standard entry's command, and the lookup that finds a widget's window: `runtime/window.py`, `runtime/app.py` and `widgeting/context_lookup.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the tray icon | the tray icon, whose menu is made of entries and whose macOS menu `NSMenuBuilder` builds: `platform/tray.py`, `platform/tray_cocoa.py`, `platform/tray_sni.py`, `platform/tray_sni_plan.py`, `platform/tray_win32.py` and `platform/tray_win32_plan.py` ([TRAY_ICON.md](TRAY_ICON.md)) |
| AppKit | AppKit's menus and their items, the main menu among them, reached through pyglet's `cocoapy` |
| the rest of the framework | the framework's other code that the menu bar calls, such as `material/menu.py`, `overlay/overlay.py` and `observable/runtime.py` ([MATERIAL.md](MATERIAL.md), [OVERLAY.md](OVERLAY.md), [OBSERVABLE.md](OBSERVABLE.md), [THEME.md](THEME.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [MODIFIER.md](MODIFIER.md), [LAYOUT.md](LAYOUT.md), [BOX.md](BOX.md), [ERROR_HANDLING.md](ERROR_HANDLING.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| the surface | `menubar/slots.py` and `menubar/bar.py` | `menubar/slots.py` and `menubar/bar.py` | `menubar/focus.py` and `menubar/nsmenu.py` | `menubar/slots.py` and `menubar/bar.py` |

A menu shortcut fires through one surface only: the in-app bar's bindings,
or the global bar's key equivalents.

### Rules

- The surface hands every entry a user chooses to
  `MenuBarController.activate`.
- A subscription that the surface or `NSMenuBuilder` makes to an entry's
  `State` is disposed when its menu stops showing the entry.
- Neither the surface nor `NSMenuBuilder` stores anything on a
  `MenuEntry`.
- `MenuBarController` holds its window by a weak reference.
- `MenuBarFocusCoordinator` holds the app and every window by a weak
  reference.
- `App._menubar_focus_coordinator` is written by
  `MenuBarFocusCoordinator.attach` alone.
- Every AppKit object that `NSMenuBridge` or `NSMenuBuilder` allocates is
  held by the builder until the builder is disposed.
- `NSMenuBridge` and `NSMenuBuilder` call AppKit on the UI thread only.
- `menubar/nsmenu.py` and `menus/nsmenu.py` import `cocoapy` only inside
  a call.
- `menus/` imports neither `menubar/`, `platform/` nor a design system's
  package.
- Under `menubar/`, only `bar.py` imports a design system's package.

## The Surface

The surface is the window's menu on screen: the in-app bar on every
platform but macOS, and the global bar on macOS.

### Structure

The modules of the surface that its rules bind, and who reaches whom.

```mermaid
flowchart LR
    appkit[AppKit]
    subgraph S[the surface]
        slots["menubar/<br>slots.py"]
        bar["menubar/<br>bar.py"]
        focus["menubar/<br>focus.py"]
        bridge["menubar/<br>nsmenu.py"]
    end

    slots -- "builds the bar it renders" --> bar
    focus -- "creates the bridge that installs a window's menu" --> bridge
    S -- "sets the main menu" --> appkit

    classDef endpoint fill:none
    class appkit endpoint
```

| Box | Role |
| --- | --- |
| `menubar/slots.py` | `DefaultMenuBarSlot` and `MenuBarArea`, the widgets that mark where the in-app bar renders |
| `menubar/bar.py` | `MenuBarWidget`, the in-app bar: the row of titles, the open popup and the shortcut bindings of a window's menu |
| `menubar/focus.py` | `MenuBarFocusCoordinator`, one per app, which picks the window whose menu the global bar shows |
| `menubar/nsmenu.py` | `NSMenuBridge`, which installs one window's menu as the macOS main menu, the application menu first |
| AppKit | AppKit's menus and their items, the main menu among them, reached through pyglet's `cocoapy` (Overview) |

### Rules

- `bar.py` is imported only inside a call.
- Inside the framework, only a bridge that `MenuBarFocusCoordinator`
  created sets the main menu.
