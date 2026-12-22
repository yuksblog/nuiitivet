# Layout

The layout system in NuiiTivet is designed to be simple yet powerful.
It incorporates intuitive aspects from Web (CSS) and Flutter, allowing you to build screens with Pythonic syntax.

## Key Concepts

### 1. Arranging Boxes (Box Model)

The basics are repeatedly "stacking vertically (Column)" and "arranging horizontally (Row)".
Even complex screens can be expressed by nesting these.

- [Basics: Row and Column](basics.md)

### 2. Spacing and Sizing

There is no `margin`. Spacing is controlled by `padding` (a container's, or an element's own) and by `gap` between elements.
Sizes can be intuitively specified in three patterns: `fixed`, `auto` (fit content), and `weight` (share the leftover space).

- [Spacing Concepts](spacing.md)
- [Sizing Methods](sizing.md)

### 3. Alignment

"Where to place" in the remaining space is determined by the `alignment` property.
"Center", "Right align", etc., are all controlled by this.

- [Layout Alignment](alignment.md)

## Topic Guides

Refer to the following guides based on what you want to create.

| What you want to do | Reference | Main Components |
| --- | --- | --- |
| Arrange vertically or horizontally | [Layout Basics](basics.md) | `Row`, `Column` |
| Partitioning like header/sidebar | [Layout Grid](grid.md) | `Grid` |
| Overlay elements (Badges, backgrounds, etc.) | [Layout Extras](extras.md) | `Stack` |
| Place a child at a point, such as a card you drag | [Layout Extras](extras.md#placing-a-stack-child-at-a-point) | `StackItem` |
| Create wrapping lists (Tag lists, etc.) | [Layout Extras](extras.md) | `Flow` |
| Make scrollable | [Layout Overflow](overflow.md) | `VerticalScrollable` / `HorizontalScrollable` |
| Create tab switching | [Layout Extras](extras.md) | `Deck` |
| Show the panel built for a selected item, or nothing | [Layout Extras](extras.md) | `Slot` |
| Dynamically generate a list from data | [Dynamic Children](dynamic.md) | `builder()` / `lazy()` / `ForEach` |
| Adapt layout to a container's size | [Adaptive Layout](adaptive.md) | `on_size_changed` / `Geometry` |

## More Details

This guide focuses on practical usage in app code.
