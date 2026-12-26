# Material Navigator

`MaterialNavigator` is a Material Design 3-flavored subclass of `Navigator`. Each window makes one for its first screen, so write `nv.Window(content=HomeScreen)` with no navigator around the screen.

The only difference from the base `Navigator` is the default transition: a screen pushed without `transition=` moves with the MD3 page transition. `push(screen, transition=...)` overrides it for that screen.

!!! note "Import convention"
    `App` and `Navigator` are the public names exported from `nuiitivet.material` for these classes.
    Import and use them by these names throughout your code.

    ```python
    import nuiitivet.material as nv
    ```

    The rest of this guide follows this convention.

## Accessing

`self` is a widget on the screen. Inside a [nested navigator](../navigation/nested.md), `root=True` picks the window's navigator instead of the nested one.

```python
nv.Navigator.of(self)             # the nearest navigator
nv.Navigator.of(self, root=True)  # the window's navigator
```

Neither can be resolved from a widget's `__init__`. Resolve one in the event handler, every time.

## Further Reading

| Topic | Guide |
| ----- | ----- |
| push / pop basics | [Navigation Overview](../navigation/index.md) |
| Custom transitions | [Navigation Overview](../navigation/index.md#transitions) |
| Intent-based routing | [Intent-Based Navigation](../navigation/intent.md) |
| Nested navigation | [Nested Navigation](../navigation/nested.md) |

---

[API Reference](../../api/material.md#nuiitivet.material.MaterialNavigator)
