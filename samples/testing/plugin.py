"""The pytest plugin

Demonstrates:
- A list of downloads that follows the filter once the typing pauses (a debounce)
- A download that finishes on a worker thread and writes its status there

tests/testing/test_guide_plugin.py fires both with the harness clock.
"""

import threading
import time

import nuiitivet.material as nv

FILES = ["report.pdf", "photo.png", "reply.txt"]


def files_matching(text: str) -> list[str]:
    """The downloads whose name holds the filter's text."""
    return [name for name in FILES if text in name]


def download(name: str, status: nv.State[str]) -> None:
    """Download one file, on a worker thread."""
    time.sleep(0.1)  # stand-in for downloading the file
    status.value = f"{name} finished"  # on the worker thread


query = nv.State("")
shown = query.debounce(0.3).map(files_matching)
status = nv.State("Nothing downloaded")


def start_download() -> None:
    threading.Thread(target=download, args=("report.pdf", status), daemon=True).start()


def build_root() -> nv.Widget:
    return nv.Column(
        padding=24,
        gap=12,
        children=[
            nv.TextField(value=query, label="Filter", key="filter"),
            nv.Text(shown.map(lambda names: ", ".join(names) or "No match"), key="files"),
            nv.Button(
                "Download report.pdf",
                on_click=start_download,
                style=nv.ButtonStyle.filled(),
                key="download",
            ),
            nv.Text(status, key="status"),
        ],
    )


def main() -> None:
    nv.App(nv.Window(content=build_root, width=420, height=260, title="The pytest plugin")).run()


if __name__ == "__main__":
    main()
