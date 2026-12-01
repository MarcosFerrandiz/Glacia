# Glacia ❄️

[English](README.md) · **Español**

Nieve ambiental y luces decorativas sobre el escritorio de **Fedora Linux**, sin
interferir con el trabajo diario: la capa de efectos es transparente, no recibe
clics y no roba el foco. Por ahora solo hay nieve.

Inspirada en [Wonderfall](https://getwonderfall.com/), pero nativa para Linux y
construida alrededor de lo que cada compositor permite de verdad.

| | |
|---|---|
| Comando | `glacia` |
| ID de aplicación | `io.github.glacia.Glacia` |
| Licencia | GPL-3.0-or-later |
| Stack | Python 3 + GTK4 + libadwaita + gtk4-layer-shell + cairo |
| Bandeja | StatusNotifierItem + dbusmenu (Gio, sin GTK3) |
| Configuración | GSettings (`/io/github/glacia/Glacia/`) |
| Idiomas | English (por defecto), Español o sistema |

---

## 1. Por qué este stack

El requisito difícil no es dibujar partículas: es **dibujar por encima de las
ventanas sin interceptar el ratón ni el teclado**. En Wayland eso depende del
compositor, no del toolkit.

| Backend | Dónde funciona | Cómo se dibuja | Click-through |
|---|---|---|---|
| `layer-shell` | KDE Plasma Wayland, Sway, Hyprland/wlroots, COSMIC | `Gtk4LayerShell`, anclado a los 4 bordes, `Layer.OVERLAY` o `BACKGROUND` | región de entrada vacía en la `Gdk.Surface` + `KeyboardMode.NONE` |
| `x11` | sesiones X11 y XWayland | ventana dock + `_NET_WM_STATE_ABOVE` (libX11 vía ctypes) | `XShapeCombineRectangles(ShapeInput, ∅)` |
| `gnome` | GNOME Wayland | extensión de GNOME Shell (GJS): `St.DrawingArea` + cairo | actor `reactive: false` |
| `preview` | cualquier otro caso | ventana a pantalla completa | región de entrada vacía (mejor esfuerzo) |

> **Mutter (GNOME) no implementa `zwlr_layer_shell_v1`.** Ninguna app GTK4,
> Qt, Tauri o Electron puede superponerse a las ventanas en GNOME Wayland; por
> eso Glacia incluye una extensión de GNOME Shell para ese caso. Es la única
> vía nativa y estable.

Consecuencias de diseño:

- El motor de partículas es **puro** (`engine/particles.py`) y tiene un port
  equivalente en GJS (`extension/engine.js`); la simulación es la misma.
- La configuración vive **fuera** de los procesos: GSettings. La app, el overlay
  y la extensión reaccionan a los mismos cambios en caliente.
- La bandeja se implementa sobre **D-Bus**, no con `AyatanaAppIndicator3`
  (GTK3), porque GTK3 y GTK4 no pueden convivir en un proceso.
- El render usa `add_tick_callback` (sincronizado con el vsync) y sprites de
  cairo cacheados: ~1–3 % de CPU con 160–800 partículas, 0 % al pausar.

## 2. Estructura

```
Glacia/
├── meson.build                    instalación (app, esquema, iconos, extensión)
├── meson-postinstall.sh           compila esquemas/cachés en instalaciones locales
├── dev-install.sh                 instalación de desarrollo en ~/.local
├── scripts/enable-extension.py    deja la extensión habilitada en GSettings
├── data/
│   ├── io.github.glacia.Glacia.autostart.desktop
│   ├── io.github.glacia.Glacia.gschema.xml
│   ├── io.github.glacia.Glacia.desktop
│   ├── io.github.glacia.Glacia.metainfo.xml
│   └── icons/hicolor/scalable/apps/io.github.glacia.Glacia.svg
├── src/glacia/
│   ├── cli.py, __main__.py        punto de entrada
│   ├── app.py                     Adw.Application: bandeja + overlays + ajustes
│   ├── config.py                  ConfigStore sobre Gio.Settings
│   ├── i18n.py                    gettext en vivo (inglés/español/sistema)
│   ├── overlay.py                 base transparente + capa de partículas
│   ├── lights_overlay.py          franja superior con la guirnalda de luces
│   ├── engine/
│   │   ├── particles.py           simulación determinista, sin GTK
│   │   ├── lights.py              geometría, paletas, escenas y sprites de bombillas
│   │   ├── pile.py                montículo de nieve acumulada (heightmap)
│   │   └── sprites.py             copos y gotas pre-renderizados con cairo
│   ├── platform/
│   │   ├── detect.py              elección de backend
│   │   ├── layershell.py          envoltorio de gtk4-layer-shell
│   │   └── x11.py                 XShape + _NET_WM_STATE_* con ctypes
│   ├── tray/
│   │   ├── sni.py                 org.kde.StatusNotifierItem
│   │   ├── dbusmenu.py            com.canonical.dbusmenu
│   │   └── icon.py                icono ARGB32 generado con cairo
│   └── ui/settings_window.py      ventana Adw con controles en vivo
├── extension/                     GNOME Shell 45–51 (ESM)
│   ├── metadata.json
│   ├── extension.js
│   ├── engine.js
│   ├── lights.js
│   ├── pile.js
│   ├── pets.js
│   ├── plow.js
│   └── assets/pets/               sprites CC0 del gato y el pingüino
├── po/                            catálogos gettext (es)
├── locale/                        .mo compilados para desarrollo
└── tests/                         partículas, montículo, luces, D-Bus, i18n
```

## 3. Dependencias (Fedora)

```bash
sudo dnf install python3-gobject python3-cairo gtk4 libadwaita gtk4-layer-shell
```

Para instalar con Meson y para la bandeja en GNOME:

```bash
sudo dnf install meson gettext desktop-file-utils
sudo dnf install gnome-shell-extension-appindicator   # solo GNOME
```

Todo lo demás (cairo, gjs, libX11, libXext) ya está en una Workstation.

## 4. Ejecutar

### Desarrollo, sin instalar nada

```bash
PYTHONPATH=src python3 -m glacia            # bandeja + overlay + ajustes
PYTHONPATH=src python3 -m glacia --overlay  # solo overlay (depuración)
PYTHONPATH=src python3 -m glacia --settings # abrir ajustes
PYTHONPATH=src python3 -m glacia --toggle   # pausar/reanudar
PYTHONPATH=src python3 -m glacia --quit
```

Si el esquema no está instalado, `config.py` lo compila automáticamente en
`~/.cache/glacia/schemas`, así que la app funciona desde el repositorio.

### Instalación de desarrollo (recomendada en GNOME)

```bash
./dev-install.sh
# el propio script activa la extensión; si el shell aún no la conoce,
# la deja habilitada para el próximo inicio de sesión
```

El script también compila los catálogos gettext en `locale/` para ejecutar
desde el árbol de fuentes.

En GNOME Wayland el JS de la extensión solo se carga al iniciar sesión: tras
instalarla (o actualizarla) hay que cerrar y volver a entrar una vez.

### Instalación con Meson

```bash
meson setup build --prefix=/usr
meson compile -C build
sudo meson install -C build
glacia
```

## 5. Uso

- **Icono de bandeja**: clic izquierdo abre ajustes; clic central pausa.
- **Luces navideñas**: interruptor propio en la bandeja y en ajustes; convive
  con la nieve. Varios tramos en **U** anclados arriba del todo (por encima del
  panel), con ganchos visibles, cable grueso y bombillas **C9** con capuchón.
  Paletas `classic`, `aurora`, `candy` y `warm-white`; escenas `twinkle`,
  `chase` y `warm`; de 1 a 12 tramos por monitor.
- **Menú**: quitanieves, llamar a la mascota, pala, ajustes y salir. El clic
  central del icono pausa sin ocupar una entrada del menú.
- **Ajustes**: idioma, pausa, intensidad, tamaño, velocidad y viento. Todo se
  aplica en vivo en todos los monitores.
- **Idioma**: English por defecto, Español o Sistema (sigue el locale). El
  cambio es inmediato, sin reiniciar.
- **Acumulación**: montículo de nieve en el borde inferior de la pantalla.
  Crece de forma progresiva: los aterrizajes aumentan el nivel objetivo y la
  altura visible sube a 5 px/s como máximo. El borde solo se dibuja donde hay
  nieve, así que nunca aparece una línea de lado a lado.
- **Pala**: activa «Pala» en la bandeja y arrastra sobre la nieve para
  retirarla. Solo esa franja captura el puntero y se apaga sola a los 60 s.
- **Quitanieves**: cruza la pantalla retirando la nieve a su paso. Se envía
  desde la bandeja/Ajustes o pasa solo cada 5 minutos (1–30, configurable) si
  hay nieve. Asusta a la mascota si se cruza.
- **Mascotas**: elige gato, pingüino o yeti en Ajustes. Cruzan cada pocos
  minutos por encima del montículo, dejan huellas y reaccionan al clic con su
  propia animación (voltereta, giro o rugido); «Llamar a la mascota» las invoca. Gato y pingüino usan
  sprites CC0 y el yeti es vectorial (GNOME).
- **CLI**: `glacia --toggle`, `--settings`, `--quit`, `--overlay`, `--version`.
- **Arranque automático**: Glacia se inicia con la sesión (autostart). Al
  arrancar activa la extensión de GNOME; al salir la desactiva, de modo que
  «Salir» quita también la nieve y las luces.

Claves de GSettings (útiles para scripts):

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

## 6. Cómo se resuelve el click-through

1. **Wayland**: la `Gdk.Surface` recibe una región de entrada vacía
   (`surface.set_input_region(cairo.Region())`). En layer-shell, además,
   `KeyboardMode.NONE`. El compositor entrega cada clic a la ventana que hay
   debajo.
2. **X11**: `XShapeCombineRectangles(..., ShapeInput, ∅)` deja la ventana sin
   área interactiva; `_NET_WM_WINDOW_TYPE_DOCK` + `_NET_WM_STATE_ABOVE` la
   mantienen encima sin aparecer en la barra de tareas.
3. **GNOME**: el actor de la extensión es `reactive: false`; el shell lo
   excluye del *hit testing*.

## 7. Pruebas

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Las pruebas cubren determinismo, respawn, límites, recorte de `dt`, el
montículo, las luces, el menú D-Bus y el sistema de traducciones, sin necesidad
de sesión gráfica.

## 8. Hoja de ruta

- **Fase 1 (esta entrega)**: overlay con click-through en los tres backends,
  motor de nieve, bandeja SNI, ajustes en vivo, empaquetado Meson.
- **Fase 2**: selectores de monitor, presets, atajos de teclado, prefs de la
  extensión y notificaciones de estado.
- **Fase 3 (en curso)**: guirnalda de luces navideñas ✅, cambio de tamaño por
  defecto ✅, la acumulación de nieve y el quitanieves ✅; quedan las imágenes
  personalizadas (PNG/SVG) y el modo clima con Open-Meteo (sin cuentas ni
  telemetría).

## 9. Limitaciones conocidas

- **GNOME Wayland** necesita la extensión; sin ella la app solo muestra la
  bandeja y los ajustes (aviso incluido en la ventana).
- **X11** es *best effort*: depende del gestor de ventanas. Se marca como
  `_NET_WM_WINDOW_TYPE_DOCK`, se declara `InputHint=False` y se intenta
  devolver el foco al mapear, pero Mutter puede enfocar la ventana una vez.
- En GNOME, la extensión se carga al iniciar sesión; tras instalarla hay que
  reiniciar la sesión una vez.
- El modo "solo escritorio" en GNOME usa `backgroundGroup`, por encima del
  fondo y por debajo de las ventanas.
- Por ahora solo hay nieve; el motor de lluvia sigue en el código pero la
  interfaz no lo ofrece.

## 10. Rendimiento y memoria

Medido en una sesión GNOME/Wayland con pantalla HiDPI:

| Componente | RSS |
|---|---|
| App `glacia` (bandeja + ajustes cerrados) | ~70 MB |
| Coste de la extensión en `gnome-shell` | ~1 MB |

El grueso del consumo es Python + GTK4 + libadwaita, no el render. Opciones:

- **Modo ligero** (`lite-mode`): al iniciar sesión la app activa la extensión y
  se cierra (≈2 s). Los efectos siguen; la bandeja desaparece. Ahorra ~70 MB.
  Los ajustes se abren con `glacia --settings` o `glacia`.
- **Fotogramas por segundo** (`render-fps`): 60 (por defecto), 45 o 30. A 30
  baja a la mitad el trabajo de CPU/GPU de las partículas.
- Las cachés de sprites están acotadas (96 por tipo, radios cuantizados) y no
  crecen con el tiempo.

```bash
gsettings set io.github.glacia.Glacia lite-mode true    # aplicar al reiniciar sesión
gsettings set io.github.glacia.Glacia render-fps 30
```

## 11. Si no ves los efectos

1. Comprueba que la extensión está activa:

   ```bash
   gnome-extensions info glacia@glacia.github.io    # Estado: ACTIVE
   ```

2. Si no lo está, abre los ajustes y pulsa **Activar** en «Extensión de GNOME»:

   ```bash
   glacia --settings
   ```

3. Si acabas de instalar o actualizar la extensión, el shell mantiene el JS
   antiguo en memoria: cierra sesión y vuelve a entrar.

4. En el overview los efectos se dibujan por encima de las miniaturas de los
   escritorios. Solo se ocultan mientras arrastras una ventana o un escritorio,
   para que los drops sigan funcionando; al soltar vuelven solos.

5. Revisa el journal:

   ```bash
   journalctl --user -b | grep -iE "glacia|clutter_timeline"
   ```

   No debe haber `clutter_timeline_start` ni errores del AppIndicator.

## 12. Seguridad

Glacia se ejecuta como tu usuario, sin servicio de red ni telemetría. Consulta
[SECURITY.md](SECURITY.md) para el modelo de amenazas y cómo reportar una
vulnerabilidad de forma privada.

## 13. Licencia

GPL-3.0-or-later. Consulta [LICENSE](LICENSE).

## Créditos

Gato (Shepardskin) y pingüino (biodegradableguy): sprites **CC0**; el yeti es
dibujo vectorial propio. Detalles y fuentes en
`extension/assets/pets/CREDITS.md`.

Traducciones en `po/`; el catálogo español es `po/es.po`. Las aportaciones de
otros idiomas son bienvenidas.
