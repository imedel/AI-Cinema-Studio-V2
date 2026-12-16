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

## Versión 2.0: duración, mejora del texto, exportación y fotograma a fotograma

20. Wan-Video/Wan2.2 — `wan/configs/wan_ti2v_5B.py` (`frame_num=121`, `sample_fps=24`,
    `sample_steps=50`, `sample_guide_scale=5.0`) y `wan/configs` de I2V-A14B (`frame_num=81`,
    `sample_fps=16`, `sample_guide_scale=(3.5, 3.5)`): límites de duración y rangos de pasos/guía.
    `wan/utils/system_prompt.py` (`I2V_A14B_EN_SYS_PROMPT`, `I2V_A14B_EMPTY_EN_SYS_PROMPT`): instrucciones
    oficiales de reescritura de prompts I2V, copiadas en `app/prompts/` (Apache-2.0).
21. ltx-2-mlx `docs/PIPELINES.md` (commit `fb838fb`): `--image inicio.png 0 1.0 --image fin.png last 1.0`
    para fotograma inicial y final, vinculación `guide` para `last`, fuerza 0,7 como valor de Lightricks
    para inicio/final, PSNR medido del primer/último fotograma frente a la imagen (35,7–36,0 / 31,5–32,8 dB),
    `--auto-duration` 1–20 s. README: 193 fotogramas (8 s) requieren 64 GB sin `--low-ram`.
    Instrucciones de mejora `gemma_i2v_system_prompt.txt` y `gemma4_i2v_system_prompt.txt` (MIT).
22. Qwen Team. *Qwen3-VL* — https://github.com/QwenLM/Qwen3-VL · versión MLX 4 bit
    https://huggingface.co/mlx-community/Qwen3-VL-4B-Instruct-4bit (Apache-2.0), ejecutada con
    *mlx-vlm* (Canuma, P.) https://github.com/Blaizzy/mlx-vlm (API 0.8.x: `load`, `apply_chat_template`,
    `generate`).
23. HaCohen, Y. et al., arXiv:2501.00103 (VAE de LTX con compresión 32×32×8) y Wan Team, arXiv:2503.20314
    e informe de Wan2.2 (VAE 16×16×4 + parche 2×2 en TI2V-5B): base de la estimación de tokens latentes
    del aviso de memoria (`controls.memory_risk`).
24. Sullivan, G. J., Ohm, J.-R., Han, W.-J. y Wiegand, T. *Overview of the High Efficiency Video Coding
    (HEVC) Standard.* IEEE TCSVT 22(12), 2012 (≈ 50 % menos de bitrate que H.264 a igual calidad
    subjetiva).
25. FFmpeg — *H.264 Video Encoding Guide* (https://trac.ffmpeg.org/wiki/Encode/H.264): CRF 17–18
    «visualmente sin pérdidas», `-movflags +faststart`; documentación de `palettegen`/`paletteuse`,
    `prores_ks` y VideoToolbox.
26. YouTube Help — *Recommended upload encoding settings* (https://support.google.com/youtube/answer/1722171):
    MP4, H.264, `moov` al principio, 8 Mb/s en 1080p SDR a 24–30 fps. Los tamaños por red social de
    `app/formats.json` (9:16 = 1080×1920, 4:5 = 1080×1350, 1:1 = 1080×1080, 16:9 = 1920×1080, 2:3 en
    Pinterest) son los valores de uso común publicados en los centros de ayuda de cada red; las redes
    los cambian con frecuencia, conviene comprobarlos antes de una campaña.
27. Qwen Team. *Qwen3-TTS* (2026) — https://github.com/QwenLM/Qwen3-TTS · conversiones MLX 8 bit
    `mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit` y `…-VoiceDesign-8bit` (Apache-2.0), ejecutadas con
    *mlx-audio* 0.6.10 (Canuma, P.) https://github.com/Blaizzy/mlx-audio. Clonación por *in-context
    learning* con audio de referencia y su transcripción; `codec_language_id` incluye `spanish`.
28. Radford, A. et al. *Robust Speech Recognition via Large-Scale Weak Supervision* (Whisper), ICML 2023,
    arXiv:2212.04356 · `mlx-community/whisper-large-v3-turbo` (MIT): transcripción con marcas de tiempo.
29. EBU R 128 (2020) *Loudness normalisation and permitted maximum level of audio signals* y filtro
    `loudnorm` de FFmpeg; −16 LUFS integrado como objetivo habitual de plataformas móviles y *podcasts*.
30. Netflix Partner Help Center — *Timed Text Style Guide: General Requirements*: ≤ 42 caracteres por
    línea, máximo 2 líneas, duración 5/6 s a 7 s, ≤ 17 caracteres por segundo (adultos).
31. Reglamento (UE) 2024/1689 (Reglamento de Inteligencia Artificial), art. 50: obligación de
    transparencia para contenidos de audio sintéticos o manipulados (*deep fakes*).
32. Ho, J. y Salimans, T. *Classifier-Free Diffusion Guidance*, arXiv:2207.12598 (2022) y FastVideo
    (Hao AI Lab), destilado DMD2 de FastWan: base de las skills de FastWan (sin guía, 3 pasos: textos
    cortos y una sola acción).
33. Pellegrino, F., Coupé, C. y Marsico, E. *A cross-language perspective on speech information rate*,
    Language 87(3), 2011: velocidad del habla (≈ 2,5 palabras/s) usada para el presupuesto de diálogo.

## Versión 2.2: personajes e idioma de la mejora

34. Lightricks. *LTX-2.5 IC-LoRA Ingredients* — https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients
    (fichero `ltx-2.5-22b-ic-lora-ingredients-0.9.safetensors`): hoja de referencia con los personajes
    sobre fondo negro, primer plano frontal y vistas giradas, sin texto; se aplica con
    `ltx-2-mlx ic-lora --lora … --video-conditioning hoja.png … --loop-still-references` y
    `LTX2_LORA_MODE=unfused` con pesos cuantizados. Lightricks, *How to maintain character consistency
    in AI video* (blog de LTX).
35. ltx-2-mlx `docs/PIPELINES.md` (commit `fb838fb`): `--segment TEXT [LEN]` (*Prompt Relay*, solo en
    `generate`, LEN en fotogramas latentes), `--image RUTA FOTOGRAMA FUERZA` repetible en `ic-lora` y
    `a2v`, `a2v --distilled --audio` (vídeo guiado por audio, el resultado lleva la onda de entrada).
36. Ruiz, N. et al. *DreamBooth: Fine Tuning Text-to-Image Diffusion Models for Subject-Driven
    Generation*, CVPR 2023, arXiv:2208.12242 (3–5 imágenes por sujeto).
37. Li, Z. et al. *PhotoMaker: Customizing Realistic Human Photos via Stacked ID Embedding*, CVPR 2024,
    arXiv:2312.04461 (varias fotos de la misma persona mejoran la fidelidad de identidad).
38. Pech-Pacheco, J. L. et al. *Diatom autofocusing in brightfield microscopy: a comparative study*,
    ICPR 2000, doi:10.1109/ICPR.2000.903548 (nitidez por varianza del laplaciano).
39. Krawetz, N. *Kind of Like That* (Hacker Factor, 2013): *difference hash* (dHash) para detectar
    imágenes casi iguales.
40. Oquab, M. et al. *DINOv2: Learning Robust Visual Features without Supervision*, arXiv:2304.07193
    (2023): similitud coseno de los descriptores CLS para la comprobación de coherencia de personajes.
41. Black Forest Labs. *FLUX.2 [klein] 4B* — https://huggingface.co/black-forest-labs/FLUX.2-klein-4B
    (Apache-2.0, 4 pasos, edición con varias referencias) · *mflux* 0.24.0 (MIT)
    https://github.com/mflux-community/mflux (`mflux-generate-flux2`, `mflux-generate-flux2-edit`).
42. Lightricks, «Prompting for LTX-2» (https://github.com/Lightricks/LTX-2): un párrafo cronológico,
    diálogo entre comillas para la voz nativa; base del encadenado «Primero… Después… Por último…».
43. IETF, RFC 9111 *HTTP Caching* (2022), §4.2.2 «Calculating Heuristic Freshness» y §5.2.2.4 `no-cache`
    — https://www.rfc-editor.org/rfc/rfc9111 · MDN, «HTTP caching: cache busting»
    — https://developer.mozilla.org/en-US/docs/Web/HTTP/Caching#cache_busting. Base de la corrección de la 2.2.1
    (huella de versión en las URL de `app.js`/`styles.css` y revalidación de `/static`).

## Versión 2.3: personaje fiel

44. HaCohen, Y. et al. *LTX-Video: Realtime Video Latent Diffusion*, arXiv:2501.00103 (2024): VAE con
    compresión espacial 32×32 y temporal ×8 (1:192). Base del cálculo de «celdas latentes por cara» del
    asesor (`ascv2/fidelity.py`) y de la recomendación de planos medios o primeros planos.
45. Lightricks. Ficha de *LTX-2.5-22b-IC-LoRA-Ingredients* (secciones *Model Details*, *Control Signal
    Requirements*, *How It Works*, *Recommended Settings*, *Tips*): entrenada a 768×448, 121 fotogramas, 24 fps;
    referencia en bucle ≥ 121 fotogramas; texto en dos partes `Reference sheet: … / Generated video: …`;
    «bigger panels carry over better»; `first_frame_conditioning_p` 0.0 en el entrenamiento.
    Flujo oficial de ComfyUI `LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled.json`
    (https://github.com/Lightricks/ComfyUI-LTXVideo, `example_workflows/2.5/`).
46. ltx-2-mlx (commit `fb838fb`): `ic-lora --help` (`--single-stage`: una pasada a resolución completa con
    la referencia en todos los pasos; `--stage-2-ic-lora`: el refinado conserva la IC-LoRA y la referencia,
    como upstream; por defecto el refinado recarga el modelo limpio y no ve la referencia) y `CLAUDE.md`,
    «Static-scene I2V recipe (preserve identity)» (los modos `generate` usan la imagen como inicio y derivan
    hacia el texto a partir de ~4 s) y «Multi-Anchor I2V» (`--two-stage` respeta las anclas con más
    fidelidad que `--distilled`).

## Versión 2.3.1: hoja sin fugas, vídeos largos y motor en Fotograma a fotograma

47. Lightricks, flujo oficial de ComfyUI `LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled.json`
    (https://github.com/Lightricks/ComfyUI-LTXVideo): transformer **destilado** + Ingredients a fuerza 1,
    muestreador `euler_ancestral_cfg_pp`, CFG 1, 8 pasos destilados (`ManualSigmas`), la hoja repetida como
    vídeo estático con `LTXAddVideoICLoRAGuide` (sin ser el primer fotograma) y `LTXVCropGuides` para quitar
    los tokens de la guía. Ficha de *Ingredients*: texto negativo sugerido «worst quality, inconsistent motion,
    blurry, jittery, distorted»; «other resolutions, much longer clips … are out of distribution».
48. ltx-2-mlx (commit `fb838fb`), `docs/PIPELINES.md` e `ic-lora --help`: `--sampler
    euler_ancestral_cfg_pp` (solo con `--single-stage`, dos pasadas por paso) y `--negative-prompt`;
    `--loop-still-references` («adds reference tokens and can keep the sheet visible longer»); guías
    `--image RUTA ÍNDICE FUERZA guide` con **índices negativos** (antes del fotograma 0); `--auto-duration`
    de 1 a 20 s.
49. Lewis, J. P. (1995). *Fast Normalized Cross-Correlation*. Vision Interface
    (http://scribblethink.org/Work/nvisionInterface/nip.html): correlación cruzada normalizada, base del
    detector de hoja visible (`ascv2/longvideo.py`).
50. Wan-Video, referencia de Wan2.1 FLF2V `wan/first_last_frame2video.py`
    (https://github.com/Wan-Video/Wan2.1): vídeo de condición `[inicio, ceros…, final]` y máscara
    `msk[:, 1:-1] = 0`. ComfyUI `comfy_extras/nodes_wan.py`, nodo `WanFirstLastFrameToVideo`
    (https://github.com/comfyanonymous/ComfyUI), y plantilla oficial *Wan 2.2 14B First-Last Frame to Video*
    con los pesos I2V-A14B de alto y bajo ruido (https://docs.comfy.org/tutorials/video/wan/wan2_2). mlx-video
    (commit `87db56a5`), `mlx_video/models/wan_2/generate.py`: vía I2V-A14B por concatenación de canales
    (máscara de 4 canales + 16 latentes de la VAE de Wan2.1).

## Versión 2.3.2: identidad del personaje en Animar imagen

51. Lightricks, ficha de *LTX-2.5-22b-IC-LoRA-Ingredients*
    (https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients), apartado *Training*: 768×448,
    121 fotogramas, 24 fps, rango 128, `reference_downscale_factor 1` y **`first_frame_conditioning_p 0.0`**
    (sin condicionar el primer fotograma). *Tips*: la hoja con «each character as a face close-up + body
    turnaround … one clean location panel … black background, no text»; «bigger panels carry over better»;
    ante la deriva de identidad, «a clean, front-facing close-up and full turnaround».
52. Lightricks, `LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled.json` (ComfyUI-LTXVideo):
    `LTXICLoRALoaderModelOnly` con **`strength_model 1.3`**; hoja redimensionada al lado corto de 544;
    `LTXAddVideoICLoRAGuide` con *bypass* activado (la hoja no es el primer fotograma) y sin imagen de inicio.
    README de ComfyUI-LTXVideo: «Describe each element in the prompt by its place on the sheet».
53. Zhong, Y., Deng, W., Hu, J., Zhao, D., Li, X. y Wen, D. (2021). *SFace: Sigmoid-Constrained Hypersphere
    Loss for Robust Face Recognition*. IEEE Transactions on Image Processing 30:2587–2598
    (https://doi.org/10.1109/TIP.2021.3056222). Modelo ONNX de OpenCV Zoo
    (https://huggingface.co/opencv/face_recognition_sface, Apache 2.0); umbral de coseno **0,363** para
    «misma persona» (tutorial de `FaceRecognizerSF` de OpenCV y `opencv_zoo/models/face_recognition_sface`).
54. Wu, W., Peng, H. y Yu, S. (2023). *YuNet: A Tiny Millisecond-level Face Detector*. Machine Intelligence
    Research 20(5):656–665 (https://doi.org/10.1007/s11633-023-1423-y). Modelo ONNX de OpenCV Zoo
    (https://huggingface.co/opencv/face_detection_yunet, MIT); `cv2.FaceDetectorYN`.
55. Henschel, R. et al. (2024). *StreamingT2V: Consistent, Dynamic, and Extendable Long Video Generation
    from Text*. arXiv:2403.14773 (https://arxiv.org/abs/2403.14773): al alargar un vídeo condicionando cada
    trozo solo con los últimos fotogramas se acumulan cambios de aspecto; un ancla de apariencia lo evita.
    Base del relevo por la cara más parecida (la hoja completa en cada tramo hace de ancla).
