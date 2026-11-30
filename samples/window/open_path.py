"""Desktop.open: open a file in its default app, a folder in the file manager

Demonstrates:
- nv.Desktop.open(file) opening a saved report in the OS default app
- nv.Desktop.open(folder) from an icon button next to the path it opens
- Catching FileNotFoundError when the path is gone, to show a snackbar
"""

import tempfile
from pathlib import Path

import nuiitivet.material as nv

EXPORT_DIR = Path(tempfile.gettempdir()) / "nuiitivet-exports"


class Exports(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.status = nv.State("Export a report, then open it")

    def build(self) -> nv.Widget:
        return nv.Column(
            padding=24,
            gap=12,
            children=[
                nv.Row(
                    gap=8,
                    cross_alignment="center",
                    children=[
                        nv.Text(str(EXPORT_DIR)),
                        nv.IconButton("folder_open", on_click=self._open_folder, key="open_folder"),
                    ],
                ),
                nv.Row(
                    gap=8,
                    children=[
                        nv.Button("Export report", on_click=self._export, key="export"),
                        nv.Button("Open report", on_click=self._open_report, key="open_report"),
                    ],
                ),
                nv.Text(self.status, key="status"),
            ],
        )

    def _export(self) -> None:
        EXPORT_DIR.mkdir(exist_ok=True)
        (EXPORT_DIR / "report.txt").write_text("1,000 rows written\n")
        self.status.value = "Exported report.txt"

    def _open_folder(self) -> None:
        self._open(EXPORT_DIR)

    def _open_report(self) -> None:
        self._open(EXPORT_DIR / "report.txt")

    def _open(self, path: Path) -> None:
        try:
            nv.Desktop.open(path)
        except FileNotFoundError:
            nv.Overlay.of(self).snackbar(f"{path.name} does not exist yet")


def build_root() -> nv.Widget:
    return Exports()


def main() -> None:
    nv.App(nv.Window(content=build_root, title="Open files and folders")).run()


if __name__ == "__main__":
    main()
