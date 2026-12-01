"""Punto de entrada de la CLI."""

from __future__ import annotations

import sys

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib


def main(argv: list[str] | None = None) -> int:
    from .app import GlaciaApplication

    args = argv if argv is not None else sys.argv
    GLib.set_prgname("glacia")
    GLib.set_application_name("Glacia")
    application = GlaciaApplication(autostart="--autostart" in args)
    return application.run(args)
