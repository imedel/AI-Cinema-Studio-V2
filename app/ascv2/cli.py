"""ascv2 — herramienta de línea de comandos.

    ascv2 animate --image foto.png --prompt "texto" --engine wan5b|fastwan|ltx|wan14b --preset draft|final
    ascv2 serve                      interfaz web local (127.0.0.1) con el asistente
    ascv2 doctor                     comprobación del equipo (semáforo)
    ascv2 models list|download|verify|remove|prepare
    ascv2 package basico|recomendado|completo
    ascv2 envs status|sync
    ascv2 smoke [motor|all]          prueba automática
    ascv2 regenerate video.json      vuelve a generar con los mismos parámetros y compara
    ascv2 bench init|plan|run|resume|metrics|report
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
import threading
import time
from pathlib import Path

from ascv2 import __version__


def _printer():
    state = {"last": 0.0}

    def emit(d: dict) -> None:
        now = time.time()
        if d.get("step") is not None and d.get("total"):
            if now - state["last"] < 0.3 and d["step"] != d["total"]:
                return
            state["last"] = now
            pct = 100 * d["step"] / d["total"]
            bar = "█" * int(pct / 4) + "·" * (25 - int(pct / 4))
            sys.stdout.write(f"\r  {bar} {d['step']}/{d['total']} ({pct:4.0f} %)   ")
            sys.stdout.flush()
            if d["step"] == d["total"]:
                sys.stdout.write("\n")
        elif d.get("message"):
            print(f"· {d['message']}")
        elif d.get("log") and d.get("phase") in ("env", "metrics"):
            print(f"  {d['log']}")

    return emit


def _gb(b) -> str:
    return f"{b / 1024**3:.1f} GB" if b else "—"


def _guide(v):
    if v is None:
        return None
    try:
        return float(v)
    except ValueError:
        return v  # par «alto,bajo» de Wan 14B


def cmd_animate(a) -> int:
    from ascv2.runner import GenParams, GenerationError, generate

    p = GenParams(image=a.image, prompt=a.prompt, engine=a.engine, preset=a.preset, model_id=a.model,
                  width=a.width, height=a.height, frames=a.frames, steps=a.steps, guide_scale=_guide(a.guide),
                  seed=a.seed, negative_prompt=a.negative, fit_mode=a.fit, enhance=a.enhance,
                  end_image=a.end_image, mode=a.mode, out_dir=a.out, project=a.project,
                  workflow="flf" if a.flf else "i2v", end_strength=a.end_strength, aspect=a.aspect,
                  resolution=a.resolution, duration_s=a.duration, exports=a.export,
                  low_ram=None if a.low_ram is None else a.low_ram == "on")
    try:
        t = generate(p, _printer())
    except GenerationError as e:
        print(f"\n✗ {e}", file=sys.stderr)
        return 1
    from ascv2 import projects_dirs

    job = projects_dirs.job_dir(t["job"])
    print(f"\n✓ Vídeo: {job / t['output']['file']}")
    print(f"  Trazabilidad: {job / 'video.json'}")
    print(f"  Motor {t['engine']} · {t['params']['width']}x{t['params']['height']} · {t['params']['frames']} frames · "
          f"semilla {t['params']['seed']} · {t['timing']['total_s']:.0f} s · pico memoria "
          f"{_gb(t['memory'].get('peak_footprint_bytes') or t['memory'].get('max_rss_bytes'))} · "
          f"presión máx. {t['memory'].get('pressure_max')}")
    if t["memory"]["flags"]:
        print(f"  ⚠ Aviso de memoria: {', '.join(t['memory']['flags'])}")
    return 0


def cmd_export(a) -> int:
    from ascv2 import export

    if not a.formats:
        for e in export.catalog()["exports"]:
            ok = f"({e['encoder']})" if e["available"] else "(no disponible en este ffmpeg)"
            print(f"  {e['id']:<16} {e['label']} {ok}\n      {', '.join(e['networks'])}")
        return 0
    rc = 0
    for fid in a.formats:
        try:
            r = export.export_video(Path(a.job), fid)
            print(f"✓ {fid}: {Path(a.job) / r['file']} ({r['width']}×{r['height']}, {r['encoder']})")
        except export.ExportError as e:
            print(f"✗ {fid}: {e}", file=sys.stderr)
            rc = 1
    return rc


def cmd_regenerate(a) -> int:
    from ascv2.runner import regenerate

    t = regenerate(Path(a.trace), _printer())
    c = t.get("comparison_with_original", {})
    print(json.dumps(c, indent=2, ensure_ascii=False))
    if c.get("identical_bytes"):
        print("✓ Idéntico bit a bit al original.")
    elif c.get("identical_pixels"):
        print("✓ Píxeles idénticos (solo difiere el contenedor).")
    else:
        print(f"≈ Diferencias numéricas (PSNR {c.get('psnr_db')} dB). En GPU pueden existir pequeñas variaciones.")
    return 0


def cmd_compare(a) -> int:
    from ascv2.runner import compare_videos

    print(json.dumps(compare_videos(Path(a.a), Path(a.b)), indent=2))
    return 0


def cmd_lastframe(a) -> int:
    from ascv2.runner import extract_last_frame

    print(extract_last_frame(Path(a.video), Path(a.out)))
    return 0


def cmd_serve(a) -> int:
    from ascv2.web.server import serve

    serve(port=a.port, open_browser=not a.no_open)
    return 0


def cmd_doctor(a) -> int:
    from ascv2 import envs, manifest, sysinfo

    res = sysinfo.run_checks(speed_test=not a.no_speed)
    icon = {"green": "🟢", "amber": "🟠", "red": "🔴", "unknown": "⚪"}
    for c in res["checks"]:
        print(f"{icon.get(c['status'], '·')} {c['title']}: {c['value']}")
        if c.get("advice"):
            print(f"     → {c['advice']}")
    print("\nEntornos:")
    for s in envs.all_status():
        print(f"  {s['name']:8s} {s['state']:9s} {s['message']}")
    print("\nModelos instalados:")
    for mid in manifest.models():
        if manifest.is_installed(mid):
            print(f"  ✓ {mid}")
    return 0 if res["overall"] != "red" else 2


def cmd_models(a) -> int:
    from ascv2 import downloader, manifest, setup_steps

    if a.action == "list":
        for mid, m in manifest.models().items():
            st = "✓" if manifest.is_installed(mid) else " "
            print(f" [{st}] {mid:16s} {m['size_gb']:6.1f} GB  {m['license']:16s} {m['label']}")
        return 0
    ids = a.ids
    if a.action == "download":
        for mid in manifest.expand_requirements(ids):
            prog = downloader.Progress(mid)
            stop = threading.Event()
            th = threading.Thread(target=_download_watch, args=(prog, stop), daemon=True)
            th.start()
            try:
                downloader.download_model(mid, prog, refresh=a.refresh)
            finally:
                stop.set()
                th.join()
            print(f"\n✓ {mid} descargado y verificado")
        setup_steps.prepare(manifest.expand_requirements(ids))
        return 0
    if a.action == "verify":
        bad_all = 0
        for mid in ids:
            bad = downloader.verify_model(mid, on_file=lambda f: print(f"  verificando {f}"))
            print(f"{'✓' if not bad else '✗'} {mid}: {'correcto' if not bad else 'fallan ' + ', '.join(bad)}")
            if bad and manifest.installed_entry(mid) is not None or bad and downloader.read_lock()["models"].get(mid):
                downloader.mark_corrupt(mid, bad)
                print(f"  → repáralo con: ascv2 models download {mid}")
            bad_all += len(bad)
        return 1 if bad_all else 0
    if a.action == "remove":
        for mid in ids:
            freed = downloader.remove_model(mid)
            print(f"✓ {mid} borrado ({_gb(freed)} liberados en blobs sin uso)")
        return 0
    if a.action == "prepare":
        setup_steps.prepare(ids or [m for m in manifest.models() if manifest.lock()["models"].get(m)])
        return 0
    return 1


def _download_watch(prog, stop: threading.Event) -> None:
    while not stop.wait(1.0):
        d = prog.as_dict()
        eta = f"{d['eta_s'] / 60:.0f} min" if d.get("eta_s") else "…"
        sys.stdout.write(f"\r  {prog.model_id}: {d['percent']:5.1f} % · {d['speed_bps'] / 1e6:6.1f} MB/s · "
                         f"quedan {eta} · {d['current_file'][:40]:40s}")
        sys.stdout.flush()


def cmd_package(a) -> int:
    from ascv2 import manifest

    ids = manifest.package_models(a.name, with_prompt_llm=a.with_llm)
    print(f"Paquete {a.name}: {', '.join(ids)} (~{manifest.package_size_gb(a.name, a.with_llm)} GB)")
    ns = argparse.Namespace(action="download", ids=ids, refresh=False)
    return cmd_models(ns)


def cmd_envs(a) -> int:
    from ascv2 import envs
    from ascv2.paths import ENV_NAMES

    if a.action == "status":
        for s in envs.all_status():
            print(f"{s['name']:8s} {s['state']:9s} {s['message']}")
        return 0
    names = list(ENV_NAMES) if a.name in (None, "all") else [a.name]
    for n in names:
        envs.sync(n, force=a.force)
    return 0


def cmd_smoke(a) -> int:
    from ascv2 import setup_steps

    engines = setup_steps.installed_engines() if a.engine in (None, "all") else [a.engine]
    rc = 0
    for e in engines:
        print(f"== Prueba automática: {e}")
        r = setup_steps.smoke_test(e, _printer())
        if r["ok"]:
            print(f"✓ {e}: {r['time_s']:.0f} s · pico {_gb(r.get('peak_memory_bytes'))} · presión {r.get('pressure_max')}")
        else:
            rc = 1
            print(f"✗ {e}: {r['error']}\n  → {r['hint']}")
    return rc


def cmd_bench(a) -> int:
    from ascv2.bench import decide, metrics, protocol

    if a.action == "init":
        d = protocol.init_testset()
        print(f"Coloca las 10 imágenes en {d} (ver README.md de esa carpeta).")
        for it in protocol.testset_status():
            print(f"  [{'✓' if it['present'] else ' '}] {it['id']} — {it['category']} ({it['orientation']})")
        return 0
    if a.action == "plan":
        runs = protocol.plan(_matrix(a), a.seeds, a.kinds, a.items)
        print(f"{len(runs)} generaciones previstas")
        for r in runs[:50]:
            print(f"  {r['engine']:8s} {r['preset']:6s} {r['item']:16s} {r['kind']:8s} s{r['seed']}")
        return 0
    if a.action == "run":
        runs = protocol.plan(_matrix(a), a.seeds, a.kinds, a.items)
        if not runs:
            print("No hay nada que generar: faltan imágenes o motores instalados.")
            return 1
        d = protocol.create_run(runs, a.name)
        print(f"Evaluación {d.name}: {len(runs)} generaciones")
        r = protocol.execute(d, _printer())
        print(f"\n✓ {r['done']}/{r['total']} vídeos generados · siguiente: ascv2 bench metrics --run {d.name}")
        return 0
    run_dir = _run_dir(a)
    if a.action == "resume":
        r = protocol.execute(run_dir, _printer())
        print(f"\n✓ {r['done']}/{r['total']} vídeos generados")
        return 0
    if a.action == "metrics":
        print(metrics.compute(run_dir, _printer()))
        return 0
    if a.action == "report":
        res = decide.report(run_dir)
        print((run_dir / "informe.md").read_text())
        if a.apply:
            dd = res["decision"]
            print(protocol.set_defaults((dd.get("draft") or {}).get("engine"), (dd.get("final") or {}).get("engine")))
        return 0
    return 1


def _matrix(a):
    if not a.engines:
        return None
    out = []
    for e in a.engines:
        eng, _, preset = e.partition(":")
        for pr in ([preset] if preset else ["draft", "final"]):
            out.append({"engine": eng, "preset": pr})
    return out


def _run_dir(a) -> Path:
    from ascv2.bench import protocol

    if a.run:
        return protocol.runs_dir() / a.run
    d = protocol.latest_run()
    if not d:
        raise SystemExit("No hay evaluaciones todavía (ascv2 bench run)")
    return d


def cmd_token(a) -> int:
    from ascv2 import keychain

    if a.action == "set":
        keychain.set_token(getpass.getpass("Token de Hugging Face (no se mostrará): "))
        print("✓ Guardado en el llavero de macOS")
    elif a.action == "delete":
        keychain.delete_token()
        print("✓ Borrado")
    else:
        print("Hay token guardado" if keychain.has_token() else "No hay token")
    return 0


def cmd_gpu_limit(a) -> int:
    from ascv2 import admin

    mb = admin.set_gpu_wired_limit(a.mb)
    print(f"✓ iogpu.wired_limit_mb = {mb}")
    return 0


def cmd_prepare_disk(a) -> int:
    from ascv2 import admin

    print(admin.prepare_disk())
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ascv2", description="AI Studio Cinema V2 — imagen + texto → vídeo, en local")
    ap.add_argument("--version", action="version", version=f"ascv2 {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("animate", help="anima una imagen a partir de un texto")
    s.add_argument("--image", required=True)
    s.add_argument("--prompt", required=True)
    s.add_argument("--engine", choices=["wan5b", "fastwan", "ltx", "wan14b", "demo"])
    s.add_argument("--preset", choices=["draft", "final", "smoke"], default="draft")
    s.add_argument("--model", help="id del modelo (p. ej. wan5b-q4)")
    s.add_argument("--width", type=int)
    s.add_argument("--height", type=int)
    s.add_argument("--frames", type=int)
    s.add_argument("--steps", type=int)
    s.add_argument("--guide", help="escala de guía (Wan 14B admite 'alto,bajo')")
    s.add_argument("--seed", type=int)
    s.add_argument("--negative")
    s.add_argument("--fit", choices=["auto", "crop", "pad"], default="auto")
    s.add_argument("--enhance", action="store_true", help="mejora el prompt (LLM local o plantilla)")
    s.add_argument("--end-image", help="fotograma final (solo LTX)")
    s.add_argument("--flf", action="store_true",
                   help="fotograma a fotograma: vídeo del --image al --end-image (Fase 2, LTX, mín. 5 s)")
    s.add_argument("--end-strength", type=float, default=1.0, help="fidelidad al fotograma final (1.0 alta, 0.7 media)")
    s.add_argument("--aspect", default="auto", help="auto, 16:9, 9:16, 1:1, 4:5, 2:3 o 21:9")
    s.add_argument("--resolution", choices=["smoke", "draft", "final", "personaje"], help="área de otro preset (personaje: 768×448 de LTX, 2.3)")
    s.add_argument("--duration", type=float, help="segundos (se ajusta a la regla de fotogramas del motor)")
    s.add_argument("--export", action="append", default=[], help="formato extra (p. ej. h264@1080); repetible")
    s.add_argument("--mode", choices=["distilled", "two-stage", "one-stage", "two-stages-hq"], help="solo LTX")
    s.add_argument("--low-ram", choices=["on", "off"], help="solo LTX (por defecto on)")
    s.add_argument("--project", help="subcarpeta de projects/")
    s.add_argument("--out", help="carpeta de salida")
    s.set_defaults(fn=cmd_animate)

    s = sub.add_parser("regenerate", help="regenera un vídeo a partir de su JSON y compara")
    s.add_argument("trace")
    s.set_defaults(fn=cmd_regenerate)

    s = sub.add_parser("compare", help="compara dos vídeos (bit a bit / PSNR)")
    s.add_argument("a")
    s.add_argument("b")
    s.set_defaults(fn=cmd_compare)

    s = sub.add_parser("lastframe", help="extrae el último fotograma (para encadenar clips)")
    s.add_argument("video")
    s.add_argument("out")
    s.set_defaults(fn=cmd_lastframe)

    s = sub.add_parser("export", help="exporta un vídeo generado a otro formato (redes sociales, edición)")
    s.add_argument("job", help="carpeta del vídeo (la que contiene video.json)")
    s.add_argument("formats", nargs="*", help="ids de formats.json (sin nada: lista los disponibles)")
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("serve", help="abre la interfaz web local")
    s.add_argument("--port", type=int)
    s.add_argument("--no-open", action="store_true")
    s.set_defaults(fn=cmd_serve)

    s = sub.add_parser("doctor", help="comprobación del equipo")
    s.add_argument("--no-speed", action="store_true")
    s.set_defaults(fn=cmd_doctor)

    s = sub.add_parser("models", help="gestor de modelos")
    s.add_argument("action", choices=["list", "download", "verify", "remove", "prepare"])
    s.add_argument("ids", nargs="*")
    s.add_argument("--refresh", action="store_true", help="volver a resolver la revisión (actualizar)")
    s.set_defaults(fn=cmd_models)

    s = sub.add_parser("package", help="descarga y prepara un paquete de modelos")
    s.add_argument("name", choices=["basico", "recomendado", "completo"])
    s.add_argument("--with-llm", action="store_true", help="incluye el LLM de mejora de prompt")
    s.set_defaults(fn=cmd_package)

    s = sub.add_parser("envs", help="entornos por motor")
    s.add_argument("action", choices=["status", "sync"])
    s.add_argument("name", nargs="?")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_envs)

    s = sub.add_parser("smoke", help="prueba automática corta")
    s.add_argument("engine", nargs="?")
    s.set_defaults(fn=cmd_smoke)

    s = sub.add_parser("bench", help="evaluación comparativa (Etapa 5)")
    s.add_argument("action", choices=["init", "plan", "run", "resume", "metrics", "report"])
    s.add_argument("--engines", nargs="*", help="motor o motor:preset (p. ej. wan5b:final fastwan:draft)")
    s.add_argument("--seeds", nargs="*", type=int)
    s.add_argument("--kinds", nargs="*", choices=["simple", "detailed"])
    s.add_argument("--items", nargs="*")
    s.add_argument("--name")
    s.add_argument("--run", help="id de la evaluación (por defecto la última)")
    s.add_argument("--apply", action="store_true", help="aplica la decisión como motores por defecto")
    s.set_defaults(fn=cmd_bench)

    s = sub.add_parser("token", help="token de Hugging Face en el llavero")
    s.add_argument("action", choices=["set", "delete", "status"])
    s.set_defaults(fn=cmd_token)

    s = sub.add_parser("gpu-limit", help="amplía la memoria disponible para la GPU (pide contraseña)")
    s.add_argument("mb", nargs="?", type=int)
    s.set_defaults(fn=cmd_gpu_limit)

    s = sub.add_parser("prepare-disk", help="excluye ASCV2 de Spotlight y Time Machine")
    s.set_defaults(fn=cmd_prepare_disk)
    return ap


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    try:
        return int(a.fn(a) or 0)
    except KeyboardInterrupt:
        print("\nInterrumpido.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
