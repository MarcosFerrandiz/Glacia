"""Backend X11: ventana visible encima, con clics transparentes.

GTK4 ya no expone ``set_keep_above`` ni los type hints de GTK3, y no tiene una
API para la región de entrada. Se resuelve con libX11/libXext mediante ctypes:

* ``_NET_WM_WINDOW_TYPE_DOCK`` antes de mapear (sin decoración ni foco),
* ``_NET_WM_STATE_ABOVE`` + ``SKIP_TASKBAR`` por ClientMessage al root,
* ``XShapeCombineRectangles(ShapeInput, región vacía)`` para click-through.

Es *best effort*: depende del gestor de ventanas, pero funciona con Mutter,
KWin y la mayoría de WMs EWMH.
"""

from __future__ import annotations

import ctypes
import ctypes.util

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("GdkX11", "4.0")
from gi.repository import GdkX11

_ATOM = ctypes.c_ulong
_WINDOW = ctypes.c_ulong
_DISPLAY = ctypes.c_void_p

XA_ATOM = 4
XA_WINDOW = 33
CLIENT_MESSAGE = 33
SUBSTRUCTURE_NOTIFY = 0x00080000
SUBSTRUCTURE_REDIRECT = 0x00100000
PROP_MODE_REPLACE = 0
SHAPE_INPUT = 2
SHAPE_SET = 0
SHAPE_UNSORTED = 0

_warned: set[str] = set()

try:  # pragma: no cover - depende de las bibliotecas del sistema
    _x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    _xext = ctypes.CDLL(ctypes.util.find_library("Xext") or "libXext.so.6")

    _x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    _x11.XOpenDisplay.restype = _DISPLAY
    _x11.XInternAtom.argtypes = [_DISPLAY, ctypes.c_char_p, ctypes.c_int]
    _x11.XInternAtom.restype = _ATOM
    _x11.XDefaultRootWindow.argtypes = [_DISPLAY]
    _x11.XDefaultRootWindow.restype = _WINDOW
    _x11.XChangeProperty.argtypes = [
        _DISPLAY, _WINDOW, _ATOM, _ATOM, ctypes.c_int, ctypes.c_int,
        ctypes.c_void_p, ctypes.c_int,
    ]
    _x11.XSendEvent.argtypes = [
        _DISPLAY, _WINDOW, ctypes.c_int, ctypes.c_long, ctypes.c_void_p,
    ]
    _x11.XRaiseWindow.argtypes = [_DISPLAY, _WINDOW]
    _x11.XGetInputFocus.argtypes = [_DISPLAY, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int)]
    _x11.XSetInputFocus.argtypes = [_DISPLAY, _WINDOW, ctypes.c_int, ctypes.c_ulong]
    _x11.XGetWindowProperty.argtypes = [
        _DISPLAY, _WINDOW, _ATOM, ctypes.c_long, ctypes.c_long, ctypes.c_int,
        _ATOM, ctypes.POINTER(_ATOM), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    _x11.XGetWindowProperty.restype = ctypes.c_int
    _x11.XFree.argtypes = [ctypes.c_void_p]
    _x11.XSetWMHints.argtypes = [_DISPLAY, _WINDOW, ctypes.c_void_p]
    _x11.XMoveResizeWindow.argtypes = [
        _DISPLAY, _WINDOW, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint,
    ]
    _x11.XFlush.argtypes = [_DISPLAY]
    _x11.XSetErrorHandler.argtypes = [ctypes.c_void_p]
    _x11.XSetErrorHandler.restype = ctypes.c_void_p
    _xext.XShapeCombineRectangles.argtypes = [
        _DISPLAY, _WINDOW, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ]
    _AVAILABLE = True
except OSError:  # pragma: no cover
    _x11 = _xext = None
    _AVAILABLE = False


class _WMHints(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_long),
        ("input", ctypes.c_int),
        ("initial_state", ctypes.c_int),
        ("icon_pixmap", ctypes.c_ulong),
        ("icon_window", ctypes.c_ulong),
        ("icon_x", ctypes.c_int),
        ("icon_y", ctypes.c_int),
        ("icon_mask", ctypes.c_ulong),
        ("window_group", ctypes.c_ulong),
    ]


class _ClientMessage(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("message_type", ctypes.c_ulong),
        ("format", ctypes.c_int),
        ("data", ctypes.c_long * 5),
    ]


class _XEvent(ctypes.Union):
    _fields_ = [("xclient", _ClientMessage), ("pad", ctypes.c_long * 24)]


class _XErrorEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("display", _DISPLAY),
        ("resourceid", ctypes.c_ulong),
        ("serial", ctypes.c_ulong),
        ("error_code", ctypes.c_ubyte),
        ("request_code", ctypes.c_ubyte),
        ("minor_code", ctypes.c_ubyte),
    ]


#: errores benignos cuando una ventana desaparece entre dos llamadas Xlib
_BAD_WINDOW = 3
_BAD_DRAWABLE = 9
_previous_error_handler = None
_error_handler = None


def available() -> bool:
    return _AVAILABLE


def _install_error_handler() -> None:
    """Evita que un BadWindow asíncrono termine el proceso.

    Xlib instala por defecto un manejador que aborta. El nuestro ignora los
    errores de ventana/drawable (carreras al destruir actores) y delega el
    resto en el manejador anterior si existía.
    """
    global _previous_error_handler, _error_handler
    if not _AVAILABLE:
        return
    handler_type = ctypes.CFUNCTYPE(ctypes.c_int, _DISPLAY, ctypes.c_void_p)

    def _on_error(display, event):
        try:
            error = ctypes.cast(event, ctypes.POINTER(_XErrorEvent)).contents
            if error.error_code in (_BAD_WINDOW, _BAD_DRAWABLE):
                return 0
        except Exception:
            pass
        if _previous_error_handler:
            try:
                return handler_type(_previous_error_handler)(display, event)
            except Exception:
                return 0
        return 0

    _error_handler = handler_type(_on_error)
    try:
        _previous_error_handler = _x11.XSetErrorHandler(
            ctypes.cast(_error_handler, ctypes.c_void_p)
        )
    except Exception:
        _error_handler = None


_install_error_handler()


def _warn(where: str, error: Exception) -> None:
    if where not in _warned:
        _warned.add(where)
        print(f"[glacia] X11 {where}: {error}", flush=True)


#: conexión Xlib propia; GDK devuelve el puntero envuelto en un boxed type que
#: no se puede convertir a entero, así que se abre una conexión adicional.
_display_pointer = None


def _display() -> int | None:
    global _display_pointer
    if _display_pointer is None:
        pointer = _x11.XOpenDisplay(None)
        if not pointer:
            return None
        _display_pointer = int(pointer)
    return _display_pointer


def _target(window) -> tuple[int, int] | None:
    """Devuelve (display, xid) o None si no estamos en X11."""
    try:
        display = window.get_display()
        if "X11" not in display.__class__.__name__:
            return None
        surface = window.get_surface()
        if surface is None:
            return None
        xid = GdkX11.X11Surface.get_xid(surface)
        xdisplay = _display()
        if not xdisplay or not xid:
            return None
        return xdisplay, int(xid)
    except Exception as error:  # pragma: no cover
        _warn("target", error)
        return None


def _atom(display: int, name: bytes) -> int:
    return int(_x11.XInternAtom(display, name, False))


def _set_atom_list(display: int, xid: int, prop: bytes, atoms: list[bytes]) -> None:
    values = (_ATOM * len(atoms))(*[_atom(display, name) for name in atoms])
    _x11.XChangeProperty(
        display, xid, _atom(display, prop), XA_ATOM, 32, PROP_MODE_REPLACE,
        ctypes.cast(values, ctypes.c_void_p), len(atoms),
    )


def _send_state(display: int, xid: int, atoms: list[bytes], *, add: bool = True) -> None:
    root = int(_x11.XDefaultRootWindow(display))
    for name in atoms:
        event = _XEvent()
        event.xclient.type = CLIENT_MESSAGE
        event.xclient.serial = 0
        event.xclient.send_event = 1
        event.xclient.display = display
        event.xclient.window = xid
        event.xclient.message_type = _atom(display, b"_NET_WM_STATE")
        event.xclient.format = 32
        event.xclient.data[0] = 1 if add else 0  # _NET_WM_STATE_ADD/REMOVE
        event.xclient.data[1] = _atom(display, name)
        event.xclient.data[2] = 0
        event.xclient.data[3] = 1  # origen: aplicación
        event.xclient.data[4] = 0
        _x11.XSendEvent(
            display, root, False, SUBSTRUCTURE_REDIRECT | SUBSTRUCTURE_NOTIFY,
            ctypes.byref(event),
        )


def prepare(window) -> None:
    """Antes de mapear: tipo dock, sin foco ni entrada de tareas."""
    target = _target(window)
    if target is None:
        return
    display, xid = target
    try:
        _set_atom_list(display, xid, b"_NET_WM_WINDOW_TYPE", [b"_NET_WM_WINDOW_TYPE_DOCK"])
        _set_atom_list(
            display, xid, b"_NET_WM_STATE",
            [b"_NET_WM_STATE_ABOVE", b"_NET_WM_STATE_SKIP_TASKBAR", b"_NET_WM_STATE_SKIP_PAGER"],
        )
        _apply_no_focus(display, xid)
        _x11.XFlush(display)
    except Exception as error:  # pragma: no cover
        _warn("prepare", error)


def _apply_no_focus(display: int, xid: int) -> None:
    """ICCCM + EWMH: la ventana no acepta foco ni lo pide al mapearse."""
    hints = _WMHints()
    hints.flags = 1  # InputHint
    hints.input = 0
    _x11.XSetWMHints(display, xid, ctypes.byref(hints))
    value = (ctypes.c_ulong * 1)(0)
    _x11.XChangeProperty(
        display, xid, _atom(display, b"_NET_WM_USER_TIME"),
        _atom(display, b"CARDINAL"), 32,
        PROP_MODE_REPLACE, ctypes.cast(value, ctypes.c_void_p), 1,
    )


def set_input_transparent(window) -> None:
    """Región de entrada vacía: todos los clics atraviesan la ventana."""
    target = _target(window)
    if target is None:
        return
    display, xid = target
    try:
        _xext.XShapeCombineRectangles(
            display, xid, SHAPE_INPUT, 0, 0, None, 0, SHAPE_SET, SHAPE_UNSORTED
        )
        _x11.XFlush(display)
    except Exception as error:  # pragma: no cover
        _warn("shape", error)


def setup(window, monitor=None, height: int | None = None) -> None:
    """Tras mapear: siempre encima, sin foco y sobre un monitor/franja."""
    target = _target(window)
    if target is None:
        return
    display, xid = target
    try:
        set_input_transparent(window)
        _apply_no_focus(display, xid)
        _send_state(display, xid, [b"_NET_WM_STATE_ABOVE", b"_NET_WM_STATE_SKIP_TASKBAR"])
        _send_state(display, xid, [b"_NET_WM_STATE_DEMANDS_ATTENTION"], add=False)
        _x11.XRaiseWindow(display, xid)
        if monitor is not None:
            geometry = monitor.get_geometry()
            scale = monitor.get_scale_factor()
            box_height = int(height) if height else int(geometry.height)
            _x11.XMoveResizeWindow(
                display, xid,
                int(geometry.x * scale), int(geometry.y * scale),
                int(geometry.width * scale), int(box_height * scale),
            )
        _x11.XFlush(display)
    except Exception as error:  # pragma: no cover
        _warn("setup", error)


def active_window() -> int:
    """XID de la ventana activa según EWMH (0 si no hay / es Wayland)."""
    pointer = _display()
    if not pointer:
        return 0
    actual_type = _ATOM(0)
    actual_format = ctypes.c_int(0)
    items = ctypes.c_ulong(0)
    after = ctypes.c_ulong(0)
    data = ctypes.c_void_p()
    try:
        status = _x11.XGetWindowProperty(
            pointer, int(_x11.XDefaultRootWindow(pointer)),
            _atom(pointer, b"_NET_ACTIVE_WINDOW"), 0, 1, False,
            _atom(pointer, b"WINDOW"),
            ctypes.byref(actual_type), ctypes.byref(actual_format),
            ctypes.byref(items), ctypes.byref(after), ctypes.byref(data),
        )
        if (
            status != 0
            or actual_type.value != XA_WINDOW
            or actual_format.value != 32
            or items.value < 1
            or not data.value
        ):
            return 0
        return int(ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))[0])
    except Exception as error:  # pragma: no cover
        _warn("active", error)
        return 0
    finally:
        if data.value:
            _x11.XFree(data)


def _activate(display: int, xid: int, window: int) -> None:
    root = int(_x11.XDefaultRootWindow(display))
    event = _XEvent()
    event.xclient.type = CLIENT_MESSAGE
    event.xclient.send_event = 1
    event.xclient.display = display
    event.xclient.window = window
    event.xclient.message_type = _atom(display, b"_NET_ACTIVE_WINDOW")
    event.xclient.format = 32
    event.xclient.data[0] = 2  # origen: paginador (evita la protección antirrobo)
    event.xclient.data[1] = 0  # CurrentTime
    event.xclient.data[2] = xid
    _x11.XSendEvent(
        display, root, False, SUBSTRUCTURE_REDIRECT | SUBSTRUCTURE_NOTIFY,
        ctypes.byref(event),
    )
    _x11.XFlush(display)


def release_focus(window, previous: int = 0) -> None:
    """Devuelve el foco si el WM nos lo dio al mapear la ventana.

    ``previous`` es el XID que estaba activo antes de mapear (0 si era una
    ventana Wayland, que no se puede reactivar desde X11). En ese caso se pasa
    el foco al puntero, que es lo más inocuo posible.
    """
    target = _target(window)
    if target is None:
        return
    display, xid = target
    try:
        if active_window() != xid:
            return
        if previous and previous != xid:
            _activate(display, xid, previous)
            return
        _x11.XSetInputFocus(display, 1, 1, 0)  # PointerRoot
        _x11.XFlush(display)
    except Exception as error:  # pragma: no cover
        _warn("focus", error)
