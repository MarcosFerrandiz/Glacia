"""Superficies transparentes: base común, partículas y geometría.

Tres caminos posibles:

* **layer-shell** (KDE Plasma Wayland, Sway/Hyprland/wlroots): superficie
  anclada a los bordes, capa OVERLAY o BACKGROUND, teclado NONE.
* **X11**: ventana dock + ``_NET_WM_STATE_ABOVE`` + región de entrada vacía.
* **preview**: ventana a pantalla completa normal, útil para depurar en GNOME.

El click-through se completa con una región de entrada vacía en la
``Gdk.Surface``, que es lo que define el protocolo de Wayland.
"""

from __future__ import annotations

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk

from .config import Config
from .engine.particles import ParticleSystem
from .engine.pile import SnowPile
from .engine.sprites import SpriteCache
from .platform import detect, layershell, x11

_CSS = b"""
window.glacia-overlay {
  background: none;
  box-shadow: none;
}
"""


def install_css(display: Gdk.Display) -> None:
    provider = Gtk.CssProvider()
    provider.load_from_data(_CSS)
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )


class TransparentSurface(Gtk.Window):
    """Ventana sin decoración, con clics transparentes y tick de vsync."""

    def __init__(
        self,
        app,
        config: Config,
        monitor: Gdk.Monitor | None = None,
        *,
        preview: bool = False,
    ) -> None:
        super().__init__(application=app)
        self.config = config
        self.monitor = monitor
        self.preview = preview
        self._layer = False
        self._x11_ready = False
        self._previous_active = 0
        self._last_frame = 0.0

        self.set_decorated(False)
        self.set_resizable(False)
        self.set_can_focus(False)
        self.set_focusable(False)
        self.add_css_class("glacia-overlay")

        self.area = Gtk.DrawingArea()
        self.area.set_draw_func(self._draw)
        self.area.set_can_focus(False)
        self.area.set_focusable(False)
        self.area.set_can_target(False)
        self.set_child(self.area)

        self._setup_geometry()
        self.set_can_target(False)

        self.connect("realize", self._on_realize)
        self.connect("map", self._on_map)
        self.add_tick_callback(self._on_tick)

    # -- a implementar por las subclases ------------------------------------
    def surface_height(self) -> int | None:
        """Alto de la franja; ``None`` significa monitor completo."""
        return None

    def advance(self, dt: float) -> bool:
        """Avanza la simulación; devuelve si hay que repintar."""
        return True

    def _draw(self, _area, _cr, _width: int, _height: int) -> None:
        raise NotImplementedError

    # -- configuración de la superficie -------------------------------------
    def _setup_geometry(self) -> None:
        height = self.surface_height()
        if not self.preview and layershell.available():
            self._layer = layershell.setup(
                self, self.monitor, above=self.config.above, height=height
            )
            return
        if self._is_x11():
            if self.monitor is not None:
                geometry = self.monitor.get_geometry()
                self.set_default_size(geometry.width, height or geometry.height)
            return
        if self.preview:
            if self.monitor is not None:
                self.fullscreen_on_monitor(self.monitor)
            else:
                self.fullscreen()

    def apply(self, config: Config) -> None:
        """Aplica una configuración nueva sin recrear la ventana."""
        if self._layer and config.above != self.config.above:
            layershell.apply_mode(self, config.above)
        self.config = config
        self.area.queue_draw()

    # -- señales ------------------------------------------------------------
    def _on_realize(self, _window) -> None:
        surface = self.get_surface()
        if surface is not None:
            surface.connect("layout", lambda *_args: self._apply_input_region())
            self._apply_input_region()
        if self._is_x11():
            self._previous_active = x11.active_window()
            x11.prepare(self)

    def _on_map(self, _window) -> None:
        if self._is_x11() and not self._x11_ready:
            self._x11_ready = True
            x11.setup(self, self.monitor, self.surface_height())
            # algunos WMs reposicionan tras el map; reintento corto
            GLib.timeout_add(250, self._refresh_x11)

    def _refresh_x11(self) -> bool:
        if self.get_mapped():
            x11.setup(self, self.monitor, self.surface_height())
            x11.release_focus(self, self._previous_active)
        return GLib.SOURCE_REMOVE

    def _is_x11(self) -> bool:
        return x11.available() and detect.gdk_is_x11(self.get_display())

    def _apply_input_region(self) -> None:
        surface = self.get_surface()
        if surface is None:
            return
        try:
            surface.set_input_region(cairo.Region())
            surface.set_opaque_region(None)
        except Exception as error:  # pragma: no cover
            print(f"[glacia] región de entrada: {error}", flush=True)
        if self._is_x11():
            x11.set_input_transparent(self)

    # -- fotograma ----------------------------------------------------------
    def _on_tick(self, _widget, clock) -> bool:
        if self.config.paused or not self.get_mapped():
            self._last_frame = 0.0
            return GLib.SOURCE_CONTINUE

        now = clock.get_frame_time() / 1_000_000.0
        dt = now - self._last_frame if self._last_frame else 1.0 / 60.0
        self._last_frame = now
        if self.advance(dt):
            self.area.queue_draw()
        return GLib.SOURCE_CONTINUE


class OverlayWindow(TransparentSurface):
    """Superficie de partículas (nieve/lluvia), una por monitor."""

    def __init__(
        self,
        app,
        config: Config,
        monitor: Gdk.Monitor | None = None,
        *,
        preview: bool = False,
        on_shovel_idle=None,
    ) -> None:
        super().__init__(app, config, monitor, preview=preview)
        self._on_shovel_idle = on_shovel_idle
        self._shovel_timer = 0
        self.sim = ParticleSystem(
            kind=config.effect,
            intensity=config.intensity,
            size=config.size,
            speed=config.speed,
            wind=config.wind,
            accumulate=config.accumulate,
        )
        self.pile = SnowPile(
            max_height=config.accumulation_height,
            rate=config.accumulation_rate,
        )
        self._sprites = SpriteCache(scale=self.get_scale_factor())
        self._accumulated = 0.0

        gesture = Gtk.GestureDrag()
        gesture.set_button(1)
        gesture.connect("drag-begin", self._on_drag_begin)
        gesture.connect("drag-update", self._on_drag_update)
        self.area.add_controller(gesture)
        self.connect("unrealize", self._on_unrealize)
        self.connect("realize", self._on_realize)
        if config.shovel_mode:
            self._arm_shovel_timer()

    # -- pala: apagado por inactividad -------------------------------------
    def _arm_shovel_timer(self) -> None:
        self._cancel_shovel_timer()
        self._shovel_timer = GLib.timeout_add_seconds(
            60, self._on_shovel_idle_timeout
        )

    def _cancel_shovel_timer(self) -> None:
        if self._shovel_timer:
            GLib.source_remove(self._shovel_timer)
            self._shovel_timer = 0

    def _on_shovel_idle_timeout(self) -> bool:
        self._shovel_timer = 0
        if self.config.shovel_mode and self._on_shovel_idle is not None:
            self._on_shovel_idle()
        return GLib.SOURCE_REMOVE

    def _on_unrealize(self, _window) -> None:
        self._cancel_shovel_timer()

    def _on_realize(self, _window) -> None:
        if self.config.shovel_mode:
            self._arm_shovel_timer()

    def _apply_input_region(self) -> None:
        if self.config.shovel_mode:
            surface = self.get_surface()
            if surface is None:
                return
            width = max(1, self.get_width())
            height = max(1, self.get_height())
            strip = max(8, int(self.config.accumulation_height)) + 12
            region = cairo.Region(
                cairo.RectangleInt(0, height - strip, width, strip)
            )
            try:
                surface.set_input_region(region)
                surface.set_opaque_region(None)
            except Exception as error:  # pragma: no cover
                print(f"[glacia] región de pala: {error}", flush=True)
            return
        super()._apply_input_region()

    def _on_drag_begin(self, _gesture, start_x: float, _start_y: float) -> None:
        self._scoop_at(start_x)

    def _on_drag_update(self, gesture, offset_x: float, _offset_y: float) -> None:
        ok, start_x, _start_y = gesture.get_start_point()
        if ok:
            self._scoop_at(start_x + offset_x)

    def _scoop_at(self, x: float) -> None:
        if not self.config.shovel_mode:
            return
        self.pile.scoop(x, 30.0, 2.6)
        self.area.queue_draw()
        self._arm_shovel_timer()

    def advance(self, dt: float) -> bool:
        self._accumulated += dt
        interval = 1.0 / max(15, self.config.render_fps)
        if self._accumulated < interval:
            return False
        self.sim.step(self._accumulated)
        for x, weight in self.sim.take_landings():
            self.pile.add_landing(x, weight)
        self.pile.step(self._accumulated)
        self._accumulated = 0.0
        return True

    def apply(self, config: Config) -> None:
        shovel_changed = config.shovel_mode != self.config.shovel_mode
        if config.clear_count != self.config.clear_count:
            self.pile.clear()
        if not config.accumulate or config.effect != "snow":
            self.pile.clear()
        super().apply(config)
        self.pile.configure(
            max_height=config.accumulation_height,
            rate=config.accumulation_rate,
        )
        self.sim.configure(
            kind=config.effect,
            intensity=config.intensity,
            size=config.size,
            speed=config.speed,
            wind=config.wind,
            accumulate=config.accumulate,
        )
        if shovel_changed:
            try:
                if config.shovel_mode:
                    self.area.set_cursor(Gdk.Cursor.new_from_name("crosshair", None))
                else:
                    self.area.set_cursor(None)
            except Exception as error:
                print(f"[glacia] cursor: {error}", flush=True)
            self._apply_input_region()
            if config.shovel_mode:
                self._arm_shovel_timer()
            else:
                self._cancel_shovel_timer()

    def _draw(self, _area, cr, width: int, height: int) -> None:
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        scale = self.get_scale_factor()
        if self._sprites.scale != scale:
            self._sprites = SpriteCache(scale=scale)

        self.sim.resize(width, height)
        wind = self.sim.wind

        for particle in self.sim.particles:
            if particle.kind == "rain":
                cr.set_line_width(max(1.0, particle.size * 0.35))
                cr.set_line_cap(cairo.LINE_CAP_ROUND)
                cr.set_source_rgba(0.72, 0.84, 1.0, particle.alpha)
                cr.move_to(particle.x, particle.y)
                cr.line_to(
                    particle.x - wind * 0.08,
                    particle.y + particle.size * 5.0,
                )
                cr.stroke()
                continue

            sprite = self._sprites.flake(particle.size)
            scale_x = sprite.get_device_scale()[0]
            radius = sprite.get_width() / scale_x / 2.0
            cr.save()
            cr.translate(particle.x, particle.y)
            cr.rotate(particle.phase * 0.5)
            cr.set_source_surface(sprite, -radius, -radius)
            cr.paint_with_alpha(particle.alpha)
            cr.restore()

        self.pile.draw(cr, width, height)
