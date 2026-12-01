"""Settings window (libadwaita).

Controls write to GSettings with a small debounce so dragging a slider does not
flood dconf. External changes (tray, CLI or another instance) are reflected in
the UI without feedback loops.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk

from .. import __version__, i18n
from ..config import Config, ConfigStore
from ..i18n import N_, _
from ..platform import detect

MODES: tuple[tuple[str, str], ...] = (
    ("above", N_("Above windows")),
    ("background", N_("Desktop only")),
)

LANGUAGES: tuple[tuple[str, str], ...] = (
    ("en", "English"),
    ("es", "Español"),
    ("system", N_("System")),
)

LIGHT_PALETTES: tuple[tuple[str, str], ...] = (
    ("classic", N_("Classic")),
    ("aurora", N_("Aurora")),
    ("candy", N_("Candy")),
    ("warm-white", N_("Warm white")),
)

FPS_OPTIONS: tuple[int, ...] = (30, 45, 60)

PET_KINDS: tuple[tuple[str, str], ...] = (
    ("cat", N_("Cat")),
    ("penguin", N_("Penguin")),
    ("yeti", N_("Yeti")),
)

LIGHT_SCENES: tuple[tuple[str, str], ...] = (
    ("twinkle", N_("Soft twinkle")),
    ("chase", N_("Chase")),
    ("warm", N_("Breathing")),
)


class SettingsWindow(Adw.ApplicationWindow):
    def __init__(
        self,
        *,
        application,
        store: ConfigStore,
        backend: str,
        extension_state: str = "n/a",
        on_enable_extension=None,
    ) -> None:
        super().__init__(application=application)
        self.store = store
        self.backend = backend
        self.extension_state = extension_state
        self._on_enable_extension = on_enable_extension
        self._config: Config = store.load()
        self._config_language = self._config.language
        i18n.set_language(self._config_language)
        self._syncing = False
        self._timers: dict[str, int] = {}
        self._groups: list[Adw.PreferencesGroup] = []

        self.set_title("Glacia")
        self.set_default_size(560, 760)
        self.set_hide_on_close(True)

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.header_title = Adw.WindowTitle(
            title="Glacia", subtitle=_("Ambient effects")
        )
        header.set_title_widget(self.header_title)
        reset_button = Gtk.Button(label=_("Reset"))
        reset_button.add_css_class("flat")
        reset_button.connect("clicked", self._on_reset)
        header.pack_end(reset_button)
        toolbar.add_top_bar(header)

        self.page = Adw.PreferencesPage()
        self._add_groups()
        toolbar.set_content(self.page)
        self.set_content(toolbar)

        store.watch(self._on_config_changed)
        self.connect("destroy", self._on_destroy)
        self._sync_widgets()

    # -- construcción -------------------------------------------------------
    def _add_group(self, group: Adw.PreferencesGroup) -> None:
        self.page.add(group)
        self._groups.append(group)

    def _add_groups(self) -> None:
        self._add_group(self._build_language_group())
        self._add_group(self._build_snow_group())
        self._add_group(self._build_lights_group())
        self._add_group(self._build_accumulation_group())
        self._add_group(self._build_fun_group())
        self._add_group(self._build_performance_group())
        self._add_group(self._build_placement_group())
        self._add_group(self._build_status_group())

    def rebuild(self) -> None:
        for group in self._groups:
            self.page.remove(group)
        self._groups = []
        self._add_groups()
        self.header_title.set_subtitle(_("Ambient effects"))
        self._sync_widgets()

    def _rebuild_language(self) -> bool:
        self.rebuild()
        return GLib.SOURCE_REMOVE

    def _build_language_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title=_("Language"))
        group.set_description(_("Choose the language of the app."))
        model = Gtk.StringList.new([_(label) for _key, label in LANGUAGES])
        self.language_row = Adw.ComboRow(title=_("Language"), model=model)
        self.language_row.connect("notify::selected", self._on_language_selected)
        group.add(self.language_row)
        return group

    def _build_snow_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title=_("Snow"))
        group.set_description(_("Snow that falls on your desktop."))

        self.pause_row = Adw.SwitchRow(
            title=_("Pause effects"),
            subtitle=_("Stops the simulation without closing the app."),
        )
        self.pause_row.connect("notify::active", self._on_pause_toggled)
        group.add(self.pause_row)

        self.intensity_row, self.intensity_scale = self._add_scale(
            group, _("Intensity"), "intensity", 10, 1200, 10, 0
        )
        self.size_row, self.size_scale = self._add_scale(
            group, _("Size"), "size", 0.5, 16.0, 0.1, 1
        )
        self.speed_row, self.speed_scale = self._add_scale(
            group, _("Speed"), "speed", 5.0, 400.0, 5.0, 0
        )
        self.wind_row, self.wind_scale = self._add_scale(
            group, _("Wind"), "wind", -120.0, 120.0, 5.0, 0
        )
        return group

    def _add_scale(
        self,
        group: Adw.PreferencesGroup,
        title: str,
        key: str,
        lower: float,
        upper: float,
        step: float,
        digits: int,
    ) -> tuple[Adw.ActionRow, Gtk.Scale]:
        row = Adw.ActionRow(title=title)
        row.set_activatable(False)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lower, upper, step)
        scale.set_digits(digits)
        scale.set_draw_value(True)
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        scale.set_size_request(260, -1)
        scale.set_hexpand(True)
        scale.set_valign(Gtk.Align.CENTER)
        scale.connect("value-changed", self._on_scale_changed, key)
        row.add_suffix(scale)
        group.add(row)
        return row, scale

    def _build_lights_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title=_("Holiday lights"))
        group.set_description(
            _("Hanging garland at the top edge, independent of the snow.")
        )

        self.lights_row = Adw.SwitchRow(title=_("Enable garland"))
        self.lights_row.connect("notify::active", self._on_lights_toggled)
        group.add(self.lights_row)

        self.palette_row = Adw.ComboRow(
            title=_("Palette"),
            model=Gtk.StringList.new([
                _(label) for _key, label in LIGHT_PALETTES
            ]),
        )
        self.palette_row.connect("notify::selected", self._on_palette_selected)
        group.add(self.palette_row)

        self.scene_row = Adw.ComboRow(
            title=_("Scene"),
            model=Gtk.StringList.new([
                _(label) for _key, label in LIGHT_SCENES
            ]),
        )
        self.scene_row.connect("notify::selected", self._on_scene_selected)
        group.add(self.scene_row)

        self.lights_spans_row, self.lights_spans_scale = self._add_scale(
            group, _("U spans"), "lights_spans", 1, 12, 1, 0
        )
        self.lights_count_row, self.lights_count_scale = self._add_scale(
            group, _("Bulbs"), "lights_count", 6, 80, 1, 0
        )
        self.lights_brightness_row, self.lights_brightness_scale = self._add_scale(
            group, _("Brightness"), "lights_brightness", 0.1, 1.0, 0.05, 2
        )
        self.lights_twinkle_row, self.lights_twinkle_scale = self._add_scale(
            group, _("Twinkle"), "lights_twinkle", 0.0, 3.0, 0.1, 1
        )
        self.lights_sag_row, self.lights_sag_scale = self._add_scale(
            group, _("Sag"), "lights_sag", 0.0, 160.0, 4.0, 0
        )
        self.lights_margin_row, self.lights_margin_scale = self._add_scale(
            group, _("Top margin"), "lights_top_margin", 0.0, 200.0, 4.0, 0
        )
        self.lights_bulb_row, self.lights_bulb_scale = self._add_scale(
            group, _("Bulb size"), "lights_bulb_size", 2.0, 14.0, 0.5, 1
        )
        return group

    def _build_accumulation_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title=_("Accumulation"))
        group.set_description(
            _("Snow that stays at the bottom edge of the screen.")
        )

        self.accumulate_row = Adw.SwitchRow(title=_("Accumulate snow"))
        self.accumulate_row.connect("notify::active", self._on_accumulate_toggled)
        group.add(self.accumulate_row)

        self.accumulation_height_row, self.accumulation_height_scale = self._add_scale(
            group, _("Maximum height"), "accumulation_height", 0.0, 160.0, 4.0, 0
        )
        self.accumulation_rate_row, self.accumulation_rate_scale = self._add_scale(
            group, _("Accumulation speed"), "accumulation_rate", 0.1, 3.0, 0.1, 1
        )

        self.plow_row = Adw.SwitchRow(
            title=_("Automatic snowplow"),
            subtitle=_("Passes every so often if there is accumulated snow."),
        )
        self.plow_row.connect("notify::active", self._on_plow_toggled)
        group.add(self.plow_row)

        self.plow_interval_row, self.plow_interval_scale = self._add_scale(
            group, _("Passes every (min)"), "plow_interval", 1.0, 30.0, 0.5, 1
        )

        self.clear_row = Adw.ActionRow(
            title=_("Send snowplow"),
            subtitle=_("Crosses the screen and clears the snow in its path."),
        )
        self.clear_button = Gtk.Button(label=_("Send"))
        self.clear_button.set_valign(Gtk.Align.CENTER)
        self.clear_button.connect("clicked", self._on_clear_snow)
        self.clear_row.add_suffix(self.clear_button)
        self.clear_row.set_activatable(False)
        group.add(self.clear_row)
        return group

    def _build_fun_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title=_("Fun"))
        group.set_description(
            _("Shovel to clear snow and a pet that walks on it.")
        )

        self.shovel_row = Adw.SwitchRow(
            title=_("Shovel mode"),
            subtitle=_("Drag over the snow to clear it; turns off after 60 s."),
        )
        self.shovel_row.connect("notify::active", self._on_shovel_toggled)
        group.add(self.shovel_row)

        self.critter_kind_row = Adw.ComboRow(
            title=_("Pet"),
            model=Gtk.StringList.new([
                _(label) for _key, label in PET_KINDS
            ]),
        )
        self.critter_kind_row.connect(
            "notify::selected", self._on_critter_kind_selected
        )
        group.add(self.critter_kind_row)

        self.critter_row = Adw.SwitchRow(
            title=_("Wandering pet"),
            subtitle=_("Crosses the snow every so often and leaves footprints."),
        )
        self.critter_row.connect("notify::active", self._on_critter_toggled)
        group.add(self.critter_row)

        self.critter_interval_row, self.critter_interval_scale = self._add_scale(
            group, _("Appears every (min)"), "critter_interval", 1.0, 15.0, 0.5, 1
        )
        self.critter_speed_row, self.critter_speed_scale = self._add_scale(
            group, _("Pet speed"), "critter_speed", 15.0, 70.0, 1.0, 0
        )

        self.call_row = Adw.ActionRow(
            title=_("Call the pet"),
            subtitle=_("Summons it right away."),
        )
        self.call_button = Gtk.Button(label=_("Call"))
        self.call_button.set_valign(Gtk.Align.CENTER)
        self.call_button.connect("clicked", self._on_call_yeti)
        self.call_row.add_suffix(self.call_button)
        self.call_row.set_activatable(False)
        group.add(self.call_row)
        return group

    def _build_performance_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title=_("Performance"))

        self.fps_row = Adw.ComboRow(
            title=_("Frames per second"),
            model=Gtk.StringList.new([str(value) for value in FPS_OPTIONS]),
        )
        self.fps_row.connect("notify::selected", self._on_fps_selected)
        group.add(self.fps_row)

        self.lite_row = Adw.SwitchRow(
            title=_("Lite mode"),
            subtitle=_(
                "On GNOME, the app enables the extension and exits at login "
                "(saves ~70 MB). The tray disappears; open settings with "
                "«glacia --settings»."
            ),
        )
        self.lite_row.connect("notify::active", self._on_lite_toggled)
        if self.backend != detect.GNOME:
            self.lite_row.set_sensitive(False)
            self.lite_row.set_subtitle(_("Only available on GNOME."))
        group.add(self.lite_row)
        return group

    def _build_placement_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title=_("Overlay"))
        group.set_description(_(detect.DESCRIPTIONS.get(self.backend, "")))

        model = Gtk.StringList.new([_(label) for _key, label in MODES])
        self.mode_row = Adw.ComboRow(title=_("Where to draw"), model=model)
        self.mode_row.connect("notify::selected", self._on_mode_selected)
        group.add(self.mode_row)
        return group

    def _build_status_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title=_("Status"))

        self.backend_row = Adw.ActionRow(
            title=_("Backend"),
            subtitle=_(detect.DESCRIPTIONS.get(self.backend, self.backend)),
        )
        group.add(self.backend_row)

        self.extension_row = Adw.ActionRow(title=_("GNOME extension"))
        self.enable_button = Gtk.Button(label=_("Enable"))
        self.enable_button.add_css_class("suggested-action")
        self.enable_button.set_valign(Gtk.Align.CENTER)
        self.enable_button.connect("clicked", self._on_enable_clicked)
        self.extension_row.add_suffix(self.enable_button)
        group.add(self.extension_row)

        about = Adw.ActionRow(
            title="Glacia",
            subtitle=_("Version {version} · GPL-3.0-or-later").format(
                version=__version__
            ),
        )
        link = Gtk.LinkButton.new_with_label(
            "https://github.com/MarcosFerrandiz/Glacia", _("Repository")
        )
        link.set_valign(Gtk.Align.CENTER)
        about.add_suffix(link)
        about.set_activatable(False)
        group.add(about)
        return group

    # -- sincronización -----------------------------------------------------
    def _sync_widgets(self) -> None:
        config = self._config
        self._syncing = True
        try:
            languages = [key for key, _label in LANGUAGES]
            self.language_row.set_selected(
                languages.index(config.language)
                if config.language in languages else 0
            )
            self.mode_row.set_selected(0 if config.above else 1)
            self.pause_row.set_active(config.paused)
            self.intensity_scale.set_value(config.intensity)
            self.size_scale.set_value(config.size)
            self.speed_scale.set_value(config.speed)
            self.wind_scale.set_value(config.wind)
            self.lights_row.set_active(config.lights_enabled)
            palettes = [key for key, _label in LIGHT_PALETTES]
            self.palette_row.set_selected(
                palettes.index(config.lights_palette)
                if config.lights_palette in palettes
                else 0
            )
            scenes = [key for key, _label in LIGHT_SCENES]
            self.scene_row.set_selected(
                scenes.index(config.lights_scene) if config.lights_scene in scenes else 0
            )
            self.lights_spans_scale.set_value(config.lights_spans)
            self.lights_count_scale.set_value(config.lights_count)
            self.lights_brightness_scale.set_value(config.lights_brightness)
            self.lights_twinkle_scale.set_value(config.lights_twinkle)
            self.lights_sag_scale.set_value(config.lights_sag)
            self.lights_margin_scale.set_value(config.lights_top_margin)
            self.lights_bulb_scale.set_value(config.lights_bulb_size)
            options = list(FPS_OPTIONS)
            self.fps_row.set_selected(
                options.index(config.render_fps)
                if config.render_fps in options
                else len(options) - 1
            )
            self.lite_row.set_active(config.lite_mode)
            self.accumulate_row.set_active(config.accumulate)
            self.accumulation_height_scale.set_value(config.accumulation_height)
            self.accumulation_rate_scale.set_value(config.accumulation_rate)
            self.plow_row.set_active(config.plow_enabled)
            self.plow_interval_scale.set_value(config.plow_interval)
            self.shovel_row.set_active(config.shovel_mode)
            kinds = [key for key, _label in PET_KINDS]
            self.critter_kind_row.set_selected(
                kinds.index(config.critter_kind)
                if config.critter_kind in kinds else 0
            )
            self.critter_row.set_active(config.critter_enabled)
            self.critter_interval_scale.set_value(config.critter_interval)
            self.critter_speed_scale.set_value(config.critter_speed)
            self.extension_row.set_subtitle(self._extension_text())
            self.enable_button.set_visible(
                self.backend == detect.GNOME and self.extension_state != "active"
            )
        finally:
            self._syncing = False

    def refresh_extension(self, state: str) -> None:
        """Refresh the status shown after an activation attempt."""
        self.extension_state = state
        self._sync_widgets()

    def _extension_text(self) -> str:
        if self.backend != detect.GNOME:
            return _("Not needed on this backend.")
        messages = {
            "active": _("Installed and active."),
            "disabled": _("Disabled: «gnome-extensions enable glacia@glacia.github.io»."),
            "error": _("Failed to load: check «journalctl --user -b | grep glacia»."),
            "installed": _("Installed; log out and back in so GNOME loads it."),
            "missing": _("Not installed: run ./dev-install.sh and log out."),
        }
        return messages.get(self.extension_state, _("Unknown status."))

    def _on_config_changed(self, config: Config, _key: str) -> None:
        self._config = config
        if config.language != self._config_language:
            i18n.set_language(config.language)
            self._config_language = config.language
            GLib.idle_add(self._rebuild_language)
            return
        self._sync_widgets()

    # -- acciones -----------------------------------------------------------
    def _on_language_selected(self, row, _param) -> None:
        if self._syncing:
            return
        index = row.get_selected()
        if not 0 <= index < len(LANGUAGES):
            return
        language = LANGUAGES[index][0]
        i18n.set_language(language)
        self._config_language = language
        self.store.set("language", language)
        GLib.idle_add(self._rebuild_language)

    def _on_mode_selected(self, row, _param) -> None:
        if self._syncing:
            return
        index = row.get_selected()
        if 0 <= index < len(MODES):
            self.store.set("overlay_mode", MODES[index][0])

    def _on_enable_clicked(self, _button) -> None:
        if self._on_enable_extension is None:
            return
        self.enable_button.set_sensitive(False)
        try:
            state, message = self._on_enable_extension()
        finally:
            self.enable_button.set_sensitive(True)
        self.extension_state = state
        self._sync_widgets()
        if message:
            self.extension_row.set_subtitle(message)

    def _on_pause_toggled(self, row, _param) -> None:
        if self._syncing:
            return
        self.store.set("paused", row.get_active())

    def _on_shovel_toggled(self, row, _param) -> None:
        if self._syncing:
            return
        self.store.set("shovel_mode", row.get_active())

    def _on_critter_kind_selected(self, row, _param) -> None:
        if self._syncing:
            return
        self.store.set("critter_kind", PET_KINDS[row.get_selected()][0])

    def _on_critter_toggled(self, row, _param) -> None:
        if self._syncing:
            return
        self.store.set("critter_enabled", row.get_active())

    def _on_call_yeti(self, _button) -> None:
        self.store.set("critter_call", int(self._config.critter_call) + 1)

    def _on_plow_toggled(self, row, _param) -> None:
        if self._syncing:
            return
        self.store.set("plow_enabled", row.get_active())

    def _on_accumulate_toggled(self, row, _param) -> None:
        if self._syncing:
            return
        self.store.set("accumulate", row.get_active())

    def _on_clear_snow(self, _button) -> None:
        self.store.set("clear_count", int(self._config.clear_count) + 1)

    def _on_fps_selected(self, row, _param) -> None:
        if self._syncing:
            return
        index = row.get_selected()
        if 0 <= index < len(FPS_OPTIONS):
            self.store.set("render_fps", FPS_OPTIONS[index])

    def _on_lite_toggled(self, row, _param) -> None:
        if self._syncing:
            return
        self.store.set("lite_mode", row.get_active())

    def _on_lights_toggled(self, row, _param) -> None:
        if self._syncing:
            return
        self.store.set("lights_enabled", row.get_active())

    def _on_palette_selected(self, row, _param) -> None:
        if self._syncing:
            return
        index = row.get_selected()
        if 0 <= index < len(LIGHT_PALETTES):
            self.store.set("lights_palette", LIGHT_PALETTES[index][0])

    def _on_scene_selected(self, row, _param) -> None:
        if self._syncing:
            return
        index = row.get_selected()
        if 0 <= index < len(LIGHT_SCENES):
            self.store.set("lights_scene", LIGHT_SCENES[index][0])

    def _on_scale_changed(self, scale, key: str) -> None:
        if self._syncing:
            return
        value = scale.get_value()
        integer = key in ("intensity", "lights_count", "lights_spans")
        self._schedule(key, int(value) if integer else float(value))

    def _schedule(self, key: str, value) -> None:
        timer = self._timers.pop(key, None)
        if timer is not None:
            GLib.source_remove(timer)
        self._timers[key] = GLib.timeout_add(120, self._flush, key, value)

    def _flush(self, key: str, value) -> bool:
        self._timers.pop(key, None)
        self.store.set(key, value)
        return GLib.SOURCE_REMOVE

    def _on_reset(self, _button) -> None:
        self.store.update(
            effect="snow",
            intensity=160,
            size=2.5,
            speed=70.0,
            wind=0.0,
            paused=False,
            overlay_mode="above",
            lights_enabled=False,
            lights_palette="classic",
            lights_scene="twinkle",
            lights_count=24,
            lights_brightness=1.0,
            lights_twinkle=1.0,
            lights_sag=70.0,
            lights_top_margin=0.0,
            lights_bulb_size=7.0,
            lights_spans=4,
            render_fps=60,
            accumulate=True,
            accumulation_height=36.0,
            accumulation_rate=1.5,
            plow_enabled=True,
            plow_interval=5.0,
            shovel_mode=False,
            critter_kind="cat",
            critter_enabled=True,
            critter_interval=3.0,
            critter_speed=30.0,
        )

    def _on_destroy(self, _window) -> None:
        for timer in self._timers.values():
            GLib.source_remove(timer)
        self._timers.clear()
        self.store.unwatch(self._on_config_changed)
