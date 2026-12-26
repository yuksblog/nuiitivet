# Window Management

This guide explains how to control and customize application windows in Nuiitivet. You can configure the title bar, adjust window size and position, and perform basic window operations.

Please refer to the following sections for detailed information:

- [Window Chrome](chrome.md): Learn how to configure OS-managed decoration, create a custom app-drawn header, or use a bare borderless window.
- [Size and Position](size_position.md): Understand how to control the dimensions and screen placement of your application window.
- [App Icon](app_icon.md): Give the app its own Dock / taskbar icon and favicon with `App(icon=...)`.
- [App Badge](app_badge.md): Show an unread count on the Dock / taskbar icon with `app.badge`.
- [UI Scale](ui_scale.md): Draw the app at a scale of its own with `App(ui_scale=...)`.
- [Operations](operations.md): Discover APIs for programmatically controlling the window state (close, maximize, minimize, etc.).
- [File Dialogs](file_dialogs.md): Show the OS-native open / save / folder dialogs and read the result.
- [Menu Bar](menu_bar.md): Register a menu bar with `Window(menu=...)` — items, shortcuts, checkable state, and placement.
- [Multiple Windows](multi_window.md): Open secondary windows with `nv.Window` — lifecycle, parent/modal windows, and the app exit policy.
- [Desktop Notifications](notifications.md): Raise an OS notification with `nv.Desktop.notify` — from an event handler or a worker thread.
- [Opening Files and Folders](open_path.md): Open a file in its default app, or a folder in the file manager, with `nv.Desktop.open`.
- [Tray Icon](tray_icon.md): Put the app in the system tray with `App(tray=nv.TrayIcon(...))` — menus, close-to-tray, and hide/show.
- [Single Instance](single_instance.md): Keep one running instance with `app.request_single_instance_lock(...)`, and open what a later launch asked for.
- [Make a screen reader say what each widget is for](screen_reader.md): Name an icon button, a checkbox or an image with `nv.semantics`.
