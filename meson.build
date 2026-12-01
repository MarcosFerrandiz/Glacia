project(
  'glacia',
  version: '0.7.0',
  license: 'GPL-3.0-or-later',
  meson_version: '>=1.0.0',
)

gnome = import('gnome')
python = import('python')
py = python.find_installation('python3', required: true)

app_id = 'io.github.glacia.Glacia'
ext_uuid = 'glacia@glacia.github.io'
datadir = get_option('datadir')
bindir = get_option('bindir')

# --- aplicación Python -------------------------------------------------------
py.install_sources(
  files(
    'src/glacia/__init__.py',
    'src/glacia/__main__.py',
    'src/glacia/cli.py',
    'src/glacia/app.py',
    'src/glacia/config.py',
    'src/glacia/overlay.py',
    'src/glacia/lights_overlay.py',
  ),
  subdir: 'glacia',
)

py.install_sources(
  files(
    'src/glacia/engine/__init__.py',
    'src/glacia/engine/particles.py',
    'src/glacia/engine/pile.py',
    'src/glacia/engine/lights.py',
    'src/glacia/engine/sprites.py',
  ),
  subdir: 'glacia/engine',
)

py.install_sources(
  files(
    'src/glacia/platform/__init__.py',
    'src/glacia/platform/detect.py',
    'src/glacia/platform/layershell.py',
    'src/glacia/platform/x11.py',
  ),
  subdir: 'glacia/platform',
)

py.install_sources(
  files(
    'src/glacia/tray/__init__.py',
    'src/glacia/tray/sni.py',
    'src/glacia/tray/dbusmenu.py',
    'src/glacia/tray/icon.py',
  ),
  subdir: 'glacia/tray',
)

py.install_sources(
  files('src/glacia/ui/__init__.py', 'src/glacia/ui/settings_window.py'),
  subdir: 'glacia/ui',
)

configure_file(
  input: 'data/glacia.in',
  output: 'glacia',
  configuration: {'PYTHON': py.full_path()},
  install_dir: bindir,
  install_mode: 'rwxr-xr-x',
)

# --- datos (esquema, .desktop, metainfo, iconos) -----------------------------
subdir('po')
subdir('data')

# --- extensión de GNOME Shell ------------------------------------------------
install_subdir(
  'extension',
  install_dir: join_paths(datadir, 'gnome-shell', 'extensions', ext_uuid),
  strip_directory: true,
)

install_data(
  'LICENSE',
  install_dir: join_paths(datadir, 'licenses', app_id),
)

meson.add_install_script(
  'meson-postinstall.sh',
  join_paths(meson.current_source_dir(), 'scripts', 'enable-extension.py'),
)

summary({
  'Python': py.full_path(),
  'Módulos en': py.get_install_dir(),
  'Extensión GNOME': join_paths(datadir, 'gnome-shell', 'extensions', ext_uuid),
}, section: 'Instalación')
