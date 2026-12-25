# Testing

The harness an app's tests import from `nuiitivet.testing`: `mount()` for one
widget, `AppHarness` for a screen, and the errors and warnings they raise. The
pytest fixtures come first.

::: nuiitivet.testing.plugin
    options:
      members: [nuiitivet_app, nuiitivet_mount, nuiitivet_clock]
      show_root_heading: false
      show_root_toc_entry: false

::: nuiitivet.testing.mount.mount
    options:
      show_root_full_path: false

::: nuiitivet.testing
    options:
      members_order: source
      show_submodules: false
      inherited_members: true
