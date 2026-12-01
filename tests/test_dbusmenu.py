"""Forma exacta del layout D-Bus que consume AppIndicator/KDE.

Un ``v`` de más hace que la extensión AppIndicator de GNOME falle con
``TypeError: (destructured parameter) is not iterable`` y entre en un bucle de
peticiones. Estas pruebas fijan la estructura para que no vuelva a pasar.
"""

from __future__ import annotations

import unittest

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib

from glacia import i18n
from glacia.config import Config
from glacia.tray import build_quick_menu
from glacia.tray.dbusmenu import MenuItem, item_properties, layout_variant


def build_menu() -> MenuItem:
    snow = MenuItem(21, "Nieve", toggle_type="radio", toggle_state=True)
    rain = MenuItem(22, "Lluvia", toggle_type="radio")
    effects = MenuItem(2, "Efecto", children=[snow, rain])
    settings = MenuItem(4, "Ajustes…")
    return MenuItem(0, children=[effects, settings])


class LayoutVariantTest(unittest.TestCase):
    def test_root_type(self) -> None:
        layout = layout_variant(build_menu(), -1)
        self.assertEqual(layout.get_type_string(), "(ia{sv}av)")
        self.assertEqual(layout.get_child_value(0).get_int32(), 0)

    def test_children_are_wrapped_exactly_once(self) -> None:
        layout = layout_variant(build_menu(), -1)
        children = layout.get_child_value(2)
        self.assertEqual(children.get_type_string(), "av")
        self.assertEqual(children.n_children(), 2)

        for index in range(children.n_children()):
            element = children.get_child_value(index)
            self.assertEqual(element.get_type_string(), "v")
            inner = element.get_variant()
            # si hubiese un 'v' extra, aquí aparecería "v" otra vez
            self.assertEqual(inner.get_type_string(), "(ia{sv}av)")

            item_id, props, grand_children = inner.unpack()
            self.assertIsInstance(item_id, int)
            self.assertIn("label", props)
            self.assertIsInstance(grand_children, list)

    def test_recursion_depth(self) -> None:
        layout = layout_variant(build_menu(), 0)
        self.assertEqual(layout.get_child_value(2).n_children(), 0)

        layout = layout_variant(build_menu(), 1)
        first_child = layout.get_child_value(2).get_child_value(0)
        self.assertEqual(first_child.get_variant().get_child_value(2).n_children(), 0)

        layout = layout_variant(build_menu(), -1)
        first_child = layout.get_child_value(2).get_child_value(0)
        self.assertEqual(first_child.get_variant().get_child_value(2).n_children(), 2)

    def test_toggle_properties(self) -> None:
        props = item_properties(MenuItem(1, "Pausar", toggle_type="checkmark", toggle_state=True))
        self.assertEqual(props["toggle-type"].get_string(), "checkmark")
        self.assertEqual(props["toggle-state"].get_int32(), 1)
        self.assertEqual(props["label"].get_string(), "Pausar")

    def test_separator_property(self) -> None:
        props = item_properties(MenuItem(11, "", item_type="separator"))
        self.assertEqual(props["type"].get_string(), "separator")
        self.assertEqual(props["label"].get_string(), "")

    def test_quick_menu_structure(self) -> None:
        i18n.set_language("en")
        menu = build_quick_menu(
            Config(),
            plow=lambda: None,
            pet=lambda: None,
            shovel=lambda: None,
            settings=lambda: None,
            quit=lambda: None,
        )
        labels = [child.label for child in menu.children]
        self.assertEqual(labels, [
            "🚛 Snowplow",
            "🐾 Call the pet",
            "🪏 Shovel",
            "",
            "⚙️ Settings…",
            "🚪 Quit",
        ])
        self.assertEqual(menu.children[3].item_type, "separator")
        self.assertEqual(menu.children[2].toggle_type, "checkmark")

        i18n.set_language("es")
        menu = build_quick_menu(
            Config(),
            plow=lambda: None,
            pet=lambda: None,
            shovel=lambda: None,
            settings=lambda: None,
            quit=lambda: None,
        )
        self.assertEqual([child.label for child in menu.children], [
            "🚛 Quitanieves",
            "🐾 Llamar a la mascota",
            "🪏 Pala",
            "",
            "⚙️ Ajustes…",
            "🚪 Salir",
        ])
        i18n.set_language("en")

    def test_submenu_property(self) -> None:
        props = item_properties(build_menu())
        self.assertEqual(props["children-display"].get_string(), "submenu")


if __name__ == "__main__":
    unittest.main()
