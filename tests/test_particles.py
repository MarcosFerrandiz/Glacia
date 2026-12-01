"""Pruebas del motor sin necesidad de pantalla."""

from __future__ import annotations

import unittest

from glacia.engine.particles import RAIN, SNOW, ParticleSystem


class ParticleSystemTest(unittest.TestCase):
    def make(self, **kwargs) -> ParticleSystem:
        defaults = dict(width=800.0, height=600.0, intensity=50)
        defaults.update(kwargs)
        return ParticleSystem(**defaults)

    def test_seed_is_deterministic(self) -> None:
        first = self.make(seed=7)
        second = self.make(seed=7)
        self.assertEqual(
            [(p.x, p.y, p.size) for p in first.particles],
            [(p.x, p.y, p.size) for p in second.particles],
        )

    def test_particle_count_follows_intensity(self) -> None:
        system = self.make(intensity=40)
        self.assertEqual(len(system.particles), 40)
        system.configure(intensity=120)
        self.assertEqual(len(system.particles), 120)
        system.configure(intensity=5)
        self.assertEqual(len(system.particles), 5)

    def test_particles_stay_inside_after_many_steps(self) -> None:
        system = self.make(intensity=200, wind=60.0)
        for _ in range(2000):
            system.step(1 / 60)
        for particle in system.particles:
            self.assertGreaterEqual(particle.x, -8 * particle.size)
            self.assertLessEqual(particle.x, system.width + 8 * particle.size)
            self.assertLessEqual(particle.y, system.height + 8 * particle.size)

    def test_dt_is_clamped(self) -> None:
        jumped = self.make(seed=3)
        clamped = self.make(seed=3)
        jumped.step(10.0)  # debe comportarse igual que 50 ms
        clamped.step(0.05)
        for a, b in zip(jumped.particles, clamped.particles):
            self.assertAlmostEqual(a.y, b.y, places=6)
            self.assertAlmostEqual(a.x, b.x, places=6)

    def test_rain_falls_faster_than_snow(self) -> None:
        snow = self.make(kind=SNOW, wind=0.0)
        rain = self.make(kind=RAIN, wind=0.0)
        snow_before = [p.y for p in snow.particles]
        rain_before = [p.y for p in rain.particles]
        snow.step(0.02)
        rain.step(0.02)
        snow_delta = sum(p.y for p in snow.particles) - sum(snow_before)
        rain_delta = sum(p.y for p in rain.particles) - sum(rain_before)
        self.assertGreater(rain_delta, snow_delta)

    def test_unknown_effect_falls_back_to_snow(self) -> None:
        system = self.make(kind="fireflies")
        self.assertEqual(system.kind, SNOW)
        system.configure(kind="leaves")
        self.assertEqual(system.kind, SNOW)

    def test_landings_need_accumulate(self) -> None:
        system = self.make(kind=SNOW, accumulate=False, speed=400.0)
        for _ in range(200):
            system.step(0.05)
        self.assertEqual(system.take_landings(), [])

    def test_landings_recorded_for_snow(self) -> None:
        system = self.make(kind=SNOW, accumulate=True, speed=400.0)
        for _ in range(200):
            system.step(0.05)
        landings = system.take_landings()
        self.assertTrue(landings)
        for x, size in landings:
            self.assertGreaterEqual(x, 0.0)
            self.assertLessEqual(x, system.width)
            self.assertGreater(size, 0.0)
        # se consumen una sola vez
        self.assertEqual(system.take_landings(), [])

    def test_no_landings_for_rain(self) -> None:
        system = self.make(kind=RAIN, accumulate=True, speed=400.0)
        for _ in range(200):
            system.step(0.05)
        self.assertEqual(system.take_landings(), [])

    def test_resize_keeps_count(self) -> None:
        system = self.make(intensity=25)
        system.resize(1920, 1080)
        self.assertEqual(len(system.particles), 25)
        self.assertEqual((system.width, system.height), (1920.0, 1080.0))


if __name__ == "__main__":
    unittest.main()
