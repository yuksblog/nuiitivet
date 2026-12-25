# Public Root

## Public Root

The public root binds every public core symbol in one module, which a
design system's root takes whole. The OS services it binds hand an app's
call for a notification, an opened path or a file dialog to the operating
system.

### Structure

The roles of the public root, and who reaches whom.

```mermaid
flowchart LR
    apps[the apps]
    modules[the core modules]
    platform[the platform]
    subgraph R[the public root]
        core["nuiitivet/<br>__init__.py"]
        services[the OS services]
        dsroot["nuiitivet/material/<br>__init__.py"]
    end

    core --> services

    apps --> R
    R --> modules & platform

    classDef endpoint fill:none
    class apps,modules,platform endpoint
```

| Box | Role |
| --- | --- |
| `nuiitivet/__init__.py` | the core root, which binds every public core symbol |
| `nuiitivet/material/__init__.py` | the Material root, the one module a Material app imports, which binds the core root's names beside Material's own |
| the OS services | the calls an app asks the operating system through for a notification, an opened path or a file dialog: `platform/desktop.py`, `platform/notification.py`, `platform/shell_open.py` and `platform/file_dialog.py` |
| the apps | the app's own code, and the sample apps in `samples/` |
| the core modules | the other modules that define a public core symbol, such as `layout/column.py`, `modifiers/background.py` and `rendering/fonts.py` ([LAYOUT.md](LAYOUT.md), [MODIFIER.md](MODIFIER.md), [TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the platform | what posts a notification, opens a path or shows a dialog for the OS services: the in-process backends `platform/notification_cocoa.py`, `platform/notification_win32.py`, `platform/file_dialog_cocoa.py`, `platform/file_dialog_win32.py` and `platform/file_dialog_browser.py`, and the OS's helpers and launchers, such as `osascript`, `xdg-open` and `zenity` ([TRAY_ICON.md](TRAY_ICON.md), [WEB_TARGET.md](WEB_TARGET.md)) |

### Rules

- A sample imports its design system's root and no other module of
  `nuiitivet`.
- `nuiitivet/__init__.py` lists in its `__all__` every name it imports from
  a core module, the keys of its `_LAZY_EXPORTS` included.
- A design system's root binds every name of the core root's `__all__` but
  the keys of `_LAZY_EXPORTS`: to the core root's object, or to its own
  under that name.
- A design system's root binds a key of `_LAZY_EXPORTS` to the core root's
  object, read when the key is accessed.
- The core root and a design system's root name each name of their
  `__all__` in an import, at the top level or under `if TYPE_CHECKING:`.
- The core root and a design system's root define `__getattr__` only when
  `TYPE_CHECKING` is false.
- A design system's root binds no core modifier's name to its own object.
- Importing `nuiitivet/__init__.py` imports no module of a design system's
  package.
- Importing `nuiitivet/__init__.py` or a design system's root imports no
  matplotlib.
- Each class that a public class's `__init__` or a public function takes is
  public, or a subclass of it is. A Protocol is exempt.
- A call that sets process-wide configuration, such as the fonts or the
  clock, is a static method of a namespace class, such as `Fonts`. It is
  never a function on a root.
- A call that asks the OS for a service and returns no object the app keeps
  is a static method of a namespace class, such as `Desktop`. It is never a
  function on a root.
- A namespace class holds static methods alone.
- A namespace class keeps no state.
- A namespace class is named in the plural for what it sets, such as
  `Fonts`, or for the service it wraps, such as `FileDialog`.
- A method of a namespace class does not repeat its class's name:
  `Fonts.register`, never `register_font`.
- `platform/file_dialog.py` and `platform/notification.py` import an
  in-process backend only on that backend's platform.
