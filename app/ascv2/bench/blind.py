"""Evaluación ciega 1–5 (adherencia al texto y calidad visual).

Los vídeos se presentan con un identificador anónimo y en orden aleatorio
(distinto para cada evaluador, pero reproducible a partir de su nombre), sin
mostrar el motor ni el preset. El plan pide dos personas evaluando a ciegas.
"""

from __future__ import annotations

import hashlib
import random
import time
from pathlib import Path

from ascv2.config import read_json, write_json_atomic


def anon_id(run_id: str, index: int) -> str:
    return hashlib.sha256(f"{run_id}:{index}".encode()).hexdigest()[:10]


def items(run_dir: Path) -> list[dict]:
    data = read_json(run_dir / "run.json")
    out = []
    for i, r in enumerate(data["runs"]):
        if r.get("status") == "ok":
            out.append({"anon": anon_id(data["id"], i), "index": i, "prompt": r["prompt"], "job": r["job"]})
    return out


def ratings(run_dir: Path) -> dict:
    return read_json(run_dir / "ratings.json", default={}) or {}


def queue_for(run_dir: Path, rater: str) -> list[dict]:
    rater = rater.strip()
    its = items(run_dir)
    rng = random.Random(hashlib.sha256(rater.lower().encode()).hexdigest())
    rng.shuffle(its)
    done = ratings(run_dir).get(rater, {})
    return [{"anon": it["anon"], "prompt": it["prompt"], "rated": it["anon"] in done,
             "video_url": f"/files/benchmark/runs/{run_dir.name}/{it['job']}/video.mp4",
             "image_url": f"/files/benchmark/runs/{run_dir.name}/{it['job']}/input_prepared.png"} for it in its]


def rate(run_dir: Path, rater: str, anon: str, adherence: int, quality: int, notes: str = "") -> dict:
    rater = rater.strip()
    if not rater:
        raise ValueError("Indica tu nombre de evaluador")
    for v in (adherence, quality):
        if not (1 <= int(v) <= 5):
            raise ValueError("Las puntuaciones van de 1 a 5")
    valid = {it["anon"] for it in items(run_dir)}
    if anon not in valid:
        raise ValueError("Vídeo desconocido")
    data = ratings(run_dir)
    data.setdefault(rater, {})[anon] = {"adherence": int(adherence), "quality": int(quality),
                                        "notes": notes[:500], "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    write_json_atomic(run_dir / "ratings.json", data)
    return {"rated": len(data[rater]), "total": len(valid)}


def scores_by_index(run_dir: Path) -> dict[int, dict]:
    """Media de todos los evaluadores por vídeo (índice en run.json)."""
    data = read_json(run_dir / "run.json")
    rs = ratings(run_dir)
    by_anon = {anon_id(data["id"], i): i for i in range(len(data["runs"]))}
    acc: dict[int, dict] = {}
    for rater, vals in rs.items():
        for anon, v in vals.items():
            i = by_anon.get(anon)
            if i is None:
                continue
            a = acc.setdefault(i, {"adherence": [], "quality": [], "raters": []})
            a["adherence"].append(v["adherence"])
            a["quality"].append(v["quality"])
            a["raters"].append(rater)
    return acc
