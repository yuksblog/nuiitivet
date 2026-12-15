# Public Root

## Overview

An app imports one root, its design system's, and reaches every public
symbol from there.

### Structure

#### An app reaches a public symbol

A public symbol, from the app's import to the module that defines it.

```mermaid
flowchart LR
    code[the app's code]
    ds[the design system]
    core["nuiitivet/<br>__init__.py"]
    services[the OS services]
    modules[the core modules]

    code -- "reads every public symbol from its root" --> ds
    ds -- "re-exports every core symbol it does not bind itself" --> core
    core -- "binds each public core symbol" --> services & modules

    classDef endpoint fill:none
    class code,ds,modules endpoint
```

#### The public surface is checked

A check of the public surface, from the test to the core root, the design
system and the samples.

```mermaid
flowchart LR
    test["tests/<br>test_public_imports.py"]
    core["nuiitivet/<br>__init__.py"]
    ds[the design system]
    samples[the samples]

    test -- "checks the symbols it lists" --> core & ds
    test -- "checks that it holds every symbol an app needs" --> ds
    test -- "checks their imports" --> samples

    classDef endpoint fill:none
    class ds,samples endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `nuiitivet/__init__.py` | the core root: every public core symbol, bound at import and listed in `__all__` |
| the OS services | the namespaces that call the operating system, and the modules behind them, such as `platform/desktop.py` and `platform/file_dialog.py` (The OS Services) |
| `tests/test_public_imports.py` | the checks of the public surface: the roots' symbols and the samples' imports |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the design system | the design system an app imports, whose root holds the core symbols beside its own: [MATERIAL.md](MATERIAL.md) |
| the core modules | the other modules that define a public core symbol, such as `layout/column.py`, `modifiers/background.py` and `rendering/fonts.py` ([LAYOUT.md](LAYOUT.md), [MODIFIER.md](MODIFIER.md), [TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the samples | the sample apps: `samples/` |

### Rules

- A sample imports its design system's root and no other module of
  `nuiitivet`.
- A test imports a symbol from the module that defines it. It imports a root
  only where the public surface is what it asserts.
- `nuiitivet/__init__.py` lists every public core symbol in its `__all__`.
- A design system's root holds every symbol of that `__all__`.
- Where a design system's root binds a symbol that the core root lists, an
  app reads the design system's binding.
- A design system's root rebinds no core modifier.
- Each class that a public class's `__init__` or a public function takes is
  public, or a subclass of it is. A Protocol is exempt.
- Importing `nuiitivet/__init__.py` imports no design system's package.
- A function on a root is vocabulary an app writes in its widgets and
  handlers. A call that sets process-wide configuration, such as the fonts
  or the clock, or asks the OS for a service is a static method of a
  namespace class, such as `Fonts` and `Desktop`.
- A namespace class holds static methods alone. Each method hands its call
  to its subsystem.
- A namespace class is named for its subsystem in the plural, such as
  `Fonts`, or for the service it wraps, such as `FileDialog`. A method drops
  the words the class name carries.

## The OS Services

The OS services hand an app's call to the operating system.

### Structure

#### A notification is raised

A notification, from the app's call to the backend or the helper that posts
it.

```mermaid
flowchart LR
    code[the app's code]
    desktop["platform/<br>desktop.py"]
    notification["platform/<br>notification.py"]
    backends[the notification backends]
    os[the operating system]

    code -- "raises a notification" --> desktop
    desktop -- "hands the notification on" --> notification
    notification -- "posts it in the app's process" --> backends
    notification -- "runs the OS's helper" --> os

    classDef endpoint fill:none
    class code,backends,os endpoint
```

#### A path is opened

A path, from the app's call to the OS's launcher that opens it.

```mermaid
flowchart LR
    code[the app's code]
    desktop["platform/<br>desktop.py"]
    shellopen["platform/<br>shell_open.py"]
    os[the operating system]

    code -- "opens a path" --> desktop
    desktop -- "hands the path on" --> shellopen
    shellopen -- "runs the OS's launcher" --> os

    classDef endpoint fill:none
    class code,os endpoint
```

#### A file dialog is shown

A file dialog, from the app's call to the backend or the helper that shows
it.

```mermaid
flowchart LR
    code[the app's code]
    dialog["platform/<br>file_dialog.py"]
    backends[the dialog backends]
    os[the operating system]

    code -- "awaits a dialog" --> dialog
    dialog -- "shows it in the app's process" --> backends
    dialog -- "runs the OS's helper" --> os

    classDef endpoint fill:none
    class code,backends,os endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `platform/desktop.py` | `Desktop`, the namespace of the OS desktop shell |
| `platform/notification.py` | `notify`, which raises a notification through the platform's backend, an in-process one where it starts, else the OS's helper |
| `platform/shell_open.py` | `open_path`, which opens a path with the OS's launcher without waiting for it |
| `platform/file_dialog.py` | `FileDialog`, the namespace of the OS file dialogs, shown through the platform's backend, an in-process one where it starts, else the OS's helper |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the notification backends | the backends that post a notification inside the app's process: `platform/notification_cocoa.py` on macOS and `platform/notification_win32.py` on Windows ([TRAY_ICON.md](TRAY_ICON.md)) |
| the dialog backends | the backends that show a dialog inside the app's process: `platform/file_dialog_cocoa.py` on macOS, `platform/file_dialog_win32.py` on Windows and `platform/file_dialog_browser.py` in the browser ([WEB_TARGET.md](WEB_TARGET.md)) |
| the operating system | the helpers and the launchers on the system, such as `osascript`, `notify-send` and `xdg-open` |

### Rules

- Only `_run_backend` calls a file dialog backend.
- Only `notify` in `platform/notification.py` calls a notification
  backend.
