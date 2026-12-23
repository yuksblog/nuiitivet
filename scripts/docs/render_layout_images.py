"""Render layout demo samples to PNG files under docs/assets.

Usage:
    uv run scripts/docs/render_layout_images.py

This loader imports each sample file by path and calls its `main(png=...)` function.
It also applies a window frame style to the generated images.

To render a new sample:
1. Ensure the sample has a `main(png_path: str)` function.
2. Add the (source_path, output_filename) tuple to the `SAMPLES` list below.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
import skia

ROOT = Path(__file__).resolve().parents[2]
ASSETS_DIR = ROOT / "docs" / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

# List of (source file relative to repo root, output png name)
SAMPLES = [
    ("samples/layout/alignment/container_alignment.py", "layout_alignment_container.png"),
    ("samples/layout/alignment/row_alignment.py", "layout_alignment_row.png"),
    ("samples/layout/alignment/row_cross_alignment.py", "layout_alignment_row_cross.png"),
    ("samples/layout/alignment/column_alignment.py", "layout_alignment_column.png"),
    ("samples/layout/alignment/column_cross_alignment.py", "layout_alignment_column_cross.png"),
    ("samples/layout/alignment/cross_aligned_widget.py", "layout_alignment_cross_aligned.png"),
    ("samples/layout/basics/basic_column.py", "layout_basics_column.png"),
    ("samples/layout/basics/basic_row.py", "layout_basics_row.png"),
    ("samples/layout/basics/row_column_combination.py", "layout_basics_form.png"),
    ("samples/layout/sizing/fixed_size.py", "layout_sizing_fixed.png"),
    ("samples/layout/sizing/auto_size.py", "layout_sizing_auto.png"),
    ("samples/layout/sizing/weight_width.py", "layout_sizing_fullwidth.png"),
    ("samples/layout/spacing/padding_demo.py", "layout_spacing_padding.png"),
    ("samples/layout/spacing/gap_demo.py", "layout_spacing_gap.png"),
    ("samples/layout/spacing/spacer_demo.py", "layout_spacing_spacer.png"),
    ("samples/layout/spacing/container_margin.py", "layout_spacing_container.png"),
    ("samples/layout/overflow/default_overflow.py", "layout_overflow_default.png"),
    ("samples/layout/overflow/clipped_content.py", "layout_overflow_clipped.png"),
    ("samples/layout/overflow/scrollable_list.py", "layout_overflow_scrollable.png"),
    ("samples/layout/grid/step1_grid.py", "layout_grid_step1.png"),
    ("samples/layout/grid/step2_span.py", "layout_grid_step2.png"),
    ("samples/layout/grid/step3_sizing.py", "layout_grid_step3.png"),
    # Step 4 は完成形(app_layout_grid.py)の画像を使うので、専用の生成はしない（または final と同じでよい）
    # app_layout_grid.py は layout_grid_final.png として生成
    ("samples/layout/grid/app_layout_grid.py", "layout_grid_final.png"),
    ("samples/layout/grid/named_areas_grid.py", "layout_grid_named.png"),
    ("samples/layout/extras/stack_demo.py", "layout_extras_stack.png"),
    ("samples/layout/extras/stack_item_demo.py", "layout_extras_stack_item.png"),
    ("samples/layout/extras/flow_minimal_demo.py", "layout_extras_flow.png"),
    ("samples/layout/extras/uniform_flow_minimal_demo.py", "layout_extras_uniform_flow.png"),
    ("samples/layout/extras/deck_demo.py", "layout_extras_deck.png"),
    ("samples/layout/extras/slot_demo.py", "layout_extras_slot.png"),
    ("samples/layout/extras/slot_message_demo.py", "layout_extras_slot_message.png"),
    ("samples/layout/extras/spacer_weight_demo.py", "layout_extras_spacer.png"),
    ("samples/layout/extras/container_demo.py", "layout_extras_container.png"),
    ("samples/layout/extras/collapsible.py", "layout_extras_collapsible.png"),
    # Adaptive (on_size_changed)
    ("samples/layout/adaptive/adaptive_toolbar.py", "layout_adaptive_toolbar.png"),
    # Advanced
    ("samples/layout/adaptive/scoped_size.py", "layout_adaptive_scoped_size.png"),
    ("samples/charts/raster_surface.py", "charts_raster_surface.png"),
    ("samples/charts/matplotlib_figure.py", "charts_matplotlib_figure.png"),
    # These three need seaborn, pandas, plotly and kaleido, which no dependency
    # group installs; without them the render fails and the image stays as it is.
    ("samples/charts/seaborn_chart.py", "charts_seaborn.png"),
    ("samples/charts/pandas_chart.py", "charts_pandas.png"),
    ("samples/charts/plotly_chart.py", "charts_plotly.png"),
    # Dialogs
    ("samples/overlay/dialogs/basic_usage.py", "dialogs_basic_usage.png"),
    ("samples/overlay/dialogs/custom_dialog.py", "dialogs_custom_dialog.png"),
    ("samples/overlay/dialogs/view_model_direct.py", "dialogs_view_model_direct.png"),
    ("samples/overlay/dialogs/view_model_intent.py", "dialogs_view_model_intent.png"),
    ("samples/overlay/dialogs/custom_intent.py", "dialogs_custom_intent.png"),
    ("samples/overlay/dialogs/window_filling.py", "dialogs_window_filling.png"),
    # Modifiers
    ("samples/modifiers/basic_usage.py", "modifier_basic.png"),
    ("samples/modifiers/decoration/background_border.py", "modifier_decoration_bg_border.png"),
    ("samples/modifiers/decoration/corner_radius_clip.py", "modifier_decoration_radius_clip.png"),
    ("samples/modifiers/decoration/shadow.py", "modifier_decoration_shadow.png"),
    ("samples/modifiers/interaction/clickable.py", "modifier_interaction_clickable.png"),
    ("samples/modifiers/interaction/hoverable.py", "modifier_interaction_hoverable.png"),
    ("samples/modifiers/interaction/cursor.py", "modifier_interaction_cursor.png"),
    ("samples/modifiers/interaction/cursor_state.py", "modifier_interaction_cursor_state.png"),
    ("samples/modifiers/interaction/focusable.py", "modifier_interaction_focusable.png"),
    (
        "samples/modifiers/interaction/block_focus_traversal.py",
        "modifier_interaction_block_focus_traversal.png",
    ),
    ("samples/modifiers/transform/opacity.py", "modifier_transform_opacity.png"),
    ("samples/modifiers/transform/rotate_scale.py", "modifier_transform_rotate_scale.png"),
    ("samples/modifiers/transform/translate.py", "modifier_transform_translate.png"),
    ("samples/modifiers/others/pop_guard.py", "modifier_others_pop_guard.png"),
    ("samples/modifiers/others/stick.py", "modifier_others_stick.png"),
    ("samples/modifiers/others/visible_static.py", "modifier_others_visible_static.png"),
    ("samples/modifiers/others/visible_animated.py", "modifier_others_visible_animated.png"),
    # Popup modifiers
    ("samples/modifiers/popup/popup_passthrough.py", "modifier_popup_passthrough.png"),
    ("samples/modifiers/popup/popup_menu.py", "modifier_popup_menu.png"),
    ("samples/modifiers/popup/tooltip_basic.py", "modifier_popup_tooltip.png"),
    ("samples/modifiers/popup/rich_tooltip_actions.py", "modifier_popup_rich_tooltip.png"),
    ("samples/modifiers/popup/context_menu_image.py", "modifier_popup_context_menu.png"),
    # Navigation
    ("samples/navigation/basic.py", "navigation_basic.png"),
    ("samples/navigation/transition.py", "navigation_transition.png"),
    ("samples/navigation/intent.py", "navigation_intent.png"),
    ("samples/navigation/nested.py", "navigation_sub.png"),
    # The intuitive grammar
    ("samples/intuitive_grammar/counter_card.py", "intuitive_grammar_counter_card.png"),
    # Window Chrome
    ("samples/window/chrome/os_chrome_default.py", "window_chrome_os_default.png"),
    ("samples/window/chrome/custom_chrome.py", "window_chrome_custom.png"),
    ("samples/window/chrome/no_chrome.py", "window_chrome_borderless.png"),
    # Material App
    ("samples/design-system/material_app/basic_usage.py", "material_app_basic_usage.png"),
    # Material Overlay
    ("samples/design-system/material_overlay/snackbar.py", "material_overlay_snackbar.png"),
    ("samples/design-system/material_overlay/snackbar_placement.py", "material_overlay_snackbar_placement.png"),
    ("samples/design-system/material_overlay/bottom_sheet.py", "material_overlay_bottom_sheet.png"),
    ("samples/design-system/material_overlay/side_sheet.py", "material_overlay_side_sheet.png"),
    ("samples/design-system/material_overlay/loading.py", "material_overlay_loading.png"),
    # Material Theme
    ("samples/design-system/material_theme/no_theme.py", "material_theme_no_theme.png"),
    ("samples/design-system/material_theme/seed_color.py", "material_theme_seed_color.png"),
    ("samples/design-system/material_theme/dark_mode.py", "material_theme_dark_mode.png"),
    ("samples/design-system/material_theme/form_factor.py", "material_theme_form_factor.png"),
    # Material Widgets
    ("samples/design-system/material_widgets/text.py", "material_widgets_text.png"),
    ("samples/design-system/material_widgets/icon.py", "material_widgets_icon.png"),
    ("samples/design-system/material_widgets/button.py", "material_widgets_button.png"),
    ("samples/design-system/material_widgets/toggle_button.py", "material_widgets_toggle_button.png"),
    ("samples/design-system/material_widgets/icon_button.py", "material_widgets_icon_button.png"),
    ("samples/design-system/material_widgets/fab.py", "material_widgets_fab.png"),
    ("samples/design-system/material_widgets/extended_fab.py", "material_widgets_extended_fab.png"),
    ("samples/design-system/material_widgets/fab_menu.py", "material_widgets_fab_menu.png"),
    ("samples/design-system/material_widgets/button_group.py", "material_widgets_button_group.png"),
    ("samples/design-system/material_widgets/split_button.py", "material_widgets_split_button.png"),
    ("samples/design-system/material_widgets/selection_controls.py", "material_widgets_selection_controls.png"),
    ("samples/design-system/material_widgets/slider.py", "material_widgets_slider.png"),
    ("samples/design-system/material_widgets/text_field.py", "material_widgets_text_field.png"),
    ("samples/design-system/material_widgets/dropdown_field.py", "material_widgets_dropdown_field.png"),
    ("samples/design-system/material_widgets/search_bar.py", "material_widgets_search_bar.png"),
    ("samples/design-system/material_widgets/card.py", "material_widgets_card.png"),
    ("samples/design-system/material_widgets/chip.py", "material_widgets_chip.png"),
    ("samples/design-system/material_widgets/badge.py", "material_widgets_badge.png"),
    ("samples/design-system/material_widgets/divider.py", "material_widgets_divider.png"),
    ("samples/design-system/material_widgets/list.py", "material_widgets_list.png"),
    ("samples/design-system/material_widgets/progress.py", "material_widgets_progress.png"),
    ("samples/design-system/material_widgets/navigation_rail.py", "material_widgets_navigation_rail.png"),
    ("samples/design-system/material_widgets/toolbar.py", "material_widgets_toolbar.png"),
    ("samples/design-system/material_widgets/menu.py", "material_widgets_menu.png"),
    ("samples/design-system/material_widgets/tooltip.py", "material_widgets_tooltip.png"),
    ("samples/design-system/material_widgets/standard_side_sheet.py", "material_widgets_standard_side_sheet.png"),
    ("samples/design-system/material_widgets/date_picker.py", "material_widgets_date_picker.png"),
    ("samples/design-system/material_widgets/docked_date_picker.py", "material_widgets_docked_date_picker.png"),
    ("samples/design-system/material_widgets/image.py", "material_widgets_image.png"),
    # Theme Extensions
    ("samples/design-system/theme_extensions/custom_widget.py", "theme_extensions_custom_widget.png"),
    ("samples/design-system/theme_extensions/custom_color_token.py", "theme_extensions_light_dark.png"),
]


def load_module_from_path(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, str(path))
    module = importlib.util.module_from_spec(spec)
    # Register in sys.modules so that @dataclass and other class machinery
    # can resolve the module by name (sys.modules.get(cls.__module__)).
    sys.modules[spec.name] = module
    loader = spec.loader
    assert loader is not None
    try:
        loader.exec_module(module)
    except Exception:
        sys.modules.pop(spec.name, None)
        raise
    return module


def extract_title(source_path: Path) -> str:
    """Extract window title from the source code.

    Looks for ``App``/``MaterialApp`` ``title=`` keyword argument first,
    then falls back to a human-readable form of the filename.
    """
    try:
        content = source_path.read_text(encoding="utf-8")
        match = re.search(r'\btitle=["\']([^"\']+)["\']', content)
        if match:
            return match.group(1)
    except Exception:
        pass

    # Fallback to readable filename
    name = source_path.stem.replace("_", " ").title()
    return name


def apply_window_frame(image_path: Path, title: str):
    """Add a macOS-like window frame and shadow to the image using Skia."""
    image = skia.Image.open(str(image_path))
    if image is None:
        print(f"Warning: Could not open {image_path} for framing")
        return

    content_width = image.width()
    content_height = image.height()

    # Window Style Config
    title_bar_height = 28
    shadow_radius = 24
    shadow_offset_y = 12
    corner_radius = 10
    padding = shadow_radius  # Space for shadow

    # Colors (macOS-like dark title bar)
    title_bar_bg_top = skia.Color(52, 52, 54, 255)
    title_bar_bg_bottom = skia.Color(42, 42, 44, 255)
    title_text = skia.Color(242, 242, 247, 235)
    title_bar_border = skia.Color(242, 242, 247, 70)
    body_border = skia.Color(60, 60, 67, 60)
    window_outer_border = skia.Color(0, 0, 0, 60)
    window_inner_highlight = skia.Color(255, 255, 255, 18)

    # Total dimensions
    total_width = content_width + padding * 2
    total_height = content_height + title_bar_height + padding * 2

    surface = skia.Surface(total_width, total_height)
    canvas = surface.getCanvas()

    # Clear transparent
    canvas.clear(skia.Color4f(0, 0, 0, 0))

    # Defines
    window_rect = skia.Rect.MakeXYWH(padding, padding, content_width, content_height + title_bar_height)

    # 1. Draw Shadow (two-layer, closer to macOS)
    shadow_rect_far = skia.Rect.MakeXYWH(
        padding,
        padding + shadow_offset_y * 0.55,
        content_width,
        content_height + title_bar_height,
    )
    shadow_paint_far = skia.Paint(
        Color=skia.Color(0, 0, 0, 28),
        AntiAlias=True,
    )
    shadow_paint_far.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, shadow_radius / 1.2))
    canvas.drawRRect(
        skia.RRect.MakeRectXY(shadow_rect_far, corner_radius, corner_radius),
        shadow_paint_far,
    )

    shadow_rect_near = skia.Rect.MakeXYWH(
        padding,
        padding + shadow_offset_y * 0.20,
        content_width,
        content_height + title_bar_height,
    )
    shadow_paint_near = skia.Paint(
        Color=skia.Color(0, 0, 0, 52),
        AntiAlias=True,
    )
    shadow_paint_near.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, shadow_radius / 4.0))
    canvas.drawRRect(
        skia.RRect.MakeRectXY(shadow_rect_near, corner_radius, corner_radius),
        shadow_paint_near,
    )

    # 2. Draw Window Background (White)
    bg_paint = skia.Paint(
        Color=skia.Color(255, 255, 255, 255),
        AntiAlias=True,
    )
    rrect = skia.RRect.MakeRectXY(window_rect, corner_radius, corner_radius)
    canvas.drawRRect(rrect, bg_paint)

    # Window border (outer + subtle inner highlight)
    outer_border_paint = skia.Paint(Color=window_outer_border, StrokeWidth=1, AntiAlias=True)
    outer_border_paint.setStyle(skia.Paint.kStroke_Style)
    canvas.drawRRect(rrect, outer_border_paint)

    inner_rect = skia.Rect.MakeXYWH(
        padding + 0.5,
        padding + 0.5,
        content_width - 1,
        content_height + title_bar_height - 1,
    )
    inner_rrect = skia.RRect.MakeRectXY(inner_rect, corner_radius - 0.5, corner_radius - 0.5)
    inner_border_paint = skia.Paint(Color=window_inner_highlight, StrokeWidth=1, AntiAlias=True)
    inner_border_paint.setStyle(skia.Paint.kStroke_Style)
    canvas.drawRRect(inner_rrect, inner_border_paint)

    # 3. Draw Title Bar Background
    canvas.save()
    canvas.clipRRect(rrect, True)

    title_bar_rect = skia.Rect.MakeXYWH(padding, padding, content_width, title_bar_height)
    header_paint = skia.Paint(AntiAlias=True)
    header_paint.setShader(
        skia.GradientShader.MakeLinear(
            [
                skia.Point(padding, padding),
                skia.Point(padding, padding + title_bar_height),
            ],
            [title_bar_bg_top, title_bar_bg_bottom],
            None,
            skia.TileMode.kClamp,
        )
    )
    canvas.drawRect(title_bar_rect, header_paint)

    # Title bar border (including separator line)
    title_border_paint = skia.Paint(Color=title_bar_border, StrokeWidth=1, AntiAlias=True)
    title_border_paint.setStyle(skia.Paint.kStroke_Style)
    canvas.drawRect(title_bar_rect, title_border_paint)
    canvas.drawLine(
        padding,
        padding + title_bar_height,
        padding + content_width,
        padding + title_bar_height,
        title_border_paint,
    )

    # 4. Draw Traffic Lights
    button_y = padding + title_bar_height / 2
    start_x = padding + 15
    gap = 18
    colors = [
        skia.Color(255, 95, 87),
        skia.Color(255, 189, 46),
        skia.Color(110, 110, 115),  # Disabled green
    ]
    border_colors = [
        skia.Color(224, 72, 62),
        skia.Color(224, 169, 41),
        skia.Color(84, 84, 88),
    ]

    for i, color in enumerate(colors):
        # Fill
        button_paint = skia.Paint(Color=color, AntiAlias=True)
        cx = start_x + i * gap
        canvas.drawCircle(cx, button_y, 5.5, button_paint)

        # Border
        stroke_paint = skia.Paint(
            Color=border_colors[i], AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=0.5
        )
        canvas.drawCircle(cx, button_y, 5.5, stroke_paint)

    # 5. Draw Title Text
    title_typeface = skia.Typeface.MakeFromName("SF Pro Text", skia.FontStyle.Normal())
    font = skia.Font(title_typeface, 12)
    text_paint = skia.Paint(Color=title_text, AntiAlias=True)
    text_width = font.measureText(title)
    text_x = padding + (content_width - text_width) / 2
    text_y = padding + title_bar_height / 2 + 4

    blob = skia.TextBlob.MakeFromText(title, font)
    if blob:
        canvas.drawTextBlob(blob, text_x, text_y, text_paint)

    canvas.restore()  # Unclip

    # 6. Draw Content Image (clip bottom corners)
    body_x = padding
    body_y = padding + title_bar_height
    body_w = content_width
    body_h = content_height
    r = float(corner_radius)
    x0 = float(body_x)
    y0 = float(body_y)
    x1 = float(body_x + body_w)
    y1 = float(body_y + body_h)

    body_clip_path = skia.Path()
    body_clip_path.moveTo(x0, y0)
    body_clip_path.lineTo(x1, y0)
    body_clip_path.lineTo(x1, y1 - r)
    body_clip_path.quadTo(x1, y1, x1 - r, y1)
    body_clip_path.lineTo(x0 + r, y1)
    body_clip_path.quadTo(x0, y1, x0, y1 - r)
    body_clip_path.close()

    canvas.save()
    canvas.clipPath(body_clip_path, True)
    canvas.drawImage(image, body_x, body_y)
    canvas.restore()

    # 7. Body border (bottom corners rounded like the window)
    body_border_paint = skia.Paint(Color=body_border, StrokeWidth=1, AntiAlias=True)
    body_border_paint.setStyle(skia.Paint.kStroke_Style)

    body_path = skia.Path()
    y0 = float(body_y) + 0.5
    body_path.moveTo(x0, y0)
    body_path.lineTo(x0, y1 - r)
    body_path.quadTo(x0, y1, x0 + r, y1)
    body_path.lineTo(x1 - r, y1)
    body_path.quadTo(x1, y1, x1, y1 - r)
    body_path.lineTo(x1, y0)
    canvas.drawPath(body_path, body_border_paint)

    # Overwrite original
    image = surface.makeImageSnapshot()
    image.save(str(image_path), skia.kPNG)


def render_all():
    failures = []
    for src, out_name in SAMPLES:
        src_path = ROOT / src
        out_path = ASSETS_DIR / out_name
        print(f"Rendering {src} -> {out_path}")
        try:
            mod = load_module_from_path(src_path)
            if hasattr(mod, "main"):
                # 1. Render raw content
                mod.main(str(out_path))

                # 2. Extract title
                title = extract_title(src_path)

                # 3. Apply window frame (skip if sample opts out)
                if not getattr(mod, "SKIP_WINDOW_FRAME", False):
                    apply_window_frame(out_path, title)
                    print(f"Framed {out_path} with title '{title}'")
                else:
                    print(f"Rendered {out_path} (no frame)")
            else:
                raise RuntimeError("module has no main()")
        except Exception as e:
            print(f"Failed {src}: {e}")
            failures.append((src, str(e)))
    if failures:
        print("Some renders failed:")
        for s, err in failures:
            print(s, err)
    else:
        print("All renders completed.")


if __name__ == "__main__":
    render_all()
