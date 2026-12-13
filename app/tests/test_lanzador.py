"""Lanzador: subcomandos estado/cerrar de ascv2.sh y ficheros servidor.pid/servidor.port.

Desde 2.0.0 el lanzador es «Abrir ASCV2.command» (Terminal), el mismo camino que funcionaba
con «Diagnóstico ASCV2»: el applet de AppleScript de 1.0.1 no arrancaba en algunos Mac.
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


def test_crear_lanzador_command(tmp_path):
    root = tmp_path / "ASCV2"
    root.mkdir(exist_ok=True)
    (root / "Abrir ASCV2.app" / "Contents").mkdir(parents=True)
    (root / "Diagnóstico ASCV2.command").write_text("viejo")
    r = subprocess.run(["bash", str(APP / "lanzador" / "crear_app.sh"), str(root)],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    cmd = root / "Abrir ASCV2.command"
    assert cmd.exists() and os.access(cmd, os.X_OK)
    assert not (root / "Abrir ASCV2.app").exists()
    assert not (root / "Diagnóstico ASCV2.command").exists()
    txt = cmd.read_text()
    assert 'app/lanzador/ascv2.sh' in txt and '"$CODE" = 10' in txt
    assert subprocess.run(["bash", "-n", str(cmd)]).returncode == 0
    assert "osacompile" not in (APP / "lanzador" / "crear_app.sh").read_text()


def test_ya_abierto_sale_con_10(tmp_path):
    """Con ASCV2 ya abierto, el lanzador solo abre el navegador y sale con 10."""
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"ascv2": "2.0.0"}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    httpd = http.server.HTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        root = _raiz(tmp_path)
        (root / "runtime" / "servidor.port").write_text(f"{httpd.server_address[1]}\n")
        if not Path("/usr/bin/curl").exists():
            pytest.skip("requiere /usr/bin/curl")
        assert _run(root, "estado").stdout.strip() == "abierto"
        r = _run(root)
        assert r.returncode == 10, r.stdout + r.stderr
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))


# --- 2.1: icono «ASCV2.app» y versión ya instalada ------------------------------------------

def test_crear_app_crea_icono_y_aplicaciones(tmp_path):
    root = tmp_path / "Disco" / "ASCV2"
    (root / "app" / "lanzador").mkdir(parents=True)
    (root / "app" / "ascv2").mkdir(parents=True)
    (root / "app" / "ascv2" / "__init__.py").write_text('__version__ = "9.9.9"\n')
    for f in ("crear_app.sh", "ASCV2.icns"):
        shutil.copy(APP / "lanzador" / f, root / "app" / "lanzador" / f)
    home = tmp_path / "home"
    home.mkdir()
    env = {**os.environ, "HOME": str(home)}
    r = subprocess.run(["bash", str(root / "app" / "lanzador" / "crear_app.sh"), str(root)], env=env,
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    for appb in (root / "ASCV2.app", home / "Applications" / "ASCV2.app"):
        c = appb / "Contents"
        assert (c / "Resources" / "ASCV2.icns").stat().st_size > 10000
        assert "<string>9.9.9</string>" in (c / "Info.plist").read_text()
        assert (c / "Resources" / "ascv2_root.txt").read_text().strip() == str(root)
        exe = c / "MacOS" / "ASCV2"
        assert os.access(exe, os.X_OK)
        assert subprocess.run(["bash", "-n", str(exe)]).returncode == 0
    assert (root / "Abrir ASCV2.command").exists()


def test_app_abre_el_command_en_terminal(tmp_path):
    """La app solo pide a Terminal que abra «Abrir ASCV2.command» (no arranca el servidor)."""
    root = tmp_path / "ASCV2"
    (root / "app" / "lanzador").mkdir(parents=True)
    for f in ("crear_app.sh", "ASCV2.icns"):
        shutil.copy(APP / "lanzador" / f, root / "app" / "lanzador" / f)
    env = {**os.environ, "HOME": str(tmp_path), "ASCV2_SIN_APLICACIONES": "1"}
    subprocess.run(["bash", str(root / "app" / "lanzador" / "crear_app.sh"), str(root)], env=env, check=True,
                   capture_output=True)
    stub = tmp_path / "stub"
    stub.mkdir()
    log = tmp_path / "open.log"
    (stub / "open").write_text(f'#!/bin/bash\necho "$*" >> "{log}"\n')
    (stub / "open").chmod(0o755)
    env["PATH"] = f"{stub}:{env['PATH']}"
    r = subprocess.run(["bash", str(root / "ASCV2.app" / "Contents" / "MacOS" / "ASCV2")], env=env, timeout=20)
    assert r.returncode == 0
    assert log.read_text().strip() == f"-a Terminal {root}/Abrir ASCV2.command"


def _vercmp(a: str, b: str) -> str:
    src = (APP.parent / "instalador" / "instalar.sh").read_text()
    fn = src[src.index("vercmp() {"):]
    fn = fn[:fn.index("\n}\n") + 3]
    return subprocess.run(["bash", "-c", fn + f'\nvercmp "{a}" "{b}"'], capture_output=True, text=True).stdout.strip()


def test_vercmp_del_instalador():
    assert _vercmp("2.0.1", "2.1.0") == "-1"
    assert _vercmp("2.1.0", "2.1.0") == "0"
    assert _vercmp("2.10.0", "2.9.9") == "1"
    assert _vercmp("2.1", "2.1.0") == "0"


def test_instalador_no_reofrece_actualizar_la_misma_version():
    src = (APP.parent / "instalador" / "instalar.sh").read_text()
    assert 'buttons {\\"Cancelar\\", \\"Reparar\\", \\"Abrir ASCV2\\"}' in src
    assert 'vercmp "$(installed_version "$FOUND")" "$NEW_VERSION")" -ge 0' in src
