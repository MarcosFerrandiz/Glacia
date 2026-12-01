"""Capa de luces navideñas: franja superior con la guirnalda.

Solo ocupa el alto imprescindible (cable + tallos + bombillas + halo), así que
re pintar las luces cuesta una fracción de lo que cuesta la nieve a pantalla
completa. Comparte con la nieve la base ``TransparentSurface``: misma
transparencia, click-through y manejo de X11/layer-shell.
"""

from __future__ import annotations

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk

from .config import Config
from .engine import lights
from .overlay import TransparentSurface


class LightsWindow(TransparentSurface):
    """Guirnalda colgante en el borde superior de un monitor."""

    FPS = 30.0

    def __init__(
        self,
        app,
        config: Config,
        monitor: Gdk.Monitor | None = None,
        *,
        preview: bool = False,
    ) -> None:
        super().__init__(app, config, monitor, preview=preview)
        self.time = 0.0
        self._accumulated = 0.0
        self.garland = lights.Garland(
            width=self._initial_width(),
            count=config.lights_count,
            sag=config.lights_sag,
            top=config.lights_top_margin + lights.TOP_INSET,
            margin=self._margin(),
            bulb_size=config.lights_bulb_size,
            palette=config.lights_palette,
            spans=config.lights_spans,
        )
        self.sprites = lights.BulbSprites(scale=self.get_scale_factor())

    # -- geometría ----------------------------------------------------------
    def surface_height(self) -> int:
        bulb = float(self.config.lights_bulb_size)
        return int(
            self.config.lights_top_margin + lights.TOP_INSET
            + self.config.lights_sag * 1.14
            + bulb * 0.65 + bulb * 1.15 + bulb * 2.95 + bulb * 3.0
            + 18.0
        )

    def _initial_width(self) -> float:
        display = self.get_display()
        if self.monitor is not None:
            return float(self.monitor.get_geometry().width)
        if display is not None:
            return float(display.get_monitor(0).get_geometry().width)
        return 1920.0

    @staticmethod
    def _margin() -> float:
        # los tramos ya reparten el ancho; solo hace falta un borde mínimo
        return 20.0

    def apply(self, config: Config) -> None:
        super().apply(config)
        self.garland.configure(
            count=config.lights_count,
            sag=config.lights_sag,
            top=config.lights_top_margin + lights.TOP_INSET,
            bulb_size=config.lights_bulb_size,
            palette=config.lights_palette,
            spans=config.lights_spans,
        )
        self.area.queue_draw()

    # -- animación ----------------------------------------------------------
    def advance(self, dt: float) -> bool:
        self.time += dt
        self._accumulated += dt
        if self._accumulated < 1.0 / self.FPS:
            return False
        self._accumulated = 0.0
        return True

    def _draw(self, _area, cr, width: int, height: int) -> None:
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        scale = self.get_scale_factor()
        if self.sprites.scale != scale:
            self.sprites = lights.BulbSprites(scale=scale)

        self.garland.configure(width=float(width), margin=self._margin())
        lights.draw(
            cr,
            self.garland,
            self.sprites,
            self.time,
            scene=self.config.lights_scene,
            brightness=self.config.lights_brightness,
            twinkle=self.config.lights_twinkle,
        )
