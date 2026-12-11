#!/bin/bash
# Prepara el disco de ASCV2 para trabajar con archivos de decenas de GB:
#  · desactiva la indexación de Spotlight en el volumen (evita E/S en segundo plano);
#  · excluye la carpeta ASCV2 de Time Machine (los modelos se pueden volver a bajar).
# Uso: preparar_disco.sh [carpeta ASCV2]   (por defecto, la de este script)
set -euo pipefail
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
VOL="$(df "$ROOT" | tail -1 | awk '{for(i=9;i<=NF;i++) printf "%s%s",$i,(i<NF?" ":"")}')"
echo "Carpeta ASCV2: $ROOT"
echo "Volumen:       $VOL"
touch "$ROOT/.metadata_never_index"
tmutil addexclusion "$ROOT" && echo "✓ Excluida de Time Machine" || echo "! No se pudo excluir de Time Machine"
if [ "$VOL" != "/" ]; then
  sudo mdutil -i off "$VOL" && echo "✓ Spotlight desactivado en $VOL"
else
  echo "· Es el disco de arranque: no se toca Spotlight (solo se marca la carpeta)."
fi
