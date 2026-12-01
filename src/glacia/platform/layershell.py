"""Envoltorio opcional de gtk4-layer-shell.

Solo existe en Wayland y en compositores que implementan
``zwlr_layer_shell_v1``: KDE Plasma, Sway, Hyprland/wlroots, COSMIC, Mir.
Mutter (GNOME) no lo implementa, por eso aquí todo es tolerante a fallos y la
biblioteca se carga de forma perezosa (así GNOME no paga ni un mensaje de más).
"""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk

_LAYER_SHELL = None
_LOAD_ATTEMPTED = False


def _is_wayland() -> bool:
    display = Gdk.Display.get_default()
    return display is not None and "Wayland" in display.__class__.__name__


def _is_gnome() -> bool:
    return "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


def _library():
    """Carga Gtk4LayerShell solo si puede ser útil en esta sesión."""
    global _LAYER_SHELL, _LOAD_ATTEMPTED
    if _LOAD_ATTEMPTED:
        return _LAYER_SHELL
    _LOAD_ATTEMPTED = True
    try:  # pragma: no cover - depende de la sesión
        gi.require_version("Gtk4LayerShell", "1.0")
        from gi.repository import Gtk4LayerShell

        _LAYER_SHELL = Gtk4LayerShell
    except (ValueError, ImportError):
        _LAYER_SHELL = None
    return _LAYER_SHELL


def available() -> bool:
    """True si el compositor actual admite layer-shell."""
    if _is_gnome() or not _is_wayland():
        return False
    shell = _library()
    if shell is None:
        return False
    try:
        return bool(shell.is_supported())
    except Exception:
        return False


def setup(
    window,
    monitor=None,
    *,
    above: bool = True,
    namespace: str = "glacia",
    height: int | None = None,
) -> bool:
    """Convierte ``window`` en una superficie layer-shell.

    Sin ``height`` se ancla a los cuatro bordes (monitor completo). Con
    ``height`` se ancla arriba, izquierda y derecha, y la superficie ocupa solo
    esa franja (guirnalda de luces).
    """
    if not available():
        return False
    shell = _library()

    shell.init_for_window(window)
    shell.set_namespace(window, namespace)
    apply_mode(window, above)
    if height is None:
        edges = (shell.Edge.TOP, shell.Edge.BOTTOM, shell.Edge.LEFT, shell.Edge.RIGHT)
    else:
        edges = (shell.Edge.TOP, shell.Edge.LEFT, shell.Edge.RIGHT)
        window.set_size_request(-1, int(height))
    for edge in edges:
        shell.set_anchor(window, edge, True)
    shell.set_exclusive_zone(window, -1)  # no reserva espacio útil
    shell.set_keyboard_mode(window, shell.KeyboardMode.NONE)
    if monitor is not None:
        shell.set_monitor(window, monitor)
    return True


def apply_mode(window, above: bool) -> None:
    """Cambia entre 'sobre ventanas' y 'solo escritorio' en caliente."""
    shell = _library()
    if shell is None:
        return
    shell.set_layer(window, shell.Layer.OVERLAY if above else shell.Layer.BACKGROUND)
