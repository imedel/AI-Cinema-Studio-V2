# Revisión de modelos (13 de noviembre a 13 de diciembre de 2026)

Esta revisión se hizo para la versión 2.1. Responde a dos preguntas:

1. ¿Ha salido en el último mes algún modelo de **imagen → vídeo** con muy buenos resultados que funcione con la arquitectura de ASCV2? Esa arquitectura es MLX en un Mac M4 Pro de 24 GB, con los paquetes `mlx-video` y `ltx-2-mlx`.
2. ¿Qué modelo de **voz** (texto a voz con clonación) en MLX sirve para la nueva pestaña «Voces»?

Fuentes: búsquedas en el Hub de Hugging Face (ordenadas por fecha y por tendencia), los historiales de `Blaizzy/mlx-video` y `dgrauet/ltx-2-mlx`, y las fichas de los modelos. Las fechas son de las fichas de Hugging Face y de los commits.

## 1. Vídeo: candidatos del último mes

| Modelo | Fecha | Licencia | ¿Encaja en ASCV2 (MLX, 24 GB)? | Decisión |
|---|---|---|---|---|
| **LongCat-Video-Avatar-1.6** (Meituan). Avatar que habla: foto + audio + texto → vídeo con sincronía labial | Ficha oficial actualizada el 13-11-2026; conversiones MLX q4/q8/bf16 de `mlx-community` el 24-11-2026 | MIT | **Parcialmente.** Usa su propio programa MLX (`xocialize/longcat-avatar-mlx`), no `mlx-video` ni `ltx-2-mlx`. El DiT en q4 cabe, pero su codificador umT5 en bf16 ocupa unos 11 GB y deja poco margen en 24 GB. Oficialmente solo admite inglés y chino. | **Candidato para la Fase 3**: con la narración de la 2.1 sería «la foto habla». No se integra aún: no está probado en 24 GB y no admite español. |
| **Adaptadores LoRA oficiales de LTX-2.5**: *Cinemagraph* (movimiento selectivo), *Slow-Motion-Control*, *Refine-Details*, *Restore* | Fichas publicadas o actualizadas el 26-11-2026 | Licencia de LTX-2.5, de acceso restringido | **Sí, en principio.** `ltx-2-mlx` aplica LoRA, incluso con `--low-ram` (commits #235 y #213). | **Candidato.** Antes hay que subir `ltx-2-mlx` de la versión fijada a una posterior, que cambia cómo se pasa `--image` (commit #251, 25-11-2026, cambio incompatible). Se deja para una versión con pruebas en el Mac. |
| `ltx-2-mlx`, mejoras del 25-11 al 03-12-2026 (IC-LoRA, CFG++, varias correcciones) | 25-11 a 03-12-2026 | Apache-2.0 | Sí | ASCV2 mantiene fijada la revisión probada. Las mejoras se adoptarán junto con los LoRA anteriores. |
| **MiniMax-H3** (33 000 M de parámetros, audio y vídeo) | Pesos publicados el 03-08-2026 (no es del último mes); actualizado el 24-11 | MiniMax H3 Community: no es de código abierto y, según PC Watch y RITS, **excluye la UE** | **No.** Es demasiado grande para 24 GB, no tiene versión MLX oficial y su licencia plantea problemas en España. | Descartado. |
| **PAN2** (IFM, «modelo del mundo», 29 000 M de parámetros) | 01-12-2026 | Apache-2.0 | **No.** Solo existe para diffusers/CUDA y es demasiado grande. | Descartado. |
| `Vidu-S3`, `hyperflow-h3-flash`, `Pika-H3-Flex` | Noviembre y diciembre de 2026 | «other» | No: son derivados de MiniMax-H3 o no tienen pesos para MLX. | Descartados. |
| `Blaizzy/mlx-video` | Último commit: 13-05-2026 | MIT | Sin modelos nuevos | Sin cambios. |

**Conclusión:** en el último mes no ha salido ningún modelo base de imagen → vídeo que mejore claramente a Wan 2.2 o LTX-2.5 y que funcione en un Mac de 24 GB con los paquetes de ASCV2. Lo más útil para ASCV2 son los **adaptadores LoRA de LTX-2.5** y **LongCat-Video-Avatar-1.6**, este último por su encaje con la narración. Ambos quedan como candidatos documentados para la Fase 3 y no se integran sin probarlos en el Mac.

## 2. Voz: modelo elegido para «Voces»

**Qwen3-TTS (12 Hz, 1,7 B)**, de Alibaba Qwen, con licencia **Apache-2.0** y publicado en enero de 2026. Las conversiones MLX de `mlx-community` funcionan con `mlx-audio` 0.6.10.

- **Idiomas:** 10, entre ellos **español** e **inglés**.
- **Base:** clona una voz con **unos 3 segundos** de audio y su transcripción. ASCV2 usa `mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit` (unos 3,1 GB).
- **VoiceDesign:** crea una voz a partir de una descripción en lenguaje natural. ASCV2 usa `mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit` (unos 3,1 GB).
- **Voces predefinidas.** La ficha oficial recomienda este flujo: *«Voice Design then Clone»*.
  1. VoiceDesign genera una muestra de referencia a partir de una descripción, por ejemplo «mujer de 30 años, español de España, voz cálida de narradora».
  2. Esa muestra se guarda como voz.
  3. A partir de ahí, Base la reproduce con cualquier texto.

  Así se obtienen voces coherentes en español de España y en inglés, masculinas y femeninas, sin distribuir grabaciones de personas reales.
- **Límite que hay que conocer:** el acento lo controla la descripción, y el modelo puede no clavar siempre el castellano peninsular. Por eso cada voz predefinida se puede «volver a crear» hasta que guste y entonces guardarla.
- **Transcripción** (para el texto de referencia y los subtítulos): **Whisper large-v3-turbo** en MLX (`mlx-community/whisper-large-v3-turbo`, 1,6 GB). Se ejecuta con el mismo paquete `mlx-audio` y da tiempos por segmento.

Se descartaron:

- **Kokoro**: sin clonación, y para el español necesita espeak-ng, que no es portátil.
- **IndexTTS2** y **Chatterbox**: más pesados o con peor soporte del español en MLX.
- **Irodori**, **Ming** y **MOSS**: centrados en el japonés o el chino.

## 3. Personajes (versión 2.2, 14-12-2026)

Pregunta: ¿cómo añadir personajes con nombre a «Fotograma a fotograma» que se animen, interactúen,
hablen con la boca sincronizada y mantengan la identidad, sin salir de MLX en 24 GB?

| Necesidad | Opción elegida | Alternativas descartadas y por qué |
|---|---|---|
| Identidad durante todo el vídeo | **IC-LoRA *Ingredients* de LTX-2.5** (oficial de Lightricks, 1,3 GB) con una hoja de referencia; `ic-lora` existe en la revisión fijada de `ltx-2-mlx` (comprobado en el código de la CLI, `fb838fb`), con `--image` para inicio y fin. Sin ella, nombres → descripción en un texto global y fotogramas como anclas. | Entrenar un LoRA por personaje (DreamBooth): horas de cómputo y más memoria por personaje. Adaptadores de identidad tipo IP-Adapter/PhotoMaker: no existen para LTX en MLX. |
| Varias acciones en orden | **Prompt Relay** (`generate --segment`): un texto por franja de la línea de tiempo. | Un único texto largo: el modelo mezcla quién hace qué (se usa solo donde `--segment` no existe: `ic-lora` y `a2v`). |
| Boca sincronizada con una voz propia | **`a2v`** de `ltx-2-mlx` guiado por la pista de diálogo sintetizada con Qwen3-TTS (voces guardadas), conservando inicio y fin con `--image`. | **LongCat-Video-Avatar-1.6**: solo inglés y chino, sin fotograma final y ≈ 11 GB más de codificador en 24 GB (ver sección 1). `--dfr` de `a2v`: ≈ 40 GB. |
| Crear o completar fotos de referencia | **FLUX.2 [klein] 4B** con `mflux` 0.24.0 (Apache-2.0, 4 pasos, edición con varias referencias, ≈ 8,6 GB a 8 bits). | FLUX.2 [dev]: licencia no comercial. Qwen-Image-Edit: ≈ 20 000 M de parámetros, demasiado grande para 24 GB junto al resto. |
| Medir la coherencia | **DINOv2** (ya instalado para la evaluación): coseno entre referencias y recortes de cada fotograma. | ArcFace/InsightFace: licencias de los pesos solo para investigación; DINOv2 es Apache-2.0. Es una medida **aproximada**. |
| Cuántas fotos pedir | 3–6 según los usos (DreamBooth 3–5; PhotoMaker: más fotos variadas, mejor identidad; guía de *Ingredients*: frontal + vistas giradas). | — |

Límites conocidos: sin probar todavía en el Mac (MLX real); con varios personajes que hablan, `a2v` no
garantiza mover solo la boca de quien habla; la voz nativa de LTX es mejor en inglés; *Ingredients* es de
acceso restringido y solo funciona con LTX-2.5.

## Referencias

- Ficha de Qwen3-TTS: https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice (sección «Voice Design then Clone»)
- Conversiones MLX: https://huggingface.co/mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit y https://huggingface.co/mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit
- mlx-audio 0.6.10: https://pypi.org/project/mlx-audio/
- Whisper large-v3-turbo (MLX): https://huggingface.co/mlx-community/whisper-large-v3-turbo
- LongCat-Video-Avatar-1.6: https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6 y https://huggingface.co/mlx-community/LongCat-Video-Avatar-1.6-q4
- LoRA de LTX-2.5: https://huggingface.co/Lightricks/LTX-2.5-22b-LoRA-Cinemagraph
- MiniMax-H3 (licencia): https://www.minimax.io/news/minimax-h3-open-source, https://rits.shanghai.nyu.edu/ai/minimax-ships-h3-weights-with-the-us-and-eu-excluded/, https://pc.watch.impress.co.jp/docs/news/2129989.html
- PAN2: https://huggingface.co/IFM/PAN2
- ltx-2-mlx: https://github.com/dgrauet/ltx-2-mlx (commits #235, #244–#255)
- IC-LoRA Ingredients: https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients
- FLUX.2 [klein] 4B: https://huggingface.co/black-forest-labs/FLUX.2-klein-4B · mflux: https://pypi.org/project/mflux/
- DreamBooth: https://arxiv.org/abs/2208.12242 · PhotoMaker: https://arxiv.org/abs/2312.04461 · DINOv2: https://arxiv.org/abs/2304.07193
