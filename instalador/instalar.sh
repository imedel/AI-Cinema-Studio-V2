#!/bin/bash
# Instalador de AI Studio Cinema V2 (ASCV2) en un disco externo Thunderbolt.
#
# - Te pide (con una ventana) el disco o carpeta donde instalar.
# - Crea ASCV2/ con la estructura del plan (runtime, envs, models, app, projects, logs).
# - Descarga uv (versión fijada y verificada con SHA-256) y un Python 3.12 autónomo.
# - Crea el entorno principal desde su lockfile y el lanzador «Abrir ASCV2.command».
# - No instala nada en el disco interno ni toca el Python del sistema.
#
# Volver a ejecutarlo sobre una instalación existente ACTUALIZA la app sin tocar
# modelos, proyectos ni configuración: detecta ASCV2 en los discos conectados y
# propone actualizarlo (no hace falta desinstalar nada). Si ya tiene esta versión (o una
# más nueva) no vuelve a actualizar: ofrece abrir ASCV2 o repararlo (2.1).
#
# Variables (las usa el botón «Actualizar» de la propia app):
#   ASCV2_DESTINO=/ruta/ASCV2   instalación que se actualiza, sin buscarla
#   ASCV2_AUTO=1                sin preguntas (actualiza y vuelve a abrir ASCV2)
set -euo pipefail

UV_VERSION="0.11.32"
UV_ASSET="uv-aarch64-apple-darwin.tar.gz"
UV_SHA256="ed336d0ba49db8ef89b2b41fffa372ce63bd032f22a56f001c265891aec32829"

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # carpeta descomprimida del zip

# Todo lo que sale en pantalla queda también en un registro (para poder diagnosticar un fallo).
LOGTMP="${TMPDIR:-/tmp}/ascv2-instalacion.log"
: >"$LOGTMP" 2>/dev/null || LOGTMP="/tmp/ascv2-instalacion.log"
exec > >(/usr/bin/tee -ai "$LOGTMP") 2>&1
ROOT=""
AUTO="${ASCV2_AUTO:-0}"

say()   { printf "\n\033[1;35m▸ %s\033[0m\n" "$1"; }
ok()    { printf "  \033[32m✓\033[0m %s\n" "$1"; }
warn()  { printf "  \033[33m!\033[0m %s\n" "$1"; }
guardar_registro() {
  if [ -n "$ROOT" ] && [ -d "$ROOT/logs" ]; then
    cp "$LOGTMP" "$ROOT/logs/instalacion.log" 2>/dev/null && echo "  Registro: $ROOT/logs/instalacion.log" && return
  fi
  echo "  Registro: $LOGTMP"
}
die() {
  trap - ERR
  printf "\n\033[31m✗ %s\033[0m\n" "$1"
  guardar_registro
  osascript -e "display alert \"No se pudo instalar ASCV2\" message \"$1\" as critical" >/dev/null 2>&1 || true
  exit 1
}
# Cualquier orden que falle sin un mensaje propio se explica (antes el instalador se cerraba sin decir nada).
trap 'die "Error inesperado en la línea $LINENO del instalador. Copia las líneas de arriba o el registro."' ERR
# Ventanas de macOS con alternativa en la Terminal si osascript falla (permisos, sesión remota…).
ask_ok() {
  local r
  [ "$AUTO" = 1 ] && return 0
  r="$(osascript -e "button returned of (display dialog \"$1\" buttons {\"Cancelar\", \"Continuar\"} default button \"Continuar\" with icon caution)" 2>/dev/null)" || r="?"
  [ "$r" = "Continuar" ] && return 0
  [ "$r" = "Cancelar" ] && return 1
  printf "%s\n¿Continuar? [s/N]: " "$1"; read -r r </dev/tty || r=""
  case "$r" in s|S|si|sí|SI|Sí) return 0 ;; *) return 1 ;; esac
}
# Pregunta de sí/no (por defecto «Sí»); en modo automático responde «No».
preguntar_si() {
  local r
  [ "$AUTO" = 1 ] && return 1
  r="$(osascript -e "button returned of (display dialog \"$1\" buttons {\"No\", \"Sí\"} default button \"Sí\" with icon note)" 2>/dev/null)" || r="?"
  [ "$r" = "Sí" ] && return 0
  [ "$r" = "No" ] && return 1
  printf "%s [S/n]: " "$1"; read -r r </dev/tty || r=""
  case "$r" in n|N|no|NO) return 1 ;; *) return 0 ;; esac
}
# Compara versiones «2.1.0» numéricamente: imprime -1, 0 o 1.
vercmp() {
  local IFS=. i a b
  local -a A=($1) B=($2)
  for i in 0 1 2 3; do
    a="${A[$i]:-0}"; b="${B[$i]:-0}"; a="${a//[!0-9]/}"; b="${b//[!0-9]/}"
    a=$((10#${a:-0})); b=$((10#${b:-0}))
    if [ "$a" -lt "$b" ]; then echo -1; return; fi
    if [ "$a" -gt "$b" ]; then echo 1; return; fi
  done
  echo 0
}
# Pide una carpeta: ventana de macOS o, si no se puede, escribiendo/arrastrando la ruta en la Terminal.
pedir_carpeta() {
  local d
  d="$(osascript -e "POSIX path of (choose folder with prompt \"$1\" default location (POSIX file \"/Volumes\"))" 2>/dev/null)" && { echo "$d"; return 0; }
  # «Cancelar» en la ventana devuelve error -128: no insistir.
  osascript -e 'return 1' >/dev/null 2>&1 && return 1
  printf "%s\nArrastra aquí la carpeta (o escribe su ruta) y pulsa Intro: " "$1" >&2
  read -r d </dev/tty || return 1
  d="${d%\"}"; d="${d#\"}"; d="${d%\'}"; d="${d#\'}"; d="${d% }"; d="${d//\\ / }"
  [ -d "$d" ] || return 1
  echo "$d"
}

clear || true
cat <<'EOF'
   ___   ____ _______   _____
  / _ | / __// ___/ | / /_  /    AI Studio Cinema V2 · Instalador
 / __ |_\ \ / /__ | |/ / / /_    Imagen + texto → vídeo, en local
/_/ |_/___/ \___/ |___/ /___/
EOF

NEW_VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/app/ascv2/__init__.py" 2>/dev/null || true)"
echo "  Instalador de la versión ${NEW_VERSION:-?} · carpeta: $SRC"

# 1. Equipo -------------------------------------------------------------------------
say "Comprobando el Mac"
[ "$(uname -s)" = "Darwin" ] || die "ASCV2 solo funciona en macOS."
[ "$(uname -m)" = "arm64" ] || die "ASCV2 necesita un Mac con chip Apple (M1 o posterior)."
MACOS="$(sw_vers -productVersion)"; MAJOR="${MACOS%%.*}"
[ "$MAJOR" -ge 14 ] || die "Se necesita macOS 14 o superior (tienes $MACOS)."
[ "$MAJOR" -ge 15 ] || warn "Se recomienda macOS 15 o superior (tienes $MACOS)."
ok "$(sysctl -n machdep.cpu.brand_string) · macOS $MACOS · $(( $(sysctl -n hw.memsize) / 1073741824 )) GB"

# 2. Destino (o actualización de una instalación existente) ---------------------------
installed_version() { sed -n 's/^__version__ = "\(.*\)"/\1/p' "$1/app/ascv2/__init__.py" 2>/dev/null; }
DEST=""
UPDATING=0
if [ -n "${ASCV2_DESTINO:-}" ]; then
  DEST="$ASCV2_DESTINO"
else
  say "Buscando una instalación anterior de ASCV2"
  FOUND=""
  # 1) Un ASCV2 abierto ahora mismo dice dónde está instalado (también la versión 1).
  for PORT in 7861 7862 7863 7864 7865; do
    R="$(curl -s -m 2 "http://127.0.0.1:$PORT/api/status" 2>/dev/null | sed -n 's/.*"root": *"\([^"]*\)".*/\1/p' || true)"
    if [ -n "$R" ] && [ -f "$R/app/ascv2/__init__.py" ]; then FOUND="$R"; break; fi
  done
  # 2) Discos conectados y carpeta personal.
  if [ -z "$FOUND" ]; then
    for d in /Volumes/*/ASCV2 /Volumes/*/*/ASCV2 /Volumes/*/*/*/ASCV2 "$HOME"/ASCV2 "$HOME"/*/ASCV2; do
      if [ -f "$d/app/ascv2/__init__.py" ]; then FOUND="$d"; break; fi
    done
  fi
  if [ -n "$FOUND" ] && [ "$(vercmp "$(installed_version "$FOUND")" "$NEW_VERSION")" -ge 0 ]; then
    # Ya tiene esta versión (o una más nueva): no se ofrece «Actualizar» (lo decide el paso siguiente).
    ok "Encontrado ASCV2 $(installed_version "$FOUND") en $FOUND"
    DEST="$FOUND"
  elif [ -n "$FOUND" ]; then
    OLD_V="$(installed_version "$FOUND")"
    ok "Encontrado ASCV2 ${OLD_V:-?} en $FOUND"
    BTN="$(osascript -e "button returned of (display dialog \"Se ha encontrado ASCV2 ${OLD_V:-?} en:\n$FOUND\n\n¿Quieres actualizarlo a la versión $NEW_VERSION? Se conservan los modelos, tus vídeos y la configuración.\" buttons {\"Cancelar\", \"Instalar en otro sitio\", \"Actualizar\"} default button \"Actualizar\" with icon note)" 2>/dev/null)" || BTN="?"
    if [ "$BTN" = "?" ]; then   # sin ventana: preguntar en la Terminal
      printf "Se ha encontrado ASCV2 %s en %s.\n¿Actualizarlo a la versión %s? [S/n]: " "${OLD_V:-?}" "$FOUND" "$NEW_VERSION"
      read -r BTN </dev/tty || BTN=""
      case "$BTN" in n|N|no|NO) BTN="Cancelar" ;; *) BTN="Actualizar" ;; esac
    fi
    case "$BTN" in
      Actualizar) DEST="$FOUND" ;;
      "Instalar en otro sitio") DEST="" ;;
      *) die "Instalación cancelada." ;;
    esac
  else
    ok "No se ha encontrado ASCV2 en los discos conectados"
    warn "Si ya lo tenías instalado, en la ventana siguiente elige la carpeta ASCV2 (o su disco) para actualizarlo."
  fi
  if [ -z "$DEST" ]; then
    say "Elige dónde instalar"
    DEST="$(pedir_carpeta "Elige tu disco Thunderbolt (o una carpeta dentro de él). ASCV2 se instalará en una carpeta «ASCV2». Si eliges una carpeta ASCV2 existente, se actualizará.")" || die "Instalación cancelada."
  fi
fi
DEST="${DEST%/}"
# Una instalación existente se actualiza en su sitio aunque su carpeta se haya renombrado.
if [ "$(basename "$DEST")" = "ASCV2" ] || [ -f "$DEST/app/ascv2/__init__.py" ]; then ROOT="$DEST"; else ROOT="$DEST/ASCV2"; fi
abrir_instalado() {  # Abre la instalación existente sin tocarla (crea el icono si falta).
  if [ ! -d "$ROOT/ASCV2.app" ] || [ ! -f "$ROOT/Abrir ASCV2.command" ] || [ ! -d "$HOME/Applications/ASCV2.app" ]; then
    say "Creando el icono de ASCV2"
    /bin/bash "$ROOT/app/lanzador/crear_app.sh" "$ROOT" || warn "No se pudo crear el icono"
    anadir_al_dock
  fi
  open "$ROOT/Abrir ASCV2.command" 2>/dev/null || warn "No se pudo abrir «Abrir ASCV2.command»"
  ok "ASCV2 se está abriendo en otra ventana de Terminal."
  echo "  La próxima vez no hace falta el instalador: abre ASCV2 con su icono (Dock, Launchpad o"
  echo "  Aplicaciones) o con «ASCV2» dentro de $ROOT"
  trap - ERR
  guardar_registro
  exit 0
}
anadir_al_dock() {  # Pregunta (una vez) si se añade el icono al Dock.
  local APPU="$HOME/Applications/ASCV2.app"
  [ -d "$APPU" ] || return 0
  local DOCK
  DOCK="$(defaults read com.apple.dock persistent-apps 2>/dev/null || true)"  # sin tubería: pipefail + grep -q
  case "$DOCK" in *Applications/ASCV2.app*) return 0 ;; esac
  if preguntar_si "¿Quieres el icono de ASCV2 en el Dock para abrirlo con un clic las próximas veces?"; then
    defaults write com.apple.dock persistent-apps -array-add "<dict><key>tile-data</key><dict><key>file-data</key><dict><key>_CFURLString</key><string>$APPU</string><key>_CFURLStringType</key><integer>0</integer></dict></dict></dict>" \
      && killall Dock 2>/dev/null && ok "Icono añadido al Dock" || warn "No se pudo añadir al Dock (arrástralo tú desde Aplicaciones)"
  fi
  return 0
}

if [ -f "$ROOT/app/ascv2/__init__.py" ]; then
  UPDATING=1
  OLD_V="$(installed_version "$ROOT")"
  CMPV="$(vercmp "${OLD_V:-0}" "$NEW_VERSION")"
  if [ "$CMPV" -ge 0 ] && [ "$AUTO" != 1 ] && [ "${ASCV2_REPARAR:-0}" != 1 ]; then
    if [ "$CMPV" = 0 ]; then
      MSG="ASCV2 $OLD_V ya está instalado y al día en:\n$ROOT\n\nNo hace falta actualizar. Para usarlo, abre el icono «ASCV2» (Dock, Launchpad o Aplicaciones).\n«Reparar» vuelve a copiar el programa sin tocar modelos ni vídeos."
    else
      MSG="En $ROOT hay una versión MÁS NUEVA ($OLD_V) que la de este instalador ($NEW_VERSION).\n\nNo se recomienda volver a una versión anterior."
    fi
    BTN="$(osascript -e "button returned of (display dialog \"$MSG\" buttons {\"Cancelar\", \"Reparar\", \"Abrir ASCV2\"} default button \"Abrir ASCV2\" with icon note)" 2>/dev/null)" || BTN="?"
    if [ "$BTN" = "?" ]; then
      printf "%b\n[A]brir ASCV2 · [r]eparar · [c]ancelar (Intro = abrir): " "$MSG"
      read -r BTN </dev/tty || BTN=""
      case "$BTN" in r|R) BTN="Reparar" ;; c|C) BTN="Cancelar" ;; *) BTN="Abrir ASCV2" ;; esac
    fi
    case "$BTN" in
      "Abrir ASCV2") abrir_instalado ;;
      Reparar) ok "Reparación: se vuelve a copiar el programa ($NEW_VERSION)" ;;
      *) die "Cancelado: no se ha cambiado nada." ;;
    esac
  fi
  ok "Actualización: $ROOT (de la versión $OLD_V a la $NEW_VERSION; se conservan modelos, vídeos y configuración)"
else
  ok "Instalación nueva en $ROOT (versión $NEW_VERSION)"
fi

MOUNT="$(df "$DEST" | tail -1 | awk '{for(i=9;i<=NF;i++) printf "%s%s",$i,(i<NF?" ":"")}')"
[ -n "$MOUNT" ] || MOUNT="/"
FS="$(diskutil info -plist "$MOUNT" 2>/dev/null | plutil -extract FilesystemType raw - 2>/dev/null || echo "?")"
INTERNAL="$(diskutil info -plist "$MOUNT" 2>/dev/null | plutil -extract Internal raw - 2>/dev/null || echo "?")"
case "$FS" in
  apfs) ok "Formato APFS" ;;
  exfat|msdos|ntfs) die "El disco está en formato $FS. ASCV2 necesita APFS (exFAT maneja mal enlaces y permisos). Formatéalo como APFS con Utilidad de Discos (borra su contenido) y vuelve a ejecutar el instalador." ;;
  *) ask_ok "El disco no es APFS ($FS). Se recomienda APFS. ¿Continuar de todos modos?" || die "Instalación cancelada." ;;
esac
if [ "$INTERNAL" = "true" ] && [ "$UPDATING" = 0 ]; then
  ask_ok "Has elegido el disco INTERNO del Mac. El plan recomienda un SSD externo Thunderbolt (los modelos ocupan de 41 a 193 GB). ¿Continuar?" || die "Instalación cancelada."
fi
FREE_GB=$(( $(df -k "$DEST" | tail -1 | awk '{print $4}') / 1048576 ))
if [ "$FREE_GB" -lt 50 ] && [ "$UPDATING" = 0 ]; then
  ask_ok "Solo quedan $FREE_GB GB libres. El paquete Básico necesita unos 50 GB, el Recomendado ~145 GB y el Completo ~200 GB (más margen para vídeos). ¿Continuar?" || die "Instalación cancelada."
fi
ok "$FREE_GB GB libres"

# 3. Estructura y código ------------------------------------------------------------------
if [ "$UPDATING" = 1 ]; then
  # Si ASCV2 está abierto, se cierra de forma ordenada antes de sustituir su código.
  for PORT in 7861 7862 7863 7864 7865; do
    if curl -s -m 2 "http://127.0.0.1:$PORT/api/ping" 2>/dev/null | grep -q '"ascv2"'; then
      say "Cerrando ASCV2 (estaba abierto en el puerto $PORT)"
      curl -s -m 3 -X POST -H 'X-ASCV2: 1' -H 'Content-Type: application/json' -d '{}' \
        "http://127.0.0.1:$PORT/api/shutdown" >/dev/null 2>&1 || true
      for i in 1 2 3 4 5 6 7 8 9 10; do
        curl -s -m 1 "http://127.0.0.1:$PORT/api/ping" >/dev/null 2>&1 || break
        sleep 1
      done
      ok "ASCV2 cerrado"
    fi
  done
fi
say "Copiando ASCV2"
mkdir -p "$ROOT"/{runtime/bin,envs,models,projects,logs,app} || die "No se pudo escribir en $ROOT (¿disco protegido o sin permiso?)."
[ -f "$SRC/app/ascv2/__init__.py" ] || die "Falta la carpeta app junto al instalador: descomprime el zip completo y vuelve a abrir «Instalar ASCV2.command»."
copiar_app() {
  # rsync (u openrsync en macOS 15) y, si falla, copia con ditto en una carpeta nueva y la intercambia.
  if rsync -a --delete \
      --exclude '.venv' --exclude '__pycache__' --exclude '.ascv2_dev' --exclude '.pytest_cache' \
      --exclude 'assets/prueba.png' "$SRC/app/" "$ROOT/app/" \
     && mkdir -p "$ROOT/app/docs" && rsync -a --delete "$SRC/docs/" "$ROOT/app/docs/"; then
    return 0
  fi
  warn "rsync no pudo copiar; se usa ditto"
  rm -rf "$ROOT/app.nueva"
  ditto "$SRC/app" "$ROOT/app.nueva" && ditto "$SRC/docs" "$ROOT/app.nueva/docs" || return 1
  rm -rf "$ROOT/app.nueva/.venv" "$ROOT/app.nueva/.pytest_cache" "$ROOT/app.nueva/.ascv2_dev"
  rm -rf "$ROOT/app.antigua" && mv "$ROOT/app" "$ROOT/app.antigua" && mv "$ROOT/app.nueva" "$ROOT/app" && rm -rf "$ROOT/app.antigua"
}
copiar_app || die "No se pudo copiar el programa en $ROOT/app."
cp "$SRC/README.md" "$ROOT/app/README.md" || true
xattr -dr com.apple.quarantine "$ROOT/app" 2>/dev/null || true
chmod +x "$ROOT/app/lanzador/"*.sh "$ROOT/app/scripts/"*.sh 2>/dev/null || true
ok "Código copiado en $ROOT/app"

export ASCV2_ROOT="$ROOT" ASCV2_APP="$ROOT/app"
export UV_CACHE_DIR="$ROOT/runtime/uv-cache" UV_PYTHON_INSTALL_DIR="$ROOT/runtime/python" UV_PYTHON_PREFERENCE="only-managed"
export UV_TOOL_DIR="$ROOT/runtime/uv-tools" XDG_CACHE_HOME="$ROOT/runtime/cache" HF_HOME="$ROOT/models/hf" PYTHONNOUSERSITE=1

# 4. uv (versión fijada + SHA-256) ------------------------------------------------------------------
say "Instalando uv $UV_VERSION"
UV="$ROOT/runtime/bin/uv"
if [ -x "$UV" ] && "$UV" --version 2>/dev/null | grep -q "$UV_VERSION"; then
  ok "uv ya instalado"
else
  TMP="$(mktemp -d)"
  curl -fL --retry 4 --retry-delay 3 -o "$TMP/$UV_ASSET" \
    "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$UV_ASSET" || die "No se pudo descargar uv. Comprueba la conexión a internet."
  GOT="$(shasum -a 256 "$TMP/$UV_ASSET" | awk '{print $1}')"
  [ "$GOT" = "$UV_SHA256" ] || die "La huella SHA-256 de uv no coincide (descarga dañada o manipulada)."
  tar -xzf "$TMP/$UV_ASSET" -C "$TMP"
  cp "$TMP"/uv-aarch64-apple-darwin/uv "$TMP"/uv-aarch64-apple-darwin/uvx "$ROOT/runtime/bin/"
  chmod +x "$ROOT/runtime/bin/uv" "$ROOT/runtime/bin/uvx"
  rm -rf "$TMP"
  ok "uv verificado (SHA-256)"
fi

# 5. Python 3.12 autónomo + entorno principal -------------------------------------------------------
say "Instalando Python 3.12 autónomo (python-build-standalone)"
"$UV" python install 3.12 || die "No se pudo instalar Python 3.12."
PY="$("$UV" python find 3.12)"
ok "$("$PY" --version) en el disco"

say "Creando el entorno principal desde uv.lock"
"$PY" -I "$ROOT/app/lanzador/preparar_entorno.py" sync core || die "No se pudo crear el entorno principal."
"$ROOT/envs/core/bin/python" -c 'from ascv2.setup_steps import ensure_ffmpeg, ensure_ffprobe; ensure_ffmpeg(log=lambda m: None); ensure_ffprobe(log=lambda m: None)' || warn "ffmpeg se preparará al abrir ASCV2"
ok "Entorno principal listo · ffmpeg y ffprobe portátiles en runtime/bin"

# 6. Lanzador, Spotlight y Time Machine ---------------------------------------------------------------
say "Creando el icono «ASCV2» y el lanzador «Abrir ASCV2»"
/bin/bash "$ROOT/app/lanzador/crear_app.sh" "$ROOT"
anadir_al_dock
touch "$ROOT/.metadata_never_index"
tmutil addexclusion "$ROOT" 2>/dev/null && ok "Excluido de Time Machine" || warn "No se pudo excluir de Time Machine (hazlo desde el asistente)"

cat >"$ROOT/LEEME.txt" <<'EOF'
AI Studio Cinema V2 (ASCV2)
===========================
· Para abrir: el icono «ASCV2» (Dock, Launchpad, carpeta Aplicaciones o esta carpeta).
  También vale doble clic en «Abrir ASCV2.command». Se abre una ventana de Terminal y
  después el navegador en http://127.0.0.1:7861
· Deja esa ventana de Terminal abierta mientras uses ASCV2 (puedes minimizarla con ⌘M).
  Para cerrar ASCV2: en la web, Ayuda → Cerrar ASCV2, o cierra esa ventana.
· La primera vez te guía un asistente paso a paso.
· Si algo falla, el error aparece en esa misma ventana. Registros: carpeta logs.
· Para actualizar: en ASCV2, Ayuda → «Actualizar ASCV2» y elige el zip nuevo (o ejecuta
  «Instalar ASCV2» del zip). No hace falta volver a ejecutar el instalador para abrirlo.
· Antes de desconectar el disco: cierra ASCV2 y EXPULSA el disco.
· Tus vídeos están en la carpeta «projects».
· Documentación: carpeta app/docs (empieza por GUIA_USUARIO.md).
EOF

if [ "$UPDATING" = 1 ]; then
  echo "$(date '+%Y-%m-%d %H:%M:%S') · actualizado de ${OLD_V:-?} a $NEW_VERSION" >>"$ROOT/logs/actualizaciones.log"
  say "¡Actualización a la versión $NEW_VERSION completada! Abriendo ASCV2…"
else
  say "¡Instalación completada! Abriendo ASCV2…"
fi
open "$ROOT" 2>/dev/null || true
open "$ROOT/Abrir ASCV2.command" 2>/dev/null || warn "No se pudo abrir «Abrir ASCV2.command»"

# Comprobación final: esperar a que la interfaz responda (hasta ~3 min la primera vez).
ESTADO="parado"
for i in $(seq 1 90); do
  sleep 2
  ESTADO="$(/bin/bash "$ROOT/app/lanzador/ascv2.sh" estado 2>/dev/null)"
  [ "$ESTADO" = "abierto" ] && break
  [ "$ESTADO" = "parado" ] && [ "$i" -ge 5 ] && break
done
if [ "$ESTADO" = "abierto" ]; then
  PUERTO="$(cat "$ROOT/runtime/servidor.port" 2>/dev/null || echo 7861)"
  ok "ASCV2 está abierto en http://127.0.0.1:$PUERTO/ (si el navegador no se abrió, copia esa dirección)"
  echo "  La próxima vez NO uses el instalador: abre el icono «ASCV2» (Dock, Launchpad o"
  echo "  Aplicaciones) o «ASCV2» dentro de $ROOT"
else
  warn "ASCV2 no ha respondido (estado: $ESTADO). Últimas líneas de los registros:"
  echo "----- logs/lanzador.log -----"; tail -n 25 "$ROOT/logs/lanzador.log" 2>/dev/null || echo "(vacío)"
  echo "----- logs/servidor.log -----"; tail -n 25 "$ROOT/logs/servidor.log" 2>/dev/null || echo "(vacío)"
  echo
  echo "  Mira la ventana de Terminal «ASCV2» que se ha abierto: muestra el error en pantalla."
fi
trap - ERR
guardar_registro
