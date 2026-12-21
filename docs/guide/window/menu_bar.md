# Menu Bar

`nv.Window(menu=...)` gives a window a menu bar. The menu is a **declarative
model** registered on the window — not widgets in the tree — and renders as a
bar at the top of the content area, below the window chrome:

```python
import nuiitivet.material as nv


class EditorState:
    """The menu binds to this, so it lives outside the widget tree."""

    def __init__(self) -> None:
        self.can_save = nv.State(False)
        self.word_wrap = nv.State(False)

    ...


class Editor(nv.ComposableWidget):
    def __init__(self, state: EditorState) -> None:
        super().__init__()
        self.state = state

    ...


state = EditorState()
app = nv.App(
    nv.Window(
        content=lambda: Editor(state),
        title="Editor",
        menu=nv.MenuBar([
            nv.MenuEntry("File", submenu=[
                nv.MenuEntry("Open...", shortcut="Accel+O", on_select=state.open),
                nv.MenuEntry("Save", shortcut="Accel+S",
                               on_select=state.save, enabled=state.can_save),
                nv.MenuEntry.separator(),
                nv.MenuEntry.quit(),
            ]),
            nv.MenuEntry("View", submenu=[
                nv.MenuEntry("Word Wrap", on_select=state.wrap_changed,
                               checked=state.word_wrap),
            ]),
        ]),
    ),
)
app.run()
```

A runnable demo is at [`samples/window/menu_bar.py`](https://github.com/yuksblog/nuiitivet/blob/main/samples/window/menu_bar.py).

## Items

One type, `nv.MenuEntry`, covers every role:

| Role | Construction |
| --- | --- |
| Action | `nv.MenuEntry("Open...", on_select=..., shortcut="Accel+O")` |
| Action of the open screen | `nv.MenuEntry("Save", intent=Save(), shortcut="Accel+S")` — see [Acting on the screen](#acting-on-the-screen) |
| Submenu | `nv.MenuEntry("File", submenu=[...])` — nesting is unlimited |
| Separator | `nv.MenuEntry.separator()` |
| Standard item | `nv.MenuEntry.quit()` and friends |

An item is exactly one of these; the constructor raises on any other
combination (e.g. `on_select` together with `submenu`). `on_select` is
called with no arguments and may be sync or async.

### Standard items

Standard items are prebuilt commands — no `on_select` needed — whose labels
and accelerators follow platform conventions (`quit()` is "Quit ⌘Q" on macOS
and "Exit" elsewhere):

- `nv.MenuEntry.quit()` — exit the application
- `nv.MenuEntry.close_window()`
- `nv.MenuEntry.minimize()` / `nv.MenuEntry.maximize()`
- `nv.MenuEntry.full_screen()` — enters full screen; pair it with
  `restore()` to offer the way back
- `nv.MenuEntry.restore()` — exit full screen / restore the pre-maximize
  size / bring a minimized window back

`label`, `shortcut` and `enabled` are overridable on each factory.

## Shortcuts

`shortcut` takes the same spec strings as [`key_shortcut()`](../modifiers/interaction.md) — `"Accel+S"`,
`"Ctrl+Shift+Z"` — or a `Shortcut` value. The one declaration does both jobs:

- The accelerator is **displayed** next to the item, in the platform's form
  (`⌘S` on macOS, `Ctrl+S` elsewhere).
- The gesture **fires the item app-wide**, without opening the menu. A
  disabled item does not fire, nor does an item in a disabled menu.

Do not also register the same gesture with `key_shortcut()` — the menu item
*is* the registration.

## Reactive properties

`label` and `enabled` accept a `State` and update the rendered menu
live.

## Adding and removing entries

An Open Recent menu lists the files the user opened last, so its entries
change while the app runs. Give `submenu` a `State` of entries. `map()` makes
the entries from the list your app keeps:

```python
self.recent = nv.State(["report.txt"])  # in EditorState

nv.MenuEntry("Open Recent", submenu=state.recent.map(
    lambda paths: [
        # path=path: each entry opens its own file, not the last one of the list.
        nv.MenuEntry(path, on_select=lambda path=path: state.open_recent(path))
        for path in paths
    ],
))
```

Assign a new list when the user opens a file. The menu shows it at once, and
on macOS a menu that is open shows it the next time it opens:

```python
self.recent.value = ["notes.txt", *self.recent.value]
```

Open Recent is greyed out while the list is empty.

`nv.MenuBar` takes a `State` of entries too, for whole menus that come and
go. On Windows and Linux, the bar takes no space while it has no entries.

## Check marks

An item shows a check mark in one of two forms.

=== "On or off"

    Pass a `State[bool]` as `checked`, as Word Wrap does in the example
    at the top of this page.

=== "One of a group"

    Give every item of the group the same `State` as `group`, and the
    value it stands for as `option`. The item whose `option` the `State`
    holds shows the check. The items need no `on_select`.

    ```python
    self.text_size = nv.State("small")  # in EditorState

    nv.MenuEntry("Text Size", submenu=[
        nv.MenuEntry("Small", group=state.text_size, option="small"),
        nv.MenuEntry("Large", group=state.text_size, option="large"),
    ])
    ```

The check mark also follows the `State` when your code writes it.

## Acting on the screen

`on_select` fits a command whose function exists when you write the menu, such
as one on the `EditorState` above. A method of a screen, or of its ViewModel,
does not exist yet at that point. Write a class that names the command, an
*intent*, and give the entry an instance of it:

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class Save:
    pass


menu = nv.MenuBar([
    nv.MenuEntry("File", submenu=[
        nv.MenuEntry("Save", intent=Save(), shortcut="Accel+S"),
    ]),
])
```

The screen that can save handles `Save` with `nv.on_intent`. Its ViewModel
keeps the method that saves and the `State` that says whether there is
anything to save:

```python
class EditorScreen(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.view_model = EditorViewModel()

    def build(self) -> nv.Widget:
        return nv.TextField(value=self.view_model.text, label="Note").modifier(
            nv.on_intent(Save, self._save, enabled=self.view_model.can_save)
        )

    def _save(self, intent: Save) -> None:
        self.view_model.save()
```

The entry is greyed out, and `Accel+S` does nothing, while `can_save` is
`False`, while the open screen handles no `Save`, or while a dialog covers the
screen.

The method receives the instance the entry holds, so an intent can carry a
value:

```python
@dataclass(frozen=True)
class OpenRecent:
    path: str


nv.MenuEntry("report.txt", intent=OpenRecent("report.txt"))  # in the menu

nv.on_intent(OpenRecent, lambda intent: self.view_model.open(intent.path))  # on the screen
```

The check mark comes from the screen too:
`nv.on_intent(..., checked=self.view_model.word_wrap)`.

### Several panes that handle the same intent

Two panes on one screen that both handle `Save` leave the entry greyed out.
Give each pane's handler `scope=nv.ShortcutScope.FOCUS`, and the focus decides.
A `label` names the pane in the menu:

```python
class Pane(nv.ComposableWidget):
    ...

    def build(self) -> nv.Widget:
        return nv.TextField(value=self.document.text, label=self.document.name).modifier(
            nv.on_intent(
                Save,
                self._save,
                label=f"Save {self.document.name}",  # shown in place of "Save"
                scope=nv.ShortcutScope.FOCUS,
            )
        )
```

Save, from the menu or from `Accel+S`, goes to the pane the user focused last.
Opening the menu does not change which one that is. Once the user focuses
something outside the panes, such as a search field, the entry is greyed out and
reads "Save".

A runnable demo is at [`samples/window/menu_bar_active_pane.py`](https://github.com/yuksblog/nuiitivet/blob/main/samples/window/menu_bar_active_pane.py).

## Placement

By default the bar appears at the top of the content area, under either
`OSChrome` or a `CustomChrome` header. To render it somewhere else — say
inside a custom title bar, VS Code-style — mount `nv.MenuBarArea` there:

```python
chrome = nv.CustomChrome(
    header=nv.Row(children=[
        nv.Text("Editor"),
        nv.MenuBarArea(),
    ]),
)
```

A mounted `MenuBarArea` suppresses the automatic insertion; the model stays
on the window either way, so menus, callbacks and shortcuts are unaffected by
placement. An area with no registered menu renders nothing. With two areas
mounted at once, only the first one renders. A warning is logged.

## Keyboard

With a menu open: `Up`/`Down` rove the items, `Left`/`Right` walk into and
out of a submenu — and, at the top level, switch to the neighboring menu —
`Enter` activates, `Escape` closes. A focused bar title opens its menu with
`Down` or `Enter`.

## Styling

Geometry and per-instance colors live in `nv.MenuBarStyle`, attached to the
model:

```python
nv.MenuBar(items, style=nv.MenuBarStyle(bar_height=40))
```

Colors come from the active theme, so the bar and its popups follow
light/dark switching automatically. To override individual colors for one
menu bar, set the corresponding `MenuBarStyle` fields (`bar_background`,
`popup_background`, ...); a field left `None` follows the theme.

## Platform notes

- **Windows / Linux** — the bar is drawn in-app, below the chrome (or at a
  `MenuBarArea`), as described above.
- **macOS** — the same model goes to the **global menu bar** (`NSMenu`);
  nothing is drawn in the window and a mounted `MenuBarArea` collapses to
  zero size. With several windows the bar follows the **focused** window's
  menu; a window with `menu=None` shows the main window's. An application
  menu is synthesized automatically — a `MenuEntry.quit()` found in one of
  your menus is relocated into it, and one is added if you have none.
  Accelerators become native key equivalents (`⌘S`). A top-level `MenuEntry`
  with `on_select` and no `submenu` becomes a menu holding that one item. A
  disabled top-level menu still opens, with every item in it greyed out. No
  platform branching is needed in app code.
