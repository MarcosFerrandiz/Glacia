"""Icono de bandeja generado con cairo.

El protocolo StatusNotifierItem acepta iconos como ARGB32 en orden de red
(A, R, G, B), mientras que cairo usa ARGB32 nativo (B, G, R, A en little
endian). Aquí se convierte píxel a píxel para no depender del endianness.
"""

from __future__ import annotations

import math

import cairo

_TAU = math.tau


def _render(size: int) -> cairo.ImageSurface:
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surface)
    center = size / 2.0
    radius = size * 0.42
    cr.translate(center, center)

    glow = cairo.RadialGradient(0.0, 0.0, 0.0, 0.0, 0.0, radius * 1.4)
    glow.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.35)
    glow.add_color_stop_rgba(1.0, 1.0, 1.0, 1.0, 0.0)
    cr.set_source(glow)
    cr.arc(0.0, 0.0, radius * 1.4, 0.0, _TAU)
    cr.fill()

    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_width(max(1.0, size * 0.075))
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.98)
    for arm in range(6):
        angle = arm * _TAU / 6.0
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        cr.move_to(0.0, 0.0)
        cr.line_to(cos_a * radius, sin_a * radius)
        for barb in (-0.62, 0.62):
            cr.move_to(cos_a * radius * 0.58, sin_a * radius * 0.58)
            cr.line_to(
                cos_a * radius * 0.58 + math.cos(angle + barb) * radius * 0.34,
                sin_a * radius * 0.58 + math.sin(angle + barb) * radius * 0.34,
            )
    cr.stroke()
    surface.flush()
    return surface


def argb_bytes(surface: cairo.ImageSurface) -> bytes:
    """Convierte un ImageSurface ARGB32 nativo a ARGB32 de red."""
    width, height = surface.get_width(), surface.get_height()
    stride = surface.get_stride()
    data = surface.get_data()
    out = bytearray(width * height * 4)
    for y in range(height):
        row = y * stride
        base = y * width * 4
        for x in range(width):
            offset = row + x * 4
            blue, green, red, alpha = data[offset : offset + 4]
            index = base + x * 4
            out[index] = alpha
            out[index + 1] = red
            out[index + 2] = green
            out[index + 3] = blue
    return bytes(out)


def pixmaps(sizes: tuple[int, ...] = (16, 22, 24, 32, 48)) -> list[tuple[int, int, bytes]]:
    """Lista ``(ancho, alto, datos)`` lista para ``a(iiay)``."""
    result = []
    for size in sizes:
        surface = _render(size)
        result.append((size, size, argb_bytes(surface)))
    return result
