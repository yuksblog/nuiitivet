"""The snippets of the guide's "Worker and Server Functions" page that its samples do not run.

The samples hold the page's last step; the browser test drives them. The
handlers of the steps before it, and the marks with options, run here. Each
function has a name of its own, where the page calls every one ``search``.
"""

from __future__ import annotations

import asyncio
from difflib import SequenceMatcher
from typing import Iterator

import pytest

import nuiitivet.material as nv
from nuiitivet.remote.worker import renew_pool

WORDS = [f"word{n}" for n in range(2_000)]
CLOSE_TO_WORD1 = 19


@pytest.fixture(autouse=True, scope="module")
def _no_children_left() -> Iterator[None]:
    yield
    renew_pool()


@nv.worker
def search(query: str) -> list[str]:
    return [word for word in WORDS if SequenceMatcher(None, query, word).ratio() > 0.9]


@nv.worker
def search_with_progress(
    query: str,
    progress: nv.WriteOnlyState[float],  # the caller passes a State
) -> list[str]:
    matches: list[str] = []
    for index, word in enumerate(WORDS):
        if SequenceMatcher(None, query, word).ratio() > 0.9:
            matches.append(word)
        if index % 200 == 0:
            progress.value = index / len(WORDS)
    return matches


@nv.server
def search_on_server(query: str) -> list[str]:
    return [word for word in WORDS if SequenceMatcher(None, query, word).ratio() > 0.9]


@nv.worker(parallel=3)  # a fourth call waits for one of the three
def search_three(query: str) -> list[str]:
    return [word for word in WORDS if SequenceMatcher(None, query, word).ratio() > 0.9]


@nv.worker(parallel=3, warm=True)
def search_warm(query: str) -> list[str]:
    return [word for word in WORDS if SequenceMatcher(None, query, word).ratio() > 0.9]


@nv.worker(parallel=3, process=True)
def search_in_process(query: str) -> list[str]:
    return [word for word in WORDS if SequenceMatcher(None, query, word).ratio() > 0.9]


class SearchScreen(nv.ComposableWidget):
    query = nv.State("word1")
    status = nv.State("")
    progress = nv.State(0.0)

    def build(self) -> nv.Widget:
        return nv.Column(
            [
                nv.LinearProgressIndicator(value=self.progress),
                nv.Button("Search", on_click=self.run_search, key="step2"),
                nv.Button("Search", on_click=self.run_search_with_progress, key="step3"),
            ]
        )

    async def run_search(self) -> None:
        self.status.value = "searching"
        matches = await search(self.query.value)
        self.status.value = f"{len(matches)} words close to {self.query.value}"

    async def run_search_with_progress(self) -> None:
        self.status.value = "searching"
        matches = await search_with_progress(self.query.value, self.progress)
        self.status.value = f"{len(matches)} words close to {self.query.value}"


@pytest.mark.parametrize("step", ["step2", "step3"])
async def test_the_handler_of_each_step_shows_how_many_words_matched(nuiitivet_app, step: str) -> None:
    screen = SearchScreen()
    app = nuiitivet_app(screen, size=(480, 320))

    app.click(key=step)
    await app.wait_for(lambda: screen.status.value == f"{CLOSE_TO_WORD1} words close to word1")

    assert (screen.progress.value > 0) == (step == "step3")


@pytest.mark.parametrize("function", [search_on_server, search_three, search_warm, search_in_process])
async def test_each_mark_takes_four_calls_at_once(function) -> None:
    answers = await asyncio.gather(*(function("word1") for _ in range(4)))

    assert [len(matches) for matches in answers] == [CLOSE_TO_WORD1] * 4


setting = "at the start"


@nv.worker
def setting_on_a_thread() -> str:
    return setting


@nv.worker(process=True)
def setting_in_a_process() -> str:
    return setting


async def test_a_global_the_screen_sets_reaches_a_thread_and_not_a_process(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(f"{__name__}.setting", "set by the screen")

    assert await setting_on_a_thread() == "set by the screen"
    assert await setting_in_a_process() == "at the start"


class QueryTooLong(Exception):
    pass


@nv.worker
def reject() -> None:
    raise QueryTooLong("at most 20 characters")


async def test_an_exception_of_the_apps_own_class_is_a_remote_error_on_the_desktop_too() -> None:
    with pytest.raises(nv.RemoteError, match="^QueryTooLong: at most 20 characters$"):
        await reject()
