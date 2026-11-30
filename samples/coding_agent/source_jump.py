"""Source jump demo: a widget built directly, and one built in a helper.

Run under the dev runner::

    python -m nuiitivet.dev run samples/coding_agent/source_jump.py

Hold ``Ctrl+Shift`` (``Cmd+Shift`` on macOS) and click a widget. A click on
"Settings" opens its line in ``build_root``. A click on "Profile" lists two
lines: the one in ``card`` and the one in ``build_root`` that calls it.

``main`` also accepts a ``png`` path so the sample harness can render it offscreen.
"""

import nuiitivet.material as nv


def card(title: str) -> nv.Widget:
    return nv.Card(nv.Text(title), padding=16)


def build_root() -> nv.Widget:
    return nv.Column(
        padding=24,
        gap=16,
        children=[
            nv.Text("Settings"),  # built directly
            card("Profile"),  # built in a helper
        ],
    )


def main(png: str = ""):
    app = nv.App(nv.Window(content=build_root, title="Source jump", width=360, height=240))
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
