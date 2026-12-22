# Layout, sizing & spacing

## The parameter principle

Size, alignment, and spacing are **parameters** of a widget, not separate wrapper
widgets. This is the deliberate difference from Flutter and the antidote to
nesting hell.

```python
# Correct
nv.Text("Hello", padding=12, width=200, alignment="center")

# Wrong (Flutter reflex): Padding(EdgeInsets.all(12), SizedBox(200, Text(...)))
```

Common parameters seen across widgets: `padding`, `width`, `height`, `gap`
(spacing between children of Row/Column), `alignment`, `cross_alignment`.

```python
nv.Column([a, b, c], gap=20, padding=20, cross_alignment="center")
nv.Row([x, y], gap=8, cross_alignment="center")
```

### padding tuple order — horizontal first, like every pair

`padding` takes three forms:

- `int` → all four sides
- `(h, v)` → **horizontal** (left/right), then **vertical** (top/bottom)
- `(l, t, r, b)` → left, top, right, bottom

Every pair is **horizontal first, then vertical** — `padding`, `alignment`,
`translate`. `padding=(16, 8)` = 16px left/right, 8px top/bottom. CSS writes
`padding: <vertical> <horizontal>`; do not carry that order over. `None` means
no padding.

## Alignment is positioning only — never sizing

Alignment answers *where to place* content in the remaining space. It does **not**
stretch or size anything — that is `width`/`height`/`Sizing`'s job. Do not bring
CSS flexbox habits here: there is no `stretch`, `fill`, `flex-start`, `flex-end`,
or `baseline`.

| Parameter | Valid values |
| --- | --- |
| `alignment` (single child) | `top-left`, `top-center`, `top-right`, `center-left`, `center`, `center-right`, `bottom-left`, `bottom-center`, `bottom-right` (and `start`/`center`/`end` on widgets like `Card`) |
| `main_alignment` (Row) | `start`, `center`, `end`, `space-between`, `space-around`, `space-evenly` |
| `main_alignment` (Column) | `start`, `center`, `end`, `space-between` |
| `cross_alignment` (Row/Column) | `start`, `center`, `end` |
| `origin` (`rotate`/`scale`) | same nine-point tokens (e.g. `top-left`, `bottom-center`), or an `(x, y)` tuple in local coords |

Write the **hyphen form** (`top-left`, `bottom-center`, ...), not `top_left`.
An unrecognized token emits a warning and falls back rather than silently
centering.

```python
# Wrong (CSS reflex): the alignment can't stretch the child to fill the cross axis
nv.Column([a, b], cross_alignment="stretch")

# Right: to fill, size the child; alignment only positions
nv.Column([a, b], cross_alignment="start")
a = nv.Text("x", width="wt")        # size the child, not the alignment
```

Use `nv.CrossAligned(child, "center")` to override cross-axis position for one
child; its values are also `start`/`center`/`end` only.

To put one Stack child at a point, or at a position a `State` holds, wrap it in
`nv.StackItem(child, offset=obs)`. Not `translate`: it moves only the paint, and
the child keeps taking clicks at its old place.

## Sizing

A size is one of three things, and the string form is the idiom:

| Intent | Write | Not |
| :--- | :--- | :--- |
| Fixed pixels | `width=200` | `nv.Sizing.fixed(200)` |
| Hug the content | `width="auto"` | `nv.Sizing.auto()` |
| Fill / take a share | `width="wt"`, `width="wt2"` | `nv.Sizing.weight(2)` |

Write the number or the string in app code; `nv.Sizing.*` is for code that
builds a size programmatically. Annotate a helper that forwards a size with
`nv.SizingLike` — that is the type `width` / `height` accept.

A weight claims a share of the space **left over** after the `fixed` and `auto`
siblings — it is never a fraction of the parent, and there is no percentage
spelling. `"50%"` raises `ValueError`; a lone `"wt"` child fills its axis.

A `ComposableWidget` is transparent to sizing: a wrapper that declares no
`width` / `height` reports the sizing of what its `build()` returns, so a
`"wt"` inside keeps filling through the wrapper. A size passed to
`super().__init__()` wins, and an explicit `"auto"` is a declaration — it pins
the intrinsic size. Alignment hints (`CrossAligned`, `layout_align`) pass
through the same way.

## Adaptive layout with `on_size_changed`

To reflow on how much space a widget actually has, attach
`nv.on_size_changed(cb)` — it reports that widget's own measured `nv.Size`
(`.width` / `.height`) after every layout that changed it. There **is** a size
API; do not override `set_layout_rect` or any other layout hook to bridge size
into a `State`.

```python
class Panel(nv.ComposableWidget):
    def __init__(self) -> None:
        # Filling sizing: measure the space offered, not the content's size.
        super().__init__(width="wt", height="wt")
        self._index = nv.State(0)                          # plain __init__

    def _on_size(self, size: nv.Size) -> None:
        self._index.value = 1 if size.width >= size.height else 0

    def build(self) -> nv.Widget:
        return nv.Deck(
            children=[portrait, landscape], index=self._index
        ).modifier(nv.on_size_changed(self._on_size))
```

- **No lifecycle override, no `Geometry`, no subscription.** The callback is
  attached to the widget itself (like `on_mount`, it adds no node to the tree),
  so the `State`s it drives are created in a plain `__init__`.
- **It fires once with the first measurement**, so the callback alone seeds the
  state it drives. After that it fires only on an actual size change; a widget
  that merely moves is silent.
- **Give the `State` the value the initial size implies.** The first report
  arrives one frame after the first paint, so a mismatched seed shows one frame
  of the other layout (and animates); a matching seed de-dupes and is silent.
- **Measure something the parent sizes** (a weight — `"wt"`), otherwise the
  widget measures its own content.
- **Don't resize the measured widget from its own callback** — that can
  oscillate. Change what is *inside* the measured box.
- This is also how to feed a **two-way** input such as
  `NavigationRail.expanded`, which its own menu button writes and so needs a
  plain mutable `State`.

The callback is dispatched between frames, never inside layout, so it may safely
mutate the tree; the effect lands on the next frame.

### When to use `Geometry` instead

`on_size_changed` tells a widget about its *own* size. Use `nv.Geometry` when the
widget that needs the size is a different one: **something nested at arbitrary
depth reacting to an ancestor's box**, without the widgets in between passing it
through.

```python
class Badge(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        size = nv.Geometry.proxy(self).size                     # State[Size]
        self._label = size.map(lambda s: f"{s.width}px")

nv.Geometry(Pane(), width="wt", height="wt")   # filling: defines the scope
```

- **`Geometry.proxy(self)` in `__init__`, never `Geometry.of(self)`.** `of`
  walks the ancestor chain, which does not exist yet in `__init__`, and raises.
  No `on_mount` override for the lookup.
- **Bind it; don't read `.value` in `build()`.** A `.value` read at build time is
  a one-time snapshot that never updates.
- **Nearest provider wins.** The app installs a root `Geometry` at the window, so
  a top-level read tracks the window.
- **The size starts as `Size(0, 0)`.** The measured size arrives a frame or two
  after the window opens, then one frame after each layout. The `map` function
  must accept `Size(0, 0)`.

## Dynamic lists

| Situation | Approach |
| --- | --- |
| Collection fixed at build time | plain list comprehension in `children=[...]` |
| Collection changes at runtime | `builder()` |
| One child for a value, or none (the panel of the selected item) | `nv.Slot(obs, lambda v: Panel(v) if v is not None else None)` |
| A grid | `nv.UniformFlow.builder(items, fn, columns=3, main_gap=8, cross_gap=8)` |

`Row`, `Column`, `Stack`, `Flow`, and `UniformFlow` expose a `builder()` class
method. Pass a **`State`** as the source to get automatic, region-scoped
regeneration:

```python
nv.Column.builder(
    self.items,                                   # a list, or a State for reactivity
    lambda item, index: nv.Text(item),            # (item, index) -> Widget
    gap=8,
    cross_alignment="center",
)
```
