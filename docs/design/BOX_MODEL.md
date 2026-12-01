# Box Model

A parent hands a widget an allocated rect. The widget's padding insets it to
the content rect. A widget that paints past the allocated rect reports how
far.

## Overview

These parts give the rects their meaning: the kernel every widget is built
on, the overflow a widget reports, the box that paints a surface, the MD3
component, and the scroll viewport that displaces its content.

### Structure

```mermaid
flowchart LR
    kernel[The Kernel]
    overflow[The Overflow]
    box[The Box]
    component[The Component]
    viewport[The Viewport]
    layout[layout/]
    window[runtime/window.py]

    layout -- "preferred_size(max_w, max_h) · layout(w, h) · set_layout_rect(x, y, w, h)" --> kernel
    window -- "root.hit_test(x, y)" --> kernel
    overflow -- "layout_rect · children · _paint_generation" --> kernel
    box -- "is a" --> kernel
    overflow -- "paint_outsets(), the shadow" --> box
    component -- "is a" --> box
    viewport -- "is a · hit_test(x, y) with the offset undone" --> kernel
    kernel -- "visual_offset()" --> viewport
```

| Module | Role |
| --- | --- |
| The Kernel | the rects, the padding, the hit resolution |
| The Overflow | how far a widget paints past its allocated rect, the walk that finds it for a subtree, and the opacity layer cut to it |
| The Box | a painted surface, a clip, a shadow |
| The Component | an MD3 container drawn inside the padding |
| The Viewport | content painted displaced and clipped |
| `layout/` | the containers that allocate rects ([LAYOUT.md](LAYOUT.md)) |
| `runtime/window.py` | the pointer dispatch ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |

### Promises

- `Widget.padding` means allocated rect to content rect, on every widget.
- Outsets take part in neither layout nor hit testing.
- Hit testing reads layout state, never paint state.

## The Kernel

`WidgetKernel` holds the rects and resolves a hit.

```text
the allocated rect, held as layout_rect
┌────────────────────────────────┐
│ padding                        │
│  ┌──────────────────────────┐  │
│  │ content rect             │  │
│  └──────────────────────────┘  │
└────────────────────────────────┘
```

### Structure

```mermaid
flowchart LR
    kernel[widgeting/widget_kernel.py]
    padding[rendering/padding.py]
    input[widgeting/widget_input.py]
    participation[widgeting/hit_participation.py]
    layout[layout/]

    kernel -- "parse_padding(pad)" --> padding
    layout -- "preferred_size(max_w, max_h) · layout(w, h) · set_layout_rect(x, y, w, h)" --> kernel
    kernel -- "_hit_is_interactive()" --> input
    participation -- "is a · _resolve_hit(x, y, child_hit, self_opaque) · _hit_test_children(x, y)" --> kernel
```

| Module | Role |
| --- | --- |
| `widgeting/widget_kernel.py` | the padding and the two rects; `hit_test`, which descends into the children and then asks the widget's own surface; `global_visual_rect`; the paint generation, advanced on the widget and its ancestors whenever one is marked changed |
| `rendering/padding.py` | the four-tuple from a number, a pair or a tuple |
| `widgeting/widget_input.py` | answers whether the widget handles pointer or scroll input ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `widgeting/hit_participation.py` | the explicit hit postures ([HIT_TESTING.md](HIT_TESTING.md)) |
| `layout/` | the containers ([LAYOUT.md](LAYOUT.md)) |

### Promises

- Every widget that occupies a rect of its own has `padding`.
  `preferred_size` includes it.
- A widget lays out its children inside its content rect.
- A widget's own surface catches a hit on its allocated rect. A component
  is the exception (The Component).

## The Overflow

A widget reports how far it paints past its allocated rect. The cull, the
paint cache and the opacity layer read the report.

### Structure

```mermaid
flowchart LR
    widget[widgeting/widget.py]
    reach[widgeting/paint_reach.py]
    bounds[rendering/visual_bounds.py]
    color[rendering/skia/color.py]
    utils[layout/layout_utils.py]
    cache[rendering/skia/paint_cache.py]
    faders[the faders]
    measurers[the widgets that measure their paint]
    movers[the widgets that move their paint]

    faders -- "subtree_paint_bounds(widget, x, y, w, h)" --> reach
    faders -- "save_opacity_layer(canvas, opacity, bounds)" --> color
    faders -- "transformed_outsets(w, h, translate, scale, rotation, origin, outsets)" --> bounds
    reach -- "_drawn_outsets() · layout_rect · children" --> widget
    measurers -- "DrawnReach(widget, x, y, w, h) · add · add_blob · kept() · drawn_outsets(widget, kept) · subtree_paint_bounds(badge, x, y, w, h)" --> reach
    measurers -- "is a · _drawn_outsets()" --> widget
    movers -- "is a · _drawn_outsets(), None while moving" --> widget
    utils -- "paint_outsets() · layout_rect" --> widget
    cache -- "paint_outsets()" --> widget
```

| Module | Role |
| --- | --- |
| `widgeting/widget.py` | the base `paint_outsets`, zero; the base `_drawn_outsets`, the paint outsets |
| `widgeting/paint_reach.py` | the rect a subtree paints in, from each widget's layout rect and drawn outsets, `None` when a widget cannot say, a descendant has no layout rect, or the subtree is large; `DrawnReach`, which a paint fills with what it drew past its rect |
| `rendering/visual_bounds.py` | the bounding box of a rect and its overflow under a transform |
| `rendering/skia/color.py` | the opacity layer, cut at the bounds it is given |
| `layout/layout_utils.py` | skips a child whose rect plus outsets lies outside the clip, with a slack band ([PAINT_CACHE.md](PAINT_CACHE.md)) |
| `rendering/skia/paint_cache.py` | sizes a widget's cache to its rect plus outsets ([PAINT_CACHE.md](PAINT_CACHE.md)) |
| the faders | fade a subtree on an opacity layer: `TransformBox` and the `visible` transition in `modifiers/`, a disabled button in `material/buttons.py`, the navigation transition's paint function in `material/navigation_visual_state.py` ([MODIFIER.md](MODIFIER.md)) |
| the widgets that measure their paint | answer `_drawn_outsets()` from what their last paint drew, such as `Text` and `TextField`; a rail item adds its badge, which is not one of its children |
| the widgets that move their paint | answer `None` while they paint themselves or a child away from the layout rect, such as `TransformBox`, `Navigator` in a transition and a dragged `Slider` |

### Sequence

#### A faded subtree is painted

```mermaid
sequenceDiagram
    participant F as the faders
    participant R as widgeting/paint_reach.py
    participant W as widgeting/widget.py
    participant M as the widgets that measure their paint
    participant C as rendering/skia/color.py

    F->>R: subtree_paint_bounds(widget, x, y, w, h)
    loop each widget of the subtree, at its layout rect
        R->>W: _drawn_outsets()
    end
    alt the bounds are unknown
        R-->>F: None
        F->>C: save_opacity_layer(canvas, opacity, None), the whole clip
    else
        R-->>F: the bounds
        F->>C: save_opacity_layer(canvas, opacity, bounds)
    end
    F->>M: paint(canvas, x, y, w, h), the subtree
    M->>R: DrawnReach(widget, x, y, w, h) · kept(), for the next frame
    F->>F: canvas.restore()
```

### Promises

- A widget that paints past its allocated rect by an amount known before it
  paints reports the overflow in `paint_outsets()`.
- A container does not fold its children's outsets into its own. A widget
  that paints one child in its own place reports that child's outsets as its
  own.
- A widget that measures its paint answers `_drawn_outsets()` with
  `paint_outsets()` grown to what its last paint drew past its rect.
- A widget that measures its paint answers `None` once it or a descendant is
  marked changed after that paint, or once its size differs from that
  paint's.
- A widget answers `None` while it paints itself or a child away from the
  layout rect without clipping the child to its own rect.
- An opacity layer covers everything the subtree it fades paints.

## The Box

`Box` paints a background, a border and a shadow on its allocated rect.

### Structure

```mermaid
flowchart LR
    box[widgets/box.py]
    kernel[widgeting/widget_kernel.py]
    widget[widgeting/widget.py]
    shadow[rendering/shadow.py]
    clip[modifiers/clip.py]
    corner[modifiers/corner_radius.py]
    decoration[modifiers/background.py · border.py · shadow.py]

    box -- "is a · _hit_self_opaque() · hit_test(x, y)" --> kernel
    box -- "overrides paint_outsets()" --> widget
    box -- "shadow_outsets(layers)" --> shadow
    clip & corner -- "ModifierBox(child, ...) · clip_content = True" --> box
    decoration -- "ModifierBox(child, background_color, border_width, shadows, ...)" --> box
```

| Module | Role |
| --- | --- |
| `widgets/box.py` | `Box`: the painted surface, `clip_content`, the shadow's reach in `paint_outsets` |
| `widgeting/widget_kernel.py` | the base hit resolution (The Kernel) |
| `widgeting/widget.py` | the base outsets (The Overflow) |
| `rendering/shadow.py` | how far a shadow's layers blur and offset |
| `modifiers/clip.py` | turns the clip on ([MODIFIER.md](MODIFIER.md)) |
| `modifiers/corner_radius.py` | rounds the corners and turns the clip on |
| `modifiers/background.py · border.py · shadow.py` | wrap a widget in a `Box` |

### Promises

- A `Box` with a background, a border or a shadow catches a hit on its own
  rect. A bare `Box` defers to its children.
- With `clip_content`, a hit outside the box's rect reaches no child.

## The Component

`InteractiveWidget` draws its container inside the content rect. The padding
band stays transparent.

### Structure

```mermaid
flowchart LR
    iw[material/interactive_widget.py]
    buttons[material/buttons.py]
    box[widgets/box.py]
    kernel[widgeting/widget_kernel.py]
    styles[material/styles/]

    iw -- "is a · paint_outsets()" --> box
    iw -- "content_rect(x, y, w, h) · overrides _in_local_bounds" --> kernel
    buttons -- "is a" --> iw
    buttons -- "content_insets · min_width · min_height · container_height" --> styles
```

| Module | Role |
| --- | --- |
| `material/interactive_widget.py` | `InteractiveWidget`: the container, the state layer, the border and the focus ring inside the content rect; the focus ring's reach in `paint_outsets` |
| `material/buttons.py` | `MaterialButtonBase`: sizes the content rect from the style and centres the container in it |
| `widgets/box.py` | the surface it is built on (The Box) |
| `widgeting/widget_kernel.py` | the content rect (The Kernel) |
| `material/styles/` | the MD3 tokens: the container's insets and its minimum size ([STYLE_THEME.md](STYLE_THEME.md)) |

### Promises

- A component hit-tests on its content rect.
- A component's internal spacing lives on a style token, never on
  `Widget.padding`.

## The Viewport

`ScrollViewport` paints its content displaced by the scroll offset and
clipped to its clip rect.

### Structure

```mermaid
flowchart LR
    viewport[layout/scroll_viewport.py]
    kernel[widgeting/widget_kernel.py]
    box[widgets/box.py]
    perception[_interaction/perception.py]
    popup[modifiers/popup.py]
    overlay[overlay/overlay_position.py]
    window[runtime/window.py]
    iw[material/interactive_widget.py]

    window -- "root.hit_test(x, y)" --> kernel
    viewport -- "is a · hit_test(x, y + offset)" --> kernel
    kernel -- "visual_offset(), each ancestor" --> viewport
    perception -- "global_visual_rect" --> kernel
    perception -- "visual_offset() · visual_clip_rect(), probed by name" --> viewport & box
    popup -- "global_visual_rect" --> kernel
    popup -- "rect_provider(), the anchor's global_visual_rect" --> overlay
    kernel -- "hit_test(x, y), a child" --> iw
```

| Module | Role |
| --- | --- |
| `layout/scroll_viewport.py` | `ScrollViewport`: the displaced paint, the hit test inside its clip rect, `visual_offset`, `visual_clip_rect` ([LAYOUT.md](LAYOUT.md)) |
| `widgeting/widget_kernel.py` | `global_visual_rect` (The Kernel) |
| `widgets/box.py` | publishes its clip rect the same way (The Box) |
| `_interaction/perception.py` | reads where a widget is on screen ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `modifiers/popup.py` | hands an anchor's on-screen rect to the overlay ([OVERLAY.md](OVERLAY.md)) |
| `overlay/overlay_position.py` | places a layer at the rect it is handed ([OVERLAY.md](OVERLAY.md)) |
| `runtime/window.py` | the pointer dispatch ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `material/interactive_widget.py` | the component a hit lands on (The Component) |

### Sequence

#### A pointer hits a scrolled component

```mermaid
sequenceDiagram
    participant W as runtime/window.py
    participant K as widget_kernel.py
    participant V as scroll_viewport.py
    participant B as widgets/box.py
    participant C as interactive_widget.py

    W->>K: root.hit_test(x, y)
    K->>V: hit_test(x - rx, y - ry)
    alt outside the clip rect
        V-->>K: None
    else
        V->>K: hit_test(x, y + offset), the content
        K->>B: hit_test(...), a child
        alt clip_content, and outside the box's rect
            B-->>K: None
        else
            B->>C: hit_test(...), a child
            C->>C: _in_local_bounds: the content rect
            C-->>W: the component, or None
        end
    end
```

### Promises

- A hit outside any ancestor's clip rect resolves to no descendant.
- A clip changes no descendant's padding, content rect or outsets.
- A container whose children take pointer events where they are painted,
  away from their layout position, publishes `visual_offset()`.
- `global_visual_rect` is the allocated rect plus every ancestor's
  `visual_offset()`. Input bounds and overlay anchors read it, never
  `last_rect`.
