# Glacia ❄️

**English** · [Español](README.es.md)

Ambient snow and decorative lights on your **Fedora Linux** desktop, without
getting in the way: the effect layer is transparent, does not receive clicks and
never steals focus.

Inspired by [Wonderfall](https://getwonderfall.com/), but native to Linux and
built around what each compositor actually allows.

| | |
|---|---|
| Command | `glacia` |
| Application ID | `io.github.glacia.Glacia` |
| License | GPL-3.0-or-later |
| Stack | Python 3 + GTK4 + libadwaita + gtk4-layer-shell + cairo |
| Tray | StatusNotifierItem + dbusmenu (Gio, no GTK3) |
| Settings | GSettings (`/io/github/glacia/Glacia/`) |
| Languages | English (default), Spanish, or system |

---

## 1. Why this stack

The hard requirement is not drawing particles: it is **drawing above windows
without intercepting the mouse or keyboard**. On Wayland that depends on the
compositor, not on the toolkit.

| Backend | Where it works | How it draws | Click-through |
|---|---|---|---|
| `layer-shell` | KDE Plasma Wayland, Sway, Hyprland/wlroots, COSMIC | `Gtk4LayerShell`, anchored to all edges, `Layer.OVERLAY` or `BACKGROUND` | empty input region on the `Gdk.Surface` + `KeyboardMode.NONE` |
| `x11` | X11 and XWayland sessions | dock window + `_NET_WM_STATE_ABOVE` (libX11 via ctypes) | `XShapeCombineRectangles(ShapeInput, ∅)` |
| `gnome` | GNOME Wayland | GNOME Shell extension (GJS): `St.DrawingArea` + cairo | actor `reactive: false` |
| `preview` | anything else | fullscreen window | empty input region (best effort) |

> **Mutter (GNOME) does not implement `zwlr_layer_shell_v1`.** No GTK4, Qt,
> Tauri or Electron app can overlay windows on GNOME Wayland, which is why
> Glacia ships a GNOME Shell extension for that case. It is the only native,
> stable path.

Design consequences:

- The particle engine is **pure** (`engine/particles.py`) with an equivalent GJS
  port (`extension/engine.js`); the simulation is identical.
- Configuration lives **outside** the processes: GSettings. The app, the overlay
  and the extension react to the same changes live.
- The tray is implemented over **D-Bus**, not with `AyatanaAppIndicator3`
  (GTK3), because GTK3 and GTK4 cannot coexist in one process.
- Rendering uses `add_tick_callback` (vsync-synced) and cached cairo sprites:
  ~1–3 % CPU with 160–800 particles, 0 % when paused.

## 2. Structure

```
Glacia/
├── meson.build                    install (app, schema, icons, extension, catalogs)
├── meson-postinstall.sh           compiles schemas/caches for local installs
├── dev-install.sh                 development install into ~/.local
├── scripts/enable-extension.py    leaves the extension enabled in GSettings
├── scripts/update-po.sh           regenerate POT and compile dev .mo files
├── data/
│   ├── io.github.glacia.Glacia.autostart.desktop
│   ├── io.github.glacia.Glacia.gschema.xml
│   ├── io.github.glacia.Glacia.desktop
│   ├── io.github.glacia.Glacia.metainfo.xml
│   └── icons/hicolor/scalable/apps/io.github.glacia.Glacia.svg
├── po/                            gettext catalogs (es)
├── locale/                        compiled .mo files for development
├── src/glacia/
│   ├── cli.py, __main__.py        entry point
│   ├── app.py                     Adw.Application: tray + overlays + settings
│   ├── config.py                  ConfigStore over Gio.Settings
│   ├── i18n.py                    gettext runtime, live language switching
│   ├── overlay.py                 transparent base + particle layer
│   ├── lights_overlay.py          top strip with the light garland
│   ├── engine/
│   │   ├── particles.py           deterministic simulation, no GTK
│   │   ├── lights.py              geometry, palettes, scenes, bulb sprites
│   │   ├── pile.py                accumulated snow heightmap
│   │   └── sprites.py             pre-rendered snowflakes and drops
│   ├── platform/
│   │   ├── detect.py              backend selection
│   │   ├── layershell.py          gtk4-layer-shell wrapper
│   │   └── x11.py                 XShape + _NET_WM_STATE_* through ctypes
│   ├── tray/
│   │   ├── sni.py                 org.kde.StatusNotifierItem
│   │   ├── dbusmenu.py            com.canonical.dbusmenu
│   │   └── icon.py                ARGB32 icon generated with cairo
│   └── ui/settings_window.py      Adw window with live controls
├── extension/                     GNOME Shell 45–51 (ESM)
│   ├── metadata.json
│   ├── extension.js
│   ├── engine.js
│   ├── lights.js
│   ├── pile.js
│   ├── pets.js
│   ├── plow.js
│   └── assets/pets/               CC0 cat and penguin sprite sheets
└── tests/                         particle, pile, lights, D-Bus, i18n tests
```

## 3. Dependencies (Fedora)

```bash
sudo dnf install python3-gobject python3-cairo gtk4 libadwaita gtk4-layer-shell
```

For Meson installs and the GNOME tray:

```bash
sudo dnf install meson gettext desktop-file-utils
sudo dnf install gnome-shell-extension-appindicator   # GNOME only
```

Everything else (cairo, gjs, libX11, libXext) ships with a Workstation.

## 4. Running

### Development, without installing

```bash
PYTHONPATH=src python3 -m glacia            # tray + overlay + settings
PYTHONPATH=src python3 -m glacia --overlay  # overlay only (debugging)
PYTHONPATH=src python3 -m glacia --settings # open settings
PYTHONPATH=src python3 -m glacia --toggle   # pause/resume
PYTHONPATH=src python3 -m glacia --quit
```

If the schema is not installed, `config.py` compiles it automatically into
`~/.cache/glacia/schemas`, so the app runs straight from the repository.

### Development install (recommended on GNOME)

```bash
./dev-install.sh
# the script enables the extension; if the shell does not know it yet,
# it leaves it enabled for the next login
```

The script also compiles the gettext catalogs into `locale/` for running
from the source tree.

On GNOME Wayland the extension JS only loads at login: after installing or
updating it, log out and back in once.

### Meson install

```bash
meson setup build --prefix=/usr
meson compile -C build
sudo meson install -C build
glacia
```

Meson builds and installs the gettext catalogs into `/usr/share/locale`.

## 5. Usage

- **Tray icon**: left click opens settings; middle click pauses.
- **Quick menu**: snowplow, call the pet, shovel, settings and quit, with
  separators. Everything else lives in Settings.
- **Snow**: intensity, size, speed and wind, applied live on every monitor.
- **Holiday lights**: their own switch and controls. Several **U**-shaped spans
  anchored at the very top (above the panel), with visible hooks, a thick cable
  and **C9** bulbs with caps. Palettes `classic`, `aurora`, `candy` and
  `warm-white`; scenes `twinkle`, `chase` and `warm`; 1 to 12 spans per monitor.
- **Accumulation**: snow pile at the bottom edge of the screen. It grows
  progressively: landings raise the target level and the visible height rises
  at most 5 px/s. The edge is only drawn where there is snow, so a side-to-side
  line never appears.
- **Shovel**: enable «Shovel» in the tray and drag over the snow to clear it.
  Only that strip captures the pointer and it turns off after 60 s.
- **Snowplow**: crosses the screen clearing snow in its path. Send it from the
  tray/settings or let it pass every 5 minutes (1–30, configurable) when there
  is snow. It scares the pet if it gets close.
- **Pets**: choose cat, penguin or yeti in Settings. They cross the pile every
  few minutes, leave footprints and react to clicks with their own animation
  (flip, spin or roar); «Call the pet» summons one. Cat and penguin use CC0
  sprites; the yeti is vector art (GNOME).
- **Language**: English by default, Spanish or follow the system locale.
  Switching applies immediately without restarting.
- **CLI**: `glacia --toggle`, `--settings`, `--quit`, `--overlay`, `--version`.
- **Autostart**: Glacia starts with the session. It enables the GNOME extension
  on start and disables it on exit, so «Quit» also removes snow and lights.

GSettings keys (handy for scripts):

```bash
gsettings get io.github.glacia.Glacia effect
gsettings set io.github.glacia.Glacia language es
gsettings set io.github.glacia.Glacia intensity 400
gsettings set io.github.glacia.Glacia wind 40
gsettings set io.github.glacia.Glacia overlay-mode background

gsettings set io.github.glacia.Glacia size 2.5
gsettings set io.github.glacia.Glacia lights-enabled true
gsettings set io.github.glacia.Glacia lights-palette aurora
gsettings set io.github.glacia.Glacia lights-scene chase
gsettings set io.github.glacia.Glacia lights-spans 5
gsettings set io.github.glacia.Glacia lights-count 30
gsettings set io.github.glacia.Glacia lights-sag 80.0
gsettings set io.github.glacia.Glacia lights-bulb-size 8.0

gsettings set io.github.glacia.Glacia accumulate true
gsettings set io.github.glacia.Glacia accumulation-height 36
gsettings set io.github.glacia.Glacia accumulation-rate 1.5
gsettings set io.github.glacia.Glacia shovel-mode true
gsettings set io.github.glacia.Glacia plow-enabled true
gsettings set io.github.glacia.Glacia plow-interval 5.0
gsettings set io.github.glacia.Glacia critter-kind cat
gsettings set io.github.glacia.Glacia critter-enabled true
gsettings set io.github.glacia.Glacia critter-interval 3.0
```

## 6. How click-through works

1. **Wayland**: the `Gdk.Surface` receives an empty input region
   (`surface.set_input_region(cairo.Region())`). In layer-shell it also gets
   `KeyboardMode.NONE`. The compositor delivers every click to the window below.
2. **X11**: `XShapeCombineRectangles(..., ShapeInput, ∅)` leaves the window with
   no interactive area; `_NET_WM_WINDOW_TYPE_DOCK` + `_NET_WM_STATE_ABOVE` keep
   it on top without appearing in the taskbar.
3. **GNOME**: the extension actor is `reactive: false`; the shell excludes it
   from hit testing.

## 7. Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

The suite covers determinism, respawn, limits, `dt` clamping, the pile, lights,
the D-Bus menu and the translation runtime, with no graphical session required.

## 8. Roadmap

- **Phase 1**: click-through overlay on the three backends, snow engine, SNI
  tray, live settings, Meson packaging.
- **Phase 2**: monitor selection, presets, keyboard shortcuts, extension
  preferences and status notifications.
- **Phase 3 (in progress)**: holiday lights ✅, default snowflake size ✅, snow
  accumulation, shovel and snowplow ✅, pets ✅, i18n ✅; still to come:
  custom images (PNG/SVG) and a weather mode with Open-Meteo (no accounts, no
  telemetry).

## 9. Known limitations

- **GNOME Wayland** needs the extension; without it the app only shows the tray
  and settings (the window explains this).
- **X11** is best effort: it depends on the window manager. The window is marked
  `_NET_WM_WINDOW_TYPE_DOCK`, declares `InputHint=False` and tries to return
  focus when mapped, but Mutter may focus it once.
- On GNOME the extension loads at login; after installing it, restart the
  session once.
- "Desktop only" mode on GNOME uses `backgroundGroup`: above the wallpaper and
  below the windows.
- Only snow is available for now; the rain engine remains in the code but the
  UI does not expose it.

## 10. Performance and memory

Measured on a GNOME/Wayland session with a HiDPI display:

| Component | RSS |
|---|---|
| `glacia` app (tray + settings closed) | ~70 MB |
| Extension cost inside `gnome-shell` | ~1 MB |

Most of the footprint is Python + GTK4 + libadwaita, not rendering. Options:

- **Lite mode** (`lite-mode`): at login the app enables the extension and exits
  (~2 s). Effects keep running; the tray disappears. Saves ~70 MB. Open settings
  with `glacia --settings` or `glacia`.
- **Frames per second** (`render-fps`): 60 (default), 45 or 30. At 30 the
  CPU/GPU particle work is halved.
- Sprite caches are bounded (96 per type, quantized radii) and do not grow over
  time.

```bash
gsettings set io.github.glacia.Glacia lite-mode true    # applies at next login
gsettings set io.github.glacia.Glacia render-fps 30
```

## 11. If you do not see the effects

1. Check that the extension is active:

   ```bash
   gnome-extensions info glacia@glacia.github.io    # State: ACTIVE
   ```

2. If not, open settings and press **Enable** under «GNOME extension»:

   ```bash
   glacia --settings
   ```

3. If you just installed or updated the extension, the shell keeps the old JS in
   memory: log out and back in.

4. In the overview the effects draw above the workspace thumbnails. They only
   hide while dragging a window or a workspace, so drops keep working; they come
   back on release.

5. Check the journal:

   ```bash
   journalctl --user -b | grep -iE "glacia|clutter_timeline"
   ```

   There should be no `clutter_timeline_start` or AppIndicator errors.

## 12. Security

Glacia runs as your user, with no network service and no telemetry. See
[SECURITY.md](SECURITY.md) for the threat model and how to report a
vulnerability privately.

## 13. License

GPL-3.0-or-later. See [LICENSE](LICENSE).

## Credits

Cat (Shepardskin) and penguin (biodegradableguy): **CC0** sprites; the yeti is
original vector art. Details and sources in
`extension/assets/pets/CREDITS.md`.

Translations live in `po/`; the Spanish catalog is `po/es.po`. Contributions
for more languages are welcome.
