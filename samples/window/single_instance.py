"""Single instance: a second launch opens its files in the window already open

Demonstrates:
- app.request_single_instance_lock() before app.run(), exiting when another instance holds it
- on_second_instance receiving the later launch's argv and working directory
- Resolving the launch's file arguments against that directory, then showing the window

Run it with a file name, then again with another one from any folder:
    python samples/window/single_instance.py notes.txt
    python samples/window/single_instance.py todo.txt
The second launch exits, and todo.txt joins the list in the first window.
"""

import sys
from pathlib import Path

import nuiitivet.material as nv

opened: nv.State[tuple[str, ...]] = nv.State(())


def open_files(names: list[str], cwd: str) -> None:
    paths = tuple(str(Path(cwd, name)) for name in names)
    opened.value = opened.value + paths


def build_root() -> nv.Widget:
    return nv.Column(
        padding=24,
        gap=12,
        children=[
            nv.Text("Opened files"),
            nv.Text(opened.map(lambda paths: "\n".join(paths) or "None yet"), key="opened"),
        ],
    )


def main() -> None:
    window = nv.Window(content=build_root, title="Single instance", width=640, height=320)
    app = nv.App(window)

    def on_second_instance(argv: list[str], cwd: str) -> None:
        open_files(argv[1:], cwd)
        window.show()

    if not app.request_single_instance_lock("nuiitivet-single-instance-sample", on_second_instance=on_second_instance):
        sys.exit(0)
    open_files(sys.argv[1:], str(Path.cwd()))
    app.run()


if __name__ == "__main__":
    main()
