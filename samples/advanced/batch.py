"""batch()

Demonstrates:
- writes after an await in an async handler, grouped with no code
- writes on a worker thread, grouped with batch()
- a subscriber that saves the total, which runs once per group
"""

import asyncio
import threading
import time

import nuiitivet.material as nv


async def fetch_order() -> tuple[int, int]:
    await asyncio.sleep(0.3)  # stand-in for a request
    return 120, 3


def compute_new_order() -> tuple[int, int]:
    time.sleep(0.3)  # stand-in for a long computation
    return 90, 5


class Order(nv.ComposableWidget):
    """A price and a quantity; the total derived from them is saved on each change."""

    def __init__(self) -> None:
        super().__init__()
        self.price = nv.State(100)
        self.quantity = nv.State(2)
        self.total = self.price.combine(self.quantity).compute(lambda p, q: p * q)
        self.saved: nv.State[tuple[int, ...]] = nv.State(())
        self.total.subscribe(self.save)

    def save(self, total: int) -> None:
        self.saved.value = (*self.saved.value, total)  # stand-in for writing to a file

    async def reload(self) -> None:
        price, quantity = await fetch_order()  # stand-in for a request
        # Grouped for you: an async handler's writes between two awaits are one change.
        self.price.value = price
        self.quantity.value = quantity

    def reprice(self) -> None:
        def work() -> None:
            price, quantity = compute_new_order()  # stand-in for a long computation
            with nv.batch():  # on the worker thread
                self.price.value = price
                self.quantity.value = quantity

        threading.Thread(target=work, daemon=True).start()

    def build(self) -> nv.Widget:
        return nv.Column(
            gap=16,
            padding=24,
            children=[
                nv.Text(self.price.map(lambda p: f"Price: {p}"), key="price"),
                nv.Text(self.quantity.map(lambda q: f"Quantity: {q}"), key="quantity"),
                nv.Text(self.total.map(lambda t: f"Total: {t}"), key="total"),
                nv.Text(self.saved.map(lambda s: "Saved: " + ", ".join(map(str, s))), key="saved"),
                nv.Row(
                    gap=12,
                    children=[
                        nv.Button("Reload", on_click=self.reload, key="reload", style=nv.ButtonStyle.filled()),
                        nv.Button("Reprice", on_click=self.reprice, key="reprice", style=nv.ButtonStyle.outlined()),
                    ],
                ),
            ],
        )


def build_root() -> nv.Widget:
    return Order()


def main(png_path: str = "") -> None:
    app = nv.App(nv.Window(content=build_root, title="batch()", width=400))
    if png_path:
        app.render_to_png(png_path)
        print(f"Rendered {png_path}")
        return
    app.run()


if __name__ == "__main__":
    main()
