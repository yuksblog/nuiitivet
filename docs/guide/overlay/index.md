# Overlay

`Overlay` is the framework's system for displaying content above the main widget tree. It acts as a transparent full-screen layer that sits on top of all other widgets, allowing you to show dialogs, toasts, menus, and other transient UI elements without disturbing the underlying layout.

![Overlay System](../../assets/overlay.png)

## Role in the Widget Tree

Each window puts an `Overlay` beside the navigator that holds your screens. Content pushed into the overlay is rendered above all other widgets, regardless of their position in the tree.

```text
Window
└── Stack
    ├── Navigator            ← your screens
    └── Overlay              ← always on top
        └── (overlay entries) ← managed by Overlay.show()
```

## Accessing Overlay

Use `Overlay.of(self)` from any mounted widget.

```python
import nuiitivet.material as nv

overlay = nv.Overlay.of(self)
```

It returns the nearest ancestor `Overlay`, and falls back to the one your
window owns when there is no nested `Overlay` above you — which is the usual
case, since the window composes its overlay as a sibling layer of the
`Navigator` rather than as a wrapper around your screens. So a screen gets its
window's overlay, and a widget inside an intentionally nested `Overlay` gets
that inner one.

To reach the window's overlay from inside a nested one — to show something
above everything in that window — pass `root=True`:

```python
overlay = nv.Overlay.of(self, root=True)
```

Because the lookup walks the tree from `self`, it resolves against *your* App.
Two `App` instances in one process each get their own.

> [!NOTE]
> `Overlay.of(self)` cannot be called from a widget's `__init__` — a widget has
> no ancestors until it is mounted. `Overlay.proxy(self)` can be made there, to
> hand to a ViewModel, as in
> [Architecting Dialogs in MVVM](dialogs.md#architecting-dialogs-in-mvvm).

## The primitive

`Overlay` exposes one primitive, `show()`, parameterised by independent flags:

| Flag | Concern | Effect |
| ---- | ------- | ------ |
| `passthrough` | Input | Whether the app behind the overlay stays usable |
| `dismiss_on_outside_tap` | Input | Whether a tap outside the content closes the overlay |
| `dismiss_on_back` | Input | Whether Esc closes the overlay |
| `passthrough_rect` | Input | A rect the blocking layer leaves alone — a tap there reaches the app and never dismisses (how `popup(anchor_passthrough=True)` exempts its anchor) |
| `backdrop` | Appearance | Whether a backdrop is painted behind the content |

Common shapes fall out of the combinations:

| Shape | Call |
| ----- | ---- |
| Dialog | `show(x, backdrop=True, dismiss_on_outside_tap=True)` |
| Must-choose dialog | `show(x, backdrop=True, dismiss_on_back=False)` |
| Toast | `show(x, passthrough=True, dismiss_on_back=False, timeout=3.0)` |
| Menu | `show(x, dismiss_on_outside_tap=True)` |

See [Primitives](primitives.md) for full documentation and usage examples.

## Material Design

`MaterialOverlay` is a subclass that adds Material Design 3-specific show methods — `dialog()`, `snackbar()`, `bottom_sheet()`, `side_sheet()`, `loading()`, and `while_loading()`. For Material Design-specific usage, see [Material Overlay](../design-system/material_overlay.md).
