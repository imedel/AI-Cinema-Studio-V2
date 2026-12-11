#!/bin/bash
# Ajusta cuánta memoria unificada puede «fijar» la GPU (iogpu.wired_limit_mb).
# Uso:  limite_memoria_gpu.sh            → muestra el valor actual y el sugerido
#       limite_memoria_gpu.sh 19456      → fija 19 GB (pide contraseña de administrador)
#       limite_memoria_gpu.sh 0          → vuelve al valor por defecto de macOS
# El cambio NO es permanente: se pierde al reiniciar (es lo más seguro).
# Regla (docs/ARQUITECTURA.md): mínimo 8 GB, máximo RAM−3 GB, sugerido RAM−5 GB.
set -euo pipefail
TOTAL_MB=$(( $(sysctl -n hw.memsize) / 1048576 ))
CUR="$(sysctl -n iogpu.wired_limit_mb 2>/dev/null || echo 0)"
SUG=$(( TOTAL_MB - 5120 )); MAX=$(( TOTAL_MB - 3072 ))
if [ $# -eq 0 ]; then
  echo "RAM total: ${TOTAL_MB} MB · límite actual: ${CUR} MB (0 = por defecto de macOS)"
  echo "Sugerido: ${SUG} MB · máximo prudente: ${MAX} MB"
  exit 0
fi
VAL="$1"
[[ "$VAL" =~ ^[0-9]+$ ]] || { echo "Valor no válido: $VAL"; exit 1; }
if [ "$VAL" -ne 0 ] && { [ "$VAL" -lt 8192 ] || [ "$VAL" -gt "$MAX" ]; }; then
  echo "Fuera de rango: usa 0 o un valor entre 8192 y $MAX MB"; exit 1
fi
sudo sysctl iogpu.wired_limit_mb="$VAL"
echo "Hecho. Límite actual: $(sysctl -n iogpu.wired_limit_mb) MB"
