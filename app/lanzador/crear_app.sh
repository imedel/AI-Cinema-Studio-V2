#!/bin/bash
# Crea en la raíz de ASCV2/:
#   «Abrir ASCV2.app»          lanzador de doble clic (applet AppleScript que permanece abierto)
#   «Diagnóstico ASCV2.command» arranca ASCV2 en Terminal mostrando cualquier error
# Se generan en el propio disco, así que macOS no los marca como descargados.
#
# Por qué un applet que permanece abierto: una app cuyo proceso principal termina hace que
# launchd mate lo que quede de su grupo de procesos, servidor incluido. El applet sigue vivo
# mientras ASCV2 está abierto (icono en el Dock): doble clic de nuevo → abre el navegador;
# Salir (⌘Q o clic derecho en el Dock) → apaga el servidor de forma ordenada; si el servidor
# se apaga desde la web, el applet se cierra solo.
set -euo pipefail

ROOT="${1:?uso: crear_app.sh /ruta/a/ASCV2}"
APPDIR="$ROOT/Abrir ASCV2.app"
rm -rf "$APPDIR"

# --- Icono (opcional): se genera a partir del SVG si macOS tiene las herramientas --------
ICNS=""
ICON_SRC="$ROOT/app/ascv2/web/static/icon.svg"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
if command -v qlmanage >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1 && [ -f "$ICON_SRC" ]; then
  if qlmanage -t -s 1024 -o "$TMP" "$ICON_SRC" >/dev/null 2>&1 && [ -f "$TMP/icon.svg.png" ]; then
    SET="$TMP/ascv2.iconset"; mkdir -p "$SET"
    for s in 16 32 64 128 256 512; do
      sips -z $s $s "$TMP/icon.svg.png" --out "$SET/icon_${s}x${s}.png" >/dev/null 2>&1 || true
      d=$((s * 2)); sips -z $d $d "$TMP/icon.svg.png" --out "$SET/icon_${s}x${s}@2x.png" >/dev/null 2>&1 || true
    done
    iconutil -c icns "$SET" -o "$TMP/ascv2.icns" >/dev/null 2>&1 && ICNS="$TMP/ascv2.icns" || true
  fi
fi

# --- 1) Applet AppleScript (método principal) -------------------------------------------
# Sin «property» ni «global»: así el applet no reescribe su propio script al salir y la
# firma de código sigue siendo válida.
cat >"$TMP/lanzador.applescript" <<'EOF'
on raiz()
	return do shell script "cd " & quoted form of (POSIX path of (path to me)) & "/.. && pwd"
end raiz

on lanzador()
	return "/bin/bash " & quoted form of (raiz() & "/app/lanzador/ascv2.sh")
end lanzador

on lanzar()
	-- En segundo plano: el applet sigue respondiendo (Dock, Salir) mientras ASCV2 arranca.
	do shell script lanzador() & " > /dev/null 2>&1 &"
end lanzar

on run
	lanzar()
	delay 3
end run

on reopen
	lanzar()
end reopen

on idle
	try
		set st to do shell script lanzador() & " estado"
		if st is "parado" then quit
	end try
	return 5
end idle

on quit
	try
		do shell script lanzador() & " cerrar"
	end try
	continue quit
end quit
EOF

APPLET_OK=0
if command -v osacompile >/dev/null 2>&1 && osacompile -s -o "$APPDIR" "$TMP/lanzador.applescript" >/dev/null 2>&1; then
  APPLET_OK=1
  PL="$APPDIR/Contents/Info.plist"
  PB=/usr/libexec/PlistBuddy
  if [ -x "$PB" ]; then
    "$PB" -c "Set :CFBundleIdentifier local.ascv2.lanzador" "$PL" 2>/dev/null \
      || "$PB" -c "Add :CFBundleIdentifier string local.ascv2.lanzador" "$PL" 2>/dev/null || true
    "$PB" -c "Set :CFBundleName Abrir ASCV2" "$PL" 2>/dev/null || true
    "$PB" -c "Add :LSMinimumSystemVersion string 14.0" "$PL" 2>/dev/null || true
    "$PB" -c "Add :NSHumanReadableCopyright string AI Studio Cinema V2" "$PL" 2>/dev/null || true
  fi
  if [ -n "$ICNS" ]; then
    cp "$ICNS" "$APPDIR/Contents/Resources/applet.icns" 2>/dev/null || true
  fi
  # Firma local (ad hoc) tras modificar el paquete; sin ella macOS puede negarse a abrirlo.
  codesign --force --deep -s - "$APPDIR" >/dev/null 2>&1 || true
fi

# --- 2) Alternativa si no hay osacompile: paquete con un script bash ---------------------
# Aquí el script NO termina hasta que se cierra ASCV2 (exec), así que launchd no mata
# el servidor. Sin icono en el Dock: se cierra desde la propia web («Apagar ASCV2»).
if [ "$APPLET_OK" = 0 ]; then
  rm -rf "$APPDIR"
  mkdir -p "$APPDIR/Contents/MacOS" "$APPDIR/Contents/Resources"
  cat >"$APPDIR/Contents/MacOS/AbrirASCV2" <<'EOF'
#!/bin/bash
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
  <key>CFBundleVersion</key><string>1.1.0</string>
  <key>CFBundleShortVersionString</key><string>1.1.0</string>
  <key>CFBundleExecutable</key><string>AbrirASCV2</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleIconFile</key><string>ascv2</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSUIElement</key><true/>
  <key>NSHumanReadableCopyright</key><string>AI Studio Cinema V2</string>
</dict>
</plist>
EOF
  [ -n "$ICNS" ] && cp "$ICNS" "$APPDIR/Contents/Resources/ascv2.icns" || true
fi
touch "$APPDIR"

# --- Diagnóstico ASCV2.command ------------------------------------------------------------
DIAG="$ROOT/Diagnóstico ASCV2.command"
cat >"$DIAG" <<'EOF'
#!/bin/bash
# Arranca ASCV2 en esta ventana de Terminal y muestra cualquier error en pantalla.
# Deja la ventana abierta mientras uses ASCV2; Ctrl+C lo cierra.
HERE="$(cd "$(dirname "$0")" && pwd)"
echo "AI Studio Cinema V2 · diagnóstico"
echo "Carpeta: $HERE"
echo
/bin/bash "$HERE/app/lanzador/ascv2.sh"
echo
echo "ASCV2 se ha cerrado. Si ves un ERROR arriba, cópialo (o el fichero logs/servidor.log)."
read -r -p "Pulsa Intro para cerrar esta ventana… " _
EOF
chmod +x "$DIAG"

if [ "$APPLET_OK" = 1 ]; then
  echo "Creado: $APPDIR (applet)"
else
  echo "Creado: $APPDIR (script; osacompile no disponible)"
fi
echo "Creado: $DIAG"
