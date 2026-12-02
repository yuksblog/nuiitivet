import unittest
from unittest.mock import MagicMock, patch
import nuiitivet.material.icon as icon_module
from nuiitivet.material.selection_controls import Checkbox
from nuiitivet.material.icon import Icon
from nuiitivet.rendering.skia import skia_module


class TestCheckboxIconScaling(unittest.TestCase):
    def test_checkbox_scaling(self):
        if skia_module.get_skia(raise_if_missing=False) is None:
            self.skipTest("skia-python is required for this test")

        # Checkbox with weight width (simulated by passing large rect to paint)
        c = Checkbox()

        # Mock canvas
        canvas = MagicMock()

        # Paint with 100x100
        c.paint(canvas, 0, 0, 100, 100)

        found_large = False

        for call in canvas.drawRRect.call_args_list:
            rrect = call[0][0]  # skia.RRect
            rect = rrect.rect()  # skia.Rect
            w = rect.width()

            # If it scales (contain), it should draw close to 100x100.
            # icon_sz is approx 37.5 for 100x100 touch target
            if 30 <= w <= 50:
                found_large = True

        self.assertTrue(found_large, "Checkbox did not scale to fit allocated rect")

    def test_icon_scaling(self):
        if skia_module.get_skia(raise_if_missing=False) is None:
            self.skipTest("skia-python is required for this test")

        # Icon with weight width
        icon = Icon("home", size="wt")

        canvas = MagicMock()

        # The real skia stays: a stand-in module leaves a stand-in typeface in the process-wide caches.
        with patch.object(icon_module, "make_font", wraps=icon_module.make_font) as make_font:
            # Paint with 100x100
            icon.paint(canvas, 0, 0, 100, 100)

        sizes = [call.args[1] for call in make_font.call_args_list]
        self.assertTrue(any(size >= 90 for size in sizes), "Icon did not scale to fit allocated rect")

    def test_checkbox_hit_test_rect(self):
        c = Checkbox()
        canvas = MagicMock()
        # Paint with 100x100
        c.paint(canvas, 0, 0, 100, 100)

        self.assertEqual(c.last_rect, (0, 0, 100, 100), "Checkbox hit test rect should match allocated rect")


if __name__ == "__main__":
    unittest.main()
