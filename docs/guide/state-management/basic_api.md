# Basic API

## Creating a State

```python
import nuiitivet.material as nv

name = nv.State("Alice")
age = nv.State(20)
items = nv.State([])
```

## Getting and Setting Values

```python
current = age.value
age.value = 21
```

### Writing from a lambda

`age.value = 21` is a statement, and a Python lambda can only hold an
expression — so it cannot be used in a callback prop or a `subscribe` lambda.
`set()` is the same write in expression form:

```python
nv.Button("Increment", on_click=lambda: age.set(age.value + 1))
```

Use `.value =` wherever a statement fits; reach for `set()` only where one does
not. Both go through the identical write path, so equality de-duping, `compare`,
batching and thread dispatch behave the same either way.

## Subscribing and Unsubscribing

```python
subscription = age.subscribe(lambda value: print(value))
subscription.dispose()
```

Inside a widget, subscribe a method of the widget in `__init__`. The widget
calls it while it is mounted. At a mount, it calls the method once if the
value changed while the widget was not mounted. Nothing needs disposing.

`subscribe()` calls your method at the next change. It does not call it with
the value the `State` holds now. When the method keeps something in step with
the `State`, call it once yourself:

```python
def __init__(self) -> None:
    super().__init__()
    self.items: nv.State[list[str]] = nv.State([])
    self.items.subscribe(self._show_item_count)
    self._show_item_count(self.items.value)  # the value now
```

Without the last line, the count is missing until `items` next changes.

A lambda is called after the widget unmounts too. Subscribe it in `on_mount`
and pass what `subscribe()` returns to `self.bind()`, which disposes it at the
unmount.

## Custom Comparison Function

By default, value equality uses `==`.

```python
count = nv.State(0)
```

You can customize comparison behavior when needed.

```python
def compare_users(a, b):
    if a is None or b is None:
        return a is b
    return a.uid == b.uid

user = nv.State(None, compare=compare_users)
```

### Compare an array or a DataFrame

A numpy array answers `==` with another array, not with `True` or `False`.
So does a pandas DataFrame. A `State` holding one prints a `RuntimeWarning`
on a write. Pass `compare=nv.same_object`. A new object then counts as a
change, and the warning is gone.

```python
import numpy as np

frame = nv.State(np.full((480, 640), 0, np.uint8), compare=nv.same_object)
frame.value = np.full((480, 640), 1, np.uint8)
```

With `nv.same_object`, an array changed in place and written back is the
same object, so nobody is notified. Write a new array instead.

---

## Next Steps

- [Operators](operators.md)
- [State Management Overview](index.md)
