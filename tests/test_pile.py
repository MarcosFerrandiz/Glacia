"""Montículo de nieve acumulada: progresión, tope, suavizado y limpieza."""

from __future__ import annotations

import unittest

import cairo

from glacia.engine.pile import SnowPile


class SnowPileTest(unittest.TestCase):
    def make(self, **kwargs) -> SnowPile:
        defaults = dict(width=1000.0, max_height=44.0, rate=0.7)
        defaults.update(kwargs)
        return SnowPile(**defaults)

    def test_grows_with_landings(self) -> None:
        pile = self.make()
        for _ in range(5):
            pile.add_landing(500.0, 3.0)
        self.assertGreater(pile.total(), 0.0)
        self.assertGreater(pile.max_target(), 0.0)
        # la altura visible todavía no ha subido: es progresiva
        self.assertEqual(pile.max_current(), 0.0)

    def test_visible_height_rises_gradually(self) -> None:
        pile = self.make()
        for _ in range(20):
            pile.add_landing(500.0, 4.0)
        target = pile.max_target()
        self.assertGreater(target, 1.0)

        pile.step(0.1)  # como máximo sube 0.5 px
        first = pile.max_current()
        self.assertGreater(first, 0.0)
        self.assertLess(first, target)

        pile.step(0.1)
        second = pile.max_current()
        self.assertGreater(second, first)

        for _ in range(100):
            pile.step(0.1)
        # el suavizado reparte el pico, así que comparamos con el objetivo actual
        self.assertAlmostEqual(
            pile.max_current(), pile.max_target(), places=2
        )

    def test_caps_height(self) -> None:
        pile = self.make(max_height=20.0)
        for _ in range(500):
            pile.add_landing(400.0, 6.0)
        self.assertLessEqual(pile.max_target(), 20.0)
        self.assertTrue(all(value <= 20.0 for value in pile.targets()))

    def test_clear(self) -> None:
        pile = self.make()
        pile.add_landing(100.0, 4.0)
        pile.step(0.5)
        pile.clear()
        self.assertEqual(pile.total(), 0.0)
        self.assertEqual(pile.max_current(), 0.0)

    def test_rate_zero_does_not_grow(self) -> None:
        pile = self.make(rate=0.0)
        for _ in range(50):
            pile.add_landing(500.0, 4.0)
        self.assertEqual(pile.total(), 0.0)

    def test_height_zero_does_not_grow(self) -> None:
        pile = self.make(max_height=0.0)
        for _ in range(50):
            pile.add_landing(500.0, 4.0)
        self.assertEqual(pile.total(), 0.0)

    def test_smoothing_spreads_targets(self) -> None:
        pile = self.make()
        pile.add_landing(500.0, 5.0)
        before = pile.targets()
        center = len(before) // 2
        self.assertGreater(before[center], 0.0)

        pile.step(0.2)
        after = pile.targets()
        self.assertLess(after[center], before[center])
        self.assertGreater(after[center - 2], before[center - 2])
        self.assertGreater(after[center + 2], before[center + 2])

    def test_draw_empty_is_safe(self) -> None:
        pile = self.make()
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 60)
        cr = cairo.Context(surface)
        pile.draw(cr, 200, 60)
        surface.flush()
        data = surface.get_data()
        self.assertEqual(sum(1 for i in range(3, len(data), 4) if data[i] > 8), 0)

    def test_edge_is_not_drawn_across_the_whole_width(self) -> None:
        pile = self.make(width=800.0)
        pile.add_landing(100.0, 4.0)
        for _ in range(20):
            pile.step(0.1)

        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 800, 60)
        cr = cairo.Context(surface)
        pile.draw(cr, 800, 60)
        surface.flush()
        data = surface.get_data()
        stride = surface.get_stride()

        def column_has_pixels(x: int) -> bool:
            return any(data[y * stride + x * 4 + 3] > 8 for y in range(60))

        self.assertTrue(column_has_pixels(100))
        self.assertFalse(column_has_pixels(700))  # extremo lejano intacto

    def test_draw_produces_snow(self) -> None:
        pile = self.make()
        for _ in range(30):
            pile.add_landing(500.0, 4.0)
        for _ in range(20):
            pile.step(0.1)

        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 400, 80)
        cr = cairo.Context(surface)
        pile.draw(cr, 400, 80)
        surface.flush()
        data = surface.get_data()
        stride = surface.get_stride()
        lit = sum(
            1
            for y in range(80)
            for x in range(400)
            if data[y * stride + x * 4 + 3] > 8
        )
        self.assertGreater(lit, 80)

    def test_deterministic(self) -> None:
        first = self.make()
        second = self.make()
        for step in range(10):
            first.add_landing(100.0 + step * 20, 2.0)
            second.add_landing(100.0 + step * 20, 2.0)
        first.step(0.3)
        second.step(0.3)
        self.assertEqual(first.heights(), second.heights())

    def test_scoop_removes_only_near_x(self) -> None:
        pile = self.make(width=1000.0)
        for _ in range(40):
            pile.add_landing(500.0, 4.0)
        pile.step(1.0)
        before_total = pile.total()
        before_far = pile.height_at(100.0)

        pile.scoop(500.0, 30.0, 3.0)
        self.assertLess(pile.total(), before_total)
        self.assertAlmostEqual(pile.height_at(100.0), before_far, places=3)
        self.assertGreaterEqual(min(pile.heights()), 0.0)

    def test_footprint_dents_surface(self) -> None:
        pile = self.make()
        for _ in range(40):
            pile.add_landing(500.0, 4.0)
        pile.step(1.0)
        before = pile.height_at(500.0)
        pile.footprint(500.0, 7.0, 0.5)
        self.assertLess(pile.height_at(500.0), before)

    def test_height_at_clamps(self) -> None:
        pile = self.make()
        pile.add_landing(500.0, 4.0)
        pile.step(1.0)
        self.assertGreater(pile.height_at(500.0), 0.0)
        self.assertEqual(pile.height_at(-50.0), pile.heights()[0])
        self.assertEqual(pile.height_at(5000.0), pile.heights()[-1])

    def test_configure_trims_existing(self) -> None:
        pile = self.make(max_height=40.0)
        for _ in range(100):
            pile.add_landing(500.0, 6.0)
        pile.configure(max_height=10.0)
        self.assertTrue(all(value <= 10.0 for value in pile.targets()))
        self.assertTrue(all(value <= 10.0 for value in pile.heights()))


if __name__ == "__main__":
    unittest.main()
