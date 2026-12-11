# AI Studio Cinema V2 (ASCV2) · Fase 1

**Animar una foto a partir de un texto (Image-to-Video), 100 % en local, en un Mac con Apple Silicon.**
Implementación completa de la *Fase 1 ASCV2* (Etapas 0–6 del plan): instalación portátil en un SSD
Thunderbolt, cuatro motores de vídeo sobre MLX, interfaz web en español con modo oscuro, asistente de
primer arranque, gestor de modelos, trazabilidad por vídeo y protocolo de evaluación comparativa.

```
ascv2 animate --image foto.png --prompt "la cámara se acerca mientras sonríe" --engine wan5b --preset final
```

| Motor (`--engine`) | Modelo | Uso | Licencia |
|---|---|---|---|
| `fastwan` | FastWan 2.2 TI2V 5B (destilado DMD, 3 pasos) | Borrador rápido (`--preset draft` por defecto) | Apache 2.0 |
| `wan5b` | Wan 2.2 TI2V 5B (q8 / q4) | **Motor principal** (`--preset final` por defecto) | Apache 2.0 |
| `ltx` | LTX-2.5 q8 (`--low-ram`), respaldo LTX-2.3 int4 | Alternativa con **audio** y fotograma final | LTX-2 Community (< 10 M$) |
| `wan14b` | Wan 2.2 I2V A14B q4 | Experimental (máxima calidad, al límite de 24 GB) | Apache 2.0 |

Los motores por defecto se pueden fijar **con datos** tras la evaluación (Etapa 5, regla del plan).

---

## 1. Instalación (desde el zip)

Requisitos: Mac con chip Apple (objetivo: **M4 Pro 24 GB**), macOS 14+ (recomendado 15+), un SSD
externo **Thunderbolt formateado en APFS** con 50–200 GB libres según el paquete, e internet durante
la instalación y las descargas.

1. Descarga `AI-Cinema-Studio-V2.zip` y descomprímelo (doble clic).
2. Haz **clic derecho → Abrir** sobre **`Instalar ASCV2.command`** (la primera vez macOS pide
   confirmación porque el script no está firmado; si lo bloquea: *Ajustes del Sistema → Privacidad y
   seguridad → Abrir igualmente*).
3. Elige tu disco Thunderbolt. El instalador:
   - comprueba el Mac (chip, macOS) y el disco (APFS, espacio, si es interno);
   - crea `ASCV2/` con la estructura del plan y copia la app;
   - descarga **uv 0.11.32** y verifica su **SHA-256** fijado;
   - instala un **Python 3.12 autónomo** *dentro del disco* (python-build-standalone);
   - crea el entorno principal desde `uv.lock` (versiones exactas, reproducible);
   - crea **«Abrir ASCV2.app»** en el propio disco (sin cuarentena), lo excluye de Time Machine y de
     Spotlight, abre la app y **comprueba que la interfaz responde** (si no, muestra el error).
4. En el navegador se abre el **asistente de 7 pasos** (semáforo del equipo → paquete
   Básico/Recomendado/Completo → licencias y token de Hugging Face en el Llavero → descargas
   reanudables y verificadas → preparación → prueba automática → listo).

A partir de ahí: **doble clic en «Abrir ASCV2»** dentro de la carpeta del disco.
Volver a ejecutar el instalador **actualiza la app** sin tocar modelos, proyectos ni configuración.

Estructura en el disco (sección 4 del plan):

```
ASCV2/
├── Abrir ASCV2.app      lanzador (applet que permanece en el Dock; Salir = cerrar ASCV2)
├── Diagnóstico ASCV2.command   arranca en Terminal mostrando cualquier error
├── runtime/             uv, Python 3.12, ffmpeg, cachés
├── envs/                core · wan · ltx · enhance · eval  (se autorreparan desde uv.lock)
├── models/              pesos + models.lock.json (commit fijado + SHA-256 por archivo)
├── app/                 código, manifiesto models.json, documentación
├── projects/            tus vídeos: AAAA-MM-DD/HHMMSS_motor_preset_sSEMILLA/{video.mp4, video.json, …}
├── logs/
└── config.json
```

## 2. Uso

**Interfaz web** (`http://127.0.0.1:7861`, solo accesible desde tu Mac): pestañas *Estudio*,
*Proyectos*, *Gestor de modelos*, *Evaluación* y *Ayuda*. Arrastra una foto, describe el movimiento
(en español; hay mejora opcional del prompt), elige *Borrador* o *Final* y pulsa **Generar vídeo**.
Cada vídeo guarda junto a él un `video.json` con modelo, commit de los pesos, semilla, pasos,
resolución, tiempos, memoria pico, presión de memoria, swap y huellas SHA-256 de entrada/salida.

**Línea de comandos** (`ASCV2/envs/core/bin/ascv2`):

```
ascv2 animate --image foto.png --prompt "texto" [--engine wan5b|fastwan|ltx|wan14b] [--preset draft|final]
              [--seed 42] [--width W --height H --frames N --steps S --guide G] [--end-image fin.png] [--enhance]
ascv2 regenerate projects/…/video.json        # repite con los mismos parámetros y compara píxel a píxel
ascv2 lastframe projects/…/video.mp4 out.png  # último fotograma para encadenar planos
ascv2 doctor                                  # semáforo del equipo
ascv2 models list|download|verify|remove|prepare
ascv2 package recomendado [--with-llm]        # descarga un paquete completo
ascv2 smoke wan5b                             # prueba automática de un motor
ascv2 bench init|plan|run|resume|metrics|report [--apply]   # protocolo de evaluación (Etapa 5)
ascv2 token set|delete|status                 # token de Hugging Face en el Llavero
ascv2 gpu-limit [MB] · ascv2 prepare-disk · ascv2 serve
```

Documentación detallada en [`docs/`](docs):
[Guía de usuario](docs/GUIA_USUARIO.md) ·
[Arquitectura](docs/ARQUITECTURA.md) ·
[Evaluación](docs/EVALUACION.md) ·
[Modelos y licencias](docs/MODELOS_Y_LICENCIAS.md) ·
[Solución de problemas](docs/SOLUCION_PROBLEMAS.md) ·
[Fuentes](docs/FUENTES.md)

## 3. Desviaciones del plan (y por qué)

Todas están verificadas contra el código fuente de las librerías en los commits fijados
(ver [FUENTES](docs/FUENTES.md)):

1. **FastWan sin FastMetal.** El ejecutor de FastVideo para MLX (`mlx_wan22_generate.py`,
   FastMetal-5B-QAD) solo admite **texto→vídeo** (no acepta imagen). Para mantener *imagen→vídeo* en
   3 pasos se usan los pesos destilados **FastWan2.2-TI2V-5B** convertidos a MLX, ejecutados con
   mlx-video y un **planificador DMD** propio (`app/engine_scripts/fastwan_dmd.py`: σ = 1,0 → 0,757 →
   0,522 → 0, predicción x₀ = xₜ − σ·v y re-ruido), equivalente al muestreo de FastVideo.
2. **LTX a 704×448 (no 704×480).** El pipeline de dos etapas de ltx-2-mlx exige múltiplos de 64; 480
   no lo es. Se usa 704×448 (final) y 512×320 (borrador), con fotogramas 8k+1.
3. **Wan 5B q4 publicado + respaldo.** Se descarga una cuantización q4 ya publicada (SceneWorks). Si
   la prueba automática falla con ella, el gestor ofrece el respaldo `wan5b-q4-conv`: pesos oficiales
   de Wan-AI convertidos en tu Mac con `mlx_video … convert --quantize --bits 4`.
4. **Métricas objetivas sin AMT/RAFT.** La suavidad de movimiento y el grado de movimiento de VBench
   usan redes (AMT, RAFT); aquí se aproximan sin red (interpolación lineal y flujo de Farnebäck con el
   mismo umbral de VBench) para no añadir otro modelo. Están marcadas como *aproximadas*; la decisión
   la toma la evaluación ciega, como dice el plan.

## 4. Estado de las pruebas

- **Revisión de código** por un subagente independiente: 18 hallazgos (6 importantes), todos
  corregidos y cubiertos por pruebas de regresión (`app/tests/test_review_fixes.py`).
- **Probado aquí** (Linux, sin GPU): 35 pruebas automáticas (`app/tests`) — preprocesado y múltiplos,
  manifiesto, descargas, regla de decisión, evaluación ciega, servidor web (seguridad incluida) y una
  generación de extremo a extremo con el motor **demo** (sin IA) que valida trazabilidad, regeneración
  bit a bit, último fotograma y el flujo completo de evaluación; script de métricas ejecutado sobre
  vídeo real; los 5 `uv.lock` resueltos; la interfaz recorrida en un navegador headless (asistente, estudio, proyectos,
gestor, evaluación) sin errores de consola.
- **Pendiente de probar en el Mac**: la inferencia real con MLX (requiere Apple Silicon). El asistente
  ejecuta una **prueba automática** de cada motor instalado y, si falla, muestra la causa probable.

Para desarrolladores: `cd app && uv sync && uv run pytest` (Linux o Mac). `ASCV2_DEV=1` activa el motor
`demo` y una carpeta de datos `.ascv2_dev/`.

## 5. Licencia

Código de ASCV2: MIT ([LICENSE](LICENSE)). **Los modelos tienen sus propias licencias** (Apache 2.0,
LTX-2 Community, Gemma, MIT, Qwen); el asistente las muestra y pide aceptarlas antes de descargar.
Resumen en [MODELOS_Y_LICENCIAS](docs/MODELOS_Y_LICENCIAS.md).
