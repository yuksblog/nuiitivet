"""The catalog of the keep-alive demo.

``app.py`` loads it once in ``main()``. Edit ``search`` and save: the next
search runs the new code on the same catalog.
"""

import time


class Catalog:
    """A list of products that is slow to load."""

    def __init__(self) -> None:
        time.sleep(1.0)  # stand-in for reading a large file
        self.loaded_at = time.strftime("%H:%M:%S")
        self.products = ["Kettle", "Teapot", "Tea strainer", "Coffee mill"]

    def search(self, word: str) -> list[str]:
        return [name for name in self.products if word.lower() in name.lower()]
