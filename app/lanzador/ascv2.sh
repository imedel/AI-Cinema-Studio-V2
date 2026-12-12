#!/bin/bash
# Lanzador portátil de ASCV2 (lo ejecuta «Abrir ASCV2.command» desde Terminal).
#
#   ascv2.sh            arranca ASCV2 (o, si ya está abierto, solo abre el navegador y sale con código 10)
#   ascv2.sh estado     imprime abierto | arrancando | parado   (siempre sale con código 0)
#   ascv2.sh cerrar     apaga el servidor de forma ordenada
#
# 1. Calcula dónde está montado el disco y fija TODAS las rutas a partir de ahí
#    (HF_HOME, caché de uv, Python, entornos): nada se instala en el disco interno.
# 2. Si el disco se montó en otra ruta (otro Mac, otro nombre) o cambió el lockfile,
#    recrea el entorno principal desde uv.lock (1–2 min, sin volver a bajar modelos).
# 3. Arranca la interfaz web en 127.0.0.1 y abre el navegador.
#
# El servidor se ejecuta como proceso HIJO de este script, nunca separado (nohup/disown):
# macOS (launchd) mata los procesos que quedan del grupo de una app cuando su proceso
# principal termina, así que un servidor «separado» moría nada más arrancar.
set -u

SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(cd "$SELF_DIR/.." && pwd)"
ROOT="$(cd "$APP/.." && pwd)"
CMD="${1:-abrir}"

export ASCV2_ROOT="$ROOT"
export ASCV2_APP="$APP"
export HF_HOME="$ROOT/models/hf"
export HF_HUB_CACHE="$ROOT/models/hf/hub"
export HF_XET_CACHE="$ROOT/models/hf/xet"
export UV_CACHE_DIR="$ROOT/runtime/uv-cache"
export UV_PYTHON_INSTALL_DIR="$ROOT/runtime/python"
export UV_PYTHON_PREFERENCE="only-managed"
export UV_TOOL_DIR="$ROOT/runtime/uv-tools"
export XDG_CACHE_HOME="$ROOT/runtime/cache"
export PYTHONNOUSERSITE=1
export PATH="$ROOT/runtime/bin:/usr/bin:/bin:/usr/sbin:/sbin"

RUN="$ROOT/runtime"
LANZ_PID="$RUN/lanzador.pid"     # este script mientras ASCV2 está abierto
SERV_PID="$RUN/servidor.pid"     # el proceso Python (lo escribe `ascv2 serve`)
SERV_PORT="$RUN/servidor.port"   # puerto real (7861 o el siguiente libre)

# --- utilidades -----------------------------------------------------------------------
pid_vivo() {  # pid_vivo FICHERO PATRÓN → éxito si el PID existe y su orden contiene PATRÓN
  local p
  p="$(cat "$1" 2>/dev/null)" || return 1
  case "$p" in ''|*[!0-9]*) return 1 ;; esac
  kill -0 "$p" 2>/dev/null || return 1
  ps -ww -p "$p" -o command= 2>/dev/null | grep -q "$2"
}
puerto() { local p; p="$(cat "$SERV_PORT" 2>/dev/null)"; case "$p" in ''|*[!0-9]*) echo 7861 ;; *) echo "$p" ;; esac; }
responde() { /usr/bin/curl -s -m 2 "http://127.0.0.1:$(puerto)/api/ping" 2>/dev/null | grep -q '"ascv2"'; }
estado() {
  if responde; then echo abierto
  elif pid_vivo "$LANZ_PID" ascv2.sh || pid_vivo "$SERV_PID" ascv2; then echo arrancando
  else echo parado
  fi
}
cerrar() {
  if responde; then
    /usr/bin/curl -s -m 3 -X POST -H 'X-ASCV2: 1' -H 'Content-Type: application/json' \
      -d '{}' "http://127.0.0.1:$(puerto)/api/shutdown" >/dev/null 2>&1 || true
  fi
  local i
  for i in 1 2 3 4 5 6 7 8 9 10; do
    pid_vivo "$SERV_PID" ascv2 || break
    sleep 0.5
  done
  if pid_vivo "$SERV_PID" ascv2; then kill "$(cat "$SERV_PID")" 2>/dev/null || true; fi
  rm -f "$SERV_PID" "$SERV_PORT"
}

case "$CMD" in
  estado) estado; exit 0 ;;
  cerrar) cerrar; exit 0 ;;
  abrir|serve|"") ;;
  *) echo "uso: ascv2.sh [estado|cerrar]"; exit 2 ;;
esac

mkdir -p "$ROOT/logs" "$RUN"
LOG="$ROOT/logs/lanzador.log"
EN_TERMINAL=0
[ -t 1 ] && EN_TERMINAL=1
if [ "$EN_TERMINAL" = 0 ]; then
  exec >>"$LOG" 2>&1
else
  # En la ventana de Terminal: se ve en pantalla Y queda en el registro (tee -i ignora Ctrl+C,
  # así se registran también los mensajes de cierre).
  exec > >(/usr/bin/tee -ai "$LOG") 2>&1
fi
echo "=== $(date '+%Y-%m-%d %H:%M:%S') · ASCV2 desde $ROOT (macOS $(sw_vers -productVersion 2>/dev/null || echo ?), $(uname -m))"

notify() {
  /usr/bin/osascript -e "display notification \"$1\" with title \"AI Studio Cinema\"" >/dev/null 2>&1 || true
}
fail() {
  echo "ERROR: $1"
  rm -f "$LANZ_PID"
  /usr/bin/osascript -e "display alert \"ASCV2 no pudo arrancar\" message \"$1\n\nRegistro: $LOG\" as critical" >/dev/null 2>&1 || true
  exit 1
}

# ¿Ya está abierto (o arrancando)? Entonces solo hay que mostrarlo.
case "$(estado)" in
  abierto)
    echo "ASCV2 ya está abierto en http://127.0.0.1:$(puerto)/"
    /usr/bin/open "http://127.0.0.1:$(puerto)/"
    exit 10 ;;   # 10 = ya estaba abierto (el .command cierra su ventana)
  arrancando)
    echo "ASCV2 ya se está iniciando en otra ventana; el navegador se abrirá solo."
    notify "ASCV2 se está iniciando; el navegador se abrirá solo."
    exit 11 ;;   # 11 = ya se estaba iniciando
esac

echo $$ >"$LANZ_PID"
trap 'rm -f "$LANZ_PID"' EXIT

UV="$ROOT/runtime/bin/uv"
[ -x "$UV" ] || fail "Falta uv en runtime/bin. Ejecuta de nuevo «Instalar ASCV2»."

# Python 3.12 autónomo (python-build-standalone) dentro del disco
PY="$("$UV" python find 3.12 2>/dev/null)"
if [ -z "$PY" ]; then
  notify "Instalando Python en el disco (una sola vez)…"
  "$UV" python install 3.12 || fail "No se pudo instalar Python 3.12 (¿hay conexión a internet?)."
  PY="$("$UV" python find 3.12)"
fi
echo "Python: $PY"

# Entorno principal: se repara solo si el disco cambió de ruta o cambió el lockfile
if ! "$PY" -I "$APP/lanzador/preparar_entorno.py" check core; then
  notify "Preparando ASCV2 en esta ubicación (1–2 minutos)…"
  "$PY" -I "$APP/lanzador/preparar_entorno.py" sync core || fail "No se pudo preparar el entorno principal."
fi
CORE_PY="$ROOT/envs/core/bin/python"
[ -x "$CORE_PY" ] || fail "Falta el entorno principal (envs/core). Ejecuta de nuevo «Instalar ASCV2»."

# Comprobación rápida de que el paquete ascv2 importa (si no, el error queda en el registro)
"$CORE_PY" -c "import ascv2.web.server" || fail "El programa no se pudo cargar (ver el registro)."

echo "Arrancando el servidor…"
if [ "$EN_TERMINAL" = 1 ]; then
  echo "Abriendo el navegador en http://127.0.0.1:7861 (o el siguiente puerto libre)…"
  echo "IMPORTANTE: deja esta ventana abierta mientras uses ASCV2 (puedes minimizarla con ⌘M)."
  echo "Para cerrar ASCV2: en la web, Ayuda → «Cerrar ASCV2», o pulsa Ctrl+C aquí."
  echo
  PYTHONUNBUFFERED=1 "$CORE_PY" -m ascv2 serve 2>&1 | /usr/bin/tee -ai "$ROOT/logs/servidor.log"
  CODE=${PIPESTATUS[0]}
else
  "$CORE_PY" -m ascv2 serve >>"$ROOT/logs/servidor.log" 2>&1 </dev/null
  CODE=$?
fi
rm -f "$SERV_PID" "$SERV_PORT"
echo "Servidor terminado (código $CODE)."
case "$CODE" in
  0|130|137|143) exit 0 ;;   # cierre normal, Ctrl+C, «Salir» o apagado del Mac
  *) fail "El servidor se cerró con un error (código $CODE). Detalles en logs/servidor.log." ;;
esac
