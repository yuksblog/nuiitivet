"""The ``.switch_map`` entry of the guide's "Operators" page, on the types of its sample.

The sample runs the plain-function form. The page's coroutine form is not in
the sample, so it runs here, in a widget mounted the way an app test mounts one.
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

import nuiitivet.material as nv


def _load_sample() -> ModuleType:
    path = Path(__file__).parents[2] / "samples" / "state-management" / "operators.py"
    spec = importlib.util.spec_from_file_location("_operators_sample", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # A dataclass looks its module up by name while it is being defined.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


sample = _load_sample()
SearchFailed = sample.SearchFailed


# The page's dataclass, as written there.
@dataclass(frozen=True)
class SearchOutcome:
    items: list[str] = field(default_factory=list)
    error: str | None = None


async def fetch_items(query: str) -> list[str]:
    """The page's stand-in for an async search client."""
    await asyncio.sleep(0.05)
    if query == "boom":
        raise SearchFailed("the search service is unavailable")
    return [item for item in sample._CATALOG if query in item]


class CoroutineSearchScreen(nv.ComposableWidget):
    """The sample's screen with the page's coroutine ``_search``."""

    def __init__(self) -> None:
        super().__init__()
        self.query = nv.State("")
        self.outcome = self.query.debounce(0.3).switch_map(self._search, initial=SearchOutcome())

    async def _search(self, query: str) -> SearchOutcome:
        # on the UI thread
        try:
            items = await fetch_items(query)  # stand-in for your async search client
            return SearchOutcome(items=sorted(items))
        except SearchFailed as exc:
            return SearchOutcome(error=str(exc))

    def build(self) -> nv.Widget:
        items = self.outcome.map(lambda outcome: outcome.items)
        return nv.Column(children=[nv.ForEach(items, lambda item, index: nv.Text(item, key=item))])


async def test_the_coroutine_form_lands_its_answer(nuiitivet_mount):
    screen = CoroutineSearchScreen()
    host = nuiitivet_mount(screen)
    host.layout(400, 300)

    screen.query.value = "berry"
    await host.wait_for(key="blueberry", timeout=5)

    assert screen.outcome.value == SearchOutcome(items=["blackberry", "blueberry", "cranberry"])


async def test_the_coroutine_form_returns_a_failure_as_a_value(nuiitivet_mount):
    screen = CoroutineSearchScreen()
    host = nuiitivet_mount(screen)
    host.layout(400, 300)

    screen.query.value = "boom"
    await host.wait_for(lambda: screen.outcome.value.error is not None, timeout=5)

    assert screen.outcome.value == SearchOutcome(error="the search service is unavailable")


async def test_the_sample_search_shows_the_newest_query_only(nuiitivet_mount):
    screen = sample.SearchScreen()
    host = nuiitivet_mount(screen)
    host.layout(600, 400)
    assert screen.outcome.value == sample.SearchOutcome()  # no search runs until the query changes

    screen.query.value = "ap"
    screen.query.value = "berry"  # within the debounce: "ap" never runs
    await host.wait_for(lambda: screen.outcome.value.items, timeout=5)

    assert screen.outcome.value == sample.SearchOutcome(items=["blackberry", "blueberry", "cranberry"])


def test_the_sample_price_follows_its_sources(nuiitivet_mount):
    model = sample.PriceModel()

    assert model.subtotal.value == 200
    assert model.display.value == "Total: ¥180"

    model.quantity.value = 5
    assert model.display.value == "Total: ¥450"

    model.show_price.value = False
    assert model.display.value == "Total: ---"
