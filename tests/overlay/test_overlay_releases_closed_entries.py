"""An overlay holds nothing of an entry that has gone."""

from __future__ import annotations

import asyncio
import gc
import weakref
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from nuiitivet.layout.container import Container
from nuiitivet.material.dialogs import BasicDialog
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.observable import protocols
from nuiitivet.overlay.result import OverlayResult


@contextmanager
def _untracked() -> Iterator[None]:
    """Pause the harness's subscription registry, which keeps an unmounted widget alive until the test ends."""
    saved = protocols._subscription_tracker
    protocols._set_subscription_tracker(None)
    try:
        yield
    finally:
        protocols._set_subscription_tracker(saved)


def _alive(refs: list[weakref.ref[Any]]) -> int:
    gc.collect()
    return sum(1 for ref in refs if ref() is not None)


async def test_timed_out_snackbars_and_closed_dialogs_are_released(nuiitivet_app) -> None:
    content = Container()
    app = nuiitivet_app(content, size=(480, 360))
    overlay = MaterialOverlay.of(content)
    entries: list[weakref.ref[Any]] = []
    dialogs: list[weakref.ref[Any]] = []

    with _untracked():
        for index in range(5):
            overlay.snackbar(f"Saved {index}", duration=0.05)
            entries.append(weakref.ref(overlay.open_entries[-1]))
        await app.wait_for(lambda: not app.open_overlays, timeout=10.0)

        for _ in range(5):
            dialog = BasicDialog(title="Title", message="Message")
            dialogs.append(weakref.ref(dialog))
            handle = overlay.dialog(dialog)
            entries.append(weakref.ref(overlay.open_entries[-1]))
            del dialog
            await app.idle()
            handle.close(None)
            del handle
            await app.wait_for(lambda: not app.open_overlays, timeout=10.0)

    assert _alive(entries) == 0
    assert _alive(dialogs) == 0


async def test_a_dialog_whose_handle_was_awaited_is_released(nuiitivet_app) -> None:
    content = Container()
    app = nuiitivet_app(content, size=(480, 360))
    overlay = MaterialOverlay.of(content)
    dialogs: list[weakref.ref[Any]] = []

    with _untracked():
        for _ in range(5):
            dialog = BasicDialog(title="Title", message="Message")
            dialogs.append(weakref.ref(dialog))
            handle = overlay.dialog(dialog)
            del dialog

            async def wait(handle: Any = handle) -> OverlayResult[Any]:
                return await handle

            waiter = asyncio.ensure_future(wait())
            await app.idle()
            handle.close("ok")
            del handle
            assert (await waiter).value == "ok"
            del waiter, wait
            await app.wait_for(lambda: not app.open_overlays, timeout=10.0)

    assert _alive(dialogs) == 0
