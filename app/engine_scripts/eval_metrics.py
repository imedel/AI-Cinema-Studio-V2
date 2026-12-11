"""Métricas objetivas de la Etapa 5 (entorno ``envs/eval``).

Inspiradas en VBench (Huang et al., CVPR 2024) y VBench++ (evaluación I2V):

* Fidelidad a la imagen de entrada (I2V): similitud coseno entre la imagen y los
  fotogramas 1, N/2 y N con DINOv2 (``fidelity_dino``) y CLIP (``fidelity_clip``).
* Consistencia del sujeto (VBench «Subject Consistency», DINO) y del fondo
  («Background Consistency», CLIP): media de ½·(cos(f₁,fₜ)+cos(fₜ₋₁,fₜ)).
* Parpadeo temporal («Temporal Flickering»): (255 − MAE entre fotogramas consecutivos)/255.
* Suavidad del movimiento («Motion Smoothness»): VBench interpola con AMT; aquí se usa
  una aproximación sin modelo: error del fotograma t frente a la media de t−1 y t+1.
* Grado de movimiento («Dynamic Degree»): VBench usa RAFT; aquí flujo óptico de
  Farnebäck (OpenCV) con el mismo criterio: media del 5 % de mayores magnitudes por
  par y umbral 6·(lado_corto/256); el vídeo es «dinámico» si lo supera en
  ≥ round(4·N/16) pares. Evita premiar vídeos casi estáticos.

Entrada: JSON por stdin [{"id", "video", "image"}]; salida: JSON {id: métricas}.
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np


def read_frames(path: str) -> np.ndarray:
    import imageio.v3 as iio

    # imageio elige el lector disponible (pyav o imageio-ffmpeg)
    return np.stack(list(iio.imiter(path)))[..., :3]


def cosine(a, b) -> float:
    a = a / (np.linalg.norm(a) + 1e-8)
    b = b / (np.linalg.norm(b) + 1e-8)
    return float((a * b).sum())


class Embedder:
    def __init__(self, dino_dir: str | None, clip_dir: str | None):
        import torch

        self.torch = torch
        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.dino = self.clip = None
        if dino_dir:
            from transformers import AutoImageProcessor, AutoModel

            self.dino_proc = AutoImageProcessor.from_pretrained(dino_dir)
            self.dino = AutoModel.from_pretrained(dino_dir).to(self.device).eval()
        if clip_dir:
            from transformers import CLIPImageProcessor, CLIPModel

            self.clip_proc = CLIPImageProcessor.from_pretrained(clip_dir)
            self.clip = CLIPModel.from_pretrained(clip_dir).to(self.device).eval()

    def dino_feats(self, images: list) -> np.ndarray | None:
        if self.dino is None:
            return None
        out = []
        with self.torch.no_grad():
            for i in range(0, len(images), 16):
                inp = self.dino_proc(images=images[i:i + 16], return_tensors="pt").to(self.device)
                out.append(self.dino(**inp).last_hidden_state[:, 0].float().cpu().numpy())
        return np.concatenate(out)

    def clip_feats(self, images: list) -> np.ndarray | None:
        if self.clip is None:
            return None
        out = []
        with self.torch.no_grad():
            for i in range(0, len(images), 16):
                inp = self.clip_proc(images=images[i:i + 16], return_tensors="pt").to(self.device)
                feats = self.clip.get_image_features(**inp)
                # transformers ≥ 5 devuelve BaseModelOutputWithPooling (pooler_output ya proyectado);
                # versiones anteriores, directamente el tensor.
                if not self.torch.is_tensor(feats):
                    feats = feats.pooler_output
                out.append(feats.float().cpu().numpy())
        return np.concatenate(out)


def consistency(feats: np.ndarray) -> float:
    if feats is None or len(feats) < 2:
        return float("nan")
    s = [0.5 * (cosine(feats[0], feats[t]) + cosine(feats[t - 1], feats[t])) for t in range(1, len(feats))]
    return float(np.mean(s))


def flicker(frames: np.ndarray) -> float:
    # Par a par para no duplicar en memoria vídeos largos en float32.
    mae = [np.abs(frames[t].astype(np.float32) - frames[t - 1].astype(np.float32)).mean()
           for t in range(1, len(frames))]
    return float((255.0 - np.mean(mae)) / 255.0) if mae else float("nan")


def smoothness(frames: np.ndarray) -> float:
    if len(frames) < 3:
        return float("nan")
    mae = []
    for t in range(1, len(frames) - 1):
        pred = 0.5 * (frames[t - 1].astype(np.float32) + frames[t + 1].astype(np.float32))
        mae.append(np.abs(pred - frames[t].astype(np.float32)).mean())
    return float((255.0 - np.mean(mae)) / 255.0)


def dynamic_degree(frames: np.ndarray) -> dict:
    import cv2

    h, w = frames.shape[1:3]
    scale = 256.0 / min(h, w)
    size = (max(int(w * scale), 1), max(int(h * scale), 1))
    gray = [cv2.cvtColor(cv2.resize(f, size, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY) for f in frames]
    tops, means = [], []
    for a, b in zip(gray[:-1], gray[1:]):
        flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        mag = np.linalg.norm(flow, axis=-1).ravel()
        k = max(int(len(mag) * 0.05), 1)
        tops.append(float(np.sort(mag)[-k:].mean()))
        means.append(float(mag.mean()))
    thres = 6.0 * (min(size) / 256.0)
    count_needed = round(4 * (len(frames) / 16.0))
    n_over = sum(1 for t in tops if t > thres)
    return {"mean_flow": float(np.mean(means)) if means else 0.0,
            "top5_flow": float(np.mean(tops)) if tops else 0.0,
            "pairs_over_threshold": n_over, "pairs_needed": count_needed,
            "is_dynamic": bool(n_over >= max(count_needed, 1))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dino", default=None)
    ap.add_argument("--clip", default=None)
    ap.add_argument("--max-frames", type=int, default=48)
    a = ap.parse_args()
    items = json.loads(sys.stdin.read())
    from PIL import Image

    emb = Embedder(a.dino, a.clip) if (a.dino or a.clip) else None
    results = {}
    for n, it in enumerate(items, 1):
        try:
            frames_all = read_frames(it["video"])
            frames = frames_all
            if a.max_frames and len(frames_all) > a.max_frames:
                idx = np.linspace(0, len(frames_all) - 1, a.max_frames).round().astype(int)
                frames = frames_all[idx]
            m: dict = {"n_frames": int(len(frames_all)),
                       "temporal_flickering": flicker(frames_all),
                       "motion_smoothness_approx": smoothness(frames_all),
                       "dynamic_degree": dynamic_degree(frames_all)}
            if emb is not None:
                img = Image.open(it["image"]).convert("RGB")
                pil = [Image.fromarray(f) for f in frames]
                key = [Image.fromarray(frames_all[i]) for i in (0, len(frames_all) // 2, len(frames_all) - 1)]
                d_img, d_key, d_all = emb.dino_feats([img]), emb.dino_feats(key), emb.dino_feats(pil)
                c_img, c_key, c_all = emb.clip_feats([img]), emb.clip_feats(key), emb.clip_feats(pil)
                if d_img is not None:
                    fid = [cosine(d_img[0], k) for k in d_key]
                    m["fidelity_dino"] = {"first": fid[0], "middle": fid[1], "last": fid[2], "mean": float(np.mean(fid))}
                    m["subject_consistency"] = consistency(d_all)
                if c_img is not None:
                    fid = [cosine(c_img[0], k) for k in c_key]
                    m["fidelity_clip"] = {"first": fid[0], "middle": fid[1], "last": fid[2], "mean": float(np.mean(fid))}
                    m["background_consistency"] = consistency(c_all)
            results[it["id"]] = m
        except Exception as e:  # una métrica fallida no detiene la evaluación
            results[it["id"]] = {"error": str(e)[:300]}
        print(json.dumps({"progress": n, "total": len(items)}), file=sys.stderr, flush=True)
    print(json.dumps(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
