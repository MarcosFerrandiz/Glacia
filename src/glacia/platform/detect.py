"""Detección del backend de superposición disponible."""

from __future__ import annotations

import os

import gi

gi.require_version("Gdk", "4.0")
from gi.repository import Gdk

from ..i18n import N_

LAYER_SHELL = "layer-shell"
X11 = "x11"
GNOME = "gnome"
PREVIEW = "preview"

DESCRIPTIONS = {
    LAYER_SHELL: N_("Wayland overlay (layer-shell)"),
    X11: N_("always-on-top X11 window with click-through"),
    GNOME: N_("GNOME Shell extension"),
    PREVIEW: N_("preview window"),
}


def session_type() -> str:
    return os.environ.get("XDG_SESSION_TYPE", "").lower()


def desktop_names() -> str:
    return os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


def is_gnome() -> bool:
    return "GNOME" in desktop_names()


def gdk_is_x11(display: Gdk.Display | None = None) -> bool:
    display = display or Gdk.Display.get_default()
    if display is None:
        return session_type() == "x11"
    return "X11" in display.__class__.__name__


def detect(display: Gdk.Display | None = None, *, prefer_preview: bool = False) -> str:
    """Elige el backend con la mejor calidad posible en esta sesión."""
    if prefer_preview:
        return PREVIEW

    from . import layershell

    if layershell.available():
        return LAYER_SHELL
    if gdk_is_x11(display):
        return X11
    if is_gnome():
        return GNOME
    return PREVIEW
