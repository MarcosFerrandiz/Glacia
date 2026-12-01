"""System tray (StatusNotifierItem + dbusmenu)."""

from __future__ import annotations

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio

from .. import APP_ID, i18n
from ..config import ConfigStore
from ..i18n import _
from .dbusmenu import DBusMenu, MenuItem
from .sni import StatusNotifierItem

ITEM_PATH = "/io/github/glacia/Glacia/StatusNotifierItem"
MENU_PATH = "/io/github/glacia/Glacia/Menu"


def build_quick_menu(config, *, plow, pet, shovel, settings, quit) -> MenuItem:
    """Quick menu: only the everyday actions."""
    return MenuItem(
        0,
        children=[
            MenuItem(7, f"🚛 {_('Snowplow')}", enabled=config.accumulate, callback=plow),
            MenuItem(10, f"🐾 {_('Call the pet')}", enabled=config.critter_enabled, callback=pet),
            MenuItem(
                9,
                f"🪏 {_('Shovel')}",
                toggle_type="checkmark",
                toggle_state=config.shovel_mode,
                callback=shovel,
            ),
            MenuItem(11, "", item_type="separator"),
            MenuItem(4, f"⚙️ {_('Settings…')}", callback=settings),
            MenuItem(5, f"🚪 {_('Quit')}", callback=quit),
        ],
    )


class Tray:
    """Persistent icon with a quick control menu."""

    def __init__(
        self,
        store: ConfigStore,
        *,
        on_settings,
        on_quit,
        backend: str = "",
    ) -> None:
        self.store = store
        self._on_settings = on_settings
        self._on_quit = on_quit
        self._backend = backend
        self._config = store.load()
        i18n.set_language(self._config.language)

        connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.menu = DBusMenu(connection, MENU_PATH)
        self.item = StatusNotifierItem(
            app_id=APP_ID,
            title=f"Glacia — {_('Snow')}",
            object_path=ITEM_PATH,
            menu_path=MENU_PATH,
            icon_name=APP_ID,
            on_activate=self._open_settings,
            on_secondary=self._toggle_pause,
        )
        self.menu.set_root(self._build(self._config))
        self.item.register()
        store.watch(self._on_changed)

    # -- menu ---------------------------------------------------------------
    def _build(self, config) -> MenuItem:
        return build_quick_menu(
            config,
            plow=self._send_plow,
            pet=self._call_yeti,
            shovel=self._toggle_shovel,
            settings=self._open_settings,
            quit=self._on_quit,
        )

    # -- actions ------------------------------------------------------------
    def _toggle_pause(self) -> None:
        self.store.set("paused", not self._config.paused)

    def _send_plow(self) -> None:
        self.store.set("clear_count", int(self._config.clear_count) + 1)

    def _toggle_shovel(self) -> None:
        self.store.set("shovel_mode", not self._config.shovel_mode)

    def _call_yeti(self) -> None:
        self.store.set("critter_call", int(self._config.critter_call) + 1)

    def _open_settings(self) -> None:
        if self._on_settings is not None:
            self._on_settings()

    def _on_changed(self, config, _key: str) -> None:
        self._config = config
        i18n.set_language(config.language)
        self.menu.set_root(self._build(config))
        label = _("Snow")
        if config.lights_enabled:
            label += f" {_('+ lights')}"
        if config.paused:
            label += f" {_('(paused)')}"
        self.item.set_title(f"Glacia — {label}")

    def shutdown(self) -> None:
        self.store.unwatch(self._on_changed)
        self.item.unregister()
        self.menu.unregister()
