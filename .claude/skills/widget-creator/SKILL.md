---
name: widget-creator
description: Create or update a widget: base class, location, value surface, MD3 spacing, parameter order, docstrings, the checklist.
---

# Create / Update Widget

Creating a new widget, or updating one, in `src/nuiitivet/`.

## Workflow

### 1. Plan the Widget

- **Purpose**: display data, handle input, or lay out children.
- **Rendering pipeline**: read `docs/design/RENDERING_PIPELINE.md` first.
  `paint()` is a pure consumer: no `layout()` call, no state mutation, no side
  effect. Side effects go in `on_mount`, `on_unmount`, input handlers and
  observable callbacks.
- **Base class**:
  - `Widget`: a fundamental component (`src/nuiitivet/widgeting/widget.py`)
  - `ComposableWidget`: built from other widgets in `build()` (`src/nuiitivet/widgeting/widget.py`)
  - `Box`: a container with padding, background, border (`src/nuiitivet/widgets/box.py`)
  - `InteractiveWidget`: every interactive MD3 component (`src/nuiitivet/material/interactive_widget.py`)
  - `Clickable`: an interactive box outside Material (`src/nuiitivet/widgets/clickable.py`)
- **Location**:
  - controls and base: `src/nuiitivet/widgets/<name>.py`
  - layouts: `src/nuiitivet/layout/<name>.py`
  - Material: `src/nuiitivet/material/<name>.py`
- **Material**: a control keeps the `InteractiveWidget` lines under
  Implementation; the design is `docs/design/MATERIAL.md`.
- **Value surface**, when the widget holds something the user sets: a public
  `value`, typed as the widget's primary input, never its whole state; the
  dev tools read that name, and `describe_state` is no substitute; a value of
  several parts takes the shape the widget already declares, such as its
  `on_change` signature, and its setter orders the parts
- **API review**: present the class name, the base class, the `__init__`
  parameters and the `value` shape to the user, and wait for approval.

### 2. Implementation

- The file in its directory, the chosen base class
- `__init__` takes content and config, calls `super().__init__()`
- An `on_mount` or `on_unmount` override calls `super()`: the chain builds
  a `ComposableWidget`'s subtree and disposes the bindings
- A child joins through `add_child` or `build()`, never by setting `_parent`
- A `ComposableWidget`'s subtree is read as `built_child`, never `_built`
- A `width` or `height` a `ComposableWidget` is given goes to
  `super().__init__()`, never to a widget in `build()`: it is the outer size,
  the `padding` included
- Rects and the layout flag change through `set_layout_rect`,
  `set_last_rect`, `clear_last_rect`, `mark_needs_layout` and
  `clear_needs_layout`, never by assignment
- A widget whose `layout()` sizes its own pixels by `Window.pixel_ratio`
  calls `window.relayout_on_scale_change(self)` from `on_mount`, as
  `RasterSurface` does
- A part or a callback handed to an object the widget holds links back
  weakly: `back_reference(self)`, `weak_method_call(self._x)`
  (`common/back_reference.py`)
- An overlay entry the widget shows is closed through its handle in
  `on_unmount`
- A widget shown on the overlay closes its own entry through
  `overlay_handle` (`OverlayAware`) or `close(target=self)`, never a bare
  `close()`
- An `OverlayAware` widget keeps its handle only in `_overlay_handle`
- A widget MD3 keeps a snackbar above, as a FAB or a bottom bar, marks
  itself in `__init__` with `set_overlay_obstacle(self, True)`
  (`overlay/obstacles.py`), so an `overlay_obstacle()` applied after wins;
  `inside_padding=True` where its padding is an empty margin; an obstacle it
  holds inside is cleared with `set_overlay_obstacle(inner, False)`
- `paint(self, canvas, x, y, width, height)` when needed, side-effect free
  - Painted only with `skia` names `backends/web/skia.py` has
  - What it draws beyond its rect is reported by `paint_outsets()`
  - `paint_outsets()` changed without a layout: `self._paint_outsets_changed()`
  - What it draws beyond its rect by an amount known only once painted,
    such as glyph ink: each paint keeps it in a `DrawnReach`, and
    `_drawn_outsets()` answers through `drawn_outsets`
  - A widget painted past the rect that is not among its children, as a
    rail item paints its badge: `_drawn_outsets()` takes in its
    `subtree_paint_bounds`
  - While it paints itself or a child away from the layout rect, unclipped:
    `_drawn_outsets()` answers `None`
  - A subtree faded on a layer: the layer is cut to `subtree_paint_bounds`
    of that subtree
  - Children painted displaced from their layout rects that take input
    where they are painted: the widget answers `visual_offset()`
  - Children clipped: the widget answers `visual_clip_rect()`, and its
    `hit_test` drops a point outside the clip
  - Mounted at full size while it draws nothing, as an idle overlay is:
    `is_visually_empty()` answers `True`
  - A region a wheel scrolls: `scroll_metrics()` reports its offset, and
    `scroll_rect_into_view()` scrolls a rect into view
  - New content not ready yet: the last content is painted; a widget that
    never had content paints nothing
  - A child with no `layout_rect` is skipped with
    `warn_child_without_rect(child)`
  - A child painted in place, neither clipped nor moved, gets the paint
    hints: `self._pass_paint_hints(child)`
  - A pending child is painted from its last layout, through
    `paint_children_at_layout_rects`, `paint_laid_out_children` or
    `paint_pending_child`, never by `child.paint`
  - A child larger than its rect is painted unclipped; only a widget that
    shows part of its child, as a scroll viewport does, that rounds its
    corners, or that the app asked to clip, clips
  - Each draw (`paint`, `draw_*`) is declared `@replay_safe` once it keeps
    nothing later code reads; a change to anything it draws calls
    `invalidate()`
  - A child is skipped for lying outside the clip only by
    `paint_laid_out_children` or `paint_children_at_layout_rects`: a
    recording knows only what they left out
- A container of several children takes them as
  `expand_layout_children(self.children_snapshot())`, never
  `self.children`: a provider's children stand in its place
- A container that hides a child and keeps it mounted, as `Deck` and
  `Collapsible` do, answers `_shown_children()` with the children it shows,
  a child still moving in a transition among them. It calls
  `shown_children_changed()` (`widgeting/shown.py`) at each change of the
  answer
- A container that moves a child out in a transition says so as the
  transition starts, for the popup at that child to close: it leaves the
  child out of `focus_traversal_children()` and calls
  `shown_children_changed()`
- A container that swaps one child for another with a
  `TransitionDefinition`, as `Deck` and `Slot` do, keeps each child's
  progress in a `ChildTransitions` and draws a moving child with
  `paint_with_visuals` (`layout/child_transition.py`)
- A container that swaps the child it shows, as `Deck`, `Slot` and
  `Navigator` do: pointer input and Tab reach only the new child from the
  moment of the change
- A child's sizing and alignment overrides are read through `width_sizing`,
  `height_sizing`, `layout_align` and `cross_align`, never their private
  fields
- A widget that scrolls its content wraps it in a `ScrollViewport`: lazy
  containers and `reveal_widget` find only that class
- `hit_test`, and any check of where a widget is, reads `layout_rect` or
  `global_visual_rect`, never `last_rect` or a rect a paint kept
- `hit_test` returns the widget itself only through `_resolve_hit`
- What the widget keeps from the pointer, as a hidden child or a part outside
  a clip, `hit_test` leaves out, never `_hit_test_children` alone: a hit
  posture such as `block_pointer()` asks `hit_test`
- A hit region narrower than the rect, as a Material control's content
  rect, is a rectangle `_in_local_bounds` answers, never the painted shape
- `preferred_size(self, max_width, max_height)`:
  - Includes the `padding`
  - Builds nothing and lays nothing out
  - Writes no `State`
  - The same size under any smaller maximum that size still fits
- `layout(self, width, height)` only for custom layout:
  - Starts with `super().layout(width, height)`: it clears the layout flag
    and the pending state, and keeps the position the parent gave
  - Each child inside `content_rect`, the rect the `padding` insets
  - Draws nothing and writes no `State`
  - Each child through `layout_child_if_needed(child, w, h, ...)`, then
    `child.set_layout_rect(...)`
  - A child whose rect comes from the container, not from its measure, is
    placed unmeasured, with `sized_by_parent=True`; `sized_by_parent(child)`
    says whether a child's sizing allows it
  - A child's `weight` on an axis the container does not share out takes
    the whole axis, except along the axis a viewport scrolls
  - Stopped at `layout_deadline()` with work left that shows:
    `leave_pending(self)`
- A change to anything `preferred_size()` or `layout()` reads calls
  `mark_needs_layout()`
- A value that moves over time is an `Animatable`; the widget never steps
  it on the clock itself
- A widget that works with no user action, as a looping indicator does,
  inherits `WorksWhileShown` (`widgeting/shown.py`). It starts and stops the
  work in `_on_shown_changed`, never in `on_mount`, and stopped it leaves
  nothing on the clock
- A widget that shows an overlay entry placed at itself inherits
  `WorksWhileShown` too. It closes the entry in `_on_staying_changed`, and
  opens one only while `stays_shown(self)`
- Each `Animatable` the widget runs lands in `on_unmount`:
  `anim.snap_to(anim.target)`, or `stop()` for a loop. The clock's ticker
  holds a running one until it lands, and through it the widget. A change
  the widget hears while out of the tree, such as the focus the window
  releases after the removal, jumps with `snap_to` instead of animating
- A `State` or an animation the widget follows is subscribed in `__init__`,
  with a method of the widget. The widget holds it: called while mounted,
  attached again after a re-mount, never passed to `bind()`.
  - A side effect at each change: `state.subscribe(self._on_x)`
  - In step with the `State`, the value now included:
    `self._observe(state, self._apply_x)`; `dependency=` when a change drops
    a named cache or recomposes a scope
  - A property that takes a value or a `State`: the setter calls
    `self._follow("x", value, self._apply_x)`, which ends what it followed
    before
  - A lambda, or anything that is not a subscription: `self.bind(...)` in
    `on_mount`, which ends it at the unmount
- A parameter takes a value or a `State`, never a `Topic`
- A `style` parameter added or changed takes the style, a `State` of it or
  `None`, followed with `self._follow("style", style, self._apply_x)`;
  a change of a style that holds no size repaints, one that holds a size
  calls `mark_needs_layout()`
- A caption a user names the widget by is exposed as `label`, `text` or
  `title`: the dev tools and the test queries match on those names
- Each class `__init__` takes is public, or a subclass of it is
  (`tests/test_public_imports.py`)
- A `style` or a type-scale role picked from a class with presets: the
  widget names that keyword and that class in `editable_parameters()`
- The theme is read through `Theme.of(self)` in `build()`, or in `paint()` or
  `preferred_size()` for a widget with no `build()`; never in `__init__` or
  `on_mount`
- A theme-resolved value kept on a field is a `ThemeKept`, or is resolved
  again when `theme_generation(self)` moves; it keeps colours, never a Skia
  paint
- A widget of no design system takes its colours from a palette extension of
  its own, with neutral defaults, put in `PlainTheme` and in each design
  system's theme; a per-instance colour is a nullable `ColorSpec` field of its
  style
- Input arrives through nodes on a host: inherit `Clickable` or
  `InteractionHostMixin`, add one node per kind of input in `__init__`
  - A focusable host adds its `FocusNode` there, disabled or not
  - Hover, press, focus and disabled are painted from the host's one `state`
  - Focus moves through `request_focus`, never `_set_focused` or
    `state.focused`
  - A host disabled while it holds the focus gives it up through its
    node's `release_focus()`
  - Taking the focus on its own, as a menu does when it opens: with the
    window's `last_input_source`
  - A subtree hidden from Tab at times, or a host other than `Clickable`
    that can be disabled: the widget inherits `FocusTraversalBlocker`
  - A child kept mounted while not shown, or leaving in a transition:
    `focus_traversal_children()` leaves it out, read anew on each call
  - Parts the widget roves: a `FocusScope` with a policy; the parts' nodes
    are `traversable=False`, the owner's `FocusNode` is the one Tab stop, a
    disabled part is no member; a policy whose members are indices names
    their nodes in `member_focus_nodes()`
  - Separate widgets that are one Tab stop, as the radio buttons of a group
    are: the same `stop_group` object on each `FocusNode`
  - The host's own cursor answer changed: `self._mouse_cursor_changed()`;
    the OS cursor is never set directly
  - An app's handler is called through `invoke_event_handler()`, never
    directly
  - A host that takes text is its window's caret source while it holds
    the focus: `window.ime.set_cursor_source` as the focus arrives,
    `clear_cursor_source` as it leaves and at the unmount. `EditableText`
    does both
- What the widget says to assistive technology is one `SemanticsNode`,
  attached through `attach_semantics`, never by writing `_semantics_node`
  - A widget that answers with a descendant's node returns it from
    `semantics_node`, and its `_create_semantics_node` returns `None`
- A Material control is an `InteractiveWidget`, whose `paint()` draws the
  state layer and the focus ring
  - The container, the state layer, the border and the ring are drawn on
    the content rect; the `padding` band is transparent and takes no hit
  - Spacing inside the container is a style token, such as
    `content_insets`, never `padding`
  - An override of `paint()` that does not call `super().paint()` draws
    both: the layer at `_get_active_state_layer_opacity()`, the ring
    through `draw_focus_indicator()`, or a ring of its own shape, while
    `should_show_focus_ring`
  - The ring, and a focus state layer where the control has one, follow
    `should_show_focus_ring`, never `state.focused`
  - `_focus_from_pointer` is written by `_handle_focus_change` alone after
    `__init__`
  - A control with its own `FocusNode`: Space and Enter activate it
    through `on_key_event`; an override hands the keys it does not take to
    `super()`
  - An override of `_create_focus_node` wires
    `on_focus_change=self._handle_focus_change` and
    `on_key=self.on_key_event`
- A Material widget's style is a frozen dataclass in `material/styles/`
- The `_style` of a `TextBase` or of a Material `Icon` is written only by
  the Material widget that built it, outside `TextBase.__init__` and
  `Icon.__init__` in `material/icon.py`. Each write puts a new style object
  there and invalidates that text or icon

### 3. Registration

- General widgets: `src/nuiitivet/__init__.py` (`__all__`)
- Material widgets: `src/nuiitivet/material/__init__.py`

### 4. Testing

- `tests/material/test_<name>.py` or `tests/test_<name>.py`, with the
  `conftest.py` fixtures
- `uv run pytest tests/test_<name>.py`

## Matching MD3 Specs to Layout

An MD3 measurement is a component-box dimension; a widget carries internal
padding, so it does not map 1:1 to Nuiitivet sizing. Verify empirically, never
tune by feel.

- **An axis MD3 leaves open is a parameter, an axis it fixes a style
  token, and a text role it fixes the style's type-scale role**: `width` or
  `height` for one open side, `length` for the side a widget of either
  orientation runs along, `size` for a square.
- **Padding order is `(left, top, right, bottom)`**, not CSS clockwise
  (`normalize_padding` in `src/nuiitivet/layout/metrics.py`). The wrong order
  silently swaps top and bottom.
- **A widget box is larger than its glyph**:
  - `IconButton` (40dp) centres a 24dp icon, about 8dp of padding a side; the
    40dp box *is* the MD3 `menu-button.container`. Measure to the box.
  - `Button` (text) enforces a 48dp minimum touch target; an MD3 40dp button is
    `ButtonStyle.text().copy_with(container_height=40, min_height=40)`.
  - Text centred in an oversized cell adds phantom space; size the cell to the line.
  - A 40dp circle plus an 8dp gap is the 48dp MD3 pitch; a grid box is `6*40 + 5*8 = 280`.
- **Compose box to box**: set each section's padding so the box-to-box gaps
  equal the MD3 values and the blocks sum to the container height. With
  content shorter than the container, `main_alignment="space-between"`
  inflates every gap; use exact sums with `gap=0`.
- **Probe before claiming a match**: monkeypatch `Widget.set_last_rect` to
  record rects, `app.render_to_png(...)`, print glyph and box positions
  relative to the container. Probes live in `scripts/dev/` and are deleted
  when done.

## Parameter Ordering

```python
def __init__(
    self,
    text: str,                    # 1. Content/Essentials (positional)
    *,
    on_click: Callable,           # 2. Configuration (behavior/event handlers)
    disabled: bool = False,       # 2. Configuration (state flags)
    width: SizingLike = None,     # 3. Layout
    height: SizingLike = None,    # 3. Layout
    padding: ... = 0,             # 3. Layout
    color: Color = "blue",        # 4. Style/Appearance
):
```

Spacing is `padding` inside the widget and `gap` between a container's
children. No widget takes a `margin`.

A parameter takes one element. A `Union` lists ways to give the same element:
`IconLike` is a `Symbol`, an icon name, or a State of either. Different
elements get separate parameters named position then element, such as
`leading_icon`, `trailing_icon` and `trailing_text`. One parameter for both
hides that they differ in size, colour and layout, and its `str` comes to mean
an icon name in one widget and text in another.

## Docstrings

The class, `__init__`, and every public method and factory have one, Google
style. `__init__` and each method carry their own `Args:`; the class docstring
holds no parameter list and names the other constructors. The rules and the
test: `/refactor`, Docstrings.

```python
class MyWidget(Widget):
    """One-line summary.

    What the caller can observe about the widget as a whole.
    From a data collection: `builder`.
    """

    def __init__(self, text: str, *, width: SizingLike = None) -> None:
        """Initialize MyWidget.

        Args:
            text: The text to display.
            width: Width specification. Defaults to auto.
        """
```

## Checklist

- [ ] File in the right directory
- [ ] The right base class
- [ ] `__init__` handles its arguments; `__init__` and each `on_mount` or `on_unmount` override call `super()`
- [ ] Interactive: state layer and focus indicator drawn
- [ ] A user-set value is published as `value`; a composite `value`'s shape was reviewed
- [ ] Every `State` and animation the widget follows is subscribed with its own method; a test mounts, unmounts and mounts the widget, then changes the `State`
- [ ] Each `Animatable` lands in `on_unmount`; a test removes the widget mid-animation and finds no interval on the clock
- [ ] A container that hides a mounted child answers `_shown_children()` and calls `shown_children_changed()`; a widget that works with no user action inherits `WorksWhileShown`, and a test hides it and finds nothing left on the clock
- [ ] Exported in the right `__init__.py`
- [ ] Test file created and passing (`uv run pytest tests/...`)
