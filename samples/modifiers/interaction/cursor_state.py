import nuiitivet.material as nv

SIZE = 200
CORNER = 40


def build_root() -> nv.Widget:
    # the cursor over the frame
    shape = nv.State(nv.MouseCursor.MOVE)

    def on_move(e: nv.PointerEvent) -> None:
        left, right = e.local_x < CORNER, e.local_x >= SIZE - CORNER
        top, bottom = e.local_y < CORNER, e.local_y >= SIZE - CORNER
        if (left and top) or (right and bottom):
            shape.value = nv.MouseCursor.RESIZE_UP_LEFT_DOWN_RIGHT
        elif (right and top) or (left and bottom):
            shape.value = nv.MouseCursor.RESIZE_UP_RIGHT_DOWN_LEFT
        else:
            shape.value = nv.MouseCursor.MOVE

    frame = nv.Container(
        width=SIZE,
        height=SIZE,
        alignment="center",
        child=nv.Text("Point at a corner"),
    ).modifier(
        nv.background("#E3F2FD")
        | nv.border("#1976D2", width=2)
        | nv.cursor(shape)
        | nv.pointer_input(on_move=on_move)
    )

    return nv.Container(padding=32, child=frame)


def main(png: str = ""):
    app = nv.App(nv.Window(content=build_root, title="Cursor From a State", width=264, height=264))
    if png:
        app.render_to_png(png)
        print(f"Rendered {png}")
        return
    app.run()


if __name__ == "__main__":
    main()
