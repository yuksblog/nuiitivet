"""Operators

Demonstrates:
- .map() to show one State in another form
- nv.combine(...).compute(fn) and .combine(...).compute(fn) for several States
- State.compute(fn) for a value where one State decides which others it reads
- .switch_map() to run a slow search off the UI thread and keep only the newest answer

Press the buttons to change the price, and turn the switch to hide it. Type in the search bar fast: only the
last query's answer reaches the list. Type 'boom' to see a failure.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import nuiitivet.material as nv


class PriceModel:
    """The price of an order, derived from its parts."""

    def __init__(self) -> None:
        self.price = nv.State(100)
        self.quantity = nv.State(2)
        self.discount = nv.State(0.1)
        self.show_price = nv.State(True)

        self.subtotal = self.price.combine(self.quantity).compute(lambda p, q: p * q)
        self.total = nv.combine(self.price, self.quantity, self.discount).compute(lambda p, q, d: int(p * q * (1 - d)))
        self.display = nv.State.compute(
            lambda: f"Total: ¥{self.total.value:,}" if self.show_price.value else "Total: ---"
        )


class PriceScreen(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.model = PriceModel()

    def build(self) -> nv.Widget:
        m = self.model
        return nv.Column(
            padding=24,
            gap=16,
            children=[
                nv.Text(m.price.map(lambda p: f"Unit price: ¥{p:,}")),
                nv.Text(m.quantity.map(lambda q: f"Quantity: {q}")),
                nv.Text(m.discount.map(lambda d: f"Discount: {int(d * 100)}%")),
                nv.Text(m.subtotal.map(lambda s: f"Subtotal: ¥{s:,}")),
                nv.Text(m.display),
                nv.Row(
                    gap=12,
                    children=[
                        nv.Text("Show price"),
                        nv.Switch(m.show_price, on_change=m.show_price.set, key="show-price"),
                    ],
                ),
                nv.Row(
                    gap=12,
                    children=[
                        nv.Button("Price +10", on_click=lambda: m.price.set(m.price.value + 10)),
                        nv.Button("Qty +1", on_click=lambda: m.quantity.set(m.quantity.value + 1)),
                        nv.Button("Discount 20%", on_click=lambda: m.discount.set(0.2)),
                    ],
                ),
            ],
        )


PAGE_COUNT = 4
_CATALOG = [
    "apple",
    "apricot",
    "avocado",
    "banana",
    "blackberry",
    "blueberry",
    "cherry",
    "cranberry",
    "grape",
    "grapefruit",
]


class SearchFailed(Exception):
    """Stand-in for whatever the HTTP client raises."""


def search_page(query: str, page: int) -> list[str]:
    """Stand-in for one page of a search request; the delay is the request."""
    time.sleep(0.25)
    if query == "boom":
        raise SearchFailed("the search service is unavailable")
    matches = [item for item in _CATALOG if query in item]
    return matches[page::PAGE_COUNT]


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
        if not query:
            return SearchOutcome()
        try:
            items: list[str] = []
            for page in range(PAGE_COUNT):
                if cancel.superseded:
                    return SearchOutcome()
                items += search_page(query, page)  # stand-in for your search client
            return SearchOutcome(items=sorted(items))
        except SearchFailed as exc:
            return SearchOutcome(error=str(exc))

    def build(self) -> nv.Widget:
        return nv.Column(
            padding=24,
            gap=16,
            children=[
                nv.SearchBar(self.query, placeholder="Search fruit", width=360),
                nv.Text(self.outcome.map(lambda outcome: outcome.error or "")),
                nv.Column(
                    gap=4,
                    children=[
                        nv.ForEach(
                            self.outcome.map(lambda outcome: outcome.items),
                            lambda item, index: nv.Text(item),
                        )
                    ],
                ),
            ],
        )


def build_root() -> nv.Widget:
    return nv.Row(gap=24, children=[PriceScreen(), SearchScreen()])


def main() -> None:
    nv.App(nv.Window(content=build_root, title="Operators")).run()


if __name__ == "__main__":
    main()
