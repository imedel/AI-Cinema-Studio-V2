"""Comprueba o repara un entorno de ASCV2 usando solo la biblioteca estándar.

Lo ejecuta el lanzador con el Python autónomo del disco, ANTES de que exista el
entorno principal (por eso no puede depender de él).

    python -I preparar_entorno.py check core   → código 0 si está listo
    python -I preparar_entorno.py sync core    → crea/repara desde uv.lock
"""

from __future__ import annotations

import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from ascv2 import envs  # noqa: E402  (solo usa la biblioteca estándar)


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("check", "sync"):
        print(__doc__)
        return 2
    action, name = sys.argv[1], sys.argv[2]
    if action == "check":
        st = envs.status(name)
        print(st["message"])
        return 0 if st["state"] == "ok" else 1
    envs.sync(name, log=print)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
