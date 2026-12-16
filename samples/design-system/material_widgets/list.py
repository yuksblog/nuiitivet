"""Material Widgets - ListGroup and ListItem."""

from __future__ import annotations

import nuiitivet.material as nv

FILES = [("report.pdf", "1.2 MB"), ("budget.xlsx", "48 KB"), ("notes.txt", "2 KB")]
STEPS = [("crop", "Crop", 12), ("blur_on", "Blur", 3), ("tune", "Adjust", 7)]


class ListDemo(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.ringtone = nv.State[str | None]("chime")
        self.checked = nv.State(frozenset({"report.pdf"}))
        self.opened = nv.State("Nothing opened yet")
        self.more_sounds = nv.State(True)
        self.step = nv.State[str | None]("blur_on")

    def build(self) -> nv.Widget:
        return nv.Column(
            [
                nv.Row([self._settings(), self._ringtones(), self._files(), self._steps()], gap=24, width="wt"),
                nv.Text(self.opened),
            ],
            gap=16,
            padding=24,
            width="wt",
            height="wt",
        ).modifier(nv.background(nv.ColorRole.SURFACE_CONTAINER))

    def _settings(self) -> nv.Widget:
        return nv.ListGroup(
            [
                nv.ListItem(
                    "Wi-Fi",
                    supporting_text="Home network",
                    leading_icon="wifi",
                    trailing_icon="chevron_right",
                    on_click=lambda: self._open("Wi-Fi"),
                ),
                nv.ListItem(
                    "Alex Morgan",
                    overline="Account",
                    supporting_text="alex@example.com",
                    leading_avatar="AM",
                    actions=[nv.IconButton("edit", on_click=lambda: self._open("Edit account"))],
                    on_click=lambda: self._open("Account"),
                ),
                nv.ListItem("Version", trailing_text="1.2.3"),
            ],
            style=nv.ListStyle.segmented(),
        )

    def _ringtones(self) -> nv.Widget:
        return nv.ListGroup(
            [
                nv.ListItem("Chime", value="chime"),
                nv.ListItem("Marimba", value="marimba"),
                nv.ListItem("Silent", value="silent", disabled=True),
                nv.ExpandableListItem(
                    "More sounds",
                    [nv.ListItem("Bell", value="bell"), nv.ListItem("Harp", value="harp")],
                    expanded=self.more_sounds,
                ),
            ],
            selection=nv.SingleSelection(self.ringtone),
            style=nv.ListStyle.standard("inset"),
        )

    def _files(self) -> nv.Widget:
        return nv.ListGroup.builder(
            FILES,
            lambda file, index: nv.ListItem(file[0], trailing_text=file[1], value=file[0]),
            # A wide file list keeps the checkbox near the name.
            selection=nv.MultiSelection(self.checked, side="leading"),
        )

    def _steps(self) -> nv.Widget:
        return nv.ListGroup.builder(
            STEPS,
            lambda step, index: nv.ListItem(step[1], leading_icon=step[0], trailing_text=f"({step[2]})", value=step[0]),
            # The list of a list-detail screen: the chosen row stays highlighted, with no radio button.
            selection=nv.SingleSelection(self.step, control=None),
            width=160,
        )

    def _open(self, name: str) -> None:
        self.opened.value = f"Opened: {name}"


def build_root() -> nv.Widget:
    return ListDemo()


def main(png_path: str = "") -> None:
    app = nv.App(nv.Window(content=build_root, title="List", width=1160, height=420))
    if png_path:
        app.render_to_png(png_path)
    else:
        app.run()


if __name__ == "__main__":
    main()
