"""ViewModel

Demonstrates:
- A ViewModel created in a widget's __init__
- while_active(): a callback on an object that outlives the widget, and a task
- A State and a Topic of a model, followed by methods of the ViewModel
- A ViewModel that receives the overlay in its constructor
- Work that runs once, however often the widget comes back
- Models made in main(), which a hot reload keeps
"""

import asyncio
import threading
import time
from collections.abc import Callable

import nuiitivet.material as nv


class Downloader:
    """Stands in for a library object: it reports through its own callback list."""

    def __init__(self) -> None:
        self.count = 0
        self._callbacks: list[Callable[[int], None]] = []
        # For the home screen of this sample only: how many callbacks are registered.
        self.listeners = nv.State(0)

    def on_progress(self, callback: Callable[[int], None]) -> Callable[[], None]:
        self._callbacks.append(callback)
        self.listeners.value = len(self._callbacks)

        def remove() -> None:
            self._callbacks.remove(callback)
            self.listeners.value = len(self._callbacks)

        return remove

    def finish_one(self) -> None:
        self.count += 1
        for callback in list(self._callbacks):
            callback(self.count)

    def speed(self) -> int:
        return 300 + 40 * (self.count % 5)  # stand-in for a measured speed, in KB/s


class Library:
    """The app's own model."""

    failed = nv.Topic[str]()

    def __init__(self) -> None:
        self.folder = nv.State("Music")

    def switch_folder(self) -> None:
        self.folder.value = "Podcasts" if self.folder.value == "Music" else "Music"


def read_history() -> list[str]:
    time.sleep(0.5)  # stand-in for reading a file
    return ["intro.mp3", "theme.mp3"]


class DownloadsViewModel(nv.ViewModel):
    """The state and the logic of the downloads dialog."""

    def __init__(self, downloader: Downloader, library: Library, overlay: nv.OverlayProtocol) -> None:
        self._downloader = downloader
        self._overlay = overlay
        self.finished = nv.State(0)
        self.speed = nv.State(0)
        self.query = nv.State("")
        self.history = nv.State[list[str]]([])
        self._history_loaded = False
        self.while_active(self._listen)
        self.while_active(self._watch_speed)
        self.while_active(self._load_history)
        library.folder.subscribe(self._on_folder)
        library.failed.subscribe(self._on_failed)

    def _listen(self) -> Callable[[], None]:
        self.finished.value = self._downloader.count
        return self._downloader.on_progress(self.finished.set)

    async def _watch_speed(self) -> None:
        while True:
            self.speed.value = self._downloader.speed()
            await asyncio.sleep(1.0)

    async def _load_history(self) -> None:
        if self._history_loaded:
            return
        self.history.value = await asyncio.to_thread(read_history)
        self._history_loaded = True

    async def retry(self) -> None:
        await asyncio.sleep(1.0)  # stand-in for the retry
        self._overlay.snackbar("Retried")

    def _on_folder(self, folder: str) -> None:
        self.query.value = ""

    def _on_failed(self, name: str) -> None:
        self._overlay.snackbar(f"{name} failed")


class DownloadsDialog(nv.ComposableWidget, nv.OverlayAware[None]):
    def __init__(self, downloader: Downloader, library: Library) -> None:
        super().__init__()
        self._library = library
        self.vm = DownloadsViewModel(downloader, library, nv.Overlay.proxy(self))

    def build(self) -> nv.Widget:
        return nv.Card(
            width=400,
            child=nv.Column(
                padding=24,
                gap=12,
                children=[
                    nv.Text(self.vm.finished.map(lambda count: f"{count} file(s) downloaded")),
                    nv.Text(self.vm.speed.map(lambda speed: f"{speed} KB/s")),
                    nv.Text(self.vm.history.map(lambda names: f"{len(names)} earlier download(s)")),
                    nv.Text(self._library.folder.map(lambda folder: f"Saving to {folder}")),
                    nv.TextField(value=self.vm.query, label="Search", width="wt"),
                    nv.Row(
                        gap=8,
                        children=[
                            nv.Button(
                                "Switch folder", on_click=self._library.switch_folder, style=nv.ButtonStyle.outlined()
                            ),
                            nv.Button("Retry", on_click=self.vm.retry, style=nv.ButtonStyle.outlined()),
                            nv.Button(
                                "Close", on_click=lambda: self.overlay_handle.close(None), style=nv.ButtonStyle.text()
                            ),
                        ],
                    ),
                ],
            ),
        )


class HomeScreen(nv.ComposableWidget):
    """Keeps one dialog and shows it at each press; shows how many callbacks the downloader holds."""

    def __init__(self, downloader: Downloader, library: Library) -> None:
        super().__init__()
        self._downloader = downloader
        self._dialog = DownloadsDialog(downloader, library)

    def _open(self) -> None:
        nv.Overlay.of(self).dialog(self._dialog)

    def build(self) -> nv.Widget:
        return nv.Column(
            padding=24,
            gap=12,
            children=[
                nv.Text(self._downloader.listeners.map(lambda count: f"{count} callback(s) on the downloader")),
                nv.Button("Open downloads", on_click=self._open, style=nv.ButtonStyle.filled()),
            ],
        )


def _download_forever(downloader: Downloader, library: Library) -> None:
    """Stand-in for the downloads: every fourth file fails."""
    count = 0
    while True:
        time.sleep(2.0)
        count += 1
        if count % 4 == 0:
            library.failed.publish(f"file-{count}.mp3")
        else:
            downloader.finish_one()


def main() -> None:
    # Made in main(), so a save keeps them and the downloads go on.
    downloader = Downloader()
    library = Library()
    threading.Thread(target=_download_forever, args=(downloader, library), daemon=True).start()
    nv.App(
        nv.Window(content=lambda: HomeScreen(downloader, library), width=480, height=480, title="ViewModel")
    ).run()


if __name__ == "__main__":
    main()
