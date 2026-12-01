"""Configuración compartida mediante GSettings.

La aplicación, el overlay y la extensión de GNOME Shell leen y escriben el
mismo esquema (``io.github.glacia.Glacia``), cuya ruta de dconf es
``/io/github/glacia/Glacia/``. Como dconf indexa por ruta y no por origen del
esquema, cualquier componente que cargue una copia compilada del XML ve los
mismos valores.

Durante el desarrollo no hace falta instalar nada: si el esquema no está en el
sistema se compila automáticamente en ``~/.cache/glacia/schemas``.
"""

from __future__ import annotations

import dataclasses
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

from . import APP_ID

SCHEMA_ID = APP_ID
SCHEMA_PATH = "/io/github/glacia/Glacia/"


@dataclass
class Config:
    """Instantánea tipada de la configuración."""

    effect: str = "snow"
    language: str = "en"
    intensity: int = 160
    size: float = 2.5
    speed: float = 70.0
    wind: float = 0.0
    paused: bool = False
    overlay_mode: str = "above"
    monitors: list[str] = field(default_factory=list)
    accumulate: bool = True
    accumulation_height: float = 36.0
    accumulation_rate: float = 1.5
    clear_count: int = 0
    plow_enabled: bool = True
    plow_interval: float = 5.0
    render_fps: int = 60
    lite_mode: bool = False
    shovel_mode: bool = False
    critter_kind: str = "cat"
    critter_enabled: bool = True
    critter_interval: float = 3.0
    critter_speed: float = 30.0
    critter_call: int = 0

    lights_enabled: bool = False
    lights_palette: str = "classic"
    lights_scene: str = "twinkle"
    lights_count: int = 24
    lights_brightness: float = 1.0
    lights_twinkle: float = 1.0
    lights_sag: float = 70.0
    lights_top_margin: float = 0.0
    lights_bulb_size: float = 7.0
    lights_spans: int = 4

    @property
    def above(self) -> bool:
        """True si el efecto debe dibujarse sobre las ventanas."""
        return self.overlay_mode != "background"


#: nombre del campo en Python -> nombre de la clave en GSettings
KEY_OF = {f.name: f.name.replace("_", "-") for f in dataclasses.fields(Config)}


def _dev_schema_source() -> Gio.SettingsSchemaSource | None:
    """Compila el esquema del repositorio en la caché del usuario."""
    xml = Path(__file__).resolve().parents[2] / "data" / f"{SCHEMA_ID}.gschema.xml"
    if not xml.exists():
        return None
    cache = Path(GLib.get_user_cache_dir()) / "glacia" / "schemas"
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / xml.name
    source = Gio.SettingsSchemaSource.new_from_directory(
        str(cache), Gio.SettingsSchemaSource.get_default(), False
    )
    stale = (
        not target.exists()
        or target.stat().st_mtime < xml.stat().st_mtime
        or source.lookup(SCHEMA_ID, True) is None
    )
    if stale:
        shutil.copyfile(xml, target)
        compiler = next(
            (
                candidate
                for candidate in (
                    "/usr/bin/glib-compile-schemas",
                    "/usr/local/bin/glib-compile-schemas",
                )
                if Path(candidate).exists()
            ),
            None,
        ) or shutil.which("glib-compile-schemas")
        if compiler is None:
            print("[glacia] falta glib-compile-schemas", flush=True)
            return None
        result = subprocess.run(
            [compiler, "--targetdir", str(cache), str(cache)],
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0 or not (cache / "gschemas.compiled").exists():
            print(
                "[glacia] no se pudo compilar el esquema:\n"
                + (result.stderr or result.stdout),
                flush=True,
            )
            for artifact in (cache / "gschemas.compiled",):
                artifact.unlink(missing_ok=True)
            return None
        source = Gio.SettingsSchemaSource.new_from_directory(
            str(cache), Gio.SettingsSchemaSource.get_default(), False
        )
    return source


def _locate_schema() -> Gio.SettingsSchema | None:
    default = Gio.SettingsSchemaSource.get_default()
    if default is not None:
        schema = default.lookup(SCHEMA_ID, True)
        if schema is not None:
            return schema
    dev = _dev_schema_source()
    if dev is not None:
        return dev.lookup(SCHEMA_ID, True)
    return None


class ConfigStore:
    """Envoltorio fino sobre Gio.Settings con notificación de cambios."""

    def __init__(self) -> None:
        schema = _locate_schema()
        self.schema_available = schema is not None
        self._settings: Gio.Settings | None = (
            Gio.Settings.new_full(schema, None, None) if schema is not None else None
        )
        self._callbacks: list[Callable[[Config, str], None]] = []
        if self._settings is not None:
            self._settings.connect("changed", self._on_changed)

    # -- lectura / escritura ------------------------------------------------
    def load(self) -> Config:
        config = Config()
        settings = self._settings
        if settings is None:
            return config
        for name, key in KEY_OF.items():
            try:
                setattr(config, name, settings.get_value(key).unpack())
            except Exception:  # esquema antiguo sin esa clave
                pass
        # Solo nieve por ahora; cualquier valor antiguo (rain, etc.) se corrige.
        if config.effect != "snow":
            config.effect = "snow"
            try:
                settings.set_string("effect", "snow")
            except Exception:
                pass
        if config.language not in ("en", "es", "system"):
            config.language = "en"
        return config

    def set(self, name: str, value) -> None:
        settings = self._settings
        if settings is None:
            return
        key = KEY_OF[name]
        type_string = settings.get_value(key).get_type_string()
        if type_string == "b":
            settings.set_boolean(key, bool(value))
        elif type_string == "i":
            settings.set_int(key, int(value))
        elif type_string == "u":
            settings.set_uint(key, int(value))
        elif type_string == "d":
            settings.set_double(key, float(value))
        elif type_string == "s":
            settings.set_string(key, str(value))
        elif type_string == "as":
            settings.set_strv(key, list(value))
        else:  # pragma: no cover - esquema inesperado
            raise TypeError(f"tipo GSettings no soportado: {type_string}")

    def update(self, **values) -> None:
        """Aplica varios cambios como una sola operación."""
        settings = self._settings
        if settings is None:
            return
        settings.delay()
        try:
            for name, value in values.items():
                self.set(name, value)
        finally:
            settings.apply()

    # -- observación --------------------------------------------------------
    def watch(self, callback: Callable[[Config, str], None]) -> None:
        """Registra ``callback(config, key)`` para cada cambio."""
        self._callbacks.append(callback)

    def unwatch(self, callback: Callable[[Config, str], None]) -> None:
        """Deja de notificar a un observador (p. ej. al cerrar una ventana)."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def _on_changed(self, _settings: Gio.Settings, key: str) -> None:
        config = self.load()
        for callback in list(self._callbacks):
            try:
                callback(config, key)
            except Exception as error:  # un observador roto no debe tumbar la app
                print(f"[glacia] error en observador de {key}: {error}", flush=True)
