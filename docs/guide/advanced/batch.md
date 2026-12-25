# batch()

`batch()` groups `State` writes, so a `subscribe` callback on a value
derived from them runs once, after the last write. An order screen that
saves its `total`, derived from `price` and `quantity`, needs it where a
worker thread writes both. The full screen is in `samples/advanced/batch.py`.

## Where writes are already grouped

| Where your code writes | Grouped for you |
| --- | --- |
| A handler run by a click, a key, typed text, a focus change, or a menu or tray item | Yes |
| An `async` handler | Yes, from one `await` to the next |
| A callback you hand to asyncio's `loop.call_soon()` or `loop.call_later()` | No |
| A function on a worker thread | No |

In an `async` handler, writes on either side of an `await` are two changes:
`save` runs after each. Where the table says No, a subscriber that saves,
sends or logs receives the value between two writes. On the UI thread the
screen never shows that value. In a callback on the loop, open a `batch()`
around the writes that belong together, as on a worker thread below.

Inside a group, a value derived from the writes still holds its old value.
Read `self.total.value` right after writing `price` and `quantity` in a
click handler, and you get the old total. Use the values you wrote. In an
`async` handler, you can also read it after the next `await`.

## On a worker thread

Without a `batch()`, `save` runs twice. The window can also paint between
the two writes, showing the new price with the old quantity for one frame.
Open the batch on the worker:

```python
def reprice(self) -> None:
    def work() -> None:
        price, quantity = compute_new_order()  # stand-in for a long computation
        with nv.batch():  # on the worker thread
            self.price.value = price
            self.quantity.value = quantity

    threading.Thread(target=work, daemon=True).start()
```

`save` runs once. Price and quantity change in the same frame.
