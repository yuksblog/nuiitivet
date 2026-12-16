"""Material Widgets - DropdownField.

A settings form: a text field and two dropdown fields line up in one column.
A click on a dropdown, or Enter, Space or an arrow key while it has the focus,
opens a menu of its options; picking one writes the State and closes it.
"""

from __future__ import annotations

from enum import Enum

import nuiitivet.material as nv


class Rule(Enum):
    LINEAR = "linear"
    STEP = "step"
    SMOOTH = "smooth"


RULES = [
    nv.DropdownOption("Linear", Rule.LINEAR),
    nv.DropdownOption("Step", Rule.STEP),
    nv.DropdownOption("Smooth", Rule.SMOOTH),
]

UNITS = [
    nv.DropdownOption("Millimetres", "mm"),
    nv.DropdownOption("Inches", "in"),
]


def build_root() -> nv.Widget:
    rule: nv.State[Rule | None] = nv.State(Rule.STEP)
    unit: nv.State[str | None] = nv.State(None)
    return nv.Container(
        padding=24,
        child=nv.Column(
            gap=16,
            cross_alignment="start",
            children=[
                nv.TextField("Plate A", label="Name", width=280, style=nv.TextFieldStyle.outlined()),
                nv.DropdownField(
                    RULES,
                    value=rule,
                    label="Interpolation",
                    width=280,
                    style=nv.DropdownFieldStyle.outlined(),
                    key="rule",
                ),
                nv.DropdownField(
                    UNITS,
                    value=unit,
                    label="Units",
                    width=280,
                    style=nv.DropdownFieldStyle.outlined(),
                    key="unit",
                ),
                nv.Text(rule.combine(unit).compute(lambda r, u: f"Chosen: {r.value if r else '-'}, {u or '-'}")),
            ],
        ),
    )


def main(png_path: str = "") -> None:
    app = nv.App(nv.Window(content=build_root, title="DropdownField", width=400, height=280))
    if png_path:
        app.render_to_png(png_path)
    else:
        app.run()


if __name__ == "__main__":
    main()
