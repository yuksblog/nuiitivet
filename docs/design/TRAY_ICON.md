# Tray Icon

## Overview

An app shows an icon in the system tray while it runs. The icon's menu is
made of the entries the menu bar uses.

### Structure

#### The tray is declared and installed with the loop

The tray, from the app's code that declares it to the bridge that shows its
icon.

```mermaid
flowchart LR
    code[the app's code]
    app[the app]
    backend[the backend]
    tray["platform/<br>tray.py"]
    bridge[The Platform Bridge]

    code -- "declares what the icon shows" --> tray
    code -- "registers the tray" --> app
    backend -- "installs and removes the tray with the loop" --> app
    app -- "installs and removes it" --> tray
    tray -- "installs and removes the icon" --> bridge

    classDef endpoint fill:none
    class code,app,backend endpoint
```

#### Code asks whether the icon shows

Whether the icon shows, from the tray to the code that reads it.

```mermaid
flowchart LR
    code[the app's code]
    window[the window]
    tray["platform/<br>tray.py"]

    code -- "follows whether the icon shows" --> tray
    window -- "asks whether the icon shows, to warn before a hide" --> tray

    classDef endpoint fill:none
    class code,window endpoint
```

#### The bridge shows the tray

What the icon shows, from the bridge to the tray and the entries it reads.

```mermaid
flowchart LR
    bridge[The Platform Bridge]
    tray["platform/<br>tray.py"]
    menus[the menu model]
    observable[observable/]

    bridge -- "reads what the icon shows" --> tray
    bridge -- "shows the entries as they are now" --> menus
    bridge -- "follows a tooltip that is a State" --> observable

    classDef endpoint fill:none
    class menus,observable endpoint
```

#### An entry or the icon is activated

An activation, from the bridge that takes the user's click to the code it
runs.

```mermaid
flowchart LR
    bridge[The Platform Bridge]
    tray["platform/<br>tray.py"]
    menus[the menu model]
    app[the app]
    code[the app's code]

    bridge -- "activates an entry or the icon, on the UI thread" --> tray
    tray -- "runs the entry" --> menus
    tray -- "quits, for a quit entry" --> app
    tray -- "runs the icon's activate callback" --> code

    classDef endpoint fill:none
    class menus,app,code endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `platform/tray.py` | `TrayIcon`, the tray an app registers: what the icon shows, and the one path an activation runs through |
| The Platform Bridge | the icon and its menu on screen, one implementation per platform: `platform/tray_win32.py`, `platform/tray_win32_plan.py`, `platform/tray_sni.py`, `platform/tray_sni_plan.py` and `platform/tray_cocoa.py` (Platforms) |
| the app's code | the app's own code: its entry point and its handlers |
| the app | the application that holds the tray and that a quit entry exits: `runtime/app.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the backend | the loop that runs the app: `backends/pyglet/runner.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the window | a window whose close button may hide it: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the menu model | the menu as plain data, whose entries the tray's menu is made of: `menus/model.py` ([MENU_BAR.md](MENU_BAR.md)) |
| `observable/` | the `State` a tooltip may be, followed through `StateBase` in `observable/protocols.py` ([OBSERVABLE.md](OBSERVABLE.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| The Platform Bridge | The Windows Bridge | The Linux Bridge | The macOS Bridge | none |

### Rules

- A desktop backend installs the app's tray as its loop starts. It removes
  the tray when the loop ends.
- `TrayIcon` holds the app by a weak reference.
- `tray.py` imports `runtime/app.py` for type checking only.
- Every bridge hands what the user activates, an entry or the icon, to
  `TrayIcon`.
- `TrayIcon` calls `uninstall()` on a bridge whose `install()` raised.
- A bridge's `uninstall()` removes the icon and ends any thread of its own,
  after a partial `install()` too.
- A bridge whose host can drop its icon tells `TrayIcon`, on the UI thread,
  each time it learns that the host dropped the icon or shows it again.
- `tray_win32.py`, `tray_sni.py`, `tray_cocoa.py` and
  `notification_win32.py` are imported only on their own platform.

## The Windows Bridge

On Windows, the icon sits in the notification area. While it shows, a
notification's balloon shows on it.

### Structure

#### The icon is added to the notification area

The icon, from the tray's install to the notification area.

```mermaid
flowchart LR
    tray["platform/<br>tray.py"]
    win32["platform/<br>tray_win32.py"]
    plan["platform/<br>tray_win32_plan.py"]
    skia[the Skia binding]
    shell[Win32]

    tray -- "installs and removes the icon" --> win32
    win32 -- "plans the icon's bitmap" --> plan
    plan -- "decodes the icon file" --> skia
    win32 -- "shows the icon" --> shell
    shell -- "tells it Explorer restarted" --> win32
    win32 -- "tells whether the icon shows again, on the UI thread" --> tray

    classDef endpoint fill:none
    class tray,skia,shell endpoint
```

#### The user opens the menu or activates the icon

A click on the icon, from the notification area to the activation handed to
the UI thread.

```mermaid
flowchart LR
    shell[Win32]
    win32["platform/<br>tray_win32.py"]
    plan["platform/<br>tray_win32_plan.py"]
    menus[the menu model]
    clock[the clock]

    shell -- "the icon's clicks" --> win32
    win32 -- "plans the menu as it is now" --> plan
    plan -- "reads the entries" --> menus
    win32 -- "pops up the menu" --> shell
    win32 -- "has the activation run on the UI thread" --> clock

    classDef endpoint fill:none
    class shell,menus,clock endpoint
```

#### A notification shows a balloon

A notification, from the dispatch that picks this backend to the icon its
balloon shows on.

```mermaid
flowchart LR
    notifications[the notifications]
    notify["platform/<br>notification_win32.py"]
    win32["platform/<br>tray_win32.py"]
    shell[Win32]

    notifications -- "a notification" --> notify
    notify -- "hands the balloon to an installed tray" --> win32
    win32 -- "shows the balloon on the tray's icon" --> shell
    notify -- "shows the balloon on a transient icon of its own" --> shell

    classDef endpoint fill:none
    class notifications,shell endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `platform/tray_win32.py` | `TrayWin32Bridge`: a thread of its own owns a hidden window, whose icon is the tray's |
| `platform/tray_win32_plan.py` | what the popup menu and the icon's bitmap will be, computed with no Win32 call |
| `platform/notification_win32.py` | `Win32NotificationBackend`: shows a notification as a balloon in the notification area |
| `platform/tray.py` | `TrayIcon` (Overview) |
| the menu model | the entries the menu is planned from (Overview) |
| the clock | the installed clock, which runs a callback on the next tick on the UI thread: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the notifications | the dispatch behind `Desktop.notify`, which picks a backend per platform: `platform/notification.py` ([PUBLIC_ROOT.md](PUBLIC_ROOT.md)) |
| the Skia binding | skia-python, which decodes the icon file |
| Win32 | the notification area, the popup menu and a window's messages, called through ctypes with the declarations in `platform/notify_icon_win32.py` |

### Rules

- Only the thread that owns a hidden window changes it or its icon. Another
  thread posts it a message.
- A window procedure stays referenced while its window class is registered.
- A message whose handling fails never escapes the tray's window procedure.
- `tray_win32_plan.py` imports nothing that loads on Windows only.

## The Linux Bridge

On Linux, the desktop draws the icon and its menu.

### Structure

#### The icon is registered

The icon, from the tray's install to the desktop.

```mermaid
flowchart LR
    tray["platform/<br>tray.py"]
    sni["platform/<br>tray_sni.py"]
    plan["platform/<br>tray_sni_plan.py"]
    skia[the Skia binding]
    bus[the desktop]

    tray -- "installs and removes the icon" --> sni
    sni -- "plans the icon's pixmap" --> plan
    plan -- "decodes the icon file" --> skia
    sni -- "registers the icon with the watcher" --> bus
    bus -- "the watcher's name changes owner" --> sni
    sni -- "tells whether the desktop shows the icon, on the UI thread" --> tray

    classDef endpoint fill:none
    class tray,skia,bus endpoint
```

#### The desktop reads the icon and its menu

The icon and its menu, from the desktop's requests and the changes it is
told of to the entries they are planned from.

```mermaid
flowchart LR
    bus[the desktop]
    sni["platform/<br>tray_sni.py"]
    plan["platform/<br>tray_sni_plan.py"]
    menus[the menu model]
    observable[observable/]

    bus -- "asks for the icon and its menu" --> sni
    sni -- "plans the menu as it is now" --> plan
    plan -- "reads the entries" --> menus
    sni -- "follows the tooltip and the entries' States" --> observable
    sni -- "signals a changed tooltip or layout" --> bus

    classDef endpoint fill:none
    class bus,menus,observable endpoint
```

#### The desktop hands over a click

A click on an item or on the icon, from the desktop to the activation handed
to the UI thread.

```mermaid
flowchart LR
    bus[the desktop]
    sni["platform/<br>tray_sni.py"]
    observable[observable/]

    bus -- "a click on an item or the icon" --> sni
    sni -- "has the activation run on the UI thread" --> observable

    classDef endpoint fill:none
    class bus,observable endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `platform/tray_sni.py` | `TraySniBridge`: a `StatusNotifierItem` and its `dbusmenu`, served on the session bus by a receiver thread of its own |
| `platform/tray_sni_plan.py` | what the menu's layout and the icon's pixmap will be, computed with no bus |
| `platform/tray.py` | `TrayIcon` (Overview) |
| the menu model | the entries the menu is planned from (Overview) |
| `observable/` | the `State`s of the tooltip and of the entries, followed through `StateBase` in `observable/protocols.py`, and the installed clock, which runs a callback on the UI thread, in `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the Skia binding | skia-python, which decodes the icon file |
| the desktop | the desktop's `StatusNotifierWatcher` and the host that draws the icon and the menu, reached over the session bus through jeepney |

### Sequence

A changed entry, from its `State` to the layout the desktop asks for again.

```mermaid
sequenceDiagram
    participant O as observable/
    participant S as platform/<br>tray_sni.py
    participant B as the desktop
    participant P as platform/<br>tray_sni_plan.py

    O->>S: an entry's State changed
    S->>B: the layout changed, with a new revision
    B->>S: asks for the layout
    S->>P: plans the menu as it is now
    S->>B: the layout
```

### Rules

- `TraySniBridge` sends every message under its send lock.
- A message whose handling fails never ends the receiver thread.
- `tray_sni_plan.py` imports no D-Bus library.

## The macOS Bridge

On macOS, the icon is a status item in the menu bar. The tray also decides
whether the app keeps its Dock icon.

### Structure

#### The status item shows the tray

The icon and its menu, from the tray's install to AppKit.

```mermaid
flowchart LR
    tray["platform/<br>tray.py"]
    cocoa["platform/<br>tray_cocoa.py"]
    appkit[AppKit]
    builder["menus/<br>nsmenu.py"]
    clock[the clock]

    tray -- "installs and removes the icon" --> cocoa
    cocoa -- "shows the status item" --> appkit
    cocoa -- "builds the menu" --> builder
    cocoa -- "updates the tooltip on the next tick" --> clock

    classDef endpoint fill:none
    class tray,appkit,builder,clock endpoint
```

#### A click reaches the tray

A click on the icon or on an item, from AppKit to `TrayIcon`.

```mermaid
flowchart LR
    appkit[AppKit]
    cocoa["platform/<br>tray_cocoa.py"]
    builder["menus/<br>nsmenu.py"]
    tray["platform/<br>tray.py"]

    appkit -- "the status button's click" --> cocoa
    cocoa -- "activates the icon" --> tray
    appkit -- "an item fired" --> builder
    builder -- "activates the entry" --> tray

    classDef endpoint fill:none
    class appkit,builder,tray endpoint
```

#### The Dock follows the windows

The Dock icon, from a window shown or hidden to the app's activation policy.

```mermaid
flowchart LR
    window[the window]
    app[the app]
    tray["platform/<br>tray.py"]
    cocoa["platform/<br>tray_cocoa.py"]
    appkit[AppKit]

    window -- "reports each change of what is visible" --> app
    app -- "the count of visible windows" --> tray
    tray -- "reads the count of visible windows at install" --> app
    tray -- "shows or drops the Dock icon" --> cocoa
    cocoa -- "switches the activation policy" --> appkit

    classDef endpoint fill:none
    class window,app,tray,appkit endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `platform/tray_cocoa.py` | `TrayCocoaBridge`: an `NSStatusItem` with the tray's menu, and the switch between the regular and the accessory activation policy |
| `platform/tray.py` | `TrayIcon` (Overview) |
| `menus/nsmenu.py` | `NSMenuBuilder`, which builds the tray's menu from the entries and follows their `State`s ([MENU_BAR.md](MENU_BAR.md)) |
| the clock | the installed clock, which runs a callback on the next tick on the UI thread: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the window | a window shown or hidden (Overview) |
| the app | the application, which counts its visible windows (Overview) |
| AppKit | the status bar, its status items, the application's activation policy and the OS windows, reached through pyglet's cocoapy |

### Sequence

A window that becomes visible, from its report to its OS window on screen.

```mermaid
sequenceDiagram
    participant W as the window
    participant A as the app
    participant T as platform/<br>tray.py
    participant C as platform/<br>tray_cocoa.py
    participant K as AppKit

    W->>A: reports that it is visible
    A->>T: the count of visible windows
    T->>C: shows the Dock icon, under the "auto" policy
    C->>K: switches to the regular activation policy
    W->>K: shows its OS window
```

### Rules

- A window reports that it is visible before its OS window appears.
- `tray_cocoa.py` calls AppKit on the UI thread only.
- `TrayCocoaBridge` holds the status item, its image and the button's target
  until `uninstall()`.
- The Python class behind the status button's target stays referenced for
  the life of the process.
