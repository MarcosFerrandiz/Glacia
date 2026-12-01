#!/usr/bin/env bash
# Instalación en ~/.local para desarrollo (sin tocar /usr).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="${HOME}/.local/bin"
SCHEMAS="${DATA}/glib-2.0/schemas"
EXT="${DATA}/gnome-shell/extensions/glacia@glacia.github.io"
UUID="glacia@glacia.github.io"
PYTHON="${PYTHON:-python3}"

AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"

mkdir -p "$SCHEMAS" "$BIN" "$DATA/applications" "$DATA/metainfo" \
         "$DATA/icons/hicolor/scalable/apps" "$AUTOSTART"

install -m 644 "$ROOT/data/io.github.glacia.Glacia.gschema.xml" "$SCHEMAS/"
glib-compile-schemas "$SCHEMAS"

install -m 644 "$ROOT/data/io.github.glacia.Glacia.desktop" "$DATA/applications/"
install -m 644 "$ROOT/data/io.github.glacia.Glacia.metainfo.xml" "$DATA/metainfo/"
install -m 644 "$ROOT/data/io.github.glacia.Glacia.autostart.desktop" \
  "$AUTOSTART/io.github.glacia.Glacia.desktop"
install -m 644 "$ROOT/data/icons/hicolor/scalable/apps/io.github.glacia.Glacia.svg" \
  "$DATA/icons/hicolor/scalable/apps/"

rm -rf "$EXT"
mkdir -p "$EXT"
if command -v msgfmt >/dev/null 2>&1; then
  for po in "$ROOT"/po/*.po; do
    [ -e "$po" ] || continue
    lang="$(basename "$po" .po)"
    mkdir -p "$ROOT/locale/$lang/LC_MESSAGES"
    msgfmt "$po" -o "$ROOT/locale/$lang/LC_MESSAGES/glacia.mo"
  done
fi

install -m 644 "$ROOT/extension/metadata.json" \
               "$ROOT/extension/extension.js" \
               "$ROOT/extension/engine.js" \
               "$ROOT/extension/lights.js" \
               "$ROOT/extension/pile.js" \
               "$ROOT/extension/pets.js" \
               "$ROOT/extension/plow.js" "$EXT/"
mkdir -p "$EXT/assets"
cp -r "$ROOT/extension/assets/." "$EXT/assets/"
mkdir -p "$EXT/schemas"
install -m 644 "$ROOT/data/io.github.glacia.Glacia.gschema.xml" "$EXT/schemas/"
glib-compile-schemas "$EXT/schemas"

cat > "$BIN/glacia" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$ROOT/src\${PYTHONPATH:+:\$PYTHONPATH}"
exec "$(command -v "$PYTHON")" -m glacia "\$@"
EOF
chmod +x "$BIN/glacia"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
fi

echo
if command -v gnome-extensions >/dev/null 2>&1; then
  if gnome-extensions enable "$UUID" >/dev/null 2>&1; then
    echo "Extensión de GNOME activada."
  else
    # El shell aún no conoce la extensión (instalada tras iniciar sesión):
    # se deja habilitada en GSettings para que cargue en el próximo acceso.
    "$PYTHON" "$ROOT/scripts/enable-extension.py" || true
    echo "Reinicia la sesión de GNOME para cargarla."
  fi
fi

cat <<'EOF'

Instalado en modo desarrollo.

  Ejecutar:        glacia
  Solo overlay:    glacia --overlay
  Ajustes:         glacia --settings
  Pausar:          glacia --toggle
  Salir:           glacia --quit
  Pruebas:         PYTHONPATH=src python3 -m unittest discover -s tests -v

EOF
