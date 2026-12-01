"""Implementación mínima pero completa de ``com.canonical.dbusmenu``.

Es el menú contextual que los anfitriones de bandeja (KDE Plasma y la
extensión AppIndicator de GNOME) piden por D-Bus. Se implementa sobre Gio para
no arrastrar GTK3, que no puede convivir con GTK4 en el mismo proceso.
"""

from __future__ import annotations

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib

MENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg type="i" direction="in" name="parentId"/>
      <arg type="i" direction="in" name="recursionDepth"/>
      <arg type="as" direction="in" name="propertyNames"/>
      <arg type="u" direction="out" name="revision"/>
      <arg type="(ia{sv}av)" direction="out" name="layout"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" direction="in" name="ids"/>
      <arg type="as" direction="in" name="propertyNames"/>
      <arg type="a(ia{sv})" direction="out" name="properties"/>
    </method>
    <method name="GetProperty">
      <arg type="i" direction="in" name="id"/>
      <arg type="s" direction="in" name="name"/>
      <arg type="v" direction="out" name="value"/>
    </method>
    <method name="Event">
      <arg type="i" direction="in" name="id"/>
      <arg type="s" direction="in" name="eventId"/>
      <arg type="v" direction="in" name="data"/>
      <arg type="u" direction="in" name="timestamp"/>
    </method>
    <method name="EventGroup">
      <arg type="a(isvu)" direction="in" name="events"/>
      <arg type="ai" direction="out" name="idErrors"/>
    </method>
    <method name="AboutToShow">
      <arg type="i" direction="in" name="id"/>
      <arg type="b" direction="out" name="needUpdate"/>
    </method>
    <method name="AboutToShowGroup">
      <arg type="ai" direction="in" name="ids"/>
      <arg type="ai" direction="out" name="updatesNeeded"/>
      <arg type="ai" direction="out" name="idErrors"/>
    </method>
    <signal name="ItemsPropertiesUpdated">
      <arg type="a(ia{sv})" name="updatedProps"/>
      <arg type="a(ias)" name="removedProps"/>
    </signal>
    <signal name="LayoutUpdated">
      <arg type="u" name="revision"/>
      <arg type="i" name="parent"/>
    </signal>
    <signal name="ItemActivationRequested">
      <arg type="i" name="id"/>
      <arg type="u" name="timestamp"/>
    </signal>
  </interface>
</node>
"""

IFACE = "com.canonical.dbusmenu"


def item_properties(item: "MenuItem") -> dict[str, GLib.Variant]:
    """Propiedades D-Bus de un nodo del menú."""
    props: dict[str, GLib.Variant] = {
        "label": GLib.Variant("s", item.label),
        "enabled": GLib.Variant("b", bool(item.enabled)),
        "visible": GLib.Variant("b", bool(item.visible)),
    }
    if item.toggle_type is not None:
        props["toggle-type"] = GLib.Variant("s", item.toggle_type)
        props["toggle-state"] = GLib.Variant("i", 1 if item.toggle_state else 0)
    if item.item_type is not None:
        props["type"] = GLib.Variant("s", item.item_type)
    if item.children:
        props["children-display"] = GLib.Variant("s", "submenu")
    return props


def layout_variant(item: "MenuItem", depth: int) -> GLib.Variant:
    """Serializa un nodo como ``(ia{sv}av)``.

    Importante: el tipo ``av`` ya envuelve cada elemento en una variante, así
    que los hijos se pasan como ``(ia{sv}av)`` *sin* envolverlos otra vez. Un
    ``v`` extra hace que AppIndicator falle con
    ``TypeError: (destructured parameter) is not iterable``.
    """
    children: list[GLib.Variant] = []
    if depth != 0:
        child_depth = -1 if depth < 0 else depth - 1
        children = [
            layout_variant(child, child_depth) for child in item.children
        ]
    return GLib.Variant("(ia{sv}av)", (item.id, item_properties(item), children))


class MenuItem:
    """Nodo del menú. ``item_id`` debe ser único; la raíz es 0."""

    def __init__(
        self,
        item_id: int,
        label: str = "",
        *,
        enabled: bool = True,
        visible: bool = True,
        toggle_type: str | None = None,
        toggle_state: bool = False,
        item_type: str | None = None,
        children: list["MenuItem"] | None = None,
        callback=None,
    ) -> None:
        self.id = item_id
        self.label = label
        self.enabled = enabled
        self.visible = visible
        self.toggle_type = toggle_type  # "checkmark" | "radio" | None
        self.toggle_state = toggle_state
        self.item_type = item_type  # "separator" | None
        self.children = children or []
        self.callback = callback


class DBusMenu:
    def __init__(self, connection: Gio.DBusConnection, object_path: str) -> None:
        self._connection = connection
        self._path = object_path
        self._root = MenuItem(0)
        self._index: dict[int, MenuItem] = {0: self._root}
        self._revision = 1
        self._registration = 0
        node = Gio.DBusNodeInfo.new_for_xml(MENU_XML)
        self._registration = connection.register_object(
            object_path,
            node.interfaces[0],
            self._on_method_call,
            self._on_get_property,
            None,
        )

    # -- API pública --------------------------------------------------------
    def set_root(self, root: MenuItem) -> None:
        self._root = root
        self._index = {}
        self._walk(root)
        self.refresh()

    def refresh(self) -> None:
        self._revision += 1
        try:
            self._connection.emit_signal(
                None, self._path, IFACE, "LayoutUpdated",
                GLib.Variant("(ui)", (self._revision, 0)),
            )
        except Exception as error:  # pragma: no cover
            print(f"[glacia] dbusmenu: {error}", flush=True)

    def unregister(self) -> None:
        if self._registration:
            self._connection.unregister_object(self._registration)
            self._registration = 0

    # -- construcción -------------------------------------------------------
    def _walk(self, item: MenuItem) -> None:
        self._index[item.id] = item
        for child in item.children:
            self._walk(child)

    def _find(self, item_id: int) -> MenuItem | None:
        return self._index.get(item_id)

    # -- D-Bus --------------------------------------------------------------
    def _on_method_call(
        self, _conn, _sender, _path, _iface, method, params, invocation
    ) -> None:
        try:
            if method == "GetLayout":
                parent_id, depth, _names = params.unpack()
                parent = self._find(parent_id) or self._root
                layout = layout_variant(parent, depth)
                invocation.return_value(
                    GLib.Variant.new_tuple(GLib.Variant("u", self._revision), layout)
                )
                return

            if method == "GetGroupProperties":
                ids, names = params.unpack()
                items = [self._find(i) for i in ids] if ids else list(self._index.values())
                values = []
                for item in items:
                    if item is None:
                        continue
                    props = item_properties(item)
                    if names:
                        props = {k: v for k, v in props.items() if k in names}
                    values.append((item.id, props))
                invocation.return_value(GLib.Variant("(a(ia{sv}))", (values,)))
                return

            if method == "GetProperty":
                item_id, name = params.unpack()
                item = self._find(item_id)
                value = item_properties(item).get(name) if item else None
                invocation.return_value(
                    GLib.Variant("(v)", (value or GLib.Variant("s", ""),))
                )
                return

            if method == "Event":
                item_id, event_id, _data, _timestamp = params.unpack()
                if event_id == "clicked":
                    item = self._find(item_id)
                    if item is not None and item.callback is not None and item.enabled:
                        item.callback()
                invocation.return_value(None)
                return

            if method == "EventGroup":
                (events,) = params.unpack()
                for item_id, event_id, _data, _timestamp in events:
                    if event_id == "clicked":
                        item = self._find(item_id)
                        if item is not None and item.callback is not None and item.enabled:
                            item.callback()
                invocation.return_value(GLib.Variant("(ai)", ([],)))
                return

            if method == "AboutToShow":
                invocation.return_value(GLib.Variant("(b)", (False,)))
                return

            if method == "AboutToShowGroup":
                invocation.return_value(GLib.Variant("(aiai)", ([], [])))
                return

            invocation.return_value(None)
        except Exception as error:  # pragma: no cover
            print(f"[glacia] dbusmenu {method}: {error}", flush=True)
            invocation.return_value(None)

    def _on_get_property(self, _conn, _sender, _path, _iface, prop):
        if prop == "Version":
            return GLib.Variant("u", 3)
        if prop == "Status":
            return GLib.Variant("s", "normal")
        if prop == "TextDirection":
            return GLib.Variant("s", "ltr")
        if prop == "IconThemePath":
            return GLib.Variant("as", [])
        return None
