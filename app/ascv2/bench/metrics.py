"""Cálculo de métricas objetivas de una evaluación (lanza engine_scripts/eval_metrics.py)."""

from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path
from typing import Callable

from ascv2 import envs, manifest
from ascv2.config import read_json, write_json_atomic
from ascv2.downloader import Progress, download_model
from ascv2.paths import get_paths

EVAL_MODELS = ("eval-dinov2", "eval-clip")


def ensure_eval_ready(log: Callable[[str], None] = print, cancel: threading.Event | None = None) -> None:
    envs.sync("eval", log=log)
    for m in EVAL_MODELS:
        if not manifest.is_installed(m):
            log(f"Descargando {m}…")
            download_model(m, Progress(m), cancel)


def compute(run_dir: Path, on_progress: Callable[[dict], None] | None = None,
            cancel: threading.Event | None = None) -> dict:
    emit = on_progress or (lambda d: None)
    ensure_eval_ready(lambda s: emit({"phase": "metrics", "log": s}), cancel)
    data = read_json(run_dir / "run.json")
    items = []
    for i, r in enumerate(data["runs"]):
        if r.get("status") != "ok":
            continue
        job = run_dir / r["job"]
        items.append({"id": str(i), "video": str(job / "video.mp4"), "image": str(job / "input_prepared.png")})
    if not items:
        raise RuntimeError("No hay vídeos generados en esta evaluación todavía.")
    paths = get_paths()
    cmd = [str(paths.env_python("eval")), str(paths.engine_scripts / "eval_metrics.py"),
           "--dino", str(manifest.model_path("eval-dinov2")), "--clip", str(manifest.model_path("eval-clip"))]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env=paths.environ())
    assert proc.stdin and proc.stderr and proc.stdout
    proc.stdin.write(json.dumps(items))
    proc.stdin.close()
    out_chunks: list[str] = []
    t = threading.Thread(target=lambda: out_chunks.append(proc.stdout.read()), daemon=True)
    t.start()
    for line in proc.stderr:
        if cancel is not None and cancel.is_set():
            proc.terminate()
            raise RuntimeError("Cancelado")
        line = line.strip()
        try:
            d = json.loads(line)
            emit({"phase": "metrics", "step": d["progress"], "total": d["total"],
                  "message": f"Métricas {d['progress']}/{d['total']}"})
        except (json.JSONDecodeError, KeyError):
            if line:
                emit({"phase": "metrics", "log": line[-300:]})
    rc = proc.wait()
    t.join(timeout=30)
    if rc != 0:
        raise RuntimeError("Falló el cálculo de métricas (ver registro)")
    results = json.loads("".join(out_chunks).strip().splitlines()[-1])
    write_json_atomic(run_dir / "metrics.json", results)
    return {"videos": len(results)}
