"""Identidad facial (ASCV2 2.3.2, entorno ``envs/eval``): detectar caras, recortarlas y compararlas.

* **Detector:** YuNet (Wu, Peng y Yu, 2023, «YuNet: A tiny millisecond-level face detector», Machine
  Intelligence Research 20(5):656–665; MIT). Detecta caras de unos 10 a 300 px, con 5 puntos (ojos,
  nariz, comisuras). OpenCV ``cv2.FaceDetectorYN``.
* **Reconocimiento:** SFace (Zhong et al., 2021, «SFace: Sigmoid-Constrained Hypersphere Loss for Robust
  Face Recognition», IEEE TIP 30:2587–2598; Apache 2.0). Vector de 128 valores por cara alineada a
  112×112. OpenCV ``cv2.FaceRecognizerSF``. Umbral de «misma persona»: similitud coseno ≥ 0,363 (el de
  OpenCV para SFace: tutorial de ``FaceRecognizerSF`` y ``opencv_zoo``).

Operaciones (JSON por stdin, una línea JSON de salida):

``{"op": "images", "images": [rutas], "refs": [rutas]}``
    Por imagen: caras encontradas, la mayor (caja, alto en px, confianza) y su parecido con las
    referencias (máximo y media de la similitud coseno). Sin ``refs``, solo la detección.
``{"op": "crop", "image": ruta, "out": ruta, "aspect": ancho/alto, "expand": 2.3}``
    Recorta la cara mayor con su pelo y cuello (la caja de YuNet va de cejas a barbilla) y la guarda.
``{"op": "video", "video": ruta, "fps": 24, "refs": {"Nombre": [rutas]}, "per_s": 2, "max": 60,
   "tail": 0}``
    Por personaje y por instante muestreado: el mejor parecido entre las caras del fotograma, el alto
    de esa cara y si se detectó alguna. ``tail`` > 0 analiza además los ``tail`` últimos fotogramas
    uno a uno (para elegir el fotograma de relevo entre tramos).
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np

SAME_ID_COS = 0.363  # OpenCV, FaceRecognizerSF (SFace): coseno ≥ 0,363 → misma persona
DET_SIZES = (640, 320, 1024)  # escalas de búsqueda (YuNet ve caras de ~10 a ~300 px)


def _cv2():
    import cv2

    return cv2


class FaceID:
    def __init__(self, yunet: str, sface: str, score: float = 0.8):
        cv2 = _cv2()
        self.cv2 = cv2
        self.det = cv2.FaceDetectorYN.create(yunet, "", (320, 320), score, 0.3, 5000)
        self.rec = cv2.FaceRecognizerSF.create(sface, "")

    # -- detección ---------------------------------------------------------------------------------
    def detect(self, img: np.ndarray, sizes=DET_SIZES) -> list[dict]:
        """Caras de la imagen BGR en coordenadas de la imagen original (la mayor primero)."""
        h, w = img.shape[:2]
        for s in sizes:
            k = s / max(h, w)
            im = img if abs(k - 1.0) < 1e-6 else self.cv2.resize(
                img, (max(1, int(round(w * k))), max(1, int(round(h * k)))),
                interpolation=self.cv2.INTER_AREA if k < 1 else self.cv2.INTER_CUBIC)
            self.det.setInputSize((im.shape[1], im.shape[0]))
            _, faces = self.det.detect(im)
            if faces is not None and len(faces):
                out = []
                for f in faces:
                    row = f.copy()
                    row[:14] = row[:14] / k
                    out.append({"row": row, "box": [float(x) for x in row[:4]], "score": float(row[14])})
                out.sort(key=lambda d: d["box"][2] * d["box"][3], reverse=True)
                return out
        return []

    def embed(self, img: np.ndarray, face: dict) -> np.ndarray:
        crop = self.rec.alignCrop(img, face["row"])
        v = self.rec.feature(crop).reshape(-1).astype(np.float32)
        return v / (np.linalg.norm(v) + 1e-8)


def cos_max(v: np.ndarray, refs: np.ndarray) -> tuple[float, float]:
    if refs.size == 0:
        return float("nan"), float("nan")
    s = refs @ v
    return float(s.max()), float(s.mean())


def read_bgr(path: str) -> np.ndarray:
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        rgb = np.asarray(ImageOps.exif_transpose(im).convert("RGB"))
    return rgb[:, :, ::-1].copy()


def ref_matrix(fid: FaceID, paths: list[str]) -> tuple[np.ndarray, list[dict]]:
    vecs, info = [], []
    for p in paths:
        img = read_bgr(p)
        faces = fid.detect(img)
        if faces:
            vecs.append(fid.embed(img, faces[0]))
        info.append({"path": p, "faces": len(faces)})
    return (np.stack(vecs) if vecs else np.zeros((0, 128), np.float32)), info


def op_images(fid: FaceID, job: dict) -> dict:
    refs, ref_info = ref_matrix(fid, job.get("refs") or [])
    out = []
    for p in job["images"]:
        img = read_bgr(p)
        faces = fid.detect(img)
        d = {"path": p, "faces": len(faces), "width": img.shape[1], "height": img.shape[0]}
        if faces:
            f = faces[0]
            d.update(box=[round(x, 1) for x in f["box"]], face_h=round(f["box"][3], 1), score=round(f["score"], 3))
            if refs.size:
                mx, mean = cos_max(fid.embed(img, f), refs)
                d.update(sim=round(mx, 4), sim_mean=round(mean, 4), same=mx >= SAME_ID_COS)
        out.append(d)
    return {"images": out, "refs_with_face": int(refs.shape[0]), "refs": ref_info, "threshold": SAME_ID_COS}


def crop_box(box: list[float], img_w: int, img_h: int, aspect: float, expand: float) -> tuple[int, int, int, int]:
    """Caja de recorte con la proporción ``aspect`` (ancho/alto) alrededor de la cara.

    La caja de YuNet va de las cejas a la barbilla: se toma ``expand`` veces su alto (pelo y cuello) y
    se centra un poco por encima del centro de la cara (la frente y el pelo ocupan más que el cuello).
    """
    x, y, w, h = box
    ch = min(img_h, expand * h)
    cw = ch * aspect
    if cw > img_w:
        cw = img_w
        ch = cw / aspect
    cx, cy = x + w / 2, y + h / 2 - 0.08 * ch
    x0 = int(round(min(max(0, cx - cw / 2), img_w - cw)))
    y0 = int(round(min(max(0, cy - ch / 2), img_h - ch)))
    return x0, y0, int(round(cw)), int(round(ch))


def op_crop(fid: FaceID, job: dict) -> dict:
    from PIL import Image

    img = read_bgr(job["image"])
    faces = fid.detect(img)
    if not faces:
        return {"ok": False, "reason": "sin cara"}
    h, w = img.shape[:2]
    x0, y0, cw, ch = crop_box(faces[0]["box"], w, h, float(job.get("aspect") or 0.75), float(job.get("expand") or 2.3))
    Image.fromarray(img[y0:y0 + ch, x0:x0 + cw, ::-1]).save(job["out"])
    return {"ok": True, "box": [x0, y0, cw, ch], "face": [round(v, 1) for v in faces[0]["box"]],
            "face_h": round(faces[0]["box"][3], 1)}


def read_video(path: str) -> list[np.ndarray]:
    cv2 = _cv2()
    cap = cv2.VideoCapture(path)
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(fr)
    cap.release()
    return frames


def frame_scores(fid: FaceID, img: np.ndarray, refs: dict[str, np.ndarray]) -> dict:
    # Fotogramas de vídeo: caras pequeñas → tamaño completo y el doble (YuNet empieza en ~10 px)
    faces = fid.detect(img, sizes=(max(img.shape[:2]), 2 * max(img.shape[:2])))
    vecs = [(f, fid.embed(img, f)) for f in faces[:6]]
    res = {}
    for name, R in refs.items():
        best = None
        for f, v in vecs:
            s = cos_max(v, R)[0] if R.size else float("nan")
            if best is None or s > best[0]:
                best = (s, f["box"][3])
        res[name] = {"sim": None if best is None else round(best[0], 4),
                     "face_h": None if best is None else round(best[1], 1)}
    return {"faces": len(faces), "per": res}


def op_video(fid: FaceID, job: dict) -> dict:
    frames = read_video(job["video"])
    n = len(frames)
    fps = float(job.get("fps") or 24)
    refs = {name: ref_matrix(fid, paths)[0] for name, paths in (job.get("refs") or {}).items()}
    step = max(1, int(round(fps / float(job.get("per_s") or 2))))
    idx = list(range(0, n, step))[: int(job.get("max") or 60)]
    if n and (not idx or idx[-1] != n - 1):
        idx.append(n - 1)
    samples = [{"i": i, "t": round(i / fps, 2), **frame_scores(fid, frames[i], refs)} for i in idx]
    tail = []
    for i in range(max(0, n - int(job.get("tail") or 0)), n) if job.get("tail") else []:
        tail.append({"i": i, **frame_scores(fid, frames[i], refs)})
    chars = {}
    for name, R in refs.items():
        sims = [s["per"][name]["sim"] for s in samples if s["per"][name]["sim"] is not None]
        hs = [s["per"][name]["face_h"] for s in samples if s["per"][name]["face_h"] is not None]
        low = [s["t"] for s in samples if s["per"][name]["sim"] is not None and s["per"][name]["sim"] < SAME_ID_COS]
        chars[name] = {
            "refs_with_face": int(R.shape[0]),
            "samples": len(samples), "with_face": len(sims),
            "median": round(float(np.median(sims)), 4) if sims else None,
            "p10": round(float(np.percentile(sims, 10)), 4) if sims else None,
            "min": round(float(min(sims)), 4) if sims else None,
            "face_h_median": round(float(np.median(hs)), 1) if hs else None,
            "low_times": low[:20],
            "curve": [[s["t"], s["per"][name]["sim"]] for s in samples],
        }
    return {"frames": n, "fps": fps, "threshold": SAME_ID_COS, "characters": chars, "tail": tail,
            "height": int(frames[0].shape[0]) if frames else None}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--yunet", required=True)
    ap.add_argument("--sface", required=True)
    a = ap.parse_args()
    job = json.loads(sys.stdin.read())
    fid = FaceID(a.yunet, a.sface)
    op = job.get("op")
    res = {"images": op_images, "crop": op_crop, "video": op_video}[op](fid, job)
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
