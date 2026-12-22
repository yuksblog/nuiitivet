# Desktop integration

What the app shows outside its widget tree: more windows, the application menu
bar, the system tray, native file dialogs, file drops, OS notifications,
opening a path with the OS, fonts.

## Windows

```python
nv.Window(content=lambda: Palette(state), title="Palette").open()
```

- A `Window` is a model until `open()`. `close()` destroys it: construct a new
  one to reopen, and keep state that must survive in app-layer `State`s.
- Hiding is different: `window.hide()` parks an open window — tree, state and
  geometry survive, no frames are drawn, and it still counts for the exit
  policy — and `window.show()` summons it back focused. `window.is_visible` is
  the matching `State`.
- Modal child: `nv.Window(content=..., parent=nv.Window.of(self), modal=True).open()`.
  Content closes its own window via `nv.Window.of(self).close()`.
- The first click into an inactive window acts, on every platform.
  `accepts_first_mouse=False` makes that click activate-only (a macOS-only
  effect).
- Exit timing: `nv.App(win, exit_policy=nv.ExitPolicy...)`. Cleanup at exit:
  `nv.App(win, on_exit=release)`, never code after `run()`.

## Application menu bar

```python
nv.Window(
    content=build_root,
    menu=nv.MenuBar([
        nv.MenuEntry("File", submenu=[
            nv.MenuEntry("Open", shortcut="Accel+O", on_select=open_file),
            nv.MenuEntry.separator(),
            nv.MenuEntry.quit(),
        ]),
    ]),
)
```

A window-level model, never built in `build()`. An entry that acts on what the
open screen holds names an intent, and the screen handles it. `window.menu` is
read-only: to add or remove entries, give `submenu` a `State` of entries
(below); to reach a screen's method, write:

```python
@dataclass(frozen=True)
class Save: pass

nv.MenuEntry("Save", intent=Save(), shortcut="Accel+S")        # in the menu

editor.modifier(nv.on_intent(Save, self._save, enabled=self.vm.can_save))  # in the screen's build()
```

`_save(self, intent)` receives the instance. The entry is disabled while no
widget on screen handles its class. Several panes that handle one intent each
pass `scope=nv.ShortcutScope.FOCUS`; never keep an "active pane" `State` for it.

`label` / `enabled` / `checked`
take `State`s. One choice out of several is a radio group,
`nv.MenuEntry("Small", group=size, option="small")` per option, never one
`checked` State per entry rewritten in `on_select`. `shortcut` also fires
window-wide, so never duplicate it with `key_shortcut`. `nv.MenuBarArea()`
relocates the bar.

Entries that come and go are a `State` of entries, mapped from the app's own
list. `submenu`, `nv.MenuBar` and `nv.TrayIcon(menu=...)` take one:

```python
nv.MenuEntry("Open Recent", submenu=state.recent.map(
    lambda paths: [nv.MenuEntry(p, on_select=lambda p=p: state.open(p)) for p in paths]
))
```

## App icon

```python
nv.App(win, icon="assets/app.png")
```

- One image for every window the app opens: the Dock tile, the Windows title
  bar and taskbar button, the X11 window icon, the favicon.
- A file that cannot be read is logged once; the app keeps the default icon.
- Not the tray icon: `TrayIcon(icon=...)` is a separate image in the tray.

## System tray

```python
tray = nv.TrayIcon(icon="tray.png", tooltip="Sync", menu=[
    nv.MenuEntry("Open", on_select=lambda: win.show()),
    nv.MenuEntry.separator(),
    nv.MenuEntry.quit(),
])
nv.App(win, tray=tray)
```

- App-owned: it lives exactly as long as the app runs.
- The menu reuses `MenuEntry`: `State` `label` / `enabled` / `checked` update
  live, and window-scoped roles are ignored. **Always include `quit()`.**
- `tray.installed` (`State[bool]`) says whether the icon actually shows —
  install can fail on a Linux desktop without raising.
- Resident (close-to-tray) app, three independent parts:
  `exit_policy=nv.ExitPolicy.EXPLICIT`, plus
  `nv.Window(..., close_action=tray.installed.map(lambda ok: "hide" if ok else "close"))`,
  plus the tray. `win.hide()` before `run()` starts the app in the tray.
- macOS Dock: `nv.TrayIcon(..., dock_visibility="always" | "auto" | "never")`
  (ignored elsewhere).

## File dialogs

```python
path = await nv.FileDialog.open_file(file_types=["txt", "md"])
```

Every method is a coroutine: call it from an `async` handler. Also
`open_files(...)`, `save_file(default_name=...)`, `open_directory()`. Extensions
are written without the dot. Cancel returns `None` (`open_files` returns `[]`)
and never raises. Calls are serialized, one dialog at a time.
`nv.FileDialogError` is raised when the dialog cannot be shown (Linux without
`zenity` / `kdialog`).

## File drops

```python
panel.modifier(nv.drop_target(self._on_drop))      # on_drop(e: nv.FileDropEvent)
```

`e.paths` is a `tuple[Path, ...]`, delivered to the innermost accepting widget
under the drop point.

## Desktop notifications

```python
nv.Desktop.notify("Import done", "1,000 rows written")
```

For a job that finished while the user is in another window. Fire-and-forget:
it never blocks, never raises, and is safe from any thread — the natural last
line of a worker job. Delivery is best-effort (the OS may suppress it), so keep
the result visible in the app too; in-app feedback is a snackbar, not this.

## Opening a file or a folder with the OS

```python
try:
    nv.Desktop.open(export_dir)        # file: its default app; folder: the file manager
except FileNotFoundError:
    nv.Overlay.of(self).snackbar("Nothing exported yet")
```

Never hand-roll `os.startfile` / `open` / `xdg-open`, nor
`webbrowser.open(path.as_uri())`, which may open a browser: `nv.Desktop.open`
dispatches per OS.

## Fonts

```python
nv.Fonts.register("assets/fonts/NotoSansJP.ttf", family_name="NotoSansJP")
```

Once at startup, before any widget renders; then `font_family="NotoSansJP"`
wherever a `font_family` is accepted (`nv.TextStyle`; icon fonts via
`nv.IconStyle(custom_font_family=...)`). The app-wide default family is
`nv.Fonts.set_default_family("Hiragino Sans")`; `None` restores locale-based
detection.

## In a browser

Of what this file covers, the menu bar (drawn in the page) and the app's own
font files carry over as they are. The rest:

| On the desktop | In a browser |
| --- | --- |
| `nv.Window(width=..., height=...)` | Ignored: the main window fills the canvas |
| `nv.Window(title=...)` | The tab title |
| `nv.App(..., icon=...)` | The tab's favicon |
| A second `nv.Window(...).open()` | Not shown |
| `nv.Desktop.notify(...)` | Nothing |
| `nv.Desktop.open(...)` | Nothing, not even `FileNotFoundError` |
| A system font name | The shipped text font |
| `threading.Thread`, `asyncio.to_thread` | `RuntimeError: can't start new thread`; see `@nv.worker` and `@nv.server` in references/state.md |
| `nv.FileDialog.open_file()` / `open_files()` / `open_directory()` | The browser's picker, from a click or key handler only; `nv.FileDialogError` elsewhere, e.g. a timer. `title` and `initial_dir` are ignored. The returned path is a copy in the page's memory, read as on the desktop |
| `nv.FileDialog.save_file()` | Never `None`: a path at once, and the file written there is downloaded under `default_name` when the handler returns. A later write to that path downloads nothing |
