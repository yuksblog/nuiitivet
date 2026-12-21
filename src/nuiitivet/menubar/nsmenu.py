"""macOS global menu bar bridge: menu bar model → ``NSMenu``.

On macOS the menu bar belongs at the top of the screen, not inside the
window, so the registered :class:`~nuiitivet.menubar.MenuBar` model is
installed as the application's main menu. Activation calls back into the
:class:`~nuiitivet.menubar.controller.MenuBarController`'s shared path, so
checkable toggling and standard-item intents behave exactly as they do under
the in-app bar. Quit alone goes to the App, since the bar outlives its
windows. Cocoa delivers menu actions on the main thread, which is the
UI thread, so no marshalling is needed.

The module separates the **pure translation** (``plan_menus`` — imported and
tested on every platform) from the **Cocoa layer** (:class:`NSMenuBridge`,
whose Objective-C imports happen lazily and only on macOS). The entry-level
``MenuEntry`` → ``NSMenu`` translation itself lives in
:mod:`nuiitivet.menus.nsmenu`, shared with the tray icon.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Sequence, Tuple

from nuiitivet.common.logging_once import exception_once
from nuiitivet.menus import MenuEntry, MenuRole
from nuiitivet.menus.model import EntryReader, EntryState
from nuiitivet.menus.nsmenu import NSMenuBuilder
from nuiitivet.observable import Disposable, StateBase, runtime

from .model import MenuBar

if TYPE_CHECKING:
    from .controller import MenuBarController

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PlanMenu:
    """One top-level menu of the translated bar.

    Attributes:
        title: The title as the menu is planned.
        entries: The entries under it.
        top: The top-level entry it comes from; ``None`` for the application menu.
    """

    title: str
    entries: Tuple[MenuEntry, ...]
    top: Optional[MenuEntry] = None


def _strip_dangling_separators(entries: Sequence[MenuEntry]) -> Tuple[MenuEntry, ...]:
    """Drop leading/trailing separators and collapse runs left by removals."""
    result: List[MenuEntry] = []
    for entry in entries:
        if entry.is_separator and (not result or result[-1].is_separator):
            continue
        result.append(entry)
    while result and result[-1].is_separator:
        result.pop()
    return tuple(result)


def plan_menus(model: MenuBar, app_name: str) -> List[PlanMenu]:
    """Arrange the model for the macOS menu bar.

    macOS requires an application menu as the first menu. A ``quit()``
    standard item found as a direct child of a top-level menu is relocated
    into it (that is its conventional place); when the model has none, one is
    synthesized. Everything else keeps the author's order. A top-level action
    item (no submenu) degrades to a menu holding that single entry, since the
    global bar has no direct-action titles.
    """
    quit_item: Optional[MenuEntry] = None
    menus: List[PlanMenu] = []

    for top in model.resolved_items():
        if top.is_separator:
            continue
        if top.submenu is not None:
            entries: List[MenuEntry] = []
            for entry in top.resolved_submenu():
                if quit_item is None and entry.role is MenuRole.QUIT:
                    quit_item = entry
                    continue
                entries.append(entry)
            menus.append(PlanMenu(top.resolved_label(), _strip_dangling_separators(entries), top))
        else:
            if quit_item is None and top.role is MenuRole.QUIT:
                quit_item = top
                continue
            menus.append(PlanMenu(top.resolved_label(), (top,), top))

    app_entries = (quit_item if quit_item is not None else MenuEntry.quit(),)
    return [PlanMenu(app_name, app_entries), *menus]


class NSMenuBridge:
    """Installs a window's menu model as the macOS global menu bar.

    Created by :class:`~nuiitivet.menubar.focus.MenuBarFocusCoordinator` for
    the window whose model the bar shows; framework-internal. ``install()``
    rebuilds the whole ``NSMenu`` tree, as does a change of the top-level
    entries or of the entries directly under one. A State of an entry updates
    its title or item, or its submenu, without a rebuild. A disabled title
    still opens, with its items greyed out. An entry with an intent is
    brought up to date as its menu opens.
    """

    @staticmethod
    def is_supported() -> bool:
        """True when the platform can host the bridge (macOS with cocoapy)."""
        if sys.platform != "darwin":
            return False
        try:
            import pyglet.libs.darwin.cocoapy  # noqa: F401
        except Exception:
            return False
        return True

    def __init__(
        self, controller: Optional["MenuBarController"], *, app_name: str, quit_app: Callable[[], None]
    ) -> None:
        """Initialize NSMenuBridge.

        Args:
            controller: The controller of the window whose menu is installed; ``None`` for
                the application menu alone.
            app_name: The title of the application menu.
            quit_app: Exits the app; called for a Quit entry, which works with no window left.
        """
        self._controller = controller
        self._quit_app = quit_app
        self._app_name = app_name
        self._builder: Optional[NSMenuBuilder] = None
        self._reader: Optional[EntryReader] = None
        self._subscriptions: List[Disposable] = []

    # ---- Install / teardown ----------------------------------------------

    def install(self, model: Optional[MenuBar]) -> None:
        """Replace the global menu bar with ``model`` (``None`` → app menu only), and follow its entries."""
        from pyglet.libs.darwin.cocoapy import ObjCClass, get_NSString

        shown = model if model is not None else MenuBar([])
        # An invalid model raises here, with the installed menu in place.
        plans = plan_menus(shown, self._app_name)
        for _entry in MenuEntry.walk(shown.resolved_items()):
            pass
        self.uninstall()
        self._builder = NSMenuBuilder(self._activate, self._read)

        NSApplication = ObjCClass("NSApplication")
        NSMenu = ObjCClass("NSMenu")

        main_menu = NSMenu.alloc().initWithTitle_(get_NSString("MainMenu"))
        self._builder.retain(main_menu)

        for plan in plans:
            self._add_top_menu(main_menu, plan)
        self._follow(shown)

        NSApplication.sharedApplication().setMainMenu_(main_menu)
        logger.debug("NSMenu bridge installed %d top-level menus", len(plans))

    def uninstall(self) -> None:
        """Drop the subscriptions and the references that keep the menu's items alive.

        Call it only after another bridge's menu has replaced this one's. The
        installed menu is not removed.
        """
        subscriptions, self._subscriptions = self._subscriptions, []
        for subscription in subscriptions:
            subscription.dispose()
        if self._builder is not None:
            self._builder.dispose()
            self._builder = None

    def _follow(self, model: MenuBar) -> None:
        """Install ``model`` again when the entries that :func:`plan_menus` arranges change."""

        def install(_dt: float = 0.0) -> None:
            if self._builder is not builder:
                return
            try:
                self.install(model)
            except Exception:
                exception_once(logger, "menubar_entries_exc", "Showing the changed entries of a menu bar raised")

        def on_change(_value: Any) -> None:
            runtime.clock.schedule_once(install, 0.0)

        builder = self._builder
        tops = model.resolved_items()
        for source in (model.items, *(top.submenu for top in tops)):
            if isinstance(source, StateBase):
                self._subscriptions.append(source.subscribe(on_change))

    def _activate(self, entry: MenuEntry) -> None:
        """Run the entry the user chose."""
        if entry.role is MenuRole.QUIT:
            self._quit_app()
        elif self._controller is not None:
            self._controller.activate(entry)

    def _read(self, entry: MenuEntry) -> EntryState:
        """What to show for ``entry`` now.

        AppKit asks item by item. The items of one pass share a reader, kept
        until the next clock tick, so the tree is walked once.
        """
        if entry.intent is None or self._controller is None:
            return entry.resolved_state()
        if self._reader is None:
            self._reader = self._controller.entry_reader()
            runtime.clock.schedule_once(self._drop_reader, 0.0)
        return self._reader(entry)

    def _drop_reader(self, _dt: float) -> None:
        self._reader = None

    # ---- Translation ---------------------------------------------------------

    def _add_top_menu(self, main_menu: Any, plan: PlanMenu) -> None:
        from pyglet.libs.darwin.cocoapy import ObjCClass, get_NSString

        NSMenuItem = ObjCClass("NSMenuItem")

        assert self._builder is not None
        holder = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            get_NSString(plan.title), None, get_NSString("")
        )
        self._builder.retain(holder)
        if plan.top is not None:
            self._builder.new_titled_menu(plan.top, plan.entries, holder)
        else:
            holder.setSubmenu_(self._builder.new_menu(plan.title, plan.entries))
        main_menu.addItem_(holder)
