#!/usr/bin/env sh
# Regenera el catálogo POT y compila los .mo de desarrollo.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$ROOT"
xgettext \
  --language=Python --from-code=UTF-8 \
  --keyword=_ --keyword=N_ --keyword=ngettext:1,2 \
  --package-name=Glacia --package-version="$(sed -n "s/.*version: '\([^']*\)'.*/\1/p" meson.build | head -1)" \
  -o po/glacia.pot \
  src/glacia/app.py src/glacia/tray/__init__.py src/glacia/tray/*.py \
  src/glacia/ui/settings_window.py src/glacia/platform/detect.py src/glacia/config.py
for po in po/*.po; do
  msgmerge --quiet --update "$po" po/glacia.pot
  lang="$(basename "$po" .po)"
  mkdir -p "locale/$lang/LC_MESSAGES"
  msgfmt "$po" -o "locale/$lang/LC_MESSAGES/glacia.mo"
done
