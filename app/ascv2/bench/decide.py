"""Tabla comparativa y regla de decisión (apartado 8 del plan).

Regla: se descarta cualquier motor que provoque presión de memoria en rojo o un
aumento de swap mayor de 5 GB. Entre los restantes se elige por calidad ciega
media; a igualdad (diferencia < 0,1 puntos), por tiempo medio. Se decide por
separado para cada preset (borrador y final).
"""

from __future__ import annotations

import csv
import io
import math
import statistics
import time
from pathlib import Path

from ascv2.bench import blind
from ascv2.config import read_json, write_json_atomic

SWAP_LIMIT = 5 * 1024**3
TIE = 0.1


def _mean(xs):
    xs = [x for x in xs if x is not None and not (isinstance(x, float) and math.isnan(x))]
    return statistics.fmean(xs) if xs else None


def aggregate(run_dir: Path) -> list[dict]:
    data = read_json(run_dir / "run.json")
    metrics = read_json(run_dir / "metrics.json", default={}) or {}
    scores = blind.scores_by_index(run_dir)
    groups: dict[tuple[str, str], list[tuple[int, dict]]] = {}
    for i, r in enumerate(data["runs"]):
        groups.setdefault((r["preset"], r["engine"]), []).append((i, r))
    rows = []
    for (preset, engine), rs in sorted(groups.items()):
        ok = [(i, r) for i, r in rs if r.get("status") == "ok"]
        m = [metrics.get(str(i), {}) for i, _ in ok]
        sc = [scores[i] for i, _ in ok if i in scores]
        swap_max = max([r.get("swap_increase_bytes") or 0 for _, r in ok], default=0)
        red = any(r.get("pressure_max") == "red" for _, r in ok)
        row = {
            "preset": preset, "engine": engine, "runs": len(rs), "ok": len(ok),
            "errors": sum(1 for _, r in rs if r.get("status") == "error"),
            "model": next((r.get("model") for _, r in ok if r.get("model")), None),
            "time_mean_s": _mean([r.get("time_s") for _, r in ok]),
            "per_step_mean_s": _mean([r.get("per_step_s") for _, r in ok]),
            "peak_memory_max_gb": (max([r.get("peak_memory_bytes") or 0 for _, r in ok], default=0) / 1024**3) or None,
            "swap_increase_max_gb": swap_max / 1024**3,
            "pressure_red": red,
            "fidelity_dino": _mean([(x.get("fidelity_dino") or {}).get("mean") for x in m]),
            "fidelity_clip": _mean([(x.get("fidelity_clip") or {}).get("mean") for x in m]),
            "subject_consistency": _mean([x.get("subject_consistency") for x in m]),
            "background_consistency": _mean([x.get("background_consistency") for x in m]),
            "temporal_flickering": _mean([x.get("temporal_flickering") for x in m]),
            "motion_smoothness_approx": _mean([x.get("motion_smoothness_approx") for x in m]),
            "dynamic_degree": _mean([1.0 if (x.get("dynamic_degree") or {}).get("is_dynamic") else 0.0
                                     for x in m if x.get("dynamic_degree")]),
            "blind_adherence": _mean([statistics.fmean(s["adherence"]) for s in sc]),
            "blind_quality": _mean([statistics.fmean(s["quality"]) for s in sc]),
            "blind_videos_rated": len(sc),
            "raters": sorted({r for s in sc for r in s["raters"]}),
        }
        excluded = []
        if red:
            excluded.append("presión de memoria en rojo")
        if swap_max > SWAP_LIMIT:
            excluded.append(f"swap +{swap_max / 1024**3:.1f} GB (> 5 GB)")
        if not ok:
            excluded.append("sin vídeos válidos")
        row["excluded"] = excluded
        rows.append(row)
    return rows


def decide(rows: list[dict]) -> dict:
    out = {}
    for preset in sorted({r["preset"] for r in rows}):
        cands = [r for r in rows if r["preset"] == preset and not r["excluded"]]
        rated = [r for r in cands if r["blind_quality"] is not None]
        if not cands:
            out[preset] = {"engine": None, "reason": "Ningún motor supera la regla de memoria."}
            continue
        if not rated:
            fastest = min(cands, key=lambda r: r["time_mean_s"] or float("inf"))
            out[preset] = {"engine": fastest["engine"], "provisional": True,
                           "reason": "Sin evaluación ciega todavía: provisionalmente el más rápido entre los que cumplen la regla de memoria."}
            continue
        best_q = max(r["blind_quality"] for r in rated)
        tied = [r for r in rated if best_q - r["blind_quality"] < TIE]
        win = min(tied, key=lambda r: r["time_mean_s"] or float("inf"))
        reason = f"Mayor calidad ciega media ({win['blind_quality']:.2f}/5)"
        if len(tied) > 1:
            reason += f"; empate con {', '.join(r['engine'] for r in tied if r is not win)} resuelto por tiempo ({win['time_mean_s']:.0f} s)"
        out[preset] = {"engine": win["engine"], "provisional": False, "reason": reason}
    return out


def _fmt(v, nd=3):
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


COLS = [("preset", "Preset"), ("engine", "Motor"), ("model", "Modelo"), ("ok", "Vídeos"),
        ("time_mean_s", "Tiempo medio (s)"), ("per_step_mean_s", "s/paso"), ("peak_memory_max_gb", "Pico mem. (GB)"),
        ("swap_increase_max_gb", "Swap máx. (GB)"), ("pressure_red", "Presión roja"),
        ("fidelity_dino", "Fidelidad DINOv2"), ("fidelity_clip", "Fidelidad CLIP"),
        ("subject_consistency", "Consist. sujeto"), ("background_consistency", "Consist. fondo"),
        ("temporal_flickering", "Sin parpadeo"), ("motion_smoothness_approx", "Suavidad (aprox.)"),
        ("dynamic_degree", "Dinámicos (frac.)"), ("blind_adherence", "Ciego: texto (1–5)"),
        ("blind_quality", "Ciego: calidad (1–5)")]


def report(run_dir: Path) -> dict:
    rows = aggregate(run_dir)
    decision = decide(rows)
    data = read_json(run_dir / "run.json")
    md = [f"# Evaluación comparativa {data['id']}", "",
          f"Generado: {time.strftime('%Y-%m-%d %H:%M')} · Protocolo: apartado 8 del plan de la Fase 1.", "",
          "| " + " | ".join(h for _, h in COLS) + " | Excluido |",
          "|" + "---|" * (len(COLS) + 1)]
    for r in rows:
        md.append("| " + " | ".join(_fmt(r[k], 2 if k.endswith(("_s", "_gb")) else 3) for k, _ in COLS) +
                  f" | {'; '.join(r['excluded']) or 'no'} |")
    md += ["", "## Decisión", ""]
    for preset, d in decision.items():
        md.append(f"- **{ {'draft': 'Borrador', 'final': 'Final'}.get(preset, preset) }**: "
                  f"{d['engine'] or 'ninguno'} — {d['reason']}")
    md += ["", "Regla: se descarta todo motor con presión de memoria en rojo o swap > 5 GB; entre los demás, "
           "mayor calidad ciega media y, a igualdad (< 0,1), menor tiempo.",
           "", "Métricas objetivas: ver docs/EVALUACION.md (VBench/VBench++; suavidad y grado de movimiento "
           "aproximados sin AMT/RAFT)."]
    (run_dir / "informe.md").write_text("\n".join(md), encoding="utf-8")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([k for k, _ in COLS] + ["excluded"])
    for r in rows:
        w.writerow([r[k] for k, _ in COLS] + ["; ".join(r["excluded"])])
    (run_dir / "tabla.csv").write_text(buf.getvalue(), encoding="utf-8")
    result = {"rows": rows, "decision": decision}
    write_json_atomic(run_dir / "decision.json", result)
    return result
