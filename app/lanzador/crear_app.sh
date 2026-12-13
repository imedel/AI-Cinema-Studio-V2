#!/bin/bash
# Crea los lanzadores de ASCV2:
#
#   ASCV2/Abrir ASCV2.command   abre una ventana de Terminal que arranca ASCV2 y muestra su estado
#   ASCV2/ASCV2.app             app con icono (doble clic) que abre ese .command en Terminal
#   ~/Applications/ASCV2.app    la misma app, para Launchpad, Spotlight y el Dock (2.1)
#
# La app solo pide a Terminal que abra «Abrir ASCV2.command»: el servidor sigue ejecutándose
# dentro de Terminal, que ya tiene permiso para leer el disco externo (la causa del fallo de 1.0.1).
#
# Por qué la app no arranca el servidor ella misma: en la versión 1.0.1 el lanzador era un
# applet de AppleScript que ejecutaba ASCV2 y en algunos Mac no llegaba a arrancar el servidor
# (sin aviso en «Privacidad y seguridad»), mientras que el mismo script lanzado desde Terminal sí
# funcionaba. Por eso la app de 2.1 solo abre «Abrir ASCV2.command» en Terminal y sale.
# Al actualizar se borran los lanzadores antiguos. Todo se genera en el propio Mac, así que
# macOS no lo marca como descargado de internet (no hace falta «Abrir igualmente»).
set -euo pipefail

ROOT="${1:?uso: crear_app.sh /ruta/a/ASCV2}"
ROOT="${ROOT%/}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Lanzadores de versiones anteriores (1.0.0 / 1.0.1)
rm -rf "$ROOT/Abrir ASCV2.app"
rm -f "$ROOT/Diagnóstico ASCV2.command" "$ROOT/Diagno"$'\xcc\x81'"stico ASCV2.command"

LAUNCHER="$ROOT/Abrir ASCV2.command"
cat >"$LAUNCHER" <<'EOF'
#!/bin/bash
# AI Studio Cinema V2 · doble clic para abrir ASCV2.
# Deja esta ventana abierta mientras uses ASCV2 (puedes minimizarla con ⌘M).
# Para cerrar ASCV2: en la web, Ayuda → «Cerrar ASCV2», o cierra esta ventana.
HERE="$(cd "$(dirname "$0")" && pwd)"
printf '\033]0;ASCV2 · AI Studio Cinema\007'
clear
echo "──────────────────────────────────────────────────────────────"
echo "  AI Studio Cinema V2"
echo "  Carpeta: $HERE"
echo "──────────────────────────────────────────────────────────────"
echo
/bin/bash "$HERE/app/lanzador/ascv2.sh"
CODE=$?
echo
if [ "$CODE" = 10 ]; then
  # ASCV2 ya estaba abierto (en otra ventana): solo se ha abierto el navegador.
  echo "ASCV2 ya estaba abierto: se ha abierto el navegador. Esta ventana se cierra sola."
  sleep 3
  exit 0
elif [ "$CODE" = 0 ]; then
  echo "ASCV2 se ha cerrado. Puedes cerrar esta ventana."
else
  echo "ASCV2 se ha detenido con un error (arriba está el detalle)."
  echo "Registros: $HERE/logs/lanzador.log y $HERE/logs/servidor.log"
fi
read -r -p "Pulsa Intro para cerrar esta ventana… " _
EOF
chmod +x "$LAUNCHER"
xattr -d com.apple.quarantine "$LAUNCHER" 2>/dev/null || true
echo "Creado: $LAUNCHER"

# --- ASCV2.app (icono) ----------------------------------------------------------------------
crear_bundle() {  # crear_bundle DESTINO.app
  local APPB="$1" TMPB="$1.nueva"
  rm -rf "$TMPB"
  mkdir -p "$TMPB/Contents/MacOS" "$TMPB/Contents/Resources"
  cat >"$TMPB/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>ASCV2</string>
  <key>CFBundleDisplayName</key><string>ASCV2 · AI Studio Cinema</string>
  <key>CFBundleIdentifier</key><string>es.ascv2.lanzador</string>
  <key>CFBundleExecutable</key><string>ASCV2</string>
  <key>CFBundleIconFile</key><string>ASCV2</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>VERSION</string>
  <key>CFBundleVersion</key><string>VERSION</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST
  local VERSION
  VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/app/ascv2/__init__.py" 2>/dev/null || true)"
  sed -i '' "s/VERSION/${VERSION:-2}/g" "$TMPB/Contents/Info.plist" 2>/dev/null \
    || sed -i "s/VERSION/${VERSION:-2}/g" "$TMPB/Contents/Info.plist"
  cp "$HERE/ASCV2.icns" "$TMPB/Contents/Resources/ASCV2.icns" 2>/dev/null || true
  printf '%s\n' "$ROOT" >"$TMPB/Contents/Resources/ascv2_root.txt"
  cat >"$TMPB/Contents/MacOS/ASCV2" <<'APPSH'
#!/bin/bash
# ASCV2 · lanzador con icono: pide a Terminal que abra «Abrir ASCV2.command».
BUNDLE="$(cd "$(dirname "$0")/../.." && pwd)"
CANDS=()
PADRE="$(dirname "$BUNDLE")"
[ "$(basename "$PADRE")" = "ASCV2" ] && CANDS+=("$PADRE")                    # app dentro de ASCV2/
GUARDADA="$(head -n 1 "$BUNDLE/Contents/Resources/ascv2_root.txt" 2>/dev/null)"
[ -n "$GUARDADA" ] && CANDS+=("$GUARDADA")                                     # ruta del instalador
for d in /Volumes/*/ASCV2 /Volumes/*/*/ASCV2 "$HOME"/ASCV2; do CANDS+=("$d"); done  # otro nombre de disco
for d in "${CANDS[@]}"; do
  L="$d/Abrir ASCV2.command"
  if [ ! -e "$L" ]; then
    # La ruta guardada se intenta aunque no se pueda comprobar (la privacidad de macOS puede impedir
    # mirar dentro de un disco externo), pero solo si su disco está conectado.
    [ "$d" = "$GUARDADA" ] || continue
    case "$d" in
      /Volumes/*) VOL="/Volumes/$(printf '%s' "$d" | cut -d/ -f3)"; [ -d "$VOL" ] || continue ;;
      *) continue ;;
    esac
  fi
  open -a Terminal "$L" 2>/dev/null && exit 0
  # Alternativa: pedírselo a Terminal por AppleScript (macOS pregunta una vez si ASCV2 puede controlar Terminal).
  osascript -e "tell application \"Terminal\" to do script \"/bin/bash \" & quoted form of \"$L\"" \
            -e 'tell application "Terminal" to activate' >/dev/null 2>&1 && exit 0
done
osascript -e 'display alert "No se encuentra ASCV2" message "Conecta el disco donde está instalada la carpeta ASCV2 y vuelve a abrir la app. Si lo moviste, abre «Abrir ASCV2.command» dentro de esa carpeta." as warning' >/dev/null 2>&1
exit 1
APPSH
  chmod +x "$TMPB/Contents/MacOS/ASCV2"
  xattr -dr com.apple.quarantine "$TMPB" 2>/dev/null || true
  codesign --force --sign - "$TMPB" >/dev/null 2>&1 || true   # firma local (ad hoc), sin cuenta de Apple
  rm -rf "$APPB" && mv "$TMPB" "$APPB"
  touch "$APPB"
  echo "Creado: $APPB"
}

crear_bundle "$ROOT/ASCV2.app"
if [ "${ASCV2_SIN_APLICACIONES:-0}" != 1 ] && [ -n "${HOME:-}" ]; then
  if mkdir -p "$HOME/Applications" 2>/dev/null; then
    crear_bundle "$HOME/Applications/ASCV2.app" || echo "No se pudo crear $HOME/Applications/ASCV2.app"
    # Que Launchpad y Spotlight la vean ya (sin esperar a la próxima indexación).
    /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister \
      -f "$HOME/Applications/ASCV2.app" >/dev/null 2>&1 || true
  fi
fi
