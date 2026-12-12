#!/bin/bash
# Crea el lanzador de doble clic en la raíz de ASCV2/:
#
#   «Abrir ASCV2.command»   abre una ventana de Terminal que arranca ASCV2 y muestra su estado
#
# Por qué un .command y no una .app: en la versión 1.0.1 el lanzador era un applet de
# AppleScript y en algunos Mac no llegaba a arrancar el servidor (sin aviso en «Privacidad y
# seguridad»), mientras que el mismo script lanzado desde Terminal sí funcionaba. Terminal ya
# tiene los permisos de macOS para leer el disco externo, así que «Abrir ASCV2» usa ahora
# exactamente ese camino. Al actualizar se borran los lanzadores antiguos.
# Se genera en el propio disco, así que macOS no lo marca como descargado de internet.
set -euo pipefail

ROOT="${1:?uso: crear_app.sh /ruta/a/ASCV2}"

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
