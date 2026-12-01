import os
import unittest
from unittest import mock

from glacia import i18n


class I18nTest(unittest.TestCase):
    def tearDown(self) -> None:
        i18n.set_language("en")

    def test_default_is_english(self) -> None:
        i18n.set_language("en")
        self.assertEqual(i18n._("Settings…"), "Settings…")
        self.assertEqual(i18n._("Snow"), "Snow")

    def test_spanish_catalog(self) -> None:
        self.assertEqual(i18n.set_language("es"), "es")
        self.assertEqual(i18n._("Settings…"), "Ajustes…")
        self.assertEqual(i18n._("Snowplow"), "Quitanieves")
        self.assertEqual(i18n._("Language"), "Idioma")

    def test_unknown_language_falls_back(self) -> None:
        self.assertEqual(i18n.set_language("de"), "en")
        self.assertEqual(i18n._("Snow"), "Snow")

    def test_system_language(self) -> None:
        with mock.patch.dict(
            os.environ, {"LANG": "es_ES.UTF-8", "LC_ALL": "", "LC_MESSAGES": ""}
        ):
            self.assertEqual(i18n.resolve("system"), "es")
        with mock.patch.dict(
            os.environ, {"LANG": "en_US.UTF-8", "LC_ALL": "", "LC_MESSAGES": ""}
        ):
            self.assertEqual(i18n.resolve("system"), "en")


if __name__ == "__main__":
    unittest.main()
