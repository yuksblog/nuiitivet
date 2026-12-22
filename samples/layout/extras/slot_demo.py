import nuiitivet.material as nv

FILES = ["photo.png", "notes.txt", "song.mp3"]


def settings_panel(name: str) -> nv.Widget:
    if name.endswith(".png"):
        rows = [nv.Text("Resolution: 1920 x 1080"), nv.Text("Color profile: sRGB")]
    elif name.endswith(".txt"):
        rows = [nv.Text("Encoding: UTF-8"), nv.Text("Line endings: LF")]
    else:
        rows = [nv.Text("Bitrate: 320 kbps"), nv.Text("Length: 3:12")]
    return nv.Card(
        nv.Column([nv.Text(name, type_scale=nv.TypeScale.TITLE_MEDIUM), *rows], gap=8),
        padding=16,
        width="wt",
        style=nv.CardStyle.outlined(),
    )


class SlotDemo(nv.ComposableWidget):
    selected: nv.State[str | None] = nv.State("photo.png")

    def build(self) -> nv.Widget:
        files = nv.Column(
            gap=8,
            children=[
                nv.Button(name, on_click=lambda name=name: self.selected.set(name), style=nv.ButtonStyle.text())
                for name in FILES
            ],
        )
        panel = nv.Slot(
            self.selected,
            lambda name: settings_panel(name) if name is not None else None,
            transition=nv.FadeIn(duration=0.2),
            width="wt",
        )
        return nv.Row(gap=16, padding=16, width="wt", children=[files, panel])


def build_root() -> nv.Widget:
    return SlotDemo()


def main(png: str = ""):
    app = nv.App(nv.Window(content=build_root, title="nv.Slot Demo", width=520, height=240))
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
