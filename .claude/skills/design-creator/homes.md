# Homes

The design doc each module is drawn in as a box of its own. A module not
listed has no home: other pages draw it only as an endpoint. `-` is a
module decided to have none. A package row homes every module under it
that has no row of its own. "also claimed by" names the pages still in
the older form that draw the module as a box of their own; each redraws it
as an endpoint when it is rewritten to the skill.

The concept pages, whose diagrams may draw no module homed on them:

- CONCURRENCY_MODEL
- ERROR_HANDLING
- UI_SCALE

| Module | Home | Note |
| --- | --- | --- |
| `_interaction/action.py` | DEV_BRIDGE |  |
| `_interaction/perception.py` | DEV_BRIDGE |  |
| `animation/animatable.py` | ANIMATION_SYSTEM |  |
| `animation/converter.py` | ANIMATION_SYSTEM |  |
| `animation/interpolate.py` | ANIMATION_SYSTEM |  |
| `animation/motion.py` | ANIMATION_SYSTEM |  |
| `animation/transition_definition.py` | ANIMATION_SYSTEM |  |
| `animation/transition_pattern.py` | ANIMATION_SYSTEM |  |
| `backends/pyglet/accessibility.py` | ACCESSIBILITY |  |
| `backends/pyglet/accessibility_linux.py` | ACCESSIBILITY |  |
| `backends/pyglet/accessibility_macos.py` | ACCESSIBILITY |  |
| `backends/pyglet/accessibility_windows.py` | ACCESSIBILITY |  |
| `backends/pyglet/event_loop.py` | RENDERING_PIPELINE |  |
| `backends/pyglet/first_mouse_macos.py` | - |  |
| `backends/pyglet/gpu_frame.py` | RENDERING_PIPELINE | also claimed by DEV_MODES, UI_SCALE |
| `backends/pyglet/ime/linux.py` | TEXT_EDITING |  |
| `backends/pyglet/ime/macos.py` | TEXT_EDITING | also claimed by UI_SCALE |
| `backends/pyglet/ime/windows.py` | TEXT_EDITING | also claimed by UI_SCALE |
| `backends/pyglet/mouse_cursor_macos.py` | - |  |
| `backends/pyglet/runner.py` | APP_WINDOW | also claimed by DEV_MODES, TRAY_ICON, UI_SCALE |
| `backends/pyglet/text_commands_macos.py` | TEXT_EDITING |  |
| `backends/pyglet/window_placement.py` | APP_WINDOW |  |
| `backends/web/clock.py` | WEB_TARGET |  |
| `backends/web/input.py` | WEB_TARGET |  |
| `backends/web/runner.py` | WEB_TARGET | also claimed by UI_SCALE |
| `backends/web/skia.py` | WEB_TARGET |  |
| `backends/web/worker.py` | WEB_TARGET |  |
| `common/call_probe.py` | DEV_BRIDGE |  |
| `common/logging_once.py` | ERROR_HANDLING |  |
| `dev/__main__.py` | - | also claimed by DEV_BRIDGE, DEV_MODES, HOT_RELOAD |
| `dev/action.py` | DEV_BRIDGE |  |
| `dev/action_overlay.py` | DEV_BRIDGE |  |
| `dev/align.py` | DEV_MODES |  |
| `dev/bridge.py` | DEV_BRIDGE |  |
| `dev/client.py` | DEV_BRIDGE |  |
| `dev/comment_mode.py` | DEV_MODES |  |
| `dev/comment_overlay.py` | DEV_MODES |  |
| `dev/comments.py` | DEV_MODES |  |
| `dev/controller.py` | HOT_RELOAD |  |
| `dev/editor.py` | DEV_MODES |  |
| `dev/error_overlay.py` | HOT_RELOAD |  |
| `dev/fold.py` | HOT_RELOAD |  |
| `dev/gesture.py` | DEV_MODES |  |
| `dev/hud.py` | DEV_MODES |  |
| `dev/inline_field.py` | DEV_MODES |  |
| `dev/interaction.py` | DEV_BRIDGE | also claimed by DEV_MODES |
| `dev/journal.py` | DEV_BRIDGE | also claimed by HOT_RELOAD |
| `dev/landing.py` | DEV_MODES |  |
| `dev/layout_edit_mode.py` | DEV_MODES |  |
| `dev/layout_edit_overlay.py` | DEV_MODES |  |
| `dev/loader.py` | HOT_RELOAD | also claimed by DEV_BRIDGE |
| `dev/mcp_server.py` | DEV_BRIDGE |  |
| `dev/navigation_snapshot.py` | HOT_RELOAD |  |
| `dev/overlay_snapshot.py` | HOT_RELOAD |  |
| `dev/patcher.py` | HOT_RELOAD |  |
| `dev/presets.py` | DEV_MODES |  |
| `dev/profiling.py` | DEV_BRIDGE |  |
| `dev/reloader.py` | HOT_RELOAD |  |
| `dev/reorder.py` | DEV_MODES |  |
| `dev/restart.py` | HOT_RELOAD |  |
| `dev/runtime_capture.py` | DEV_BRIDGE |  |
| `dev/runtime_journal.py` | DEV_BRIDGE |  |
| `dev/session.py` | HOT_RELOAD | also claimed by DEV_BRIDGE |
| `dev/slow_calls.py` | DEV_BRIDGE |  |
| `dev/snapshot.py` | HOT_RELOAD |  |
| `dev/source.py` | DEV_MODES |  |
| `dev/source_edit.py` | DEV_MODES |  |
| `dev/source_jump.py` | DEV_MODES |  |
| `dev/spacing.py` | DEV_MODES |  |
| `dev/startup_calls.py` | HOT_RELOAD |  |
| `dev/toolbar.py` | DEV_MODES |  |
| `dev/watcher.py` | HOT_RELOAD |  |
| `input/codes.py` | KEYBOARD_SHORTCUTS |  |
| `input/pointer.py` | - |  |
| `input/shortcut.py` | KEYBOARD_SHORTCUTS |  |
| `layout/alignment.py` | LAYOUT |  |
| `layout/collapsible.py` | LAYOUT |  |
| `layout/column.py` | LAYOUT |  |
| `layout/container.py` | LAYOUT |  |
| `layout/cross_aligned.py` | LAYOUT |  |
| `layout/deck.py` | LAYOUT |  |
| `layout/flow.py` | LAYOUT |  |
| `layout/for_each.py` | LAYOUT |  |
| `layout/gap.py` | - |  |
| `layout/geometry.py` | GEOMETRY |  |
| `layout/grid.py` | LAYOUT |  |
| `layout/layout_engine.py` | RENDERING_PIPELINE |  |
| `layout/layout_utils.py` | RENDERING_PIPELINE |  |
| `layout/lazy.py` | LAYOUT |  |
| `layout/measure.py` | RENDERING_PIPELINE |  |
| `layout/metrics.py` | - |  |
| `layout/row.py` | LAYOUT |  |
| `layout/scroll_viewport.py` | LAYOUT |  |
| `layout/scrollable.py` | LAYOUT |  |
| `layout/spacer.py` | - |  |
| `layout/stack.py` | LAYOUT |  |
| `layout/uniform_flow.py` | LAYOUT |  |
| `material/` | MATERIAL |  |
| `material/calendar_labels.py` | - |  |
| `material/date_format.py` | - |  |
| `material/shapes.py` | - |  |
| `material/styles/` | MATERIAL |  |
| `material/symbols/` | - |  |
| `material/theme/color_role.py` | MATERIAL |  |
| `material/theme/elevation.py` | MATERIAL |  |
| `material/theme/form_factor.py` | MATERIAL |  |
| `material/theme/material_theme.py` | MATERIAL |  |
| `material/theme/palette.py` | MATERIAL |  |
| `material/theme/resolver.py` | - |  |
| `material/theme/scheme_variant.py` | - |  |
| `material/theme/theme_data.py` | MATERIAL |  |
| `material/window.py` | MATERIAL |  |
| `matplotlib/theme_data.py` | THEME |  |
| `menubar/bar.py` | MENU_BAR |  |
| `menubar/controller.py` | MENU_BAR |  |
| `menubar/focus.py` | MENU_BAR |  |
| `menubar/model.py` | MENU_BAR |  |
| `menubar/nsmenu.py` | MENU_BAR |  |
| `menubar/slots.py` | MENU_BAR |  |
| `menubar/style.py` | MENU_BAR |  |
| `menubar/theme_data.py` | THEME |  |
| `menus/model.py` | MENU_BAR |  |
| `menus/nsmenu.py` | MENU_BAR |  |
| `modifiers/absorb_pointer.py` | HIT_TESTING |  |
| `modifiers/background.py` | MODIFIER |  |
| `modifiers/block_focus_traversal.py` | MODIFIER |  |
| `modifiers/block_pointer.py` | HIT_TESTING |  |
| `modifiers/border.py` | MODIFIER |  |
| `modifiers/clickable.py` | MODIFIER |  |
| `modifiers/clip.py` | MODIFIER |  |
| `modifiers/context_menu.py` | MODIFIER |  |
| `modifiers/corner_radius.py` | MODIFIER |  |
| `modifiers/cursor.py` | MODIFIER |  |
| `modifiers/defer_pointer.py` | HIT_TESTING |  |
| `modifiers/drop_target.py` | MODIFIER |  |
| `modifiers/focus.py` | MODIFIER |  |
| `modifiers/hover.py` | MODIFIER |  |
| `modifiers/key_shortcut.py` | KEYBOARD_SHORTCUTS |  |
| `modifiers/lifecycle.py` | MODIFIER |  |
| `modifiers/passthrough_pointer.py` | HIT_TESTING |  |
| `modifiers/pointer_input.py` | MODIFIER |  |
| `modifiers/popup.py` | MODIFIER |  |
| `modifiers/semantics.py` | ACCESSIBILITY |  |
| `modifiers/shadow.py` | MODIFIER |  |
| `modifiers/size_changed.py` | GEOMETRY |  |
| `modifiers/stick.py` | MODIFIER |  |
| `modifiers/tooltip.py` | MODIFIER |  |
| `modifiers/transform.py` | MODIFIER |  |
| `modifiers/visible.py` | MODIFIER |  |
| `modifiers/will_pop.py` | MODIFIER |  |
| `navigation/layer_composer.py` | NAVIGATION |  |
| `navigation/navigator.py` | NAVIGATION |  |
| `navigation/protocols.py` | NAVIGATION |  |
| `navigation/proxy.py` | NAVIGATION |  |
| `navigation/route.py` | NAVIGATION |  |
| `nuiitivet/__init__.py` | PUBLIC_ROOT |  |
| `nuiitivet/material/__init__.py` | PUBLIC_ROOT |  |
| `observable/__init__.py` | - |  |
| `observable/_notify.py` | OBSERVABLE |  |
| `observable/_sentinel.py` | - |  |
| `observable/batching.py` | OBSERVABLE |  |
| `observable/clocks.py` | - | also claimed by PUBLIC_ROOT |
| `observable/combine.py` | OBSERVABLE |  |
| `observable/computed.py` | OBSERVABLE | also claimed by VIEW_MODEL |
| `observable/contexts.py` | - |  |
| `observable/equality.py` | OBSERVABLE |  |
| `observable/filtered.py` | OBSERVABLE |  |
| `observable/protocols.py` | OBSERVABLE |  |
| `observable/runtime.py` | OBSERVABLE | also claimed by DEV_BRIDGE, PUBLIC_ROOT |
| `observable/scanned.py` | OBSERVABLE |  |
| `observable/switched.py` | OBSERVABLE |  |
| `observable/timed.py` | OBSERVABLE |  |
| `observable/topic.py` | OBSERVABLE |  |
| `observable/value.py` | OBSERVABLE | also claimed by VIEW_MODEL |
| `observable/wrapper.py` | OBSERVABLE |  |
| `overlay/dialogs.py` | - |  |
| `overlay/intent_resolver.py` | OVERLAY |  |
| `overlay/intents.py` | - |  |
| `overlay/layer_composer.py` | OVERLAY |  |
| `overlay/overlay.py` | OVERLAY |  |
| `overlay/overlay_aware.py` | OVERLAY |  |
| `overlay/overlay_entry.py` | OVERLAY |  |
| `overlay/overlay_handle.py` | OVERLAY |  |
| `overlay/overlay_position.py` | OVERLAY |  |
| `overlay/protocols.py` | OVERLAY |  |
| `overlay/proxy.py` | OVERLAY |  |
| `overlay/result.py` | OVERLAY |  |
| `overlay/toast.py` | - |  |
| `platform/badge.py` | - |  |
| `platform/desktop.py` | PUBLIC_ROOT |  |
| `platform/file_dialog.py` | PUBLIC_ROOT |  |
| `platform/file_dialog_browser.py` | WEB_TARGET |  |
| `platform/ime.py` | TEXT_EDITING |  |
| `platform/notification.py` | PUBLIC_ROOT |  |
| `platform/notification_win32.py` | TRAY_ICON |  |
| `platform/shell_open.py` | PUBLIC_ROOT |  |
| `platform/tray.py` | TRAY_ICON |  |
| `platform/tray_cocoa.py` | TRAY_ICON |  |
| `platform/tray_sni.py` | TRAY_ICON |  |
| `platform/tray_sni_plan.py` | TRAY_ICON |  |
| `platform/tray_win32.py` | TRAY_ICON |  |
| `platform/tray_win32_plan.py` | TRAY_ICON |  |
| `remote/codec.py` | WORKER_AND_SERVER_FUNCTIONS | also claimed by WEB_TARGET |
| `remote/function.py` | WORKER_AND_SERVER_FUNCTIONS | also claimed by WEB_TARGET |
| `remote/pool.py` | WORKER_AND_SERVER_FUNCTIONS | also claimed by WEB_TARGET |
| `remote/process.py` | WORKER_AND_SERVER_FUNCTIONS | also claimed by WEB_TARGET |
| `remote/scope.py` | WORKER_AND_SERVER_FUNCTIONS | also claimed by WEB_TARGET |
| `remote/threads.py` | WORKER_AND_SERVER_FUNCTIONS | also claimed by WEB_TARGET |
| `remote/worker.py` | WORKER_AND_SERVER_FUNCTIONS | also claimed by WEB_TARGET |
| `remote/writer.py` | WORKER_AND_SERVER_FUNCTIONS | also claimed by WEB_TARGET |
| `rendering/background_renderer.py` | BOX |  |
| `rendering/fit.py` | - |  |
| `rendering/fonts.py` | TYPOGRAPHY |  |
| `rendering/padding.py` | - |  |
| `rendering/shadow.py` | BOX |  |
| `rendering/sizing.py` | LAYOUT |  |
| `rendering/skia/` | - |  |
| `rendering/skia/color.py` | - |  |
| `rendering/skia/effects.py` | - |  |
| `rendering/skia/font.py` | TYPOGRAPHY | also claimed by PUBLIC_ROOT |
| `rendering/skia/geometry.py` | - |  |
| `rendering/skia/paint_cache.py` | BOX |  |
| `rendering/skia/skia_module.py` | - |  |
| `rendering/visual_bounds.py` | WIDGET_ARCHITECTURE |  |
| `runtime/app.py` | APP_WINDOW | also claimed by TRAY_ICON, UI_SCALE |
| `runtime/app_events.py` | INTERACTION_ARCHITECTURE |  |
| `runtime/chrome.py` | APP_WINDOW |  |
| `runtime/gc_pacing.py` | RENDERING_PIPELINE |  |
| `runtime/pointer.py` | INTERACTION_ARCHITECTURE |  |
| `runtime/protocols.py` | APP_WINDOW |  |
| `runtime/proxy.py` | APP_WINDOW |  |
| `runtime/semantics_tree.py` | ACCESSIBILITY |  |
| `runtime/shortcut_dispatch.py` | KEYBOARD_SHORTCUTS |  |
| `runtime/threading.py` | CONCURRENCY_MODEL |  |
| `runtime/title_bar.py` | APP_WINDOW |  |
| `runtime/ui_scale.py` | UI_SCALE |  |
| `runtime/window.py` | APP_WINDOW | also claimed by DEV_BRIDGE, DEV_MODES, TEXT_EDITING, TRAY_ICON, UI_SCALE |
| `runtime/window_sizing.py` | APP_WINDOW |  |
| `scrolling/controller.py` | LAYOUT |  |
| `scrolling/scrollbar_style.py` | - |  |
| `scrolling/scrollbar_theme_data.py` | THEME |  |
| `testing/__init__.py` | - |  |
| `testing/_contained.py` | TESTING |  |
| `testing/_leaks.py` | TESTING |  |
| `testing/_support.py` | TESTING |  |
| `testing/_tasks.py` | TESTING |  |
| `testing/clock.py` | TESTING |  |
| `testing/errors.py` | - |  |
| `testing/harness.py` | TESTING |  |
| `testing/mount.py` | TESTING |  |
| `testing/node.py` | TESTING |  |
| `testing/plugin.py` | TESTING |  |
| `tests/test_public_imports.py` | PUBLIC_ROOT |  |
| `theme/dependency.py` | THEME |  |
| `theme/manager.py` | THEME |  |
| `theme/plain_theme.py` | THEME |  |
| `theme/resolver.py` | THEME |  |
| `theme/theme.py` | THEME |  |
| `theme/type_scale.py` | TYPOGRAPHY |  |
| `theme/types.py` | THEME |  |
| `transition/engine.py` | ANIMATION_SYSTEM |  |
| `transition/spec.py` | ANIMATION_SYSTEM |  |
| `transition/stack.py` | ANIMATION_SYSTEM |  |
| `transition/state.py` | ANIMATION_SYSTEM |  |
| `web/__main__.py` | WEB_TARGET |  |
| `web/assets.py` | WEB_TARGET |  |
| `web/calls.py` | WEB_TARGET |  |
| `web/server.py` | WEB_TARGET |  |
| `web/stubs.py` | WEB_TARGET |  |
| `widgeting/binding_probe.py` | - |  |
| `widgeting/callbacks.py` | ERROR_HANDLING | also claimed by HOT_RELOAD |
| `widgeting/children_store.py` | WIDGET_ARCHITECTURE |  |
| `widgeting/context_lookup.py` | APP_WINDOW |  |
| `widgeting/frame_clock.py` | RENDERING_PIPELINE |  |
| `widgeting/held_subscription.py` | WIDGET_ARCHITECTURE |  |
| `widgeting/hit_participation.py` | HIT_TESTING |  |
| `widgeting/idle_work.py` | RENDERING_PIPELINE |  |
| `widgeting/modifier.py` | MODIFIER |  |
| `widgeting/paint_reach.py` | WIDGET_ARCHITECTURE |  |
| `widgeting/paint_replay.py` | RENDERING_PIPELINE |  |
| `widgeting/unlaid_child.py` | RENDERING_PIPELINE |  |
| `widgeting/view_model.py` | VIEW_MODEL |  |
| `widgeting/widget.py` | WIDGET_ARCHITECTURE |  |
| `widgeting/widget_binding.py` | WIDGET_ARCHITECTURE |  |
| `widgeting/widget_builder.py` | WIDGET_ARCHITECTURE |  |
| `widgeting/widget_children.py` | WIDGET_ARCHITECTURE |  |
| `widgeting/widget_input.py` | INTERACTION_ARCHITECTURE |  |
| `widgeting/widget_kernel.py` | WIDGET_ARCHITECTURE |  |
| `widgeting/widget_lifecycle.py` | WIDGET_ARCHITECTURE |  |
| `widgeting/widget_size_change.py` | GEOMETRY |  |
| `widgets/_line_break_data.py` | - |  |
| `widgets/box.py` | BOX |  |
| `widgets/clickable.py` | - |  |
| `widgets/editable_text.py` | TEXT_EDITING |  |
| `widgets/image.py` | - |  |
| `widgets/input_filter.py` | TEXT_EDITING |  |
| `widgets/interaction.py` | INTERACTION_ARCHITECTURE |  |
| `widgets/raster_surface.py` | - | also claimed by UI_SCALE |
| `widgets/scrollbar.py` | LAYOUT |  |
| `widgets/semantics.py` | ACCESSIBILITY |  |
| `widgets/text.py` | TYPOGRAPHY |  |
| `widgets/text_editing.py` | TEXT_EDITING | also claimed by DEV_MODES |
| `widgets/text_field.py` | TEXT_EDITING |  |
| `widgets/text_lines.py` | TEXT_EDITING |  |
| `widgets/text_style.py` | TYPOGRAPHY |  |
| `widgets/toggleable.py` | - |  |
