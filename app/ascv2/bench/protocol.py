"""Conjunto de prueba fijo y ejecución de la matriz motor × preset × imagen × prompt × semilla."""

from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path
from typing import Callable

from ascv2 import config, manifest
from ascv2.config import read_json, write_json_atomic
from ascv2.paths import get_paths

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def protocol() -> dict:
    return read_json(get_paths().app / "benchmark" / "prompts.json")


def images_dir() -> Path:
    return get_paths().benchmark_dir / "imagenes"


def runs_dir() -> Path:
    return get_paths().benchmark_dir / "runs"


def init_testset() -> Path:
    d = images_dir()
    d.mkdir(parents=True, exist_ok=True)
    readme = get_paths().app / "benchmark" / "imagenes" / "README.md"
    if readme.exists() and not (d / "README.md").exists():
        shutil.copy2(readme, d / "README.md")
    return d


def find_image(item_id: str) -> Path | None:
    d = images_dir()
    for ext in IMAGE_EXTS:
        p = d / f"{item_id}{ext}"
        if p.exists():
            return p
    return None


def testset_status() -> list[dict]:
    out = []
    for it in protocol()["items"]:
        p = find_image(it["id"])
        out.append({**it, "image": p.name if p else None, "present": p is not None})
    return out


def plan(matrix: list[dict] | None = None, seeds: list[int] | None = None, kinds: list[str] | None = None,
         items: list[str] | None = None) -> list[dict]:
    proto = protocol()
    matrix = matrix or proto["matrix_default"]
    seeds = seeds or proto["seeds"]
    kinds = kinds or ["simple", "detailed"]
    runs = []
    for combo in matrix:
        eng = combo["engine"]
        if not manifest.engine_available(eng):
            continue
        for it in proto["items"]:
            if items and it["id"] not in items:
                continue
            img = find_image(it["id"])
            if not img:
                continue
            for kind in kinds:
                for seed in seeds:
                    runs.append({"engine": eng, "preset": combo["preset"], "item": it["id"], "category": it["category"],
                                 "kind": kind, "prompt": it[kind], "seed": seed, "image": img.name, "status": "pending"})
    return runs


def create_run(runs: list[dict], name: str | None = None) -> Path:
    rid = name or time.strftime("eval_%Y%m%d_%H%M%S")
    d = runs_dir() / rid
    if (d / "run.json").exists():
        raise ValueError(f"Ya existe una evaluación llamada «{rid}»: usa «reanudar» o elige otro nombre")
    d.mkdir(parents=True, exist_ok=True)
    write_json_atomic(d / "run.json", {"id": rid, "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                       "runs": runs})
    return d


def list_runs() -> list[dict]:
    out = []
    if runs_dir().exists():
        for d in sorted(runs_dir().iterdir(), reverse=True):
            r = read_json(d / "run.json")
            if r:
                st = [x["status"] for x in r["runs"]]
                out.append({"id": r["id"], "created_at": r["created_at"], "total": len(st),
                            "done": st.count("ok"), "errors": st.count("error"),
                            "has_metrics": (d / "metrics.json").exists(),
                            "has_report": (d / "informe.md").exists()})
    return out


def execute(run_dir: Path, on_progress: Callable[[dict], None] | None = None,
            cancel: threading.Event | None = None) -> dict:
    """Ejecuta (o reanuda) las generaciones pendientes de una evaluación."""
    from ascv2.runner import GenParams, generate

    emit = on_progress or (lambda d: None)
    cancel = cancel or threading.Event()
    data = read_json(run_dir / "run.json")
    runs = data["runs"]
    total = len(runs)
    for i, r in enumerate(runs):
        if cancel.is_set():
            break
        if r["status"] == "ok":
            continue
        emit({"phase": "bench", "run_index": i + 1, "run_total": total, "step": 0, "total": None,
              "message": f"{i + 1}/{total} · {r['engine']} ({r['preset']}) · {r['item']} · {r['kind']} · semilla {r['seed']}"})
        job_dir = run_dir / "videos" / f"{i + 1:03d}_{r['engine']}_{r['preset']}_{r['item']}_{r['kind']}_s{r['seed']}"
        if job_dir.exists():
            shutil.rmtree(job_dir)
        try:
            trace = generate(GenParams(image=str(images_dir() / r["image"]), prompt=r["prompt"], engine=r["engine"],
                                       preset=r["preset"], seed=r["seed"], out_dir=str(job_dir),
                                       tag=f"bench:{data['id']}"),
                             on_progress=lambda d: emit({**d, "run_index": i + 1, "run_total": total}),
                             cancel=cancel)
            r.update(status="ok", job=str(job_dir.relative_to(run_dir)), time_s=trace["timing"]["total_s"],
                     per_step_s=trace["timing"]["per_step_s"],
                     peak_memory_bytes=trace["memory"].get("peak_footprint_bytes") or trace["memory"].get("max_rss_bytes"),
                     pressure_max=trace["memory"].get("pressure_max"),
                     swap_increase_bytes=trace["memory"].get("swap_increase_bytes"),
                     model=(trace.get("model") or {}).get("id"))
        except Exception as e:
            if cancel.is_set():
                r["status"] = "pending"
                break
            r.update(status="error", error=str(e)[:500])
        write_json_atomic(run_dir / "run.json", data)
    write_json_atomic(run_dir / "run.json", data)
    return {"done": sum(1 for r in runs if r["status"] == "ok"), "total": total}


def default_matrix() -> list[dict]:
    return protocol()["matrix_default"]


def latest_run() -> Path | None:
    rs = list_runs()
    return runs_dir() / rs[0]["id"] if rs else None


def set_defaults(draft: str | None, final: str | None, source: str = "evaluacion") -> dict:
    cfg = config.load()
    if draft:
        cfg["defaults"]["draft"] = draft
    if final:
        cfg["defaults"]["final"] = final
    cfg["defaults_source"] = source
    config.save(cfg)
    return cfg["defaults"]
