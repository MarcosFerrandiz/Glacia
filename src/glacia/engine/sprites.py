"""Sprites pre-renderizados con cairo.

Dibujar un copo con degradados en cada fotograma cuesta; aquí se rasteriza una
vez por radio y luego solo se pega con ``paint_with_alpha``/``set_source_surface``.
"""

from __future__ import annotations

import math

import cairo

CACHE_LIMIT = 96
_TAU = math.tau


class SpriteCache:
    def __init__(
        self,
        color: tuple[float, float, float] = (1.0, 1.0, 1.0),
        scale: float = 1.0,
    ) -> None:
        self._cache: dict[tuple[str, float], cairo.ImageSurface] = {}
        self._color = color
        #: escala del dispositivo: los sprites se rasterizan a resolución nativa
        self.scale = max(1.0, float(scale))

    def flake(self, radius: float) -> cairo.ImageSurface:
        """Copo de seis brazos con halo suave."""
        radius = max(1.5, float(radius))
        quantized = round(radius * 2.0) / 2.0
        key = ("flake", quantized)
        surface = self._cache.get(key)
        if surface is None:
            surface = self._make_flake(quantized)
            self._store(key, surface)
        return surface

    def droplet(self, radius: float) -> cairo.ImageSurface:
        """Gota redondeada para la lluvia."""
        radius = max(1.0, float(radius))
        quantized = round(radius * 2.0) / 2.0
        key = ("drop", quantized)
        surface = self._cache.get(key)
        if surface is None:
            surface = self._make_droplet(quantized)
            self._store(key, surface)
        return surface

    # -- internos -----------------------------------------------------------
    def _store(self, key: tuple[str, float], surface: cairo.ImageSurface) -> None:
        if len(self._cache) >= CACHE_LIMIT:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = surface

    def _make_flake(self, radius: float) -> cairo.ImageSurface:
        side = int(math.ceil(radius * 3.2)) + 2
        pixels = max(side, int(math.ceil(side * self.scale)))
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, pixels, pixels)
        if self.scale != 1.0:
            surface.set_device_scale(self.scale, self.scale)
        cr = cairo.Context(surface)
        center = side / 2.0
        cr.translate(center, center)
        red, green, blue = self._color

        glow = cairo.RadialGradient(0.0, 0.0, 0.0, 0.0, 0.0, radius * 1.55)
        glow.add_color_stop_rgba(0.0, red, green, blue, 0.55)
        glow.add_color_stop_rgba(0.55, red, green, blue, 0.18)
        glow.add_color_stop_rgba(1.0, red, green, blue, 0.0)
        cr.set_source(glow)
        cr.arc(0.0, 0.0, radius * 1.55, 0.0, _TAU)
        cr.fill()

        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(max(0.9, radius * 0.26))
        cr.set_source_rgba(red, green, blue, 0.95)
        for arm in range(6):
            angle = arm * _TAU / 6.0
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            cr.move_to(0.0, 0.0)
            cr.line_to(cos_a * radius, sin_a * radius)
            for barb_angle, barb_len in ((angle - 0.62, radius * 0.38), (angle + 0.62, radius * 0.38)):
                cr.move_to(cos_a * radius * 0.60, sin_a * radius * 0.60)
                cr.line_to(
                    cos_a * radius * 0.60 + math.cos(barb_angle) * barb_len,
                    sin_a * radius * 0.60 + math.sin(barb_angle) * barb_len,
                )
        cr.stroke()

        cr.set_source_rgba(red, green, blue, 1.0)
        cr.arc(0.0, 0.0, max(0.8, radius * 0.18), 0.0, _TAU)
        cr.fill()
        surface.flush()
        return surface

    def _make_droplet(self, radius: float) -> cairo.ImageSurface:
        side = int(math.ceil(radius * 2.0)) + 2
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, side, side)
        cr = cairo.Context(surface)
        center = side / 2.0
        cr.translate(center, center)
        red, green, blue = self._color

        gradient = cairo.RadialGradient(0.0, 0.0, 0.0, 0.0, 0.0, radius)
        gradient.add_color_stop_rgba(0.0, red, green, blue, 0.85)
        gradient.add_color_stop_rgba(0.6, red, green, blue, 0.35)
        gradient.add_color_stop_rgba(1.0, red, green, blue, 0.0)
        cr.set_source(gradient)
        cr.arc(0.0, 0.0, radius, 0.0, _TAU)
        cr.fill()
        surface.flush()
        return surface
