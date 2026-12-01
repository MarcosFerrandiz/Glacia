#!/usr/bin/env python3
"""Deja Glacia habilitada en GNOME para el próximo inicio de sesión.

Se usa cuando ``gnome-extensions enable`` falla porque el shell todavía no
conoce la extensión (se instaló después de iniciar la sesión). No toca las
demás extensiones de la lista.
"""

from __future__ import annotations

import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio

UUID = "glacia@glacia.github.io"


def main() -> int:
    try:
        settings = Gio.Settings.new("org.gnome.shell")
    except Exception as error:
        print(f"No se pudo abrir la configuración de GNOME: {error}", file=sys.stderr)
        return 1

    if settings.get_boolean("disable-user-extensions"):
        print(
            "Las extensiones de usuario están desactivadas "
            "(org.gnome.shell disable-user-extensions). Actívalas primero.",
            file=sys.stderr,
        )
        return 1

    current = list(settings.get_strv("enabled-extensions"))
    if UUID in current:
        print(f"{UUID} ya estaba habilitada.")
        return 0

    current.append(UUID)
    settings.set_strv("enabled-extensions", current)
    settings.sync()
    print(f"{UUID} habilitada para el próximo inicio de sesión.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
