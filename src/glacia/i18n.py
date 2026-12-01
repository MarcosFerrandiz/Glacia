"""Traducciones en tiempo de ejecución (gettext).

Las cadenas fuente están en inglés; el inglés funciona siempre aunque no haya
catálogo. Los catálogos se buscan en ``$GLACIA_LOCALEDIR``, ``locale/`` del
repositorio, ``/usr/share/locale`` y ``~/.local/share/locale``.
"""

from __future__ import annotations

import gettext
import locale as locale_module
import os
from pathlib import Path

DOMAIN = "glacia"
LANGUAGES = ("en", "es")

_current = "en"
_translator: gettext.NullTranslations = gettext.NullTranslations()
_cache: dict[str, gettext.NullTranslations] = {}


def _localedirs():
    # Override de desarrollo/empaquetado: debe apuntar a un directorio propio
    # y de confianza; no lo expongas a entradas no confiables.
    override = os.environ.get("GLACIA_LOCALEDIR")
    if override:
        yield Path(override)
    yield Path(__file__).resolve().parents[2] / "locale"
    yield Path("/usr/share/locale")
    yield Path.home() / ".local/share/locale"


def _system_language() -> str:
    for variable in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(variable)
        if not value:
            continue
        code = value.split(".")[0].split("_")[0].lower()
        return code if code in LANGUAGES else "en"
    try:
        detected = locale_module.getlocale(locale_module.LC_MESSAGES)[0] or ""
    except (ValueError, TypeError):
        return "en"
    code = detected.split(".")[0].split("_")[0].lower()
    return code if code in LANGUAGES else "en"


def resolve(language: str) -> str:
    if language == "system":
        return _system_language()
    return language if language in LANGUAGES else "en"


def set_language(language: str) -> str:
    """Activa un idioma y devuelve el idioma realmente aplicado."""
    global _current, _translator
    resolved = resolve(language)
    if resolved == "en":
        _current = "en"
        _translator = gettext.NullTranslations()
        return "en"
    if resolved in _cache:
        _current = resolved
        _translator = _cache[resolved]
        return resolved
    for directory in _localedirs():
        try:
            translator = gettext.translation(
                DOMAIN, localedir=str(directory), languages=[resolved]
            )
        except (FileNotFoundError, OSError):
            continue
        _cache[resolved] = translator
        _translator = translator
        _current = resolved
        return resolved
    _current = "en"
    _translator = gettext.NullTranslations()
    return "en"


def current_language() -> str:
    return _current


def _(message: str) -> str:
    return _translator.gettext(message)


def N_(message: str) -> str:
    """Mark a string for extraction without translating it yet."""
    return message


def ngettext(singular: str, plural: str, number: int) -> str:
    return _translator.ngettext(singular, plural, number)
