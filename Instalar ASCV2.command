#!/bin/bash
# Doble clic para instalar AI Studio Cinema V2 en tu disco externo.
# La primera vez macOS puede bloquearlo: clic derecho → Abrir (o Ajustes del Sistema →
# Privacidad y seguridad → «Abrir igualmente»).
cd "$(dirname "$0")" || exit 1
/bin/bash "./instalador/instalar.sh"
status=$?
echo
read -r -p "Pulsa Intro para cerrar esta ventana… " _
exit $status
