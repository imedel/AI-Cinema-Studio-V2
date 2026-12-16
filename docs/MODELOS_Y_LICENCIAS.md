# Modelos y licencias

Fuente de verdad: `app/models.json`. Al descargar, la revisión se resuelve a un **commit** concreto
que queda registrado en `models/models.lock.json` junto con el SHA-256 de cada archivo.

## Modelos

| id | Repositorio Hugging Face | Tamaño | Motor | Licencia | Paquete |
|---|---|---|---|---|---|
| fastwan-5b | `lBroth/FastWan2.2-TI2V-5B-MLX` | 24,2 GB | fastwan | Apache 2.0 | Básico |
| wan5b-q4 | `SceneWorks/wan2.2-ti2v-5b-mlx` (carpeta `q4`) | 17,1 GB | wan5b | Apache 2.0 | Básico |
| wan5b-q8 | `Anes1032/Wan2.2-TI2V-5B-mlx-q8` | 19,6 GB | wan5b | Apache 2.0 | Recomendado |
| ltx25-q8 | `dgrauet/ltx-2.5-mlx-q8` (*acceso restringido*) | 74,7 GB | ltx | LTX-2 Community | Recomendado |
| wan14b-q4 | `SceneWorks/wan2.2-i2v-a14b-mlx` (carpeta `q4`) | 28,6 GB | wan14b | Apache 2.0 | Completo |
| ltx23-q4 | `dgrauet/ltx-2.3-mlx-q4` | 20,7 GB | ltx (respaldo) | LTX-2 Community | Completo |
| umt5-tokenizer | `google/umt5-xxl` (solo ficheros del tokenizador) | 0,02 GB | tokenizador de texto de todos los Wan | Apache 2.0 | automático |
| gemma3-12b-4bit | `mlx-community/gemma-3-12b-it-4bit` | 8,1 GB | codificador de texto de LTX-2.3 | Gemma | Completo |
| wan5b-q4-conv | `Wan-AI/Wan2.2-TI2V-5B` → conversión local q4 | 34,2 GB descarga | wan5b (respaldo) | Apache 2.0 | oculto |
| prompt-llm | `mlx-community/Qwen3-4B-Instruct-2507-4bit` | 2,3 GB | mejora de prompt | Apache 2.0 | opcional |
| prompt-vlm | `mlx-community/Qwen3-VL-4B-Instruct-4bit` | 3,1 GB | mejora de prompt **mirando la foto** (2.0) | Apache 2.0 | opcional (con «mejora del texto» en el asistente o desde el Estudio) |
| eval-dinov2 | `facebook/dinov2-small` | 0,09 GB | métricas | Apache 2.0 | se baja al evaluar |
| eval-clip | `openai/clip-vit-base-patch32` | 0,61 GB | métricas | MIT | se baja al evaluar |
| face-yunet | `opencv/face_detection_yunet` (`face_detection_yunet_2023mar.onnx`) | 0,0002 GB | detector de caras de la identidad facial (2.3.2) | MIT | con face-sface |
| face-sface | `opencv/face_recognition_sface` (`face_recognition_sface_2021dec.onnx`) | 0,039 GB | identidad facial: verificar fotos del avatar, vigilar la cara, relevo entre tramos (2.3.2) | Apache 2.0 | opcional (Gestor de modelos, Avatares) |
| tts-clone | `mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit` | 3,1 GB | clonar voces y narrar (2.1) | Apache 2.0 | opcional (pestaña Voces) |
| tts-design | `mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit` | 3,1 GB | voces predefinidas y diseñadas (2.1) | Apache 2.0 | opcional (pestaña Voces) |
| flux2-klein-4b | `black-forest-labs/FLUX.2-klein-4B` (formato diffusers) | 15,9 GB (≈ 8,6 GB en memoria a 8 bits) | crear y completar imágenes de personajes; colocarlos en los fotogramas (2.2) | Apache 2.0 | opcional (Personajes) |
| ltx25-ingredients | `Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients` (*acceso restringido*) | 1,31 GB | identidad de personajes con hoja de referencia, solo con LTX-2.5 q8 (2.2) | LTX-2 Community | opcional (Personajes) |
| stt-whisper | `mlx-community/whisper-large-v3-turbo` | 1,6 GB | transcripción y subtítulos automáticos (2.1) | MIT | opcional (pestaña Voces) |

Totales aproximados (sin entornos): **Básico ≈ 41 GB · Recomendado ≈ 136 GB · Completo ≈ 193 GB**.
Los entornos de Python (MLX, PyTorch para métricas) suman ≈ 5–8 GB más.

## Licencias (resumen, no es asesoramiento legal)

- **Apache 2.0** (Wan 2.2, FastWan, umT5, DINOv2, Qwen3, FLUX.2 [klein] 4B): uso comercial permitido; conservar avisos al
  redistribuir pesos.
- **LTX-2.x Community License** (Lightricks): gratuita, también comercial, para personas/empresas con
  **< 10 M$ de ingresos anuales**; por encima, licencia de pago. Incluye una política de usos
  prohibidos. Los repositorios de LTX-2.5 exigen aceptar las condiciones en Hugging Face y un token.
- **Gemma Terms of Use**: uso comercial permitido aceptando la política de uso prohibido de Google.
- **MIT** (CLIP de OpenAI): solo para métricas. **Whisper** (OpenAI, MIT): transcripción.
- **Voces clonadas**: solo con permiso de la persona. El Reglamento europeo de IA (UE 2024/1689, art. 50)
  obliga a indicar que un audio es sintético al publicarlo; ASCV2 pide confirmarlo al clonar.
- **Personajes**: si un personaje es una persona real, solo con su permiso (derecho a la propia imagen);
  ASCV2 exige marcarlo antes de aceptar fotos. Un vídeo con personas reales generado por IA también es
  un contenido manipulado a efectos del art. 50 del Reglamento de IA y debe indicarse al publicarlo.

El asistente muestra estos resúmenes con enlace al texto completo y registra la aceptación en
`config.json` (`licenses_accepted`) antes de descargar.

## Código de terceros (fijado por commit)

| Paquete | Uso | Commit / versión | Licencia |
|---|---|---|---|
| mlx-video (Blaizzy) | inferencia y conversión Wan 2.2 en MLX | `87db56a51758fefb748a359b90a5283bb8ba4837` | MIT |
| ltx-2-mlx (dgrauet) | inferencia LTX-2.x en MLX | `fb838fbdde30b8f93b6bdf27099528946181c524` (v0.18.0) | MIT |
| mlx-vlm (Blaizzy) | modelo de visión para mejorar el texto | 0.8.4 (lock del entorno `enhance`) | MIT |
| mlx-audio (Blaizzy) | voz: Qwen3-TTS y Whisper | 0.6.10 (lock del entorno `tts`) | MIT |
| mflux (Filip Strand y comunidad) | FLUX.2 [klein] en MLX: retratos, vistas y edición con referencias (2.2) | 0.24.0 (lock del entorno `image`) | MIT |
| MLX (Apple) | framework | 0.32.5 (lock) | MIT |
| uv (Astral) | gestor de entornos | 0.11.32 (SHA-256 verificado) | MIT / Apache 2.0 |
| python-build-standalone | Python 3.12 portátil | vía uv | MPL 2.0 / PSF |
