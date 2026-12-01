"""Geometría, escenas y sprites de la guirnalda de luces."""

from __future__ import annotations

import math
import unittest

import cairo

from glacia.engine.lights import (
    PALETTES,
    SCENES,
    Bulb,
    BulbSprites,
    Garland,
    bulb_alpha,
    draw,
)


class GarlandTest(unittest.TestCase):
    def make(self, **kwargs) -> Garland:
        defaults = dict(
            width=1200.0,
            count=20,
            sag=46.0,
            top=3.0,
            margin=20.0,
            bulb_size=7.0,
        )
        defaults.update(kwargs)
        return Garland(**defaults)

    def test_default_spans_and_hooks(self) -> None:
        garland = self.make(spans=4)
        self.assertEqual(len(garland.spans_list), 4)
        self.assertEqual(len(garland.hooks), 5)
        self.assertEqual(len(garland.bulbs), 20)
        self.assertEqual(sum(len(span.bulbs) for span in garland.spans_list), 20)

    def test_every_span_anchors_at_the_top_edge(self) -> None:
        garland = self.make(spans=5)
        for span in garland.spans_list:
            self.assertAlmostEqual(span.p0[1], garland.top)
            self.assertAlmostEqual(span.p1[1], garland.top)
            self.assertGreater(span.depth, 0.0)

    def test_bulbs_stay_between_margins(self) -> None:
        garland = self.make(count=40, spans=3)
        for bulb in garland.bulbs:
            self.assertGreaterEqual(bulb.x, garland.hooks[0] - 0.001)
            self.assertLessEqual(bulb.x, garland.hooks[-1] + 0.001)
            self.assertGreaterEqual(bulb.y, garland.top - 0.001)
            self.assertLessEqual(bulb.y, garland.top + garland.sag * 1.14 + 0.5)

    def test_flat_single_span_is_equally_spaced(self) -> None:
        garland = self.make(sag=0.0, spans=1)
        gaps = [b.x - a.x for a, b in zip(garland.bulbs, garland.bulbs[1:])]
        for gap in gaps:
            self.assertAlmostEqual(gap, gaps[0], places=6)

    def test_each_span_dips(self) -> None:
        garland = self.make(spans=2, count=8)
        for span in garland.spans_list:
            middle = min(span.bulbs, key=lambda b: abs(b.x - (span.p0[0] + span.p1[0]) / 2))
            self.assertGreater(middle.y, garland.top + 10)

    def test_colors_cycle_across_spans(self) -> None:
        garland = self.make(count=9, spans=3, palette="classic")
        colors = [bulb.color for bulb in garland.bulbs]
        self.assertEqual(colors, [index % 4 for index in range(9)])

    def test_narrow_width_clamps_margin(self) -> None:
        garland = self.make(width=60.0, count=6, spans=3)
        for bulb in garland.bulbs:
            self.assertTrue(math.isfinite(bulb.x))
            self.assertGreaterEqual(bulb.x, 0.0)

    def test_configure_changes_geometry(self) -> None:
        garland = self.make()
        self.assertTrue(garland.configure(count=30, sag=80.0, spans=6))
        self.assertEqual(len(garland.bulbs), 30)
        self.assertEqual(len(garland.spans_list), 6)
        self.assertEqual(garland.sag, 80.0)
        self.assertFalse(garland.configure(count=30, sag=80.0, spans=6))

    def test_invalid_palette_falls_back(self) -> None:
        garland = self.make(palette="no-existe")
        self.assertEqual(garland.palette, "classic")
        garland.configure(palette="tampoco")
        self.assertEqual(garland.palette, "classic")

    def test_strip_height_grows_with_sag(self) -> None:
        flat = self.make(sag=0.0).strip_height()
        deep = self.make(sag=120.0).strip_height()
        self.assertGreater(deep, flat + 100)

    def test_all_palettes_have_colors(self) -> None:
        for name, colors in PALETTES.items():
            self.assertGreaterEqual(len(colors), 2, name)
            for color in colors:
                self.assertEqual(len(color), 3)
                for channel in color:
                    self.assertGreaterEqual(channel, 0.0)
                    self.assertLessEqual(channel, 1.0)


class BulbAlphaTest(unittest.TestCase):
    def bulb(self) -> Bulb:
        return Bulb(x=10.0, y=3.0, stem=8.0, radius=7.0, color=0, phase=0.7, u=0.4)

    def test_scenes_stay_in_range(self) -> None:
        bulb = self.bulb()
        for scene in SCENES:
            for step in range(120):
                alpha = bulb_alpha(bulb, step * 0.05, scene=scene, twinkle=1.3, brightness=1.0)
                self.assertGreaterEqual(alpha, 0.0)
                self.assertLessEqual(alpha, 1.0)

    def test_twinkle_never_goes_dark(self) -> None:
        bulb = self.bulb()
        values = [
            bulb_alpha(bulb, step * 0.05, scene="twinkle", twinkle=1.0, brightness=1.0)
            for step in range(200)
        ]
        self.assertGreater(min(values), 0.35)

    def test_twinkle_zero_is_static(self) -> None:
        bulb = self.bulb()
        first = bulb_alpha(bulb, 0.0, twinkle=0.0, brightness=0.8)
        later = bulb_alpha(bulb, 10.0, twinkle=0.0, brightness=0.8)
        self.assertAlmostEqual(first, later)
        self.assertAlmostEqual(first, 0.76, places=6)

    def test_brightness_scales(self) -> None:
        bulb = self.bulb()
        low = bulb_alpha(bulb, 3.0, brightness=0.3)
        high = bulb_alpha(bulb, 3.0, brightness=1.0)
        self.assertGreater(high, low)


class SpritesTest(unittest.TestCase):
    def test_device_scale_keeps_logical_size(self) -> None:
        for scale in (1.0, 2.0):
            sprites = BulbSprites(scale=scale)
            surface = sprites.bulb(0, 5.0, "classic")
            scale_x = surface.get_device_scale()[0]
            # sprite cuadrado: halo 4.6 r por lado
            self.assertAlmostEqual(surface.get_width() / scale_x, 50.0, places=1)

    def test_draw_produces_pixels_and_hooks(self) -> None:
        width, height = 640, 190
        garland = Garland(width=width, count=16, sag=70.0, top=3.0, margin=20.0, spans=3)
        sprites = BulbSprites(scale=1.0)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        cr = cairo.Context(surface)
        draw(cr, garland, sprites, 1.5, scene="twinkle", brightness=1.0, twinkle=1.0)
        surface.flush()
        data = surface.get_data()
        stride = surface.get_stride()

        lit = 0
        top_band = 0
        for y in range(height):
            for x in range(width):
                if data[y * stride + x * 4 + 3] > 8:
                    lit += 1
                    if y < 8:
                        top_band += 1

        self.assertGreater(lit, 500)
        self.assertGreater(top_band, 20)  # ganchos visibles en el borde superior


if __name__ == "__main__":
    unittest.main()
