"""Biblioteca de personajes (ASCV2 2.2): crear, guardar y reutilizar personajes con nombre.

Cada personaje vive en ``ASCV2/personajes/<id>/``:

* ``meta.json``: nombre, aspecto (descripción visual), aspecto en inglés (opcional), papel,
  personalidad, relaciones con otros personajes **por nombre**, voz guardada (pestaña Voces),
  usos previstos y la lista de imágenes de referencia con su vista y sus medidas de calidad.
* ``ref_*.png``: de 1 a 6 imágenes de referencia normalizadas (lado mayor ≤ 2048 px).

Asesor de referencias (``advise``): dice cuántas imágenes hacen falta y cuáles faltan según el
uso previsto, y revisa la calidad de cada una. Fundamento:

* Lightricks, guía de la IC-LoRA «Ingredients» de LTX-2.5 (la que ASCV2 usa para mantener la
  identidad): por personaje, **un primer plano frontal limpio + vistas de giro** (tres cuartos,
  perfil, cuerpo entero), fondo despejado y sin texto; cuanto más grande el panel, más fiel.
  https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients ·
  https://ltx.io/model/capabilities/ingredients
* DreamBooth (Ruiz et al., CVPR 2023, arXiv:2208.12242): 3–5 imágenes del sujeto bastan para
  fijar su identidad; con variedad de vista y contexto se evita copiar la pose o el fondo.
* PhotoMaker (Li et al., CVPR 2024, arXiv:2312.04461): apilar varias imágenes de la misma
  persona da una identidad más fiel que una sola; mejora al pasar de 1 a 4 referencias.
* Nitidez por varianza del laplaciano (Pech-Pacheco et al., ICPR 2000): por debajo de ≈100
  (imagen en gris reescalada a 512 px de lado corto) la foto suele estar movida o desenfocada.
  El umbral es empírico; se muestra como aviso, nunca bloquea.
* Duplicados por *dHash* de 64 bits (N. Krawetz, «Kind of Like That», 2013): distancia de
  Hamming ≤ 6 → misma foto o casi; no aporta información nueva.

Hoja de referencia (``build_sheet``): todos los personajes de la escena en una sola imagen sobre
fondo negro, un panel grande por personaje (primer plano frontal) y paneles menores con las
otras vistas, sin texto: es el formato que espera la IC-LoRA «Ingredients».
"""

from __future__ import annotations

import re
import secrets
import functools
import shutil
import threading
import time
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from ascv2 import config, monitor
from ascv2.paths import get_paths


class CharacterError(RuntimeError):
    pass


MAX_REFS = 6
MAX_CAST = 4  # personajes por vídeo: más no caben con detalle en la hoja ni en 5–20 s
MAX_SIDE = 2048
MIN_SHORT_OK = 768    # recomendado (≈ el panel grande de la hoja a 1024 px)
MIN_SHORT_HARD = 384  # por debajo no aporta detalle de cara
SHARP_MIN = 100.0     # varianza del laplaciano (ver docstring)
DUP_HAMMING = 6

VIEWS = {
    "frontal": "Primer plano frontal (cara)",
    "tres_cuartos": "Tres cuartos",
    "perfil": "Perfil",
    "cuerpo": "Cuerpo entero",
    "espalda": "De espaldas",
    "expresion": "Otra expresión o gesto",
}
# Para qué sirve cada vista (se muestra en el asesor)
VIEW_WHY = {
    "frontal": "Fija la cara: es la más importante y la que usa la sincronía labial.",
    "tres_cuartos": "Ayuda a que la cara siga siendo la misma cuando gira la cabeza o habla con otro.",
    "perfil": "Necesaria si se gira de lado o camina cruzando el plano.",
    "cuerpo": "Fija la ropa, la complexión y la altura: imprescindible si entra andando o se ve entero.",
    "espalda": "Solo si sale de escena de espaldas o se le ve de detrás.",
    "expresion": "Opcional: enseña al modelo cómo cambia la cara al sonreír o hablar.",
}

USES = {
    "habla": "Habla (sincronía labial)",
    "camina": "Entra o sale andando / se ve de cuerpo entero",
    "gira": "Se gira o se ve de lado",
    "interactua": "Interactúa con otros personajes",
    "espalda": "Se le ve de espaldas",
}
# Vistas que pide cada uso (además del primer plano frontal, siempre necesario)
USE_VIEWS = {
    "habla": ["frontal", "tres_cuartos"],
    "camina": ["cuerpo"],
    "gira": ["tres_cuartos", "perfil"],
    "interactua": ["tres_cuartos", "cuerpo"],
    "espalda": ["espalda"],
}

# Relación vista desde ESTE personaje hacia el otro (las asimétricas tienen los dos sentidos)
RELATIONS = {
    "amigos": "Amigos",
    "pareja": "Pareja",
    "familia": "Familia",
    "companeros": "Compañeros de trabajo",
    "profesional_cliente": "Le atiende (es su profesional)",
    "cliente_profesional": "Es su cliente",
    "jefe_empleado": "Es su jefe/a",
    "empleado_jefe": "Trabaja para él/ella",
    "profesor_alumno": "Es su profesor/a",
    "alumno_profesor": "Es su alumno/a",
    "rivales": "Rivales",
    "desconocidos": "Desconocidos",
}
ROLES = ["protagonista", "secundario", "presentador/a", "profesional", "cliente", "narrador/a", "extra"]

SOURCES = [
    {"id": "ingredients", "label": "Lightricks · LTX-2.5 IC-LoRA Ingredients (guía de la hoja de referencia)",
     "url": "https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients"},
    {"id": "ltx-consistency", "label": "Lightricks · Cómo mantener la coherencia de personajes en vídeo con IA",
     "url": "https://ltx.io/blog/how-to-maintain-character-consistency-in-ai-video"},
    {"id": "dreambooth", "label": "Ruiz et al. (CVPR 2023) · DreamBooth: 3–5 imágenes por sujeto",
     "url": "https://arxiv.org/abs/2208.12242"},
    {"id": "photomaker", "label": "Li et al. (CVPR 2024) · PhotoMaker: varias fotos apiladas mejoran la identidad",
     "url": "https://arxiv.org/abs/2312.04461"},
    {"id": "laplacian", "label": "Pech-Pacheco et al. (ICPR 2000) · nitidez por varianza del laplaciano",
     "url": "https://doi.org/10.1109/ICPR.2000.903548"},
]


# Una sola escritura de fichas a la vez (editor, subidas y tareas de FLUX.2 leen-modifican-escriben meta.json)
_LOCK = threading.RLock()


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        with _LOCK:
            return fn(*a, **kw)
    return wrapper


# --- biblioteca --------------------------------------------------------------------------------

# 2.2.1 · Carpeta de avatares: la predeterminada (ASCV2/personajes) o una carpeta fija elegida por el
# usuario (config.json → characters_dir), común a todos los proyectos. Si la carpeta propia no está
# disponible (disco desconectado) no se usa otra en silencio: se avisa.

def default_library() -> Path:
    return get_paths().characters


def configured_library() -> str | None:
    v = config.load().get("characters_dir")
    return str(v) if v else None


def library() -> Path:
    custom = configured_library()
    if custom:
        p = Path(custom).expanduser()
        if not p.is_dir():
            raise CharacterError(f"La carpeta de avatares no está disponible ({custom}): conecta el disco o vuelve a "
                                 "la carpeta predeterminada en la pestaña Avatares.")
        return p
    d = default_library()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _count_in(root: Path) -> int:
    try:
        return sum(1 for d in root.iterdir() if d.is_dir() and not d.name.startswith("_")
                   and (d / "meta.json").is_file())
    except OSError:
        return 0


def folder_status() -> dict:
    custom = configured_library()
    available = (not custom) or Path(custom).expanduser().is_dir()
    current = Path(custom).expanduser() if custom else default_library()
    return {"default": str(default_library()), "custom": custom, "available": available,
            "current": str(current), "location": "propia" if custom else "predeterminada",
            "count": _count_in(current) if available else 0}


@_locked
def set_folder(custom: str | None, copy_existing: bool = True) -> dict:
    """Cambia la carpeta de avatares. Con ``copy_existing`` copia los de la carpeta actual que falten en la nueva
    (mismo id o mismo nombre: se conserva el de la carpeta nueva). Los originales no se borran."""
    from ascv2 import projects_dirs

    try:
        src = library()
    except CharacterError:
        src = None
    if custom in (None, ""):
        dst = default_library()
        dst.mkdir(parents=True, exist_ok=True)
        new_value = None
    else:
        paths = get_paths()
        try:
            dst = projects_dirs.validate_user_folder(str(custom), [
                (default_library(), "Esa carpeta está dentro de la carpeta predeterminada de avatares: elige otra"),
                (paths.projects, "Esa carpeta está dentro de la carpeta de proyectos: elige otra")])
        except projects_dirs.ProjectsDirError as e:
            raise CharacterError(str(e)) from e
        new_value = str(dst)
    copied, skipped = [], []
    if copy_existing and src is not None and src.resolve() != dst.resolve():
        have_ids = {d.name for d in dst.iterdir() if d.is_dir()}
        have_names = set()
        for d in dst.iterdir():
            m = config.read_json(d / "meta.json") if d.is_dir() else None
            if m and m.get("name"):
                have_names.add(_norm_name(m["name"]))
        for d in sorted(src.iterdir()):
            if not d.is_dir() or d.name.startswith("_"):
                continue
            m = config.read_json(d / "meta.json")
            if not m or m.get("id") != d.name:
                continue
            if d.name in have_ids or _norm_name(m.get("name", "")) in have_names:
                skipped.append(m.get("name") or d.name)
                continue
            shutil.copytree(d, dst / d.name)
            copied.append(m.get("name") or d.name)
    cfg = config.load()
    cfg["characters_dir"] = new_value
    config.save(cfg)
    return {**folder_status(), "copied": copied, "skipped": skipped}


def _slug(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40]
    return s or "personaje"


def char_dir(cid: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,80}", cid or ""):
        raise CharacterError("Identificador de personaje no válido")
    return library() / cid


def _clean_text(v, limit: int) -> str:
    return " ".join(str(v or "").split())[:limit]


def _norm_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return " ".join(s.split())


def _validate_fields(data: dict, current: dict | None = None) -> dict:
    """Campos editables (texto acotado, relaciones y usos conocidos)."""
    out = dict(current or {})
    if "name" in data or current is None:
        name = _clean_text(data.get("name"), 40)
        if not name:
            raise CharacterError("Escribe el nombre del personaje")
        out["name"] = name
    for k, lim in (("aspecto", 600), ("aspecto_en", 600), ("rol", 40), ("personalidad", 300)):
        if k in data:
            out[k] = _clean_text(data.get(k), lim)
    if "relaciones" in data:
        rels = data.get("relaciones") or {}
        if not isinstance(rels, dict):
            raise CharacterError("Relaciones no válidas")
        clean = {}
        for other, rel in list(rels.items())[:12]:
            other = _clean_text(other, 40)
            if not other:
                continue
            if rel not in RELATIONS:
                raise CharacterError(f"Relación desconocida: {rel}")
            clean[other] = rel
        out["relaciones"] = clean
    if "usos" in data:
        usos = data.get("usos") or []
        if not isinstance(usos, list) or any(u not in USES for u in usos):
            raise CharacterError("Usos no válidos")
        out["usos"] = list(dict.fromkeys(usos))
    if "voice_id" in data:
        vid = data.get("voice_id") or None
        if vid is not None:
            from ascv2 import voices

            try:
                voices.get_voice(vid)
            except voices.VoiceError as e:
                raise CharacterError(f"Voz no disponible: {e}") from e
        out["voice_id"] = vid
    if "consent" in data:
        out["consent"] = bool(data.get("consent"))
    out.setdefault("aspecto", "")
    out.setdefault("aspecto_en", "")
    out.setdefault("rol", "")
    out.setdefault("personalidad", "")
    out.setdefault("relaciones", {})
    out.setdefault("usos", ["habla", "interactua"])
    out.setdefault("voice_id", None)
    out.setdefault("consent", False)
    out.setdefault("refs", [])
    return out


def _name_taken(name: str, except_id: str | None = None) -> bool:
    n = _norm_name(name)
    return any(_norm_name(c["name"]) == n and c["id"] != except_id for c in list_characters())


@_locked
def create(data: dict) -> dict:
    meta = _validate_fields(data)
    if _name_taken(meta["name"]):
        raise CharacterError(f"Ya existe un personaje llamado «{meta['name']}»: los nombres deben ser únicos, "
                             "porque las relaciones y los diálogos se deciden por el nombre")
    base = f"{_slug(meta['name'])}-{time.strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2)}"
    cid, i = base, 1
    while (library() / cid).exists():
        cid, i = f"{base}-{i}", i + 1
    char_dir(cid).mkdir(parents=True)
    meta.update(id=cid, created_at=monitor.now_iso(), updated_at=monitor.now_iso())
    _save(meta)
    return public(meta)


def _save(meta: dict) -> None:
    config.write_json_atomic(char_dir(meta["id"]) / "meta.json", meta)


def get(cid: str) -> dict:
    meta = config.read_json(char_dir(cid) / "meta.json")
    if not meta:
        raise CharacterError("El personaje no existe (¿se borró?)")
    return meta


@_locked
def update(cid: str, data: dict) -> dict:
    meta = get(cid)
    old_name = meta["name"]
    meta = _validate_fields(data, meta)
    if _name_taken(meta["name"], cid):
        raise CharacterError(f"Ya existe un personaje llamado «{meta['name']}»")
    meta["updated_at"] = monitor.now_iso()
    _save(meta)
    if old_name != meta["name"]:  # también si solo cambian mayúsculas o tildes (las claves son exactas)
        _rename_in_relations(old_name, meta["name"])
    return public(meta)


def _rename_in_relations(old: str, new: str) -> None:
    for c in list_characters(raw=True):
        rels = c.get("relaciones") or {}
        hit = [k for k in rels if _norm_name(k) == _norm_name(old)]
        if hit:
            for k in hit:
                rels[new] = rels.pop(k)
            c["relaciones"] = rels
            _save(c)


@_locked
def delete(cid: str) -> None:
    d = char_dir(cid)
    if not (d / "meta.json").exists():
        raise CharacterError("El personaje no existe")
    shutil.rmtree(d)


def public(meta: dict) -> dict:
    """Lo que ve la interfaz: con URLs de las imágenes y el consejo de referencias."""
    cid = meta["id"]
    refs = [{**r, "url": f"/personajes/{cid}/{r['file']}"} for r in meta.get("refs", [])]
    return {**meta, "refs": refs, "advice": advise(meta)}


def list_characters(raw: bool = False) -> list[dict]:
    out = []
    root = library()
    def mtime(p: Path) -> float:
        try:
            return p.stat().st_mtime
        except OSError:  # borrado mientras se lista
            return 0.0

    for d in sorted(root.iterdir(), key=mtime, reverse=True):
        try:
            if d.name.startswith("_") or not d.is_dir():
                continue
            meta = config.read_json(d / "meta.json")
        except OSError:  # borrado mientras se lista
            continue
        if meta and meta.get("id") == d.name:
            out.append(meta if raw else public(meta))
    return out


def by_name(name: str) -> dict | None:
    n = _norm_name(name)
    return next((c for c in list_characters(raw=True) if _norm_name(c["name"]) == n), None)


# --- imágenes de referencia ----------------------------------------------------------------------

def _gray512(img: Image.Image) -> np.ndarray:
    g = ImageOps.grayscale(img)
    s = 512 / min(g.size)
    if s < 1:
        g = g.resize((max(1, round(g.width * s)), max(1, round(g.height * s))), Image.Resampling.BILINEAR)
    return np.asarray(g, dtype=np.float32)


def sharpness(img: Image.Image) -> float:
    """Varianza del laplaciano 4-vecinos (Pech-Pacheco et al., 2000)."""
    a = _gray512(img)
    if a.shape[0] < 3 or a.shape[1] < 3:
        return 0.0
    lap = (a[1:-1, :-2] + a[1:-1, 2:] + a[:-2, 1:-1] + a[2:, 1:-1] - 4 * a[1:-1, 1:-1])
    return round(float(lap.var()), 1)


def dhash(img: Image.Image) -> str:
    """dHash de 64 bits (Krawetz, 2013)."""
    g = ImageOps.grayscale(img).resize((9, 8), Image.Resampling.LANCZOS)
    a = np.asarray(g, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


@_locked
def add_reference(cid: str, src: Path, view: str, generated: bool = False) -> dict:
    meta = get(cid)
    if view not in VIEWS:
        raise CharacterError("Vista desconocida")
    if len(meta.get("refs", [])) >= MAX_REFS:
        raise CharacterError(f"Máximo {MAX_REFS} imágenes por personaje: borra alguna antes de añadir otra")
    from ascv2.preprocess import _load_rgb

    try:
        img = _load_rgb(Path(src))
    except Exception as e:  # noqa: BLE001
        raise CharacterError("No se pudo leer la imagen") from e
    w, h = img.size
    if max(w, h) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    name = f"ref_{time.strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(3)}.png"
    img.save(char_dir(cid) / name, "PNG")
    ref = {"file": name, "view": view, "width": w, "height": h, "sharpness": sharpness(img),
           "dhash": dhash(img), "generated": bool(generated), "added_at": monitor.now_iso()}
    meta.setdefault("refs", []).append(ref)
    meta["updated_at"] = monitor.now_iso()
    _save(meta)
    return public(meta)


def _ref_index(meta: dict, file: str) -> int:
    for i, r in enumerate(meta.get("refs", [])):
        if r["file"] == file:
            return i
    raise CharacterError("La imagen no existe")


@_locked
def remove_reference(cid: str, file: str) -> dict:
    meta = get(cid)
    i = _ref_index(meta, file)
    meta["refs"].pop(i)
    (char_dir(cid) / file).unlink(missing_ok=True)
    meta["updated_at"] = monitor.now_iso()
    _save(meta)
    return public(meta)


@_locked
def set_reference_view(cid: str, file: str, view: str) -> dict:
    if view not in VIEWS:
        raise CharacterError("Vista desconocida")
    meta = get(cid)
    meta["refs"][_ref_index(meta, file)]["view"] = view
    meta["updated_at"] = monitor.now_iso()
    _save(meta)
    return public(meta)


def ref_path(cid: str, file: str) -> Path:
    if not re.fullmatch(r"ref_[0-9a-z_]+\.png", file or ""):
        raise CharacterError("Imagen no válida")
    return char_dir(cid) / file


def best_ref(meta: dict, prefer: tuple[str, ...] = ("frontal", "tres_cuartos", "cuerpo")) -> dict | None:
    refs = meta.get("refs") or []
    for v in prefer:
        cands = [r for r in refs if r["view"] == v]
        if cands:
            return max(cands, key=lambda r: (min(r["width"], r["height"]), r.get("sharpness", 0)))
    return refs[0] if refs else None


# --- asesor ----------------------------------------------------------------------------------------

def required_views(usos: list[str]) -> list[str]:
    views = ["frontal"]
    for u in usos or []:
        views += USE_VIEWS.get(u, [])
    return list(dict.fromkeys(views))


def advise(meta: dict, usos: list[str] | None = None) -> dict:
    """Cuántas imágenes de referencia hacen falta, cuáles faltan y qué falla en las que hay."""
    usos = list(usos if usos is not None else meta.get("usos") or [])
    refs = meta.get("refs") or []
    need = required_views(usos)
    have_views = {r["view"] for r in refs}
    # Recomendado: una por vista necesaria y nunca menos de 3 (DreamBooth 3–5; Ingredients: frontal
    # + giro); como máximo 6 (lo que cabe con detalle en un panel de la hoja de referencia).
    recommended = max(3, min(len(need) + (1 if "habla" in usos else 0), MAX_REFS))
    issues: list[dict] = []
    for i, r in enumerate(refs):
        short = min(r["width"], r["height"])
        label = f"Imagen {i + 1} ({VIEWS.get(r['view'], r['view'])})"
        if short < MIN_SHORT_HARD:
            issues.append({"ref": r["file"], "level": "err",
                           "text": f"{label}: muy pequeña ({r['width']}×{r['height']} px). Usa una de al menos "
                                   f"{MIN_SHORT_OK} px de lado corto."})
        elif short < MIN_SHORT_OK:
            issues.append({"ref": r["file"], "level": "warn",
                           "text": f"{label}: algo pequeña ({r['width']}×{r['height']} px); lo ideal es ≥ "
                                   f"{MIN_SHORT_OK} px de lado corto."})
        if r.get("sharpness", SHARP_MIN) < SHARP_MIN:
            issues.append({"ref": r["file"], "level": "warn",
                           "text": f"{label}: parece movida o desenfocada (nitidez {r['sharpness']:.0f} < "
                                   f"{SHARP_MIN:.0f})."})
        for j in range(i):
            if hamming(r["dhash"], refs[j]["dhash"]) <= DUP_HAMMING:
                issues.append({"ref": r["file"], "level": "warn",
                               "text": f"{label}: casi igual que la imagen {j + 1}; no aporta información nueva."})
                break
    missing = [v for v in need if v not in have_views]
    usable = [r for r in refs if min(r["width"], r["height"]) >= MIN_SHORT_HARD]
    if not refs:
        level, summary = "err", (f"Sube al menos 1 imagen (un primer plano frontal). Para este personaje se "
                                 f"recomiendan {recommended}.")
    elif "frontal" not in have_views:
        level, summary = "err", "Falta el primer plano frontal: es la imagen que fija la cara."
    elif missing or len(usable) < recommended:
        level = "warn"
        summary = (f"Tienes {len(refs)} de {recommended} recomendadas."
                   + (f" Faltan: {', '.join(VIEWS[v].lower() for v in missing)}." if missing else ""))
    else:
        level, summary = "ok", f"Referencias completas ({len(refs)}): cubren todo lo que va a hacer."
    if any(x["level"] == "err" for x in issues) and level == "ok":
        level = "warn"
    return {
        "level": level,
        "summary": summary,
        "minimum": 1,
        "recommended": recommended,
        "maximum": MAX_REFS,
        "have": len(refs),
        "needed_views": [{"view": v, "label": VIEWS[v], "why": VIEW_WHY[v], "ok": v in have_views} for v in need],
        "missing_views": missing,
        "issues": issues,
        "usos": usos,
        "tips": [
            "Fondo liso y despejado, sin texto ni marcas de agua, y una sola persona por foto.",
            "Luz uniforme, cara sin gafas de sol ni pelo que la tape; la misma ropa que llevará en el vídeo.",
            "Mejor pocas fotos variadas (frente, tres cuartos, cuerpo entero) que muchas casi iguales.",
        ],
        "sources": SOURCES,
    }


# --- hoja de referencia (IC-LoRA Ingredients) ------------------------------------------------------

def _contain(img: Image.Image, w: int, h: int) -> Image.Image:
    im = img.copy()
    im.thumbnail((max(1, w), max(1, h)), Image.Resampling.LANCZOS)
    return im


SHEET_ORDER = {"cuerpo": 0, "tres_cuartos": 1, "perfil": 2, "expresion": 3, "espalda": 4, "frontal": 5}


def sheet_refs(meta: dict) -> list[dict]:
    """Referencias de la columna de un personaje en la hoja: [principal, hasta 2 vistas más]."""
    top = best_ref(meta)
    if top is None:
        return []
    others = [r for r in meta.get("refs", []) if r["file"] != top["file"]]
    return [top, *sorted(others, key=lambda r: SHEET_ORDER.get(r["view"], 9))[:2]]


def build_sheet(cast: list[dict], out: Path, width: int, height: int, margin: int = 12) -> dict:
    """Hoja con todos los personajes sobre negro, sin texto (formato de «Ingredients»).

    Una columna por personaje: arriba el primer plano frontal (60 % del alto) y debajo hasta dos
    vistas más (cuerpo entero primero, luego tres cuartos / perfil).
    """
    if not cast:
        raise CharacterError("No hay personajes para la hoja de referencia")
    sheet = Image.new("RGB", (width, height), (0, 0, 0))
    col_w = width // len(cast)
    used = []
    for ci, meta in enumerate(cast):
        x0 = ci * col_w
        col = sheet_refs(meta)
        if not col:
            raise CharacterError(f"«{meta['name']}» no tiene imágenes de referencia")
        top, others = col[0], col[1:]
        top_h = int(height * (0.6 if others else 1.0))
        panels = [(top, x0, 0, col_w, top_h)]
        if others:
            pw = col_w // len(others)
            for k, r in enumerate(others):
                panels.append((r, x0 + k * pw, top_h, pw, height - top_h))
        for r, x, y, w, h in panels:
            with Image.open(char_dir(meta["id"]) / r["file"]) as im:
                fit = _contain(im.convert("RGB"), w - 2 * margin, h - 2 * margin)
            sheet.paste(fit, (x + (w - fit.width) // 2, y + (h - fit.height) // 2))
            used.append({"character": meta["name"], "file": r["file"], "view": r["view"]})
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, "PNG")
    return {"file": out.name, "width": width, "height": height, "panels": used}


def catalog() -> dict:
    return {"views": VIEWS, "view_why": VIEW_WHY, "uses": USES, "relations": RELATIONS, "roles": ROLES,
            "max_refs": MAX_REFS, "max_cast": MAX_CAST, "sources": SOURCES}
