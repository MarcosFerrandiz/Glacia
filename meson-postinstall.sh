#!/bin/sh
set -e

prefix="${MESON_INSTALL_PREFIX:-/usr/local}"
destdir_prefix="${MESON_INSTALL_DESTDIR_PREFIX:-$prefix}"
enable_script="${1:-}"

# En instalaciones empaquetadas (DESTDIR) los scripts %post del paquete se
# encargan de compilar esquemas y cachés.
if [ "$destdir_prefix" != "$prefix" ]; then
  exit 0
fi

schemas="$prefix/share/glib-2.0/schemas"
compile_schemas=/usr/bin/glib-compile-schemas
[ -x "$compile_schemas" ] || compile_schemas="$(command -v glib-compile-schemas || true)"
if [ -d "$schemas" ] && [ -n "$compile_schemas" ]; then
  "$compile_schemas" "$schemas"
fi

apps="$prefix/share/applications"
update_desktop=/usr/bin/update-desktop-database
[ -x "$update_desktop" ] || update_desktop="$(command -v update-desktop-database || true)"
if [ -d "$apps" ] && [ -n "$update_desktop" ]; then
  "$update_desktop" "$apps" || true
fi

printf '\nGlacia instalado. Inícialo con: glacia\n'

if [ -d "$prefix/share/gnome-shell/extensions/glacia@glacia.github.io" ]; then
  if [ "$(id -u)" != "0" ] && command -v gnome-extensions >/dev/null 2>&1; then
    if gnome-extensions enable glacia@glacia.github.io >/dev/null 2>&1; then
      printf 'Extensión de GNOME activada.\n'
    elif [ -n "$enable_script" ] && command -v python3 >/dev/null 2>&1; then
      python3 "$enable_script" || true
      printf 'Reinicia la sesión de GNOME para cargar la extensión.\n'
    fi
  else
    printf 'En GNOME, activa la extensión desde tu usuario:\n'
    printf '  gnome-extensions enable glacia@glacia.github.io\n'
    printf '  (cierra y vuelve a iniciar sesión si no aparece)\n'
  fi
fi
