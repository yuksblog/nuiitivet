"""The work: on the desktop it runs on a thread, in a browser on the page's worker."""

from difflib import SequenceMatcher

import nuiitivet.material as nv

WORDS = [f"word{n}" for n in range(200_000)]


class QueryTooLong(Exception):
    pass


@nv.worker
def search(
    query: str,
    progress: nv.WriteOnlyState[float],  # the caller passes a State
    cancel: nv.CancelToken = nv.CancelToken(),  # set when the caller gives up
) -> list[str]:
    if not query:
        raise ValueError("type something to look for")  # built-in: the caller gets a ValueError
    if len(query) > 20:
        raise QueryTooLong("at most 20 characters")  # your own class: the caller gets an nv.RemoteError
    matches: list[str] = []
    for index, word in enumerate(WORDS):
        if cancel.cancelled:
            break
        if SequenceMatcher(None, query, word).ratio() > 0.9:
            matches.append(word)
        if index % 2000 == 0:
            progress.value = index / len(WORDS)
    return matches
