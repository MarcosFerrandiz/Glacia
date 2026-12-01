"""Aplicación principal: bandeja, ajustes y superposiciones."""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gio", "2.0")
from gi.repository import Adw, Gdk, Gio, GLib

from . import APP_ID, EXTENSION_UUID
from .config import Config, ConfigStore
from . import i18n
from .i18n import _
from .lights_overlay import LightsWindow
from .overlay import OverlayWindow, install_css
from .platform import detect
from .tray import Tray
from .ui.settings_window import SettingsWindow

SHELL_EXTENSIONS_BUS = "org.gnome.Shell.Extensions"
SHELL_EXTENSIONS_PATH = "/org/gnome/Shell/Extensions"
SHELL_EXTENSIONS_IFACE = "org.gnome.Shell.Extensions"


class GlaciaApplication(Adw.Application):
    def __init__(self, autostart: bool = False) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.store = ConfigStore()
        self.config: Config = self.store.load()
        i18n.set_language(self.config.language)
        self.backend = detect.PREVIEW
        self.extension_state = "n/a"

        self._overlays: list[OverlayWindow] = []
        self._lights: list[LightsWindow] = []
        self._tray: Tray | None = None
        self._settings: SettingsWindow | None = None
        self._preview_requested = False
        self._exit_after = 0.0
        self._held = False
        self._activated = False
        self._autostart = autostart
        self._lite_exit_pending = False

        for name, callback in (
            ("toggle", self._on_toggle),
            ("settings", self._on_settings_action),
            ("quit", self._on_quit_action),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)

        self.add_main_option(
            "overlay", ord("o"), GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
            _("Show only the overlay (debugging)"), None,
        )
        self.add_main_option(
            "toggle", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
            _("Pause or resume the effects"), None,
        )
        self.add_main_option(
            "settings", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
            _("Open the settings window"), None,
        )
        self.add_main_option(
            "quit", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
            _("Quit the running instance"), None,
        )
        self.add_main_option(
            "exit-after", 0, GLib.OptionFlags.HIDDEN, GLib.OptionArg.DOUBLE,
            _("Exit automatically after N seconds (tests)"), "SEGUNDOS",
        )
        self.add_main_option(
            "version", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
            _("Show the version"), None,
        )
        self.add_main_option(
            "autostart", 0, GLib.OptionFlags.HIDDEN, GLib.OptionArg.NONE,
            _("Session autostart"), None,
        )

    # -- ciclo de vida ------------------------------------------------------
    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        display = Gdk.Display.get_default()
        if display is not None:
            install_css(display)
        self.backend = detect.detect(display)
        self.extension_state = self._probe_extension()

        if self.backend == detect.GNOME and self.extension_state in (
            "installed", "disabled"
        ):
            # La app manda: si está instalada, los efectos se encienden con ella.
            if self._shell_extension_call("EnableExtension"):
                self.extension_state = "active"

        self.store.watch(self._on_config_changed)

        if (
            self._autostart
            and self.config.lite_mode
            and self.backend == detect.GNOME
        ):
            # Modo ligero: la extensión sigue dibujando y el proceso Python sale.
            self._lite_exit_pending = True
            GLib.timeout_add(1200, self._exit_keep_effects)
        else:
            self._start_tray()

        if display is not None:
            monitors = display.get_monitors()
            if monitors is not None:
                monitors.connect("items-changed", lambda *_args: self._sync_all())

        if not self._held:
            self.hold()  # la app vive en la bandeja aunque no haya ventanas
            self._held = True
        self.connect("shutdown", self._on_shutdown)

    def do_activate(self) -> None:
        if self._activated:
            # segunda invocación de ``glacia``: mostrar ajustes
            self.open_settings()
            return
        self._activated = True
        self._sync_all()
        if self._needs_attention():
            # En GNOME sin extensión activa no se dibuja nada: mejor mostrarlo
            # que dejar al usuario con la sensación de que la app no hace nada.
            self.open_settings()

    def _ensure_active(self) -> None:
        if not self._activated:
            self._activated = True
            self._sync_all()

    def do_handle_local_options(self, options) -> int:
        # Se ejecuta antes de startup: --version no debe crear bandeja ni bucle.
        if options.contains("version"):
            from . import __version__

            print(f"Glacia {__version__} (backend: {detect.detect()})")
            return 0
        return -1

    def do_command_line(self, command_line) -> int:
        options = command_line.get_options_dict()

        if options.contains("quit"):
            self._quit()
            return 0

        if options.contains("exit-after"):
            value = options.lookup_value("exit-after", GLib.VariantType.new("d"))
            if value is not None:
                self._exit_after = float(value.unpack())

        if options.contains("autostart"):
            if self._lite_exit_pending:
                return 0
            self._ensure_active()
            return 0

        if options.contains("overlay"):
            self._preview_requested = True
            self.backend = detect.PREVIEW
            self._activated = True
            self._sync_all()
        elif options.contains("toggle"):
            self._ensure_active()
            self._on_toggle(None, None)
        elif options.contains("settings"):
            self._ensure_active()
            self.open_settings()
        else:
            self.activate()

        if self._exit_after > 0:
            GLib.timeout_add(int(self._exit_after * 1000), self._auto_exit)
        return 0

    def _exit_keep_effects(self) -> bool:
        """Sale sin desactivar la extensión (modo ligero)."""
        self._lite_exit_pending = False
        if self._held:
            self._held = False
            self.release()
        self.quit()
        return GLib.SOURCE_REMOVE

    def _auto_exit(self) -> bool:
        self._quit()
        return GLib.SOURCE_REMOVE

    def _quit(self) -> None:
        self._lite_exit_pending = False
        if self.backend == detect.GNOME and self.extension_state == "active":
            # Sin esto la extensión seguiría dibujando tras cerrar la app.
            self._shell_extension_call("DisableExtension")
            self.extension_state = "disabled"
        if self._held:
            self._held = False
            self.release()
        self.quit()

    def _on_shutdown(self, _app) -> None:
        for window in self._overlays:
            window.destroy()
        self._overlays.clear()
        for window in self._lights:
            window.destroy()
        self._lights.clear()
        if self._tray is not None:
            self._tray.shutdown()
            self._tray = None

    # -- bandeja ------------------------------------------------------------
    def _start_tray(self) -> None:
        try:
            self._tray = Tray(
                self.store,
                on_settings=self.open_settings,
                on_quit=self._quit,
                backend=self.backend,
            )
        except Exception as error:
            print(f"[glacia] bandeja no disponible: {error}", flush=True)
            self._tray = None

    def _extension_on_disk(self) -> bool:
        bases = [GLib.get_user_data_dir(), *GLib.get_system_data_dirs()]
        for base in bases:
            metadata = os.path.join(
                base, "gnome-shell", "extensions", EXTENSION_UUID, "metadata.json"
            )
            if os.path.exists(metadata):
                return True
        return False

    def _shell_extension_call(self, method: str) -> bool:
        """Llama a EnableExtension/DisableExtension en el shell."""
        try:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            reply = connection.call_sync(
                SHELL_EXTENSIONS_BUS,
                SHELL_EXTENSIONS_PATH,
                SHELL_EXTENSIONS_IFACE,
                method,
                GLib.Variant("(s)", (EXTENSION_UUID,)),
                None,
                Gio.DBusCallFlags.NONE,
                3000,
                None,
            )
            return bool(reply.unpack()[0])
        except GLib.Error as error:
            print(f"[glacia] {method}: {error.message}", flush=True)
            return False

    def _needs_attention(self) -> bool:
        return self.backend == detect.GNOME and self.extension_state != "active"

    def _add_to_enabled_extensions(self) -> bool:
        """Deja la extensión habilitada para el siguiente inicio de sesión."""
        try:
            settings = Gio.Settings.new("org.gnome.shell")
            current = list(settings.get_strv("enabled-extensions"))
            if EXTENSION_UUID not in current:
                current.append(EXTENSION_UUID)
                settings.set_strv("enabled-extensions", current)
            return True
        except Exception as error:
            print(f"[glacia] enabled-extensions: {error}", flush=True)
            return False

    def enable_extension(self) -> tuple[str, str]:
        """Activa la extensión de GNOME y devuelve ``(estado, mensaje)``."""
        if self.backend != detect.GNOME:
            return self.extension_state, _("Not needed on this backend.")

        if self._shell_extension_call("EnableExtension"):
            self.extension_state = "active"
            return "active", _("Extension enabled.")

        self.extension_state = self._probe_extension()
        if self.extension_state == "active":
            return "active", _("Extension enabled.")

        if self._add_to_enabled_extensions():
            self.extension_state = self._probe_extension()
            return (
                "installed",
                _("Enabled for the next login: log out and back in."),
            )
        return self.extension_state, _("Could not enable it automatically.")

    def _probe_extension(self) -> str:
        if self.backend != detect.GNOME:
            return "n/a"
        try:
            proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SESSION,
                Gio.DBusProxyFlags.NONE,
                None,
                SHELL_EXTENSIONS_BUS,
                SHELL_EXTENSIONS_PATH,
                SHELL_EXTENSIONS_IFACE,
                None,
            )
            reply = proxy.call_sync(
                "GetExtensionInfo",
                GLib.Variant("(s)", (EXTENSION_UUID,)),
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
            info = reply.unpack()[0]
            state = info.get("state")
            return {1: "active", 2: "disabled", 3: "error"}.get(
                state, "installed"
            )
        except GLib.Error:
            # El shell aún no la conoce: instalada pero pendiente de reinicio.
            return "installed" if self._extension_on_disk() else "missing"
        except Exception:
            return "installed" if self._extension_on_disk() else "missing"

    # -- superposición ------------------------------------------------------
    def _sync_all(self) -> None:
        self._sync_overlays()
        self._sync_lights()

    def _selected_monitors(self) -> list:
        display = Gdk.Display.get_default()
        if display is None:
            return []
        model = display.get_monitors()
        monitors = [model.get_item(index) for index in range(model.get_n_items())]
        selected = self.config.monitors
        if selected:
            monitors = [m for m in monitors if m.get_connector() in selected]
        return monitors

    def _sync_overlays(self) -> None:
        if self.backend == detect.GNOME:
            # GNOME dibuja mediante su extensión; no hay ventanas propias.
            return

        for window in self._overlays:
            window.destroy()
        self._overlays = []

        for monitor in self._selected_monitors():
            window = OverlayWindow(
                self,
                self.config,
                monitor,
                preview=self.backend == detect.PREVIEW,
                on_shovel_idle=self._disable_shovel_mode,
            )
            window.present()
            self._overlays.append(window)

    def _sync_lights(self, *, recreate: bool = False) -> None:
        if self.backend == detect.GNOME or not self.config.lights_enabled:
            for window in self._lights:
                window.destroy()
            self._lights = []
            return

        if self._lights and not recreate:
            return

        for window in self._lights:
            window.destroy()
        self._lights = []

        for monitor in self._selected_monitors():
            window = LightsWindow(
                self,
                self.config,
                monitor,
                preview=self.backend == detect.PREVIEW,
            )
            window.present()
            self._lights.append(window)

    def _on_config_changed(self, config: Config, key: str) -> None:
        self.config = config
        if key == "language":
            i18n.set_language(config.language)
        if key == "monitors":
            self._sync_all()
            return
        if key.startswith("lights-"):
            self._sync_lights(
                recreate=key in (
                    "lights-sag", "lights-top-margin", "lights-bulb-size", "lights-spans"
                )
            )
            for window in self._lights:
                window.apply(config)
            return
        for window in self._overlays:
            window.apply(config)
        for window in self._lights:
            window.apply(config)

    def _disable_shovel_mode(self) -> None:
        self.store.set("shovel_mode", False)

    # -- acciones -----------------------------------------------------------
    def _on_toggle(self, _action, _param) -> None:
        self.store.set("paused", not self.config.paused)

    def _on_settings_action(self, _action, _param) -> None:
        self.open_settings()

    def _on_quit_action(self, _action, _param) -> None:
        self._quit()

    def open_settings(self) -> None:
        if self._settings is None:
            self._settings = SettingsWindow(
                application=self,
                store=self.store,
                backend=self.backend,
                extension_state=self.extension_state,
                on_enable_extension=self.enable_extension,
            )
        else:
            self._settings.refresh_extension(self.extension_state)
        self._settings.present()
