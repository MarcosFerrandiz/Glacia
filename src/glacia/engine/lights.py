"""Guirnalda colgante de luces navideñas.

Varios tramos en U anclados al borde superior (con ganchos visibles), cable
grueso de dos pasadas y bombillas C9 alargadas con capuchón. Igual que el motor
de partículas, no depende de GTK: se puede dibujar sobre cualquier contexto
cairo y probar sin pantalla. La versión GJS (``extension/lights.js``) replica
el mismo modelo.
"""

from __future__ import annotations

import bisect
import math
import random
from dataclasses import dataclass, field

import cairo

TAU = math.tau

#: colores por paleta (r/g/b en 0..1)
PALETTES: dict[str, tuple[tuple[float, float, float], ...]] = {
    "classic": (
        (1.00, 0.22, 0.18),
        (0.25, 0.85, 0.35),
        (1.00, 0.78, 0.25),
        (0.35, 0.55, 1.00),
    ),
    "aurora": (
        (0.25, 0.85, 1.00),
        (0.55, 0.45, 1.00),
        (0.35, 1.00, 0.85),
        (0.75, 0.55, 1.00),
    ),
    "candy": (
        (1.00, 0.45, 0.55),
        (1.00, 1.00, 1.00),
        (1.00, 0.25, 0.30),
        (0.95, 0.65, 0.85),
    ),
    "warm-white": (
        (1.00, 0.85, 0.60),
        (1.00, 0.92, 0.75),
        (1.00, 0.78, 0.50),
    ),
}

PALETTE_NAMES = tuple(PALETTES)
SCENES = ("twinkle", "chase", "warm")

WIRE_DARK = (0.03, 0.04, 0.06)
WIRE_LIGHT = (0.58, 0.64, 0.75)
HOOK_COLOR = (0.62, 0.66, 0.74)

#: separación entre el borde superior y el cable (para no recortar el gancho)
TOP_INSET = 3.0

#: cuánto baja el centro de la bombilla respecto al cable, en radios
BULB_DROP = 1.70


@dataclass(slots=True)
class Bulb:
    x: float
    y: float
    stem: float
    radius: float
    color: int
    phase: float
    u: float

    @property
    def center_y(self) -> float:
        return self.y + self.stem + BULB_DROP * self.radius


@dataclass(slots=True)
class Span:
    p0: tuple[float, float]
    p1: tuple[float, float]
    control: tuple[float, float]
    depth: float
    bulbs: list[Bulb] = field(default_factory=list)
    lengths: list[float] = field(default_factory=list)
    params: list[float] = field(default_factory=list)


def _quad(p0, control, p1, t: float) -> tuple[float, float]:
    inv = 1.0 - t
    return (
        inv * inv * p0[0] + 2.0 * inv * t * control[0] + t * t * p1[0],
        inv * inv * p0[1] + 2.0 * inv * t * control[1] + t * t * p1[1],
    )


def _sample(p0, control, p1, samples: int = 128):
    points: list[tuple[float, float]] = []
    lengths: list[float] = []
    params: list[float] = []
    total = 0.0
    previous: tuple[float, float] | None = None
    for index in range(samples + 1):
        t = index / samples
        point = _quad(p0, control, p1, t)
        if previous is not None:
            total += math.hypot(point[0] - previous[0], point[1] - previous[1])
        points.append(point)
        lengths.append(total)
        params.append(t)
        previous = point
    return points, lengths, params


def _parameter_at(lengths: list[float], params: list[float], distance: float) -> float:
    index = bisect.bisect_left(lengths, distance)
    if index <= 0:
        return params[0]
    if index >= len(lengths):
        return params[-1]
    before, after = lengths[index - 1], lengths[index]
    if after <= before:
        return params[index]
    fraction = (distance - before) / (after - before)
    return params[index - 1] + fraction * (params[index] - params[index - 1])


class Garland:
    """Conjunto de tramos en U con bombillas equidistantes por arco."""

    def __init__(
        self,
        *,
        width: float = 1920.0,
        count: int = 24,
        sag: float = 70.0,
        top: float = TOP_INSET,
        margin: float = 20.0,
        bulb_size: float = 7.0,
        palette: str = "classic",
        spans: int = 4,
        seed: int = 0xC0FFEE,
    ) -> None:
        self.width = float(width)
        self.count = int(count)
        self.sag = float(sag)
        self.top = float(top)
        self.margin = float(margin)
        self.bulb_size = float(bulb_size)
        self.palette = palette if palette in PALETTES else "classic"
        self.spans = max(1, int(spans))
        self.seed = seed

        self.hooks: list[float] = []
        self.spans_list: list[Span] = []
        self.bulbs: list[Bulb] = []
        self.rebuild()

    # -- configuración ------------------------------------------------------
    def configure(self, **values) -> bool:
        changed = False
        for name, value in values.items():
            if name == "spans":
                target = "spans"
            elif hasattr(self, name):
                target = name
            else:
                continue
            if target == "count":
                value = max(1, int(value))
            elif target == "spans":
                value = max(1, int(value))
            elif target in ("width", "sag", "top", "margin", "bulb_size"):
                value = float(value)
            elif target == "palette" and value not in PALETTES:
                value = "classic"
            if getattr(self, target) != value:
                setattr(self, target, value)
                changed = True
        if changed:
            self.rebuild()
        return changed

    # -- construcción de la escena -----------------------------------------
    def rebuild(self) -> None:
        width = max(1.0, self.width)
        margin = min(max(4.0, self.margin), max(4.0, width / 2.0 - 20.0))
        span_count = max(1, int(self.spans))
        usable = max(1.0, width - 2.0 * margin)
        step = usable / span_count

        rng = random.Random(self.seed)
        sizes = [self.count // span_count] * span_count
        for index in range(self.count % span_count):
            sizes[(index + span_count // 2) % span_count] += 1

        palette_size = len(PALETTES[self.palette])
        color_index = 0
        hooks = [margin + index * step for index in range(span_count + 1)]
        spans: list[Span] = []
        bulbs: list[Bulb] = []

        for index in range(span_count):
            x0 = hooks[index]
            x1 = hooks[index + 1]
            depth = self.sag * rng.uniform(0.90, 1.14) if self.sag > 0.0 else 0.0
            p0 = (x0, self.top)
            p1 = (x1, self.top)
            control = ((x0 + x1) / 2.0, self.top + 2.0 * depth)
            _points, lengths, params = _sample(p0, control, p1)
            span = Span(p0=p0, p1=p1, control=control, depth=depth,
                        lengths=lengths, params=params)
            total = lengths[-1] or 1.0
            span_bulbs = max(0, sizes[index])
            for position in range(span_bulbs):
                target = total * (position + 0.5) / span_bulbs
                t = _parameter_at(lengths, params, target)
                x, y = _quad(p0, control, p1, t)
                bulb = Bulb(
                    x=x,
                    y=y,
                    stem=self.bulb_size * rng.uniform(0.5, 1.15),
                    radius=self.bulb_size * rng.uniform(0.90, 1.10),
                    color=color_index % palette_size,
                    phase=rng.uniform(0.0, TAU),
                    u=(position + 0.5) / span_bulbs,
                )
                color_index += 1
                span.bulbs.append(bulb)
                bulbs.append(bulb)
            spans.append(span)

        self.hooks = hooks
        self.spans_list = spans
        self.bulbs = bulbs

    # -- utilidades ---------------------------------------------------------
    def strip_height(self, padding: float = 18.0) -> int:
        if not self.bulbs or not self.spans_list:
            return int(math.ceil(self.top + self.sag + padding))
        deepest = max(span.depth for span in self.spans_list)
        tallest = max(bulb.stem + 2.95 * bulb.radius for bulb in self.bulbs)
        return int(
            math.ceil(self.top + deepest + tallest + 3.0 * self.bulb_size + padding)
        )


def bulb_alpha(
    bulb: Bulb,
    time: float,
    *,
    scene: str = "twinkle",
    twinkle: float = 1.0,
    brightness: float = 1.0,
) -> float:
    """Brillo de una bombilla en un instante dado (0..1)."""
    brightness = min(max(float(brightness), 0.0), 1.0)
    speed = max(0.0, float(twinkle))
    if speed <= 0.001:
        return brightness * 0.95

    t = time * speed
    if scene == "chase":
        wave = 0.5 + 0.5 * math.sin(TAU * (bulb.u * 2.0 - 0.35 * t))
        return brightness * (0.55 + 0.45 * wave**2)
    if scene == "warm":
        return brightness * (0.82 + 0.18 * math.sin(TAU * 0.10 * t + bulb.phase * 0.15))
    return brightness * (0.70 + 0.30 * math.sin(TAU * 0.30 * t + bulb.phase))


class BulbSprites:
    """Sprites C9 (halo + cuerpo + capuchón) por color y radio."""

    LIMIT = 96

    def __init__(self, scale: float = 1.0) -> None:
        self.scale = max(1.0, float(scale))
        self._cache: dict[tuple[int, float, str], cairo.ImageSurface] = {}

    def bulb(
        self, color_index: int, radius: float, palette: str = "classic"
    ) -> cairo.ImageSurface:
        radius = max(1.5, float(radius))
        quantized = round(radius * 2.0) / 2.0
        key = (color_index, quantized, palette)
        surface = self._cache.get(key)
        if surface is None:
            if len(self._cache) >= self.LIMIT:
                self._cache.pop(next(iter(self._cache)))
            surface = self._make(color_index, quantized, palette)
            self._cache[key] = surface
        return surface

    def _make(self, color_index: int, radius: float, palette: str) -> cairo.ImageSurface:
        colors = PALETTES.get(palette, PALETTES["classic"])
        red, green, blue = colors[color_index % len(colors)]
        scale = self.scale
        pad = radius * 4.6
        side = int(math.ceil(pad * 2.0)) + 4
        pixels = max(side, int(math.ceil(side * scale)))
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, pixels, pixels)
        if scale != 1.0:
            surface.set_device_scale(scale, scale)

        cr = cairo.Context(surface)
        cr.translate(side / 2.0, side / 2.0)

        # halo amplio y saturado
        glow = cairo.RadialGradient(0.0, 0.0, 0.0, 0.0, 0.0, radius * 4.5)
        glow.add_color_stop_rgba(0.0, red, green, blue, 0.55)
        glow.add_color_stop_rgba(0.22, red, green, blue, 0.30)
        glow.add_color_stop_rgba(0.55, red, green, blue, 0.10)
        glow.add_color_stop_rgba(1.0, red, green, blue, 0.0)
        cr.set_source(glow)
        cr.arc(0.0, 0.0, radius * 4.5, 0.0, TAU)
        cr.fill()

        # capuchón metálico (arriba del cuerpo)
        cap_width = radius * 1.05
        cap_height = radius * 0.55
        cap_bottom = -radius * 1.15
        cap_top = cap_bottom - cap_height
        _rounded_rect(cr, -cap_width / 2.0, cap_top, cap_width, cap_height, radius * 0.16)
        metal = cairo.LinearGradient(0.0, cap_top, 0.0, cap_bottom)
        metal.add_color_stop_rgba(0.0, 0.52, 0.55, 0.62, 1.0)
        metal.add_color_stop_rgba(0.45, 0.24, 0.26, 0.31, 1.0)
        metal.add_color_stop_rgba(1.0, 0.10, 0.11, 0.14, 1.0)
        cr.set_source(metal)
        cr.fill()

        # cuerpo con forma de huevo alargado
        cr.save()
        cr.scale(0.80, 1.25)
        body = cairo.RadialGradient(-radius * 0.30, -radius * 0.40, radius * 0.05,
                                    0.0, 0.0, radius)
        body.add_color_stop_rgba(
            0.0,
            min(1.0, red + 0.72),
            min(1.0, green + 0.72),
            min(1.0, blue + 0.72),
            1.0,
        )
        body.add_color_stop_rgba(0.30, red, green, blue, 1.0)
        body.add_color_stop_rgba(0.78, red * 0.82, green * 0.82, blue * 0.82, 1.0)
        body.add_color_stop_rgba(1.0, red * 0.45, green * 0.45, blue * 0.45, 0.98)
        cr.set_source(body)
        cr.arc(0.0, 0.0, radius, 0.0, TAU)
        cr.fill()
        cr.restore()

        # reflejo especular
        cr.save()
        cr.translate(-radius * 0.26, -radius * 0.62)
        cr.rotate(-0.35)
        cr.scale(0.42, 0.95)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.78)
        cr.arc(0.0, 0.0, radius * 0.30, 0.0, TAU)
        cr.fill()
        cr.restore()

        surface.flush()
        return surface


def _rounded_rect(cr: cairo.Context, x: float, y: float, width: float,
                  height: float, radius: float) -> None:
    radius = min(radius, width / 2.0, height / 2.0)
    cr.new_sub_path()
    cr.arc(x + width - radius, y + radius, radius, -math.pi / 2.0, 0.0)
    cr.arc(x + width - radius, y + height - radius, radius, 0.0, math.pi / 2.0)
    cr.arc(x + radius, y + height - radius, radius, math.pi / 2.0, math.pi)
    cr.arc(x + radius, y + radius, radius, math.pi, 1.5 * math.pi)
    cr.close_path()


def _stroke_span(cr: cairo.Context, span: Span) -> None:
    p0, control, p1 = span.p0, span.control, span.p1
    c1 = (
        p0[0] + (2.0 / 3.0) * (control[0] - p0[0]),
        p0[1] + (2.0 / 3.0) * (control[1] - p0[1]),
    )
    c2 = (
        p1[0] + (2.0 / 3.0) * (control[0] - p1[0]),
        p1[1] + (2.0 / 3.0) * (control[1] - p1[1]),
    )

    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_width(2.8)
    cr.set_source_rgba(*WIRE_DARK, 0.90)
    cr.move_to(*p0)
    cr.curve_to(*c1, *c2, *p1)
    cr.stroke()

    cr.set_line_width(1.0)
    cr.set_source_rgba(*WIRE_LIGHT, 0.55)
    cr.move_to(*p0)
    cr.curve_to(*c1, *c2, *p1)
    cr.stroke()


def _draw_hook(cr: cairo.Context, x: float, top: float) -> None:
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_width(2.4)
    cr.set_source_rgba(*HOOK_COLOR, 0.95)
    cr.move_to(x, 0.0)
    cr.line_to(x, top + 1.5)
    cr.stroke()

    cr.set_line_width(1.6)
    cr.arc(x, top + 1.0, 3.0, 0.0, TAU)
    cr.stroke()

    cr.set_source_rgba(*WIRE_LIGHT, 0.9)
    cr.arc(x, top + 1.0, 1.4, 0.0, TAU)
    cr.fill()


def draw(
    cr: cairo.Context,
    garland: Garland,
    sprites: BulbSprites,
    time: float,
    *,
    scene: str = "twinkle",
    brightness: float = 1.0,
    twinkle: float = 1.0,
) -> None:
    """Pinta ganchos, cable, tallos y bombillas sobre un contexto ya limpio."""
    for x in garland.hooks:
        _draw_hook(cr, x, garland.top)

    for span in garland.spans_list:
        _stroke_span(cr, span)

    for bulb in garland.bulbs:
        alpha = bulb_alpha(
            bulb, time, scene=scene, twinkle=twinkle, brightness=brightness
        )
        cr.set_line_width(1.4)
        cr.set_source_rgba(*WIRE_DARK, 0.85)
        cr.move_to(bulb.x, bulb.y)
        cr.line_to(bulb.x, bulb.y + bulb.stem)
        cr.stroke()

        sprite = sprites.bulb(bulb.color, bulb.radius, garland.palette)
        scale_x, _scale_y = sprite.get_device_scale()
        half = sprite.get_width() / scale_x / 2.0
        cr.save()
        cr.translate(bulb.x, bulb.center_y)
        cr.set_source_surface(sprite, -half, -half)
        cr.paint_with_alpha(alpha)
        cr.restore()
