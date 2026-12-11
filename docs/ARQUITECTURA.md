# Arquitectura · ASCV2 Fase 1

## 1. Principios

| Requisito del plan | Cómo se cumple |
|---|---|
| Todo en el disco externo, portátil entre Macs | Rutas calculadas en cada arranque desde la ubicación del lanzador (`app/lanzador/ascv2.sh`, `ascv2/paths.py`). `HF_HOME`, cachés de uv, Python y entornos apuntan al disco. |
| Reproducible | Cada entorno se instala desde su `uv.lock` (`uv sync --frozen`). Los modelos se fijan a un **commit** de Hugging Face y se verifican con **SHA-256** (archivos LFS) o SHA-1 git (resto) → `models/models.lock.json`. El código de los motores se fija por commit (`engine_packages` en `models.json`). |
| Autorreparable | `envs/<env>/.ascv2_stamp.json` guarda la ruta y el hash del lock. Si el disco cambia de punto de montaje o cambia el lock, el entorno se recrea (primero `--offline` desde la caché de uv del disco). |
| Aislamiento de dependencias | Un entorno por familia de motor (`core`, `wan`, `ltx`, `enhance`, `eval`): mlx-video y ltx-2-mlx fijan versiones de MLX distintas y el entorno de métricas necesita PyTorch. |
| Sin terminal para el usuario | Instalador `.command`, lanzador `.app`, interfaz web en español, asistente. «Abrir ASCV2.app» es un applet AppleScript que **permanece abierto** (icono en el Dock) mientras el servidor vive como proceso hijo del lanzador: un doble clic con ASCV2 ya abierto solo reabre el navegador; *Salir* apaga el servidor (`ascv2.sh cerrar`); si se apaga desde la web, el applet se cierra solo (`ascv2.sh estado` cada 5 s). El servidor nunca se separa (`nohup`): launchd mata el grupo de procesos de una app cuando su proceso principal termina. |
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
│   ├── enhance.py       mejora de prompt (Qwen3-4B en MLX o plantilla)
│   ├── setup_steps.py   preparación, conversión y prueba automática
│   ├── tasks.py         cola: carril «gpu» (1 trabajo a la vez) y carril «io» (descargas)
│   ├── bench/           protocolo, métricas, evaluación ciega, decisión
│   ├── admin.py         acciones con contraseña (límite de GPU, Spotlight) vía osascript
│   ├── cli.py           CLI `ascv2`
│   └── web/             FastAPI + SPA (HTML/CSS/JS sin dependencias, modo oscuro)
├── engine_scripts/  se ejecutan DENTRO del entorno del motor: fastwan_dmd.py, enhance_prompt.py, eval_metrics.py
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
| `ltx` | `envs/ltx/bin/ltx-2-mlx generate` | `--distilled` (8+3 pasos) y `--low-ram` por defecto; múltiplos de 64 y 8k+1 fotogramas; fotograma final con `--image fin.png <último> 1.0`; LTX-2.3 int4 usa Gemma-3-12B 4 bit como codificador de texto. |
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

## 4. Trazabilidad (`video.json`)

`ascv2_version`, motor y preset; `model` (id, repo, **commit de los pesos**, cuantización); software
del motor (paquete y commit); `environment.uv_lock_sha256`; `params` (semilla, resolución,
fotogramas, fps, pasos, guía, modo…); `prompt` (original, usado, si se mejoró y con qué); imagen de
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

- **Fotograma final** (LTX, ya disponible) y **encadenado** por último fotograma (ya disponible).
- **Audio**: LTX-2.x genera audio; `output.has_audio` lo registra.
- **Escalado**: el entorno `enhance` y la cola de tareas admiten nuevos pasos de post-proceso.
- **Firma**: el lanzador se crea localmente; para distribución pública faltaría firma y notarización.
