"""Simulación de nieve y lluvia.

El motor no sabe nada de GTK ni de cairo: recibe un ``dt`` en segundos y deja
las partículas actualizadas. Eso permite probarlo sin pantalla y portarlo a
GJS (la extensión de GNOME) manteniendo el mismo comportamiento.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

SNOW = "snow"
RAIN = "rain"

#: efectos implementados en esta fase
SUPPORTED = (SNOW, RAIN)

#: ningún fotograma debe avanzar más de esto (evita saltos al desbloquear)
MAX_DT = 0.05


@dataclass(slots=True)
class Particle:
    x: float
    y: float
    size: float
    alpha: float
    phase: float
    spin: float
    kind: str


class ParticleSystem:
    """Conjunto de partículas determinista para un tamaño de superficie dado."""

    def __init__(
        self,
        *,
        kind: str = SNOW,
        width: float = 1920.0,
        height: float = 1080.0,
        intensity: int = 160,
        speed: float = 70.0,
        wind: float = 0.0,
        size: float = 4.0,
        accumulate: bool = False,
        seed: int = 0xC0FFEE,
    ) -> None:
        self.kind = kind if kind in SUPPORTED else SNOW
        self.width = max(1.0, float(width))
        self.height = max(1.0, float(height))
        self.intensity = max(0, int(intensity))
        self.speed = float(speed)
        self.wind = float(wind)
        self.size = max(0.1, float(size))
        self.accumulate = bool(accumulate)
        self._rng = random.Random(seed)
        self.particles: list[Particle] = []
        self._landings: list[tuple[float, float]] = []
        self.reset()

    # -- configuración ------------------------------------------------------
    def configure(self, **values) -> bool:
        """Actualiza parámetros; devuelve True si la escena se regeneró."""
        regenerated = False
        for name, value in values.items():
            if not hasattr(self, name):
                continue
            if name == "kind":
                value = value if value in SUPPORTED else SNOW
            if name in ("width", "height", "size", "speed", "wind"):
                value = float(value)
            elif name == "accumulate":
                value = bool(value)
            elif name == "intensity":
                value = max(0, int(value))
            if getattr(self, name) == value:
                continue
            setattr(self, name, value)
            if name in ("kind", "intensity", "width", "height"):
                regenerated = True
        if regenerated:
            self.reset()
        return regenerated

    def resize(self, width: float, height: float) -> None:
        width, height = max(1.0, float(width)), max(1.0, float(height))
        if (width, height) == (self.width, self.height):
            return
        self.width, self.height = width, height
        self.reset()

    # -- construcción de la escena -----------------------------------------
    def reset(self) -> None:
        self._landings.clear()
        self.particles = [
            self._spawn(y=self._rng.uniform(-self.height, self.height))
            for _ in range(self.intensity)
        ]

    def _spawn(self, y: float | None = None) -> Particle:
        rng, width = self._rng, self.width
        if y is None:
            y = rng.uniform(-self.height, 0.0)

        if self.kind == RAIN:
            return Particle(
                x=rng.uniform(-0.10 * width, 1.10 * width),
                y=y,
                size=self.size * rng.uniform(0.7, 1.2),
                alpha=rng.uniform(0.15, 0.45),
                phase=0.0,
                spin=0.0,
                kind=RAIN,
            )

        size = self.size * rng.uniform(0.45, 1.4)
        return Particle(
            x=rng.uniform(-0.05 * width, 1.05 * width),
            y=y,
            size=size,
            alpha=rng.uniform(0.35, 0.95),
            phase=rng.uniform(0.0, math.tau),
            spin=rng.uniform(-0.8, 0.8),
            kind=SNOW,
        )

    # -- simulación ---------------------------------------------------------
    def step(self, dt: float) -> None:
        dt = min(max(float(dt), 0.0), MAX_DT)
        if dt == 0.0:
            return

        width, height = self.width, self.height
        size_ref = max(self.size, 1e-6)

        for index, particle in enumerate(self.particles):
            if particle.kind == SNOW:
                particle.phase += particle.spin * dt
                particle.x += (
                    self.wind + math.sin(particle.phase) * self.speed * 0.45
                ) * dt
                particle.y += (
                    self.speed * (0.55 + 0.50 * particle.size / size_ref)
                ) * dt
            else:
                particle.x += self.wind * 1.5 * dt
                particle.y += self.speed * 7.0 * dt

            if (
                particle.y - particle.size > height
                or particle.x < -4.0 * particle.size
                or particle.x > width + 4.0 * particle.size
            ):
                if (
                    self.accumulate
                    and particle.kind == SNOW
                    and particle.y - particle.size > height
                    and 0.0 <= particle.x <= width
                ):
                    self._landings.append((particle.x, particle.size))
                self.particles[index] = self._spawn()

    # -- utilidades ---------------------------------------------------------
    def take_landings(self) -> list[tuple[float, float]]:
        """Aterrizajes acumulados desde la última llamada (x, tamaño)."""
        landings = self._landings
        self._landings = []
        return landings

    def bottom_count(self) -> int:
        """Partículas que ya salieron por abajo (útil en la Fase 3)."""
        return sum(1 for p in self.particles if p.y - p.size > self.height)
