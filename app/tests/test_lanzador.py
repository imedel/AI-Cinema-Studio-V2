"""Lanzador: subcomandos estado/cerrar de ascv2.sh y ficheros servidor.pid/servidor.port.

Corrige el fallo «Abrir ASCV2 no arranca nada»: el servidor ya no se separa del lanzador
(launchd lo mataba al terminar la app), y el applet consulta `ascv2.sh estado`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1]
LANZADOR = APP / "lanzador" / "ascv2.sh"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="requiere bash")


def _raiz(tmp_path: Path) -> Path:
    root = tmp_path / "ASCV2"
    (root / "app" / "lanzador").mkdir(parents=True, exist_ok=True)
    shutil.copy(LANZADOR, root / "app" / "lanzador" / "ascv2.sh")
    (root / "runtime").mkdir(exist_ok=True)
    return root


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(root / "app" / "lanzador" / "ascv2.sh"), *args],
                          capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)


def test_sintaxis_scripts():
    for f in ("ascv2.sh", "crear_app.sh"):
        assert subprocess.run(["bash", "-n", str(APP / "lanzador" / f)]).returncode == 0
    assert subprocess.run(["bash", "-n", str(APP.parent / "instalador" / "instalar.sh")]).returncode == 0


def test_sin_nohup_ni_disown():
    """El servidor debe ser hijo del lanzador: separarlo hacía que launchd lo matara."""
    code = "\n".join(l for l in LANZADOR.read_text().splitlines() if not l.lstrip().startswith("#"))
    assert "nohup" not in code and "disown" not in code


def test_estado_parado_y_pid_obsoleto(tmp_path):
    root = _raiz(tmp_path)
    r = _run(root, "estado")
    assert r.returncode == 0 and r.stdout.strip() == "parado"
    # PID de un proceso que no es ASCV2 (este mismo pytest) → no cuenta como arrancando
    (root / "runtime" / "servidor.pid").write_text(f"{os.getpid()}\n")
    (root / "runtime" / "lanzador.pid").write_text("999999\n")
    assert _run(root, "estado").stdout.strip() == "parado"


def test_estado_arrancando_con_lanzador_vivo(tmp_path):
    root = _raiz(tmp_path)
    # Un proceso cuya orden contiene «ascv2.sh» hace de lanzador en curso
    dummy = root / "ascv2.sh"
    dummy.write_text("sleep 20\n")
    proc = subprocess.Popen(["bash", str(dummy)])
    try:
        (root / "runtime" / "lanzador.pid").write_text(f"{proc.pid}\n")
        (root / "runtime" / "servidor.port").write_text("1\n")  # puerto donde no escucha nadie
        assert _run(root, "estado").stdout.strip() == "arrancando"
    finally:
        proc.kill()
        proc.wait()


def test_cerrar_sin_servidor_limpia(tmp_path):
    root = _raiz(tmp_path)
    (root / "runtime" / "servidor.pid").write_text("999999\n")
    (root / "runtime" / "servidor.port").write_text("1\n")
    assert _run(root, "cerrar").returncode == 0
    assert not (root / "runtime" / "servidor.pid").exists()
    assert not (root / "runtime" / "servidor.port").exists()


def test_subcomando_desconocido(tmp_path):
    assert _run(_raiz(tmp_path), "nada").returncode == 2


def test_ficheros_pid_y_puerto(tmp_path):
    from ascv2.web import server

    files = server._write_run_files(tmp_path / "runtime", 7862)
    assert (tmp_path / "runtime" / "servidor.pid").read_text().strip() == str(os.getpid())
    assert (tmp_path / "runtime" / "servidor.port").read_text().strip() == "7862"
    server._PORT["value"] = 7862
    server._remove_run_files(files)
    assert not any(f.exists() for f in files)


def test_no_borra_pid_de_otro_servidor(tmp_path):
    from ascv2.web import server

    files = server._write_run_files(tmp_path, 7863)
    files[0].write_text("12345\n")  # otro proceso lo sobrescribió
    server._PORT["value"] = 7863
    server._remove_run_files(files)
    assert files[0].exists() and not files[1].exists()


def test_applet_stay_open_en_crear_app():
    s = (APP / "lanzador" / "crear_app.sh").read_text()
    assert "osacompile -s" in s and "on reopen" in s and "on idle" in s and "continue quit" in s
    assert "property " not in s.split("lanzador.applescript")[1].split("EOF")[1]
    assert "Diagnóstico ASCV2.command" in s


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
