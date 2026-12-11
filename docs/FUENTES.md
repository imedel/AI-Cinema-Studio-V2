# Fuentes y base científica

## Modelos de generación

1. Wan Team (Alibaba). *Wan: Open and Advanced Large-Scale Video Generative Models.* arXiv:2503.20314,
   2025. Código y pesos Wan 2.2 (TI2V-5B con VAE 16×16×4; I2V-A14B MoE de dos expertos):
   https://github.com/Wan-Video/Wan2.2 · https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B
2. HaCohen, Y. et al. (Lightricks). *LTX-Video: Realtime Video Latent Diffusion.* arXiv:2501.00103,
   2024. LTX-2 (vídeo + audio): https://github.com/Lightricks/LTX-2
3. FastVideo / FastWan (Hao AI Lab, UCSD): destilación de pocos pasos de Wan 2.2.
   https://github.com/hao-ai-lab/FastVideo · Zhang, P. et al. *VSA: Faster Video Diffusion with
   Trainable Sparse Attention.* arXiv:2505.13389, 2025.
4. Yin, T. et al. *One-step Diffusion with Distribution Matching Distillation* (DMD). CVPR 2024,
   arXiv:2311.18828 · *Improved Distribution Matching Distillation for Fast Image Synthesis* (DMD2).
   NeurIPS 2024, arXiv:2405.14867. Base del muestreo de 3 pasos con re-ruido de `fastwan_dmd.py`.
5. Lipman, Y. et al. *Flow Matching for Generative Modeling.* ICLR 2023, arXiv:2210.02747 · Liu, X.
   et al. *Flow Straight and Fast: Rectified Flow.* ICLR 2023, arXiv:2209.03003. (Wan y LTX usan
   *flow matching*: el modelo predice la velocidad v y x₀ = xₜ − σ·v.)

## Ejecución en Apple Silicon

6. Apple ML Research. *MLX: An array framework for Apple silicon.* https://github.com/ml-explore/mlx
   (memoria unificada; `iogpu.wired_limit_mb` documentado en https://github.com/ml-explore/mlx-lm
   para modelos grandes).
7. Canuma, P. *mlx-video* — https://github.com/Blaizzy/mlx-video (commit
   `87db56a51758fefb748a359b90a5283bb8ba4837`, revisado: argumentos de `wan_2.generate`/`convert`,
   planificadores euler/dpm++/unipc, múltiplos de resolución).
8. Grauet, D. *ltx-2-mlx* — https://github.com/dgrauet/ltx-2-mlx (v0.18.0, commit
   `fb838fbdde30b8f93b6bdf27099528946181c524`, revisado: modos `--distilled/--two-stage`,
   `--low-ram`, `--image RUTA FOTOGRAMA FUERZA`, múltiplos de 64 en dos etapas, fotogramas 8k+1).

## Evaluación

9. Huang, Z. et al. *VBench: Comprehensive Benchmark Suite for Video Generative Models.* CVPR 2024,
   arXiv:2311.17982. Definiciones de *Subject/Background Consistency, Temporal Flickering, Motion
   Smoothness, Dynamic Degree*. https://github.com/Vchitect/VBench
10. Huang, Z. et al. *VBench++: Comprehensive and Versatile Benchmark Suite for Video Generative
    Models.* arXiv:2411.13503, 2024 (dimensiones Image-to-Video: consistencia con la imagen).
11. Oquab, M. et al. *DINOv2: Learning Robust Visual Features without Supervision.* TMLR 2024,
    arXiv:2304.07193.
12. Radford, A. et al. *Learning Transferable Visual Models From Natural Language Supervision* (CLIP).
    ICML 2021, arXiv:2103.00020.
13. Teed, Z. y Deng, J. *RAFT: Recurrent All-Pairs Field Transforms for Optical Flow.* ECCV 2020,
    arXiv:2003.12039 (usado por VBench; aquí sustituido por Farnebäck).
14. Farnebäck, G. *Two-Frame Motion Estimation Based on Polynomial Expansion.* SCIA 2003, LNCS 2749.
15. Li, Z. et al. *AMT: All-Pairs Multi-Field Transforms for Efficient Frame Interpolation.* CVPR 2023,
    arXiv:2304.09790 (usado por VBench para suavidad; aquí aproximado).
16. Evaluación humana ciega con escala de 1–5 (MOS, *Mean Opinion Score*): ITU-T Rec. P.910,
    *Subjective video quality assessment methods for multimedia applications*, 2023.

## Infraestructura

17. Astral. *uv* — https://github.com/astral-sh/uv (lockfiles reproducibles, Python gestionado).
18. *python-build-standalone* — https://github.com/astral-sh/python-build-standalone (Python
    relocalizable usado en el disco externo).
19. Hugging Face Hub API — https://huggingface.co/docs/hub/api (resolución de revisión a commit,
    árbol con `lfs.oid` = SHA-256 por archivo).
