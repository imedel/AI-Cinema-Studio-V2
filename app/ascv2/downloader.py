"""Descargas de Hugging Face reanudables, con revisión fijada y verificación SHA-256.

Paso 4 del asistente (apartado 6.4):
  * la revisión pedida (p. ej. ``main``) se resuelve al commit exacto y se guarda
    en ``models/models.lock.json``; las descargas siguientes usan ese commit;
  * cada fichero LFS se verifica con su SHA-256 (el ``lfs.oid`` publicado por el Hub)
    y cada fichero pequeño con su ``git blob sha1``;
  * si se corta la conexión, se reanuda con cabeceras ``Range`` desde el byte exacto;
  * los ficheros idénticos entre modelos (p. ej. el codificador T5 de Wan, 11 GB) se
    guardan una sola vez en ``models/.blobs/<sha256>`` y se enlazan (hard link de APFS).
"""

from __future__ import annotations

import fnmatch
import hashlib
import os
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import quote

import httpx

from ascv2 import keychain
from ascv2.config import read_json, write_json_atomic
from ascv2.manifest import model as manifest_model
from ascv2.paths import get_paths

HF_ENDPOINT = os.environ.get("HF_ENDPOINT", "https://huggingface.co").rstrip("/")
CHUNK = 4 * 1024 * 1024
MAX_RETRIES = 8
_LOCK_FILE_LOCK = threading.RLock()
USER_AGENT = "ascv2-downloader/1.0"


class DownloadError(RuntimeError):
    pass


class GatedError(DownloadError):
    pass


class Cancelled(DownloadError):
    pass


@dataclass
class RemoteFile:
    path: str  # ruta en el repositorio
    size: int
    sha256: str | None  # ficheros LFS
    git_oid: str | None  # ficheros normales (sha1 de git)

    @property
    def is_lfs(self) -> bool:
        return self.sha256 is not None


@dataclass
class Progress:
    model_id: str
    total_bytes: int = 0
    done_bytes: int = 0
    current_file: str = ""
    files_total: int = 0
    files_done: int = 0
    speed_bps: float = 0.0
    state: str = "pending"  # pending|listing|downloading|verifying|done|error|cancelled
    message: str = ""
    started_at: float = field(default_factory=time.time)

    def as_dict(self) -> dict:
        eta = None
        if self.speed_bps > 0 and self.total_bytes:
            eta = max(self.total_bytes - self.done_bytes, 0) / self.speed_bps
        return {**self.__dict__, "eta_s": eta,
                "percent": round(100 * self.done_bytes / self.total_bytes, 1) if self.total_bytes else 0.0}


# --- utilidades ------------------------------------------------------------------

def _headers(token: str | None) -> dict[str, str]:
    h = {"User-Agent": USER_AGENT}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _client(token: str | None, timeout: float = 60.0) -> httpx.Client:
    return httpx.Client(headers=_headers(token), follow_redirects=True,
                        timeout=httpx.Timeout(timeout, connect=20.0))


def git_blob_sha1(path: Path) -> str:
    h = hashlib.sha1()
    h.update(f"blob {path.stat().st_size}\0".encode())
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(CHUNK), b""):
            h.update(b)
    return h.hexdigest()


def sha256_file(path: Path, cancel: threading.Event | None = None) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(CHUNK), b""):
            if cancel is not None and cancel.is_set():
                raise Cancelled("Cancelado")
            h.update(b)
    return h.hexdigest()


def _match(path: str, include: list[str] | None, exclude: list[str] | None) -> bool:
    name = path
    if include and not any(fnmatch.fnmatch(name, pat) for pat in include):
        return False
    if exclude and any(fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(Path(name).name, pat) for pat in exclude):
        return False
    return True


def _raise_for_status(r: httpx.Response, repo: str) -> None:
    if r.status_code in (401, 403):
        raise GatedError(
            f"Hugging Face denegó el acceso a {repo} (HTTP {r.status_code}). Este modelo exige aceptar su licencia "
            f"en https://huggingface.co/{repo} con tu cuenta y guardar un token de lectura en el asistente.")
    if r.status_code == 404:
        raise DownloadError(f"No existe {repo} o la revisión indicada (HTTP 404).")
    r.raise_for_status()


# --- API del Hub -------------------------------------------------------------------

def resolve_revision(repo: str, revision: str, token: str | None) -> str:
    """Devuelve el hash del commit de ``revision`` (rama, etiqueta o commit)."""
    with _client(token) as c:
        r = c.get(f"{HF_ENDPOINT}/api/models/{repo}/revision/{quote(revision, safe='')}")
        _raise_for_status(r, repo)
        sha = r.json().get("sha")
        if not sha:
            raise DownloadError(f"No se pudo resolver la revisión {revision} de {repo}")
        return sha


def list_remote_files(repo: str, commit: str, token: str | None) -> list[RemoteFile]:
    files: list[RemoteFile] = []
    url: str | None = f"{HF_ENDPOINT}/api/models/{repo}/tree/{commit}?recursive=true&expand=false"
    with _client(token) as c:
        while url:
            r = c.get(url)
            _raise_for_status(r, repo)
            for e in r.json():
                if e.get("type") != "file":
                    continue
                lfs = e.get("lfs") or {}
                files.append(RemoteFile(path=e["path"], size=int(e.get("size", 0)),
                                        sha256=lfs.get("oid") or lfs.get("sha256"), git_oid=e.get("oid")))
            nxt = r.links.get("next") if hasattr(r, "links") else None
            url = nxt.get("url") if nxt else None
    return files


def network_speed_test(token: str | None = None, nbytes: int = 32 * 1024 * 1024) -> float | None:
    """MB/s descargando un trozo de un fichero grande y público del Hub."""
    url = f"{HF_ENDPOINT}/Anes1032/Wan2.2-TI2V-5B-mlx-q8/resolve/main/t5_encoder.safetensors"
    try:
        with _client(token, timeout=30) as c:
            t0 = time.perf_counter()
            got = 0
            with c.stream("GET", url, headers={"Range": f"bytes=0-{nbytes - 1}"}) as r:
                if r.status_code not in (200, 206):
                    return None
                for b in r.iter_bytes(CHUNK):
                    got += len(b)
                    if got >= nbytes or time.perf_counter() - t0 > 20:
                        break
            dt = max(time.perf_counter() - t0, 1e-6)
            return round(got / dt / 1e6, 1)
    except httpx.HTTPError:
        return None


# --- lockfile de modelos --------------------------------------------------------------

def read_lock() -> dict:
    return read_json(get_paths().models_lock, default=None) or {"schema": 1, "models": {}}


def write_lock_entry(model_id: str, entry: dict | None) -> None:
    with _LOCK_FILE_LOCK:
        lk = read_lock()
        if entry is None:
            lk["models"].pop(model_id, None)
        else:
            lk["models"][model_id] = entry
        write_json_atomic(get_paths().models_lock, lk)


def update_lock_entry(model_id: str, **fields) -> None:
    with _LOCK_FILE_LOCK:
        lk = read_lock()
        e = lk["models"].get(model_id, {})
        e.update(fields)
        lk["models"][model_id] = e
        write_json_atomic(get_paths().models_lock, lk)


# --- descarga de un fichero ---------------------------------------------------------------

def _link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _download_to(client: httpx.Client, url: str, part: Path, expected_size: int,
                 on_bytes: Callable[[int], None], cancel: threading.Event, repo: str) -> None:
    """Descarga ``url`` en ``part`` reanudando donde se quedó."""
    attempt = 0
    while True:
        have = part.stat().st_size if part.exists() else 0
        if expected_size and have > expected_size:
            part.unlink()
            have = 0
        if expected_size and have == expected_size:
            return
        headers = {"Range": f"bytes={have}-"} if have else {}
        try:
            with client.stream("GET", url, headers=headers) as r:
                if r.status_code == 416:  # ya completo
                    return
                _raise_for_status(r, repo)
                if have and r.status_code == 200:  # el servidor ignoró Range: empezar de cero
                    on_bytes(-have)
                    have = 0
                    mode = "wb"
                else:
                    mode = "ab" if have else "wb"
                with open(part, mode) as fh:
                    for b in r.iter_bytes(CHUNK):
                        if cancel.is_set():
                            raise Cancelled("Descarga cancelada (se reanudará donde se quedó)")
                        fh.write(b)
                        on_bytes(len(b))
            if expected_size and part.stat().st_size < expected_size:
                raise httpx.ReadError("Conexión cerrada antes de tiempo")
            return
        except (httpx.TransportError, httpx.RemoteProtocolError) as e:
            attempt += 1
            if attempt > MAX_RETRIES:
                raise DownloadError(f"Falló la descarga tras {MAX_RETRIES} reintentos: {e}") from e
            wait = min(2 ** attempt, 60)
            for _ in range(int(wait * 10)):
                if cancel.is_set():
                    raise Cancelled("Descarga cancelada")
                time.sleep(0.1)


def download_model(model_id: str, progress: Progress | None = None,
                   cancel: threading.Event | None = None, token: str | None = None,
                   refresh: bool = False) -> dict:
    """Descarga (o completa) un modelo del manifiesto y devuelve su entrada de lock.

    Si el modelo ya tiene un commit fijado en el lock se reutiliza (reproducibilidad);
    ``refresh=True`` vuelve a resolver la revisión (acción «Actualizar» del gestor).
    """
    spec = manifest_model(model_id)
    paths = get_paths()
    paths.ensure()
    cancel = cancel or threading.Event()
    progress = progress or Progress(model_id)
    token = token or keychain.get_token()
    repo = spec["repo"]

    lk_entry = read_lock()["models"].get(model_id, {})
    progress.state = "listing"
    progress.message = "Consultando Hugging Face…"
    commit = lk_entry.get("commit") if lk_entry.get("revision_requested") == spec.get("revision", "main") else None
    if refresh or not commit or len(spec.get("revision", "main")) == 40:
        commit = resolve_revision(repo, spec.get("revision", "main"), token)

    remote = [f for f in list_remote_files(repo, commit, token)
              if _match(f.path, spec.get("include"), spec.get("exclude"))]
    if not remote:
        raise DownloadError(f"Ningún fichero de {repo} coincide con el manifiesto.")
    subfolder = (spec.get("subfolder") or "").strip("/")
    dest_root = paths.model_dir(model_id)
    dest_root.mkdir(parents=True, exist_ok=True)

    progress.files_total = len(remote)
    progress.total_bytes = sum(f.size for f in remote)
    progress.done_bytes = 0
    progress.state = "downloading"
    files_entry: dict[str, dict] = {}
    already = dict(lk_entry.get("files", {})) if lk_entry.get("commit") == commit else {}
    if lk_entry.get("status") == "corrupt":
        # Reparación: los ficheros dañados (o todos, si no se sabe cuáles) se vuelven a bajar.
        # Se borra también el blob: es el mismo inodo (enlace duro) que el fichero dañado.
        bad = lk_entry.get("bad_files") or list(already)
        for rel in bad:
            info = already.pop(rel, None) or {}
            (dest_root / rel).unlink(missing_ok=True)
            if info.get("sha256"):
                (paths.blobs / info["sha256"]).unlink(missing_ok=True)

    window: list[tuple[float, int]] = []
    lock = threading.Lock()

    def on_bytes(n: int) -> None:
        with lock:
            progress.done_bytes += n
            now = time.time()
            window.append((now, progress.done_bytes))
            while window and now - window[0][0] > 10:
                window.pop(0)
            if len(window) >= 2 and window[-1][0] > window[0][0]:
                progress.speed_bps = (window[-1][1] - window[0][1]) / (window[-1][0] - window[0][0])

    update_lock_entry(model_id, repo=repo, revision_requested=spec.get("revision", "main"), commit=commit,
                      status="downloading", license=spec.get("license"))

    with _client(token, timeout=120) as client:
        for f in remote:
            if cancel.is_set():
                raise Cancelled("Descarga cancelada")
            rel = f.path[len(subfolder) + 1:] if subfolder and f.path.startswith(subfolder + "/") else f.path
            dest = dest_root / rel
            progress.current_file = rel
            known = already.get(rel)
            # ¿Ya está bajado y verificado?
            if known and dest.exists() and dest.stat().st_size == f.size and \
                    known.get("sha256") == f.sha256 and known.get("git_oid") == f.git_oid:
                on_bytes(f.size)
                files_entry[rel] = known
                progress.files_done += 1
                continue
            url = f"{HF_ENDPOINT}/{repo}/resolve/{commit}/{quote(f.path)}"
            if f.is_lfs:
                blob = paths.blobs / f.sha256
                if blob.exists() and blob.stat().st_size == f.size:
                    on_bytes(f.size)  # deduplicado: ya lo tenía otro modelo
                else:
                    part = paths.blobs / f"{f.sha256}.part"
                    have = part.stat().st_size if part.exists() else 0
                    on_bytes(min(have, f.size))
                    _download_to(client, url, part, f.size, on_bytes, cancel, repo)
                    progress.state = "verifying"
                    progress.message = f"Verificando SHA-256 de {rel}…"
                    digest = sha256_file(part, cancel)
                    progress.state = "downloading"
                    progress.message = ""
                    if digest != f.sha256:
                        part.unlink(missing_ok=True)
                        on_bytes(-f.size)
                        raise DownloadError(f"SHA-256 no coincide en {rel}: se ha borrado y se volverá a descargar al reintentar.")
                    os.replace(part, blob)
                _link_or_copy(blob, dest)
                files_entry[rel] = {"size": f.size, "sha256": f.sha256, "git_oid": f.git_oid}
            else:
                tmp = dest.with_name(dest.name + ".part")
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp.unlink(missing_ok=True)
                _download_to(client, url, tmp, f.size, on_bytes, cancel, repo)
                if f.git_oid and git_blob_sha1(tmp) != f.git_oid:
                    tmp.unlink(missing_ok=True)
                    raise DownloadError(f"La suma de verificación de {rel} no coincide.")
                os.replace(tmp, dest)
                files_entry[rel] = {"size": f.size, "sha256": None, "git_oid": f.git_oid}
            progress.files_done += 1
            # Guardar avance para reanudar sin volver a verificar lo ya hecho
            update_lock_entry(model_id, files={**already, **files_entry})

    entry = {
        "repo": repo,
        "revision_requested": spec.get("revision", "main"),
        "commit": commit,
        "files": files_entry,
        "size_bytes": sum(v["size"] for v in files_entry.values()),
        "license": spec.get("license"),
        "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "status": "ok" if not spec.get("convert") else "needs_prepare",
    }
    write_lock_entry(model_id, entry)
    progress.state = "done"
    progress.message = "Descargado y verificado"
    return entry


def mark_corrupt(model_id: str, bad_files: list[str]) -> None:
    """Marca el modelo como dañado; la próxima descarga repara exactamente esos ficheros."""
    update_lock_entry(model_id, status="corrupt", bad_files=list(bad_files))


def verify_model(model_id: str, cancel: threading.Event | None = None,
                 on_file: Callable[[str], None] | None = None) -> list[str]:
    """Recalcula las sumas de verificación. Devuelve la lista de ficheros con problemas."""
    entry = read_lock()["models"].get(model_id)
    if not entry:
        return ["(modelo no instalado)"]
    root = get_paths().model_dir(model_id)
    bad: list[str] = []
    for rel, info in entry.get("files", {}).items():
        if on_file:
            on_file(rel)
        p = root / rel
        if not p.exists() or p.stat().st_size != info["size"]:
            bad.append(rel)
            continue
        if info.get("sha256"):
            if sha256_file(p, cancel) != info["sha256"]:
                bad.append(rel)
        elif info.get("git_oid") and git_blob_sha1(p) != info["git_oid"]:
            bad.append(rel)
    return bad


def remove_model(model_id: str) -> int:
    """Borra un modelo y los blobs que ya no use ningún otro. Devuelve bytes liberados."""
    paths = get_paths()
    root = paths.model_dir(model_id)
    freed = 0
    if root.exists():
        shutil.rmtree(root)
    write_lock_entry(model_id, None)
    if paths.blobs.exists():
        for b in paths.blobs.iterdir():
            try:
                st = b.stat()
            except OSError:
                continue
            if b.suffix != ".part" and st.st_nlink <= 1:
                freed += st.st_size
                b.unlink()
    return freed
