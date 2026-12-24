# Operators

An operator derives a `State` from other `State`s. The derived `State`
changes when they change. Pass it to a widget as any `State`.

## `.map(fn)`

Use `.map(fn)` to show one `State` in another form, such as a quantity as
the text "Quantity: 2":

```python
import nuiitivet.material as nv

quantity = nv.State(2)
nv.Text(quantity.map(lambda q: f"Quantity: {q}"))
```

`fn` runs on the UI thread, even when a worker thread writes `quantity`. A
function that takes time freezes the window while it runs. [`.switch_map`](#switch_mapfn-initial)
runs it on a worker thread instead.

## `nv.combine(...).compute(fn)`

Use `nv.combine(...).compute(fn)` for a value that several `State`s decide,
such as an order total from its price, quantity and discount:

```python
import nuiitivet.material as nv

price = nv.State(100)
quantity = nv.State(2)
discount = nv.State(0.1)
total = nv.combine(price, quantity, discount).compute(lambda p, q, d: int(p * q * (1 - d)))
nv.Text(total.map(lambda t: f"Total: ¥{t:,}"))
```

## `nv.State.compute(fn)`

Use `nv.State.compute(fn)` when one `State` decides which others the value
reads, such as a Show price switch that hides the total:

```python
import nuiitivet.material as nv

show_price = nv.State(True)
price = nv.State(100)
quantity = nv.State(2)
display = nv.State.compute(lambda: f"¥{price.value * quantity.value:,}" if show_price.value else "---")
nv.Text(display)
```

## `.switch_map(fn, initial=)`

Use `.switch_map(fn, initial=)` when `fn` takes time, such as a search box
that asks a search service as the user types. `_search` returns one type for
both outcomes, the items or the error:

```python
from dataclasses import dataclass, field

import nuiitivet.material as nv


@dataclass(frozen=True)
class SearchOutcome:
    items: list[str] = field(default_factory=list)
    error: str | None = None


class SearchScreen(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.query = nv.State("")
        self.outcome = self.query.debounce(0.3).switch_map(self._search, initial=SearchOutcome())

    def _search(self, query: str, cancel: nv.CancelToken) -> SearchOutcome:
        # on a worker thread
        try:
            items: list[str] = []
            for page in range(PAGE_COUNT):  # stand-in: the pages your search client returns
                if cancel.superseded:
                    return SearchOutcome()
                items += search_page(query, page)  # stand-in for your search client
            return SearchOutcome(items=sorted(items))
        except SearchFailed as exc:  # stand-in for what your search client raises
            return SearchOutcome(error=str(exc))
```

`query.debounce(0.3)` starts a search once the typing pauses for 0.3 s.
[Practical Controls](practical_controls.md#debounce) covers it.

A `ForEach` bound to `self.outcome.map(lambda outcome: outcome.items)` lists
the items of `initial` until the first answer. No search runs until the user
types.

An exception that escapes `_search` publishes nothing, so the failure goes
back as a value.

The diagram follows two queries typed in a row:

```mermaid
sequenceDiagram
    actor you as You
    participant screen as SearchScreen
    participant worker as Worker thread
    you->>screen: type "py"
    Note over screen: 0.3 s with no typing
    screen->>worker: _search("py")
    you->>screen: type "pyt"
    Note over screen: 0.3 s with no typing
    screen->>worker: _search("pyt")
    worker-->>screen: the answer for "pyt"
    Note over screen: on the UI thread, outcome changes
    screen-->>you: the list shows the answer for "pyt"
    worker-->>screen: the answer for "py"
    Note over screen: thrown away
    screen-->>you: the list still shows the answer for "pyt"
```

Reading `cancel` is optional. A search that returns once `cancel.superseded`
is `True` saves its remaining pages.

Keep the `State` that `switch_map` returns on `self`, as `self.outcome`. A
`switch_map` that nothing holds stops searching.

A Retry button, a progress bar or a Cancel button needs a [hand-written worker](background_work.md).
`switch_map` starts no search for the same query. It reports nothing until it
answers. Only a new query throws a search away.

The whole sample is `samples/state-management/operators.py`. Type `boom` in
its search bar to see the error.

### A coroutine function

Pass a coroutine function when the search client is `async`:

```python
    async def _search(self, query: str) -> SearchOutcome:
        # on the UI thread
        try:
            items = await fetch_items(query)  # stand-in for your async search client
            return SearchOutcome(items=sorted(items))
        except SearchFailed as exc:
            return SearchOutcome(error=str(exc))
```

A blocking call inside it freezes the window. A search the user typed over
stops at its next `await`.

---

## Next Steps

- [Practical Controls](practical_controls.md)
- [State Management Overview](index.md)
