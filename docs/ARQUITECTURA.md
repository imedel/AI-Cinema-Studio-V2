# Arquitectura · ASCV2 Fase 1

## 1. Principios

| Requisito del plan | Cómo se cumple |
|---|---|
| Todo en el disco externo, portátil entre Macs | Rutas calculadas en cada arranque desde la ubicación del lanzador (`app/lanzador/ascv2.sh`, `ascv2/paths.py`). `HF_HOME`, cachés de uv, Python y entornos apuntan al disco. |
| Reproducible | Cada entorno se instala desde su `uv.lock` (`uv sync --frozen`). Los modelos se fijan a un **commit** de Hugging Face y se verifican con **SHA-256** (archivos LFS) o SHA-1 git (resto) → `models/models.lock.json`. El código de los motores se fija por commit (`engine_packages` en `models.json`). |
| Autorreparable | `envs/<env>/.ascv2_stamp.json` guarda la ruta y el hash del lock. Si el disco cambia de punto de montaje o cambia el lock, el entorno se recrea (primero `--offline` desde la caché de uv del disco). |
| Aislamiento de dependencias | Un entorno por familia de motor (`core`, `wan`, `ltx`, `enhance`, `eval`): mlx-video y ltx-2-mlx fijan versiones de MLX distintas y el entorno de métricas necesita PyTorch. |
| Arranque fiable | Instalador `.command`, lanzador **«Abrir ASCV2.command»** (2.0), interfaz web en español, asistente. El lanzador abre Terminal y ejecuta `ascv2.sh` en primer plano: el servidor es hijo del lanzador y nunca se separa (`nohup`), así que vive mientras la ventana siga abierta y muere con ella (SIGHUP); el servidor atiende SIGHUP y detiene antes los motores en marcha, que corren en su propia sesión. Lanzador y servidor escriben también en `logs/` con `tee`. Se abandonó el applet AppleScript de 1.0.1 porque en algunos Mac no arrancaba el servidor ni aparecía en *Privacidad y seguridad*; Terminal ya tiene el permiso TCC de volúmenes extraíbles. `ascv2.sh` sale con código 10 si ASCV2 ya estaba abierto (solo abre el navegador) y 11 si ya se estaba iniciando; la ventana termina sola (se cierra con el perfil por defecto de Terminal); `estado` / `cerrar` consultan `runtime/servidor.{pid,port}` (`ps -ww` para que la ruta larga no se recorte). |
| Actualización sin desinstalar | `instalar.sh` busca `/Volumes/*/ASCV2`, ofrece «Actualizar», apaga ASCV2 por `/api/shutdown`, sustituye `app/` y el lanzador y conserva `models/`, `envs/`, `projects/`, `config.json` (se fusiona con los valores por defecto nuevos) y el token. Cada entorno guarda el SHA-256 de su `uv.lock`: si cambió, se reinstala solo (core al arrancar; los demás en su primer uso). |
| Trazabilidad | `video.json` por vídeo (sección 4). |
| Seguridad | Servidor solo en `127.0.0.1`; middleware que rechaza `Host` ajenos (anti DNS-rebinding), exige cabecera `X-ASCV2` y `Origin` local en peticiones que modifican (anti CSRF); rutas validadas contra *path traversal*; subidas verificadas con Pillow y limitadas a 60 MB; token de HF en el Llavero (`keyring`); comandos guardados con `${ASCV2_ROOT}` en vez de rutas absolutas; las operaciones que escriben en disco (prueba de velocidad) o piden contraseña solo por POST; las esperas largas (diálogo de administrador, LLM) fuera del bucle de eventos. |

## 2. Componentes

```
app/
├── lanzador/        ascv2.sh (arranque, autorreparación, `estado`, `cerrar`) · preparar_entorno.py (solo stdlib) · crear_app.sh
├── ascv2/
│   ├── paths.py         estructura de carpetas y variables de entorno
│   ├── config.py        config.json (escritura atómica)
│   ├── manifest.py      models.json: modelos, licencias, paquetes, motores y presets
│   ├── sysinfo.py       semáforo del equipo (sysctl, diskutil, vm_stat, prueba de lectura F_NOCACHE)
│   ├── downloader.py    API de HF: revisión→commit, árbol con hashes, descarga con Range, deduplicación
│   ├── envs.py          entornos uv por motor
│   ├── preprocess.py    ajuste de imagen y múltiplos de resolución/fotogramas
│   ├── engines/         wan.py (wan5b, fastwan, wan14b) · ltx.py · demo.py
│   ├── runner.py        generación: comando, progreso, memoria, trazas, regeneración, comparación
│   ├── monitor.py       presión de memoria, swap, /usr/bin/time -l, caffeinate, ffprobe vía ffmpeg
│   ├── controls.py      límites por motor (duración 3 s → máx.), proporciones, riesgo de memoria, validación de rangos
│   ├── export.py        exportación con ffmpeg (H.264/HEVC/ProRes/VP9/GIF) con detección de codificadores
│   ├── enhance.py       mejora de prompt por motor: Qwen3-VL (mira la foto) → Qwen3-4B → plantilla
│   ├── setup_steps.py   preparación, conversión y prueba automática
│   ├── tasks.py         cola: carril «gpu» (1 trabajo a la vez), «io» (descargas) y «cpu» (exportaciones)
│   ├── bench/           protocolo, métricas, evaluación ciega, decisión
│   ├── postaudio.py     audio, narración y subtítulos sobre el vídeo terminado (2.1)
│   ├── voices.py        biblioteca de voces, clonación y narración con Qwen3-TTS (2.1)
│   ├── memrelease.py    liberación de memoria entre trabajos de GPU (2.1)
│   ├── projects_dirs.py carpeta de proyectos predeterminada o propia (2.1)
│   ├── updater.py       actualizar desde un ZIP (2.1)
│   ├── admin.py         acciones con contraseña (límite de GPU, Spotlight) vía osascript
│   ├── cli.py           CLI `ascv2`
│   └── web/             FastAPI + SPA (HTML/CSS/JS sin dependencias, modo oscuro)
├── engine_scripts/  se ejecutan DENTRO del entorno del motor: fastwan_dmd.py, enhance_prompt.py, enhance_vlm.py, eval_metrics.py
├── skills/          una skill por motor para la mejora del texto (2.1)
├── help/            ayuda por herramientas con capturas (2.1)
├── prompts/         instrucciones de sistema oficiales por motor (Wan2.2, LTX-2.3, LTX-2.5) + fotograma a fotograma
├── formats.json     proporciones, tamaños, códecs y redes sociales
├── envs/<env>/      pyproject.toml + uv.lock de cada entorno
├── benchmark/       prompts.json del protocolo (10 casos × prompt simple/detallado)
└── models.json      manifiesto
```

El proceso de la interfaz (`core`) **nunca importa MLX**: cada generación es un subproceso en el
entorno de su motor. Así la memoria de la GPU se libera al 100 % al terminar, un fallo del motor no
tumba la interfaz, y se puede medir la memoria pico del proceso con `/usr/bin/time -l`.

## 3. Motores

| Motor | Ejecutable | Notas técnicas |
|---|---|---|
| `wan5b` | `engine_scripts/wan_run.py` → `mlx_video.models.wan_2.generate` | TI2V-5B: VAE de compresión 4×16×16 → resolución múltiplo de 32 y fotogramas 4n+1; 24 fps; `--tiling` para el VAE. |
| `fastwan` | `engine_scripts/fastwan_dmd.py` → mlx-video | Sustituye el planificador por uno DMD de 3 pasos (σ 1→0,757→0,522→0), CFG desactivado (guía 1). |
| `ltx` | `envs/ltx/bin/ltx-2-mlx generate` | `--distilled` (8+3 pasos) y `--low-ram` por defecto; múltiplos de 64 y 8k+1 fotogramas; fotograma final con `--image fin.png last <fuerza> guide` (Fase 2); LTX-2.3 int4 usa Gemma-3-12B 4 bit como codificador de texto. |
| `wan14b` | `engine_scripts/wan_run.py` → mlx-video | MoE de dos expertos (ruido alto/bajo) → guía `"3.5,3.5"`; 16 fps; se descarta el primer fotograma latente. |
| `demo` | `ascv2.engines.demo_render` | Ken Burns determinista sin IA, solo en modo desarrollo/pruebas. |

**Tokenizador sin red.** mlx-video carga `AutoTokenizer.from_pretrained("google/umt5-xxl")` desde
internet en cada ejecución (sin revisión fijada). ASCV2 descarga una vez solo los ficheros del
tokenizador (modelo `umt5-tokenizer`, requisito de todos los modelos Wan, commit fijado + SHA-256) y
`engine_scripts/wan_local_tokenizer.py` redirige esa llamada a la copia local (`ASCV2_UMT5_DIR`).
Resultado: Wan y FastWan funcionan sin conexión y de forma reproducible.

Resolución: se respeta la orientación de la foto (16:9 ↔ 9:16) y el área base del preset; ver
`preprocess.target_size`; las fotos cuadradas se redondean hacia abajo para no superar el área
máxima del modelo (p. ej. 928×928 en Wan 5B final, cuyo máximo es 1280×704). Algunos modelos limitan
los modos (`modes` en el manifiesto: LTX-2.3 int4 solo trae el transformer destilado). Fotogramas: `snap_frames` (4n+1 o 8k+1).

### 3.1 Duración, proporción y memoria (2.0)

| Motor | fps | Fotogramas | Duración | Fuente |
|---|---|---|---|---|
| FastWan / Wan 5B | 24 | 73 → 121 (4n+1) | 3 → 5,04 s | `frame_num=121`, `sample_fps=24` en `wan/configs/wan_ti2v_5B.py` (Wan2.2) |
| Wan A14B | 16 | 49 → 81 (4n+1) | 3,06 → 5,06 s | `frame_num=81`, `sample_fps=16` en `wan/configs` (Wan2.2) |
| LTX | 24 | 73 → 481 (8k+1) | 3 → 20 s | `--auto-duration` 1–20 s en `docs/PIPELINES.md` de ltx-2-mlx |
| LTX · fotograma a fotograma | 24 | 121 → 481 | 5 → 20 s | mínimo pedido para la Fase 2 |

**Proporción:** `controls.aspect_size` calcula ancho y alto para la proporción elegida conservando
(sin superar) el área del preset, redondeando hacia abajo al múltiplo del motor.

**Riesgo de memoria:** se estima la carga del transformer en tokens latentes
(⌈W/s⌉·⌈H/s⌉·((F−1)/t+1), con s×t = 32×4 en Wan 5B —VAE 16×16×4 + parche 2×2—, 16×4 en Wan A14B y
32×8 en LTX) y se compara con la mayor configuración predefinida del motor. ≤ 1,05 = dentro de lo
probado; ≤ 1,6 = aviso; > 1,6 = riesgo alto. Es una heurística orientativa (la atención crece más que
linealmente con los tokens), no una medida; la medida real queda en `memory` del `video.json`.

### 3.2 Mejora del texto por motor (2.0)

| Estilo | Motor | Instrucciones |
|---|---|---|
| `wan` / `wan_vacio` | FastWan, Wan 5B, Wan A14B | `I2V_A14B_EN_SYS_PROMPT` / `…_EMPTY_…` de `wan/utils/system_prompt.py` (Wan2.2, Apache-2.0) |
| `ltx23` | LTX-2.3 | `gemma_i2v_system_prompt.txt` (ltx-2-mlx `fb838fb`, MIT) |
| `ltx25` | LTX-2.5 | `gemma4_i2v_system_prompt.txt` (ltx-2-mlx `fb838fb`, MIT) |
| `flf` | Fotograma a fotograma | `prompts/flf.txt` (ASCV2, mismas reglas que LTX aplicadas a dos fotogramas) |

Vías: `vlm` (Qwen3-VL-4B-Instruct 4 bit con `mlx-vlm`, recibe la imagen o las dos imágenes reducidas a
≤ 1024 px, como los mejoradores oficiales de Wan2.2 y LTX), `llm` (Qwen3-4B de texto con una nota de
que no ve la imagen) y `plantilla`. Temperatura 0. La traza guarda vía, estilo, modelo, commit y
fichero de instrucciones.

**2.1 · Skills.** Encima de esas instrucciones oficiales, cada motor tiene una *skill*
(`app/skills/<id>/SKILL.md`: `fastwan`, `wan5b`, `wan14b`, `ltx23`, `ltx25`, `flf`). Su cabecera fija
longitud (palabras mín./máx.), política de cámara, si admite diálogo/audio y el fichero base; su cuerpo
trae fundamento con fuentes, instrucciones y ejemplos. `enhance.system_prompt(skill, duración,
audio_externo)` compone: instrucciones oficiales + reglas de la skill + presupuesto de acciones según la
duración (≤ 4 s → 1, ≤ 7 s → 2, ≤ 12 s → 3, más → 4) + presupuesto de diálogo (2,5 palabras/s) o, con
audio externo, prohibición de diálogos. La traza guarda la skill usada.

### 3.3 Exportación (2.0)

`export.py` usa el ffmpeg portátil y comprueba sus codificadores (`-encoders`) antes de usarlos:
H.264 libx264 CRF 18 → `h264_videotoolbox`; HEVC libx265 CRF 20 `hvc1` → `hevc_videotoolbox`; ProRes
422 HQ `prores_ks` perfil 3 → `prores_videotoolbox`; VP9 `libvpx-vp9` CRF 30; GIF con
`palettegen/paletteuse` a 15 fps. Escalado Lanczos; con una proporción exacta se recorta el sobrante
(≤ 3 %) para entregar tamaños estándar (1080×1920, 1080×1350…). Cada exportación se anota en
`video.json → exports` (códec, codificador, tamaño, SHA-256, comando).

### 3.4 Audio, subtítulos, cola y memoria (2.1)

- `postaudio.py` (paso 4 del runner, después de que el motor haya terminado y liberado la GPU): audio de
  una voz (`voices.speak`, Qwen3-TTS en el entorno `tts`) o subido; `loudnorm` a −16 LUFS/−1,5 dBTP
  (EBU R128); *Mezclar* con `sidechaincompress` (ducking) + `amix`; *Alargar* con `tpad=stop_mode=clone`
  (máx. 60 s) o *Recortar* con `afade`. Subtítulos de Whisper (marcas de tiempo) o del texto repartido
  por longitud, con normas tipo Netflix; grabados como PNG transparentes (`overlay` con
  `enable='between(t,s,e)'`, zona segura 16 % en vertical / 7 % en horizontal) o pista `mov_text`; `.srt`
  siempre. Salida `video_final.mp4` y `trace["final"]`.
- `tasks.py`: los carriles son listas ordenadas con `Condition`; `move()` reordena lo que espera.
- `memrelease.py`: tras cada trabajo de GPU, `kill_all_engines` + `gc` y, en macOS, espera a que
  `vm_stat`/presión de memoria se estabilicen en verde (máx. 60 s). Queda en `video.json → memory_release`.
- `projects_dirs.py`: carpeta predeterminada o propia (prefijo `@propia/` en los id); rechaza raíz, carpeta
  personal, carpetas internas de ASCV2 y antecesores de ASCV2.
- `voices.py` + `engine_scripts/tts.py`: biblioteca `ASCV2/voces/<id>/` (`ref.wav` 24 kHz mono ≤ 20 s +
  `meta.json`); clonación por ICL (audio + transcripción), VoiceDesign por descripción.
- `updater.py`: valida el ZIP (zip-slip, enlaces, tamaño ≤ 300 MB/1 GB descomprimido, versión mayor),
  lo prepara en `runtime/update/` y lanza el instalador con `ASCV2_DESTINO` y `ASCV2_AUTO=1`.

### 3.5 Personajes (2.2)

- `characters.py`: biblioteca `ASCV2/personajes/<id>/` (`meta.json` + `ref_*.png`, ≤ 6). Nombre único
  (normalizado sin tildes ni mayúsculas); relaciones **por nombre** (al renombrar se actualizan en los
  demás). Asesor: vistas necesarias según los usos (habla → frontal + tres cuartos; camina → cuerpo
  entero; gira → tres cuartos + perfil; interactúa → tres cuartos + cuerpo; espalda), recomendadas
  `max(3, min(vistas + 1 si habla, 6))`; calidad por tamaño, varianza del laplaciano y dHash.
  `build_sheet`: hoja de referencia sobre negro, una columna por personaje, sin texto.
- `scene_plan.py`: tramos (apertura, una por frase, cierre) con tiempos a 2,5 palabras/s + 0,4 s; los
  nombres se sustituyen por la descripción (completa en el texto global, corta y no ambigua en los
  tramos); la relación de cada pareja (con sentido: profesional→cliente, etc.) fija el estilo y quién
  lleva la conversación; reparto en latentes que suma `(N − 1)/8 + 1`.
- `cast_pipeline.py`: valida la petición y elige la vía: `a2v` si hay voces guardadas (pista
  `dialogo.wav` a 24 kHz montada sin solapes; el vídeo se alarga para que quepa, regla 8k+1),
  `ic-lora` con la hoja si está *Ingredients* + LTX-2.5, si no `generate` con `--segment` por tramo.
  Opcional: FLUX.2 coloca a los personajes en los fotogramas (`imagegen.py`, entorno `image`) y
  `engine_scripts/character_check.py` mide el parecido con DINOv2 (2 muestras/s, rejillas 2×2 y 3×3).
- `runner.py`: solo en el flujo *Fotograma a fotograma*; errores como «Personajes: …»; `video.json →
  characters` (plan, vía, hoja, pista, comprobación) y `params.extra` para regenerar idéntico.
- `enhance.py`: `lang` = `en`/`es` en plantilla, LLM y VLM (línea de idioma de salida en las instrucciones).

### 3.6 Avatares y caché de la interfaz (2.2.1)

- `characters.library()`: carpeta propia (`config.characters_dir`) o la predeterminada
  `paths.characters`. Si la propia no existe lanza `CharacterError` (no se cae a otra en silencio);
  `GET /api/characters` lo devuelve como `folder_error` con estado 200 para que la interfaz siga viva.
  `set_folder(custom, copy_existing)` valida con `projects_dirs.validate_user_folder` (prohíbe la
  predeterminada y la de proyectos), copia con `shutil.copytree` los avatares que falten por id o nombre
  normalizado y guarda la configuración; todo bajo el `RLock` de la biblioteca.
- `projects_dirs.validate_user_folder(path, forbid)`: reglas comunes a la carpeta de proyectos y a la de
  avatares (absoluta, no del sistema, no interna de ASCV2, disco `/Volumes/<x>` montado, escribible).
- Interfaz: `GET /` sustituye `/static/app.js` y `/static/styles.css` por `…?v=<sha256[:12]>` (calculado
  con caché por `mtime_ns`) y se sirve con `no-store`; `/static` es un `StaticFiles` que añade
  `Cache-Control: no-cache` (revalidación con ETag). `app.js` compara `APP_VERSION` con `/api/status →
  version` y recarga una vez por versión (guardia en `sessionStorage`).

### 3.7 ffprobe portátil (2.2.2)

- ltx-2-mlx (`ltx_core_mlx.utils.ffmpeg`) busca `ffmpeg` y `ffprobe` con `shutil.which`. El `PATH` de los
  motores empieza por `runtime/bin` (`paths.environ`).
  - `setup_steps.ensure_ffmpeg` enlaza ahí el ffmpeg estático de imageio-ffmpeg.
  - `ensure_ffprobe` escribe un lanzador `sh` con la marca `# ASCV2 ffprobe-lite`. Ejecuta
    `engine_scripts/ffprobe_lite.py` con el Python del entorno `core` y `-I` (solo biblioteca estándar).
    Usa rutas `$D/…` relativas al lanzador cuando están en el disco de ASCV2.
- `ffprobe_lite.py` lee la cabecera de `ffmpeg -i` y cuenta `nb_frames` con `-map 0:N -c copy -f framecrc`.
  - Formatos de salida: JSON, `csv` y `default`.
  - Opciones: `-select_streams`, `-show_entries` y `-count_frames`.
- Se llama en el instalador, al arrancar el servidor y en `runner.generate` antes de cada motor real.

### 3.8 Personaje fiel (2.3)

- **`fidelity.recommend`**: asesor puro (sin estado). A partir de flujo, motor, modelo, ajustes resueltos,
  bloque de personajes y modelos instalados devuelve:
  - `items` (`id`, `title`, `why`, `state` ok/todo/warn/unavailable, `sources`, `patch`, `action`);
  - `patch` (lo pendiente) y `best` (lo que la interfaz marca con ★);
  - `face` (celdas latentes: alto de la primera pasada × fracción de cara / 32).
  - `POST /api/characters/recommend` lo expone con un bloque «indulgente» (no exige voces ni fotos), para
    aconsejar también cuando falta algo.
- **Composición**:
  - `cast_pipeline.compose_still` hace una pasada de `imagegen.edit` por personaje: base + hasta 3 vistas
    (`refs_for`: frontal, cuerpo, tres cuartos), o 2 vistas + el fotograma inicial compuesto (*vestuario fijo*).
  - La base es `fit_image(original, imagegen.hq_size(w, h))` (≈1 MP, lados múltiplos de 16, la proporción
    del vídeo). El resultado se reduce con `fit_image(…, "crop")` al tamaño del vídeo.
  - `compose_frames` devuelve `(fotogramas, fotogramas_hq)`. `prepare` recibe `sources` (las copias
    originales del trabajo) y `fit_mode`.
  - `compose_preview` es la variante del Estudio: guarda en `_subidas/<imagen>__con_personajes_<semilla>.png`
    y mide el parecido con `character_check.py` sobre la imagen (si DINOv2 está instalado).
- **Ingredients**:
  - `plan_for` envuelve el texto global en `ingredients_prompt` (paneles descritos desde
    `characters.sheet_refs`, que también usa `build_sheet`).
  - `prepare` sube `frames` a `INGREDIENTS_MIN_FRAMES` (121).
  - `extra["ic_topology"]` (`single` | `stage2` | `standard`) se traduce en `LTXEngine.command` a
    `--single-stage` o `--stage-2-ic-lora`, y se guarda en la traza para regenerar.
- **Resolución `personaje`**: `controls.trained_size` usa exactamente 768×448 (o 448×768) si la proporción
  pedida está a ≤ 10 % de la del preajuste. `memory_risk` ignora los preajustes `untested` como referencia.
- **Personajes en el Estudio**: `_params_from_body` acepta `characters` en `i2v`. `api_generate` y
  `runner.generate` exigen la capacidad `characters` del motor (LTX y demo).

### 3.9 Hoja sin fugas, tramos y Wan con fotograma final (2.3.1)

- **Receta por defecto**: `cast_pipeline.DEFAULT_TOPOLOGY = "single"` (validate, plan, prepare, servidor y
  asesor). Con `single` y `extra["ic_sampler"] == "cfgpp"`, `LTXEngine.command` añade
  `--sampler euler_ancestral_cfg_pp --negative-prompt "<INGREDIENTS_NEGATIVE>, <negativo del usuario>"`.
- **Detector** (`longvideo.check_sheet_leak`): decodifica a 96 px de ancho, reduce la hoja con BOX y calcula
  por fotograma `max(ZNCC(luma), ZNCC(|∇luma|))`; `leak_report` busca rachas ≥ 3 sobre 0,6.
  `runner._leak_guard` repite con `seed + 7919` y se queda el intento con menos fotogramas de hoja; si
  `leak_retry` es falso, solo avisa.
- **Tramos** (`runner._run_ic_chain`, `longvideo.chain_layout`, `cast_pipeline.chain_prompts`):
  `n = ⌈(F − 1)/120⌉ ≤ 4`, total `1 + 120·n`. Cada tramo es un `GenRequest` de 121 fotogramas con la hoja,
  `image` = último fotograma del anterior, `extra["context_frames"] = [[ctx, −8, 1.0]]` (→ `--image ctx -8 1
  guide`), `end_image` solo en el último y semilla `seed + k`. `longvideo.concat` une con `filter_complex`
  (`trim=start_frame=1` y `atrim` + `afade` de 10 ms en cada unión) y el codificador de `export`.
  `memory_risk` se calcula con 121 fotogramas.
- **Wan2.2 A14B FLF** (`engine_scripts/wan_flf.py`): antes de `runpy` sustituye
  `mlx_video.models.wan_2.utils.load_vae_encoder` (el vídeo de condición `[1, 3, F, H, W]` recibe la imagen
  final en el último fotograma) y `WanModel.__call__` (`y[3, −1] = 1`, conservando la identidad de las
  entradas repetidas de CFG). `Wan14BEngine` lo usa cuando hay `end_image`. `models.json`: `wan14b` con
  `end_frame`, `flf`, `flf_min_frames` 81 y `flf_experimental`.
- **Interfaz**: `engineKey` usa `ss.flfEngine` en Fotograma a fotograma; opciones `muestreador` y
  `reintentar` en el bloque de personajes; `sheetCheckHtml` en el resultado.

### 3.10 Identidad en Animar imagen (2.3.2)

- **Inicio** (`cast_pipeline.STARTS`): `validate(block, workflow)` añade `inicio` (`imagen` por defecto;
  `flf` lo fuerza a `imagen`), `fuerza` (0,8–1,6; `DEFAULT_LORA_STRENGTH = 1.3`) y `vigilar`. Con
  `referencia`, `prepare` construye la hoja con `setting = imagen del usuario` y pone
  `extra["start_anchor"] = False`: `LTXEngine._anchors` omite `--image <inicio> 0 1`. Las guías de contexto
  (`context_frames`) y el fotograma final se mantienen. `extra["ic_strength"]` → `--lora RUTA 1.3`.
- **Hoja v2** (`characters.sheet_layout`): `face_source` (recorte `cara_hoja.png` si `face_panel` sigue
  siendo válido: misma lista de referencias y foto de origen presente), `turnaround_refs` (una por vista, en
  orden de giro) y `_pack` (filas justificadas, 1–3 filas, máxima superficie). Un personaje: cara a la
  izquierda (≤ 46 % del ancho) y giro a la derecha; varios: columnas con la cara arriba (58 %) y el giro
  debajo. Escenario: fila inferior del 34 %, recorte central ≤ 2,4:1. `cast_pipeline.sheet_description`
  nombra cada panel con su posición.
- **Identidad facial** (`engine_scripts/face_id.py`, entorno `eval`, OpenCV ≥ 4.10): `FaceDetectorYN`
  (YuNet 2023mar) a varias escalas y `FaceRecognizerSF` (SFace 2021dec: `alignCrop` + `feature`, coseno).
  Operaciones `images`, `crop` y `video` (2 muestras/s, máx. 60, más los `tail` últimos fotogramas), JSON
  por stdin. `ascv2/faceid.py`: `analyze_character` (guarda `meta["face"]`), `summary`, `pick_candidate`,
  `video_identity` + `verdict`, `score` (peor mediana) y `handoff_index`.
- **Guardia** (`runner._guard`): hoja visible (2.3.1) e identidad (`_identity_bad`: mediana < 0,363). Si
  falla algo, un reintento con `seed + 7919`; se conserva el intento con menor
  `(fotogramas de hoja, −score)`. Traza `characters.sheet_check.reason` y `characters.identity`.
- **Relevo** (`_run_ic_chain`): `id_tail = 9` en los tramos no finales; `faceid.handoff_index` →
  `end_i`; `longvideo.concat(…, ends)` recorta con `trim=…:end_frame=end_i+1` y `atrim=…:end=`. El tramo
  siguiente usa ese fotograma como inicio (ancla) y `end_i − 8` como contexto.
- **Kit** (`imagegen.complete_kit`, `complete_views(candidates=2)`): dos semillas por vista
  (`seed + i + 1000·j`), elección por `faceid.pick_candidate`; espalda sin verificar.
- **Interfaz**: controles `data-inicio`, `#castforce`, `#castwatch` en el bloque de personajes;
  `faceKitHtml`/`refFaceBadge` en la ficha del avatar; `identityHtml` (curva SVG) en el resultado.

## 4. Trazabilidad (`video.json`)

`ascv2_version`, `workflow` (`i2v` o `flf`), motor y preset; `model` (id, repo, **commit de los pesos**, cuantización); software
del motor (paquete y commit); `environment.uv_lock_sha256`; `params` (semilla, resolución,
fotogramas, fps, duración, proporción, pasos, guía, modo, fuerza del fotograma final, riesgo de memoria estimado…); `prompt` (original, usado, si se mejoró y con qué); imagen de
entrada (tamaños, modo de ajuste, SHA-256 de original y preparada); `timing` (total, generación,
s/paso); `memory` (presión máxima y muestras, swap inicial/pico/incremento, RSS máximo y *peak memory
footprint* de `/usr/bin/time -l`, banderas `presion_roja` y `swap_mayor_5GB`); `system` (chip, macOS,
RAM, límite de GPU); `output` (SHA-256, bytes, duración, fps, audio); comando exacto con
`${ASCV2_ROOT}`. `ascv2 regenerate` repite y añade `comparison_with_original` (bit a bit, píxel a
píxel, MAE máximo/medio, PSNR).

> El determinismo bit a bit no está garantizado en GPU (orden de reducciones en Metal); la comparación
> lo **mide** en lugar de suponerlo.

## 5. Memoria en 24 GB

macOS limita por defecto la memoria que la GPU puede fijar (≈ 2/3–3/4 de la RAM). `ascv2 gpu-limit`
ajusta `iogpu.wired_limit_mb` (mín. 8 GB, máx. RAM−3 GB, sugerido RAM−5 GB), temporalmente hasta
reiniciar. Durante la generación se muestrea `kern.memorystatus_vm_pressure_level` (1 normal, 2
aviso, 4 crítico) y `vm.swapusage`; la regla de evaluación del plan descarta motores con presión roja o
swap > 5 GB.

## 6. Fases futuras (preparado)

- **Fotograma a fotograma** (Fase 2, LTX) y **encadenado** por último fotograma: disponibles.
- **Audio**: LTX-2.x genera audio; `output.has_audio` lo registra.
- **Escalado**: el entorno `enhance` y la cola de tareas admiten nuevos pasos de post-proceso.
- **Firma**: el lanzador se crea localmente; para distribución pública faltaría firma y notarización.
