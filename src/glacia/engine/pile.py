"""Acumulación de nieve: montículo inferior con heightmap suavizado.

Modelo en dos capas: los aterrizajes aumentan un *objetivo* por columna y la
altura visible sube hacia él a velocidad limitada, de modo que la nieve crece
de forma progresiva y nunca aparece de golpe.

No depende de GTK: mantiene una altura por columna, recibe los aterrizajes de
las partículas y dibuja una silueta suave sobre un contexto cairo. La versión
GJS (``extension/pile.js``) replica el mismo modelo.
"""

from __future__ import annotations

import math

import cairo

#: cuánto pesa un aterrizaje (se multiplica por ``rate`` y por el tamaño del copo)
LANDING_WEIGHT = 0.7

#: suavizado: cuántos segundos entre pasadas de difusión
SMOOTH_INTERVAL = 0.12

#: velocidad de subida/bajada de la altura visible, en píxeles por segundo
RISE_SPEED = 5.0
FALL_SPEED = 1.5

#: altura mínima para dibujar el borde superior (evita una línea de lado a lado)
EDGE_THRESHOLD = 0.4


class SnowPile:
    def __init__(
        self,
        *,
        width: float = 1920.0,
        max_height: float = 36.0,
        rate: float = 1.5,
        bins: int = 256,
    ) -> None:
        self.width = max(1.0, float(width))
        self.max_height = max(0.0, float(max_height))
        self.rate = max(0.0, float(rate))
        self.bins = max(16, int(bins))
        self._targets = [0.0] * self.bins
        self._heights = [0.0] * self.bins
        self._smooth_accumulated = 0.0

    # -- estado -------------------------------------------------------------
    def resize(self, width: float) -> None:
        width = max(1.0, float(width))
        if width == self.width:
            return
        self.width = width
        self._targets = [0.0] * self.bins
        self._heights = [0.0] * self.bins

    def configure(
        self, *, max_height: float | None = None, rate: float | None = None
    ) -> None:
        if max_height is not None:
            self.max_height = max(0.0, float(max_height))
            self._targets = [min(t, self.max_height) for t in self._targets]
            self._heights = [min(h, self.max_height) for h in self._heights]
        if rate is not None:
            self.rate = max(0.0, float(rate))

    def clear(self) -> None:
        self._targets = [0.0] * self.bins
        self._heights = [0.0] * self.bins

    def heights(self) -> list[float]:
        """Altura visible (la que se dibuja)."""
        return list(self._heights)

    def targets(self) -> list[float]:
        """Nivel acumulado al que tiende la altura visible."""
        return list(self._targets)

    def total(self) -> float:
        """Nivel acumulado total (suma de objetivos)."""
        return sum(self._targets)

    def visible_total(self) -> float:
        return sum(self._heights)

    def max_current(self) -> float:
        return max(self._heights, default=0.0)

    def max_target(self) -> float:
        return max(self._targets, default=0.0)

    # -- simulación ---------------------------------------------------------
    def add_landing(self, x: float, weight: float = 1.0) -> None:
        if self.max_height <= 0.0 or self.rate <= 0.0:
            return
        index = int(x / self.width * self.bins)
        index = min(max(index, 0), self.bins - 1)
        amount = self.rate * max(0.02, float(weight)) * LANDING_WEIGHT
        for offset, factor in ((-1, 0.25), (0, 0.5), (1, 0.25)):
            target = min(max(index + offset, 0), self.bins - 1)
            self._targets[target] = min(
                self.max_height, self._targets[target] + amount * factor
            )

    def height_at(self, x: float) -> float:
        index = int(x / self.width * self.bins)
        index = min(max(index, 0), self.bins - 1)
        return self._heights[index]

    def scoop(self, x: float, radius: float = 30.0, amount: float = 2.2) -> None:
        """Retira nieve alrededor de ``x`` (pala)."""
        if self.max_height <= 0.0 or self.rate <= 0.0:
            return
        span = max(1, int(radius / self.width * self.bins))
        center = min(max(int(x / self.width * self.bins), 0), self.bins - 1)
        for offset in range(-span, span + 1):
            index = center + offset
            if index < 0 or index >= self.bins:
                continue
            falloff = 0.5 * (1.0 + math.cos(math.pi * offset / span))
            bite = amount * falloff
            self._targets[index] = max(0.0, self._targets[index] - bite)
            self._heights[index] = max(0.0, self._heights[index] - bite)

    def footprint(self, x: float, radius: float = 7.0, depth: float = 0.55) -> None:
        """Hunde un poco la nieve al pisarla."""
        if self.max_height <= 0.0:
            return
        span = max(1, int(radius / self.width * self.bins))
        center = min(max(int(x / self.width * self.bins), 0), self.bins - 1)
        for offset in range(-span, span + 1):
            index = center + offset
            if index < 0 or index >= self.bins:
                continue
            falloff = 0.5 * (1.0 + math.cos(math.pi * offset / span))
            dent = depth * falloff
            self._targets[index] = max(0.0, self._targets[index] - dent)
            self._heights[index] = max(0.0, self._heights[index] - dent)

    def step(self, dt: float) -> None:
        dt = max(0.0, float(dt))
        if dt == 0.0:
            return

        self._smooth_accumulated += dt
        if self._smooth_accumulated >= SMOOTH_INTERVAL:
            self._smooth_accumulated = 0.0
            targets = self._targets
            smoothed = targets[:]
            for index in range(1, len(targets) - 1):
                smoothed[index] = (
                    targets[index - 1] + 2.0 * targets[index] + targets[index + 1]
                ) * 0.25
            self._targets = smoothed

        rise = RISE_SPEED * dt
        fall = FALL_SPEED * dt
        for index, target in enumerate(self._targets):
            current = self._heights[index]
            delta = target - current
            if delta > 0.0:
                current += min(delta, rise)
            elif delta < 0.0:
                current += max(delta, -fall)
            self._heights[index] = current

    # -- dibujo -------------------------------------------------------------
    def draw(self, cr: cairo.Context, width: float, height: float) -> None:
        """Silueta en el borde inferior del lienzo ``width x height``."""
        if self.max_current() < 0.05 or width <= 1:
            return

        count = self.bins
        samples = count * 3
        points: list[tuple[float, float, float]] = []
        for sample in range(samples + 1):
            position = sample / samples * (count - 1)
            low = int(position)
            high = min(low + 1, count - 1)
            fraction = position - low
            value = (
                self._heights[low] * (1.0 - fraction)
                + self._heights[high] * fraction
            )
            points.append((sample / samples * width, height - value, value))

        cr.save()
        cr.new_path()
        cr.move_to(0.0, height)
        for x, y, _value in points:
            cr.line_to(x, y)
        cr.line_to(width, height)
        cr.close_path()

        gradient = cairo.LinearGradient(
            0.0, height - max(self.max_current(), 1.0), 0.0, height
        )
        gradient.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.96)
        gradient.add_color_stop_rgba(0.55, 0.94, 0.97, 1.0, 0.95)
        gradient.add_color_stop_rgba(1.0, 0.82, 0.90, 1.0, 0.92)
        cr.set_source(gradient)
        cr.fill()

        # borde superior: solo en los tramos donde hay nieve, para que no
        # aparezca una línea blanca de lado a lado con la primera acumulación
        cr.set_line_width(1.2)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.9)
        run: list[tuple[float, float]] = []
        for x, y, value in points:
            if value > EDGE_THRESHOLD:
                run.append((x, y))
                continue
            if len(run) > 1:
                cr.new_path()
                cr.move_to(*run[0])
                for point in run[1:]:
                    cr.line_to(*point)
                cr.stroke()
            run = []
        if len(run) > 1:
            cr.new_path()
            cr.move_to(*run[0])
            for point in run[1:]:
                cr.line_to(*point)
            cr.stroke()
        cr.restore()
