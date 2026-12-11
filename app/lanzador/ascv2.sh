#!/bin/bash
# Lanzador portátil de ASCV2 (lo ejecuta «Abrir ASCV2.app»).
#
# 1. Calcula dónde está montado el disco y fija TODAS las rutas a partir de ahí
#    (HF_HOME, caché de uv, Python, entornos): nada se instala en el disco interno.
# 2. Si el disco se montó en otra ruta (otro Mac, otro nombre) o cambió el lockfile,
#    recrea el entorno principal desde uv.lock (1–2 min, sin volver a bajar modelos).
# 3. Arranca la interfaz web en 127.0.0.1 y abre el navegador.
set -u

SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(cd "$SELF_DIR/.." && pwd)"
ROOT="$(cd "$APP/.." && pwd)"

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

mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/lanzador.log"
if [ ! -t 1 ]; then
  exec >>"$LOG" 2>&1
fi
echo "=== $(date '+%Y-%m-%d %H:%M:%S') · ASCV2 desde $ROOT"

notify() {
  /usr/bin/osascript -e "display notification \"$1\" with title \"AI Studio Cinema\"" >/dev/null 2>&1 || true
}
fail() {
  echo "ERROR: $1"
  /usr/bin/osascript -e "display alert \"ASCV2 no pudo arrancar\" message \"$1\n\nRegistro: $LOG\" as critical" >/dev/null 2>&1 || true
  exit 1
}

UV="$ROOT/runtime/bin/uv"
[ -x "$UV" ] || fail "Falta uv en runtime/bin. Ejecuta de nuevo «Instalar ASCV2»."

# Python 3.12 autónomo (python-build-standalone) dentro del disco
PY="$("$UV" python find 3.12 2>/dev/null)"
if [ -z "$PY" ]; then
  notify "Instalando Python en el disco (una sola vez)…"
  "$UV" python install 3.12 || fail "No se pudo instalar Python 3.12 (¿hay conexión a internet?)."
  PY="$("$UV" python find 3.12)"
fi

# Entorno principal: se repara solo si el disco cambió de ruta o cambió el lockfile
if ! "$PY" -I "$APP/lanzador/preparar_entorno.py" check core >/dev/null 2>&1; then
  notify "Preparando ASCV2 en esta ubicación (1–2 minutos)…"
  "$PY" -I "$APP/lanzador/preparar_entorno.py" sync core || fail "No se pudo preparar el entorno principal."
fi

# Mantener el Mac despierto lo gestiona el servidor durante cada generación (caffeinate).
if [ -t 1 ]; then
  # Desde Terminal: en primer plano (Ctrl+C para cerrar)
  exec "$ROOT/envs/core/bin/python" -m ascv2 serve
fi
# Desde «Abrir ASCV2.app»: el servidor se separa y el lanzador termina. Así cada doble clic
# vuelve a ejecutar este script: si ASCV2 ya está abierto, `serve` solo abre el navegador.
nohup "$ROOT/envs/core/bin/python" -m ascv2 serve >>"$ROOT/logs/servidor.log" 2>&1 </dev/null &
disown 2>/dev/null || true
exit 0
