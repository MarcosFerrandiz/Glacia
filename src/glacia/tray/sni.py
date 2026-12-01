"""Item de bandeja según ``org.kde.StatusNotifierItem``.

Funciona con el applet nativo de KDE Plasma y con la extensión AppIndicator de
GNOME (paquete ``gnome-shell-extension-appindicator``). El registro se hace por
*ruta de objeto* sobre la conexión de la propia aplicación, así que no hace
falta un nombre de bus adicional.
"""

from __future__ import annotations

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib

from . import icon

SNI_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="u" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconPixmap" type="a(iiay)" access="read"/>
    <property name="OverlayIconName" type="s" access="read"/>
    <property name="OverlayIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionMovieName" type="s" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <method name="ContextMenu">
      <arg type="i" direction="in"/>
      <arg type="i" direction="in"/>
    </method>
    <method name="Activate">
      <arg type="i" direction="in"/>
      <arg type="i" direction="in"/>
    </method>
    <method name="SecondaryActivate">
      <arg type="i" direction="in"/>
      <arg type="i" direction="in"/>
    </method>
    <method name="Scroll">
      <arg type="i" direction="in"/>
      <arg type="s" direction="in"/>
    </method>
    <signal name="NewTitle"/>
    <signal name="NewIcon"/>
    <signal name="NewAttentionIcon"/>
    <signal name="NewOverlayIcon"/>
    <signal name="NewToolTip"/>
    <signal name="NewStatus">
      <arg type="s"/>
    </signal>
  </interface>
</node>
"""

WATCHER_NAME = "org.kde.StatusNotifierWatcher"
WATCHER_PATH = "/StatusNotifierWatcher"
WATCHER_IFACE = "org.kde.StatusNotifierWatcher"
ITEM_IFACE = "org.kde.StatusNotifierItem"


class StatusNotifierItem:
    def __init__(
        self,
        *,
        app_id: str,
        title: str,
        object_path: str,
        menu_path: str,
        icon_name: str = "",
        subtitle: str = "Efectos ambientales",
        on_activate=None,
        on_secondary=None,
        on_scroll=None,
    ) -> None:
        self._app_id = app_id
        self._title = title
        self._subtitle = subtitle
        self._icon_name = icon_name
        self._path = object_path
        self._menu_path = menu_path
        self._pixmaps = icon.pixmaps()
        self._on_activate = on_activate
        self._on_secondary = on_secondary
        self._on_scroll = on_scroll
        self._registration = 0

        self._connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        node = Gio.DBusNodeInfo.new_for_xml(SNI_XML)
        self._registration = self._connection.register_object(
            object_path,
            node.interfaces[0],
            self._on_method_call,
            self._on_get_property,
            None,
        )

    # -- público ------------------------------------------------------------
    def register(self) -> None:
        """Se anuncia al watcher; si no existe, la app sigue funcionando."""
        self._connection.call(
            WATCHER_NAME,
            WATCHER_PATH,
            WATCHER_IFACE,
            "RegisterStatusNotifierItem",
            GLib.Variant("(s)", (self._path,)),
            None,
            Gio.DBusCallFlags.NONE,
            3000,
            None,
            self._on_registered,
        )

    def set_title(self, title: str) -> None:
        self._title = title
        self._emit("NewTitle")

    def unregister(self) -> None:
        if self._registration:
            self._connection.unregister_object(self._registration)
            self._registration = 0

    # -- internos -----------------------------------------------------------
    def _on_registered(self, connection, result) -> None:
        try:
            connection.call_finish(result)
        except GLib.Error as error:
            print(
                "[glacia] no hay StatusNotifierWatcher "
                f"(instala gnome-shell-extension-appindicator): {error.message}",
                flush=True,
            )

    def _emit(self, signal: str, variant: GLib.Variant | None = None) -> None:
        try:
            self._connection.emit_signal(None, self._path, ITEM_IFACE, signal, variant)
        except Exception as error:  # pragma: no cover
            print(f"[glacia] SNI {signal}: {error}", flush=True)

    def _on_method_call(
        self, _conn, _sender, _path, _iface, method, params, invocation
    ) -> None:
        try:
            if method == "Activate":
                if self._on_activate is not None:
                    self._on_activate()
            elif method == "SecondaryActivate":
                if self._on_secondary is not None:
                    self._on_secondary()
            elif method == "Scroll":
                delta, orientation = params.unpack()
                if self._on_scroll is not None:
                    self._on_scroll(delta, orientation)
            invocation.return_value(None)
        except Exception as error:  # pragma: no cover
            print(f"[glacia] SNI {method}: {error}", flush=True)
            invocation.return_value(None)

    def _on_get_property(self, _conn, _sender, _path, _iface, prop):
        if prop == "Category":
            return GLib.Variant("s", "ApplicationStatus")
        if prop == "Id":
            return GLib.Variant("s", self._app_id)
        if prop == "Title":
            return GLib.Variant("s", self._title)
        if prop == "Status":
            return GLib.Variant("s", "Active")
        if prop == "WindowId":
            return GLib.Variant("u", 0)
        if prop == "IconName":
            return GLib.Variant("s", self._icon_name)
        if prop in ("IconPixmap", "OverlayIconPixmap", "AttentionIconPixmap"):
            values = self._pixmaps if prop == "IconPixmap" else []
            return GLib.Variant("a(iiay)", values)
        if prop in ("OverlayIconName", "AttentionIconName", "AttentionMovieName"):
            return GLib.Variant("s", "")
        if prop == "ToolTip":
            return GLib.Variant(
                "(sa(iiay)ss)",
                ("", self._pixmaps[:1], self._title, self._subtitle),
            )
        if prop == "ItemIsMenu":
            return GLib.Variant("b", False)
        if prop == "Menu":
            return GLib.Variant("o", self._menu_path)
        return None
