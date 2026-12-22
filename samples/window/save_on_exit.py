"""Save on exit: the app saves its settings once, as it exits

Demonstrates:
- App(on_exit=...) saving a value the window changed
- The value loaded again at the next launch

Run it, press "Add one" a few times, close the window, and run it again:
    python samples/window/save_on_exit.py
The count starts where it stopped. Under python -m nuiitivet.dev run the app
saves at exit too, and a hot reload saves nothing.
"""

import json
import tempfile
from pathlib import Path

import nuiitivet.material as nv

SETTINGS_FILE = Path(tempfile.gettempdir()) / "nuiitivet-save-on-exit.json"


def load_count() -> int:
    try:
        return int(json.loads(SETTINGS_FILE.read_text())["count"])
    except (OSError, ValueError, KeyError):
        return 0


def save_count(count: int) -> None:
    SETTINGS_FILE.write_text(json.dumps({"count": count}))
    print(f"Saved count {count} to {SETTINGS_FILE}")


class Counter(nv.ComposableWidget):
    def __init__(self, count: nv.State[int]) -> None:
        super().__init__()
        self.count = count

    def _add_one(self) -> None:
        self.count.value += 1

    def build(self) -> nv.Widget:
        return nv.Column(
            children=[
                nv.Text(self.count.map(lambda n: f"Count: {n}"), type_scale=nv.TypeScale.TITLE_MEDIUM),
                nv.Button("Add one", on_click=self._add_one),
            ],
            gap=12,
            padding=24,
        )


def main(png: str = "") -> None:
    count = nv.State(load_count())
    app = nv.App(
        nv.Window(content=lambda: Counter(count), title="Save on exit", width=360, height=180),
        on_exit=lambda: save_count(count.value),
    )
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
