# Tray Icon

## Tray Icon

The tray icon shows an app's icon and its menu in the system tray while the
app runs. On Windows, a notification shows as a balloon in the system tray.

### Structure

The roles of the tray icon, and who reaches whom.

```mermaid
flowchart LR
    code[the app's code]
    app[the app]
    notifications[the notifications]
    menus[the menu model]
    rest[the rest of the framework]
    os[the platform]
    subgraph T[the tray icon]
        tray["platform/<br>tray.py"]
        bridges[the bridges]
        notify["platform/<br>notification_win32.py"]
    end

    tray <--> bridges
    notify --> bridges

    code & notifications --> T
    app <--> T
    T --> menus & rest & os

    classDef endpoint fill:none
    class code,app,notifications,menus,rest,os endpoint
```

| Box | Role |
| --- | --- |
| `platform/tray.py` | `TrayIcon`, the tray an app declares: what the icon shows, and the one path an activation of an entry or of the icon runs through |
| the bridges | the icon and its menu in the system tray, one implementation per platform: `platform/tray_win32.py`, `platform/tray_win32_plan.py`, `platform/tray_sni.py`, `platform/tray_sni_plan.py` and `platform/tray_cocoa.py` |
| `platform/notification_win32.py` | `Win32NotificationBackend`, which shows a notification as a balloon in the system tray, on the tray's icon while a tray is installed |
| the app's code | the app's own code: the tray it declares, the handlers an activation runs, and the code that follows whether the icon shows |
| the app | the app, its windows and the loop that runs them, which install the tray, quit for a quit entry and count the visible windows: `runtime/app.py`, `runtime/window.py` and `backends/pyglet/runner.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the notifications | the dispatch behind `Desktop.notify`, which picks a backend per platform: `platform/notification.py` ([PUBLIC_ROOT.md](PUBLIC_ROOT.md)) |
| the menu model | the menu as plain data, whose entries the tray's menu is made of: `menus/model.py` ([MENU_BAR.md](MENU_BAR.md)) |
| the rest of the framework | the framework's other code that the tray calls, such as `observable/runtime.py`, `widgeting/callbacks.py` and `menus/nsmenu.py` ([OBSERVABLE.md](OBSERVABLE.md), [ERROR_HANDLING.md](ERROR_HANDLING.md), [MENU_BAR.md](MENU_BAR.md)) |
| the platform | the system tray and what the tray icon reaches it through: Win32 through ctypes with the declarations in `platform/notify_icon_win32.py`, the desktop's `StatusNotifierWatcher` over the session bus through jeepney, and AppKit through pyglet's `cocoapy` |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| the bridges | `platform/tray_win32.py` and `platform/tray_win32_plan.py` | `platform/tray_sni.py` and `platform/tray_sni_plan.py` | `platform/tray_cocoa.py` | none: no backend installs a tray |

### Rules

- A desktop backend has the app install the tray as its loop starts. It has
  the app remove the tray once the loop ends.
- `TrayIcon` holds the app by a weak reference.
- `platform/tray.py` imports `runtime/app.py` for type checking only.
- `platform/tray_win32.py`, `platform/tray_sni.py`, `platform/tray_cocoa.py`
  and `platform/notification_win32.py` are imported only on their own
  platform.
- `platform/tray_win32_plan.py` and `platform/tray_sni_plan.py` import no
  module that loads on one platform only.
- Every bridge hands an entry or the icon the user activates to `TrayIcon`.
- A bridge's `uninstall()` removes the icon and ends any thread of its own,
  also after its `install()` raised.
- A bridge's `uninstall()` disposes every subscription the bridge made to a
  `State`.
- A bridge whose host can drop its icon reports to `TrayIcon` each time the
  host drops the icon or shows it again.
- Neither `TrayIcon` nor a bridge stores anything on a `MenuEntry`.
- Only the thread that owns a hidden window of `platform/tray_win32.py` or
  `platform/notification_win32.py` calls Win32 on that window or its icon.
  Another thread posts the window a message.
- `TraySniBridge` sends every message under its send lock.
- `platform/tray_cocoa.py` calls AppKit on the UI thread only.
