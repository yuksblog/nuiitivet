# Layout Overflow

A child larger than its parent is drawn past the parent's frame. Clip the
parent when the part outside can go unseen. Make it scroll when the user must
reach that part.

## Default Behavior (Overflow)

A 200x200 card inside a 150x150 card reaches past its parent's right and
bottom edges.

```python
import nuiitivet.material as nv

nv.Card(
    width=150,
    height=150,
    padding=10,
    child=nv.Card(  # larger than the parent
        width=200,
        height=200,
        child=nv.Text("Overflow Content"),
    ),
    style=nv.CardStyle.outlined(),
)
```

![Default overflow example](../../assets/layout_overflow_default.png)

The sample is `samples/layout/overflow/default_overflow.py`.

## Hiding Overflow (Clip)

Add `.modifier(nv.clip())` to the parent. The part outside the parent is
hidden.

```python
import nuiitivet.material as nv

nv.Card(
    width=150,
    height=150,
    padding=10,
    child=nv.Card(
        width=200,
        height=200,
        child=nv.Text("Clipped Content"),
    ),
    style=nv.CardStyle.outlined(),
).modifier(nv.clip())  # on the parent
```

![Clipped overflow example](../../assets/layout_overflow_clipped.png)

The sample is `samples/layout/overflow/clipped_content.py`.

## Making Scrollable (VerticalScrollable / HorizontalScrollable)

Wrap the content in [`VerticalScrollable`](../../api/nuiitivet.md#nuiitivet.VerticalScrollable) to scroll it up and down, or in
`HorizontalScrollable` to scroll it sideways.

```python
import nuiitivet.material as nv

nv.VerticalScrollable(
    height=300,  # 50 items scroll inside 300 px
    child=nv.Column(
        children=[nv.Text(f"Item {i}") for i in range(50)],
        gap=8,
        padding=16,
    ),
)
```

![Scrollable example](../../assets/layout_overflow_scrollable.png)

Neither class takes a `direction`.

The scrollbar sits over the right edge of the content and can cover the end
of a long item. Pass `style=nv.ScrollableStyle(scrollbar_overlay=False)` to
give it a gutter of its own.

The sample is `samples/layout/overflow/scrollable_list.py`.

## Next Steps

- [Dynamic Children](dynamic.md)
- [Layout Overview](index.md)
