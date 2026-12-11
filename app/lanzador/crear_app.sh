#!/bin/bash
# Crea «Abrir ASCV2.app» en la raíz de ASCV2/ (lanzador de doble clic).
# La app se genera en el propio disco, así que macOS no la marca como descargada.
set -euo pipefail

ROOT="${1:?uso: crear_app.sh /ruta/a/ASCV2}"
APPDIR="$ROOT/Abrir ASCV2.app"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/Contents/MacOS" "$APPDIR/Contents/Resources"

cat >"$APPDIR/Contents/MacOS/AbrirASCV2" <<'EOF'
#!/bin/bash
# Busca ASCV2/ a partir de la ubicación de la app (funciona con cualquier nombre de disco).
HERE="$(cd "$(dirname "$0")/../../.." && pwd)"
exec /bin/bash "$HERE/app/lanzador/ascv2.sh"
EOF
chmod +x "$APPDIR/Contents/MacOS/AbrirASCV2"

cat >"$APPDIR/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Abrir ASCV2</string>
  <key>CFBundleDisplayName</key><string>Abrir ASCV2</string>
  <key>CFBundleIdentifier</key><string>local.ascv2.lanzador</string>
  <key>CFBundleVersion</key><string>1.0.0</string>
  <key>CFBundleShortVersionString</key><string>1.0.0</string>
  <key>CFBundleExecutable</key><string>AbrirASCV2</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleIconFile</key><string>ascv2</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSRequiresNativeExecution</key><true/>
  <key>LSUIElement</key><true/>
  <key>NSHumanReadableCopyright</key><string>AI Studio Cinema V2</string>
</dict>
</plist>
EOF

# Icono (opcional): se genera a partir del SVG si macOS tiene las herramientas.
ICON_SRC="$ROOT/app/ascv2/web/static/icon.svg"
if command -v qlmanage >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1 && [ -f "$ICON_SRC" ]; then
  TMP="$(mktemp -d)"
  if qlmanage -t -s 1024 -o "$TMP" "$ICON_SRC" >/dev/null 2>&1 && [ -f "$TMP/icon.svg.png" ]; then
    SET="$TMP/ascv2.iconset"; mkdir -p "$SET"
    for s in 16 32 64 128 256 512; do
      sips -z $s $s "$TMP/icon.svg.png" --out "$SET/icon_${s}x${s}.png" >/dev/null 2>&1 || true
      d=$((s * 2)); sips -z $d $d "$TMP/icon.svg.png" --out "$SET/icon_${s}x${s}@2x.png" >/dev/null 2>&1 || true
    done
    iconutil -c icns "$SET" -o "$APPDIR/Contents/Resources/ascv2.icns" >/dev/null 2>&1 || true
  fi
  rm -rf "$TMP"
fi
touch "$APPDIR"
echo "Creado: $APPDIR"
