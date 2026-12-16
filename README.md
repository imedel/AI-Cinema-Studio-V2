# AI Studio Cinema V2 (ASCV2) · versión 2.3.2

**Animar una foto a partir de un texto (Image-to-Video) y crear vídeos que van de un fotograma a
otro, 100 % en local, en un Mac con Apple Silicon.**
*Fase 1* (Etapas 0–6 del plan): instalación portátil en un SSD Thunderbolt, cuatro motores de vídeo
sobre MLX, interfaz web en español con modo oscuro, asistente, gestor de modelos, trazabilidad y
evaluación comparativa. *Versión 2.0*: opciones avanzadas explicadas, duración de 3 s al máximo de
cada modelo, proporciones y formatos para redes sociales, mejora del texto adaptada al motor (mirando
la foto) y **Fase 2 · Fotograma a fotograma** (vídeo del fotograma 1 al 2, de 5 a 20 s, con LTX).
*Versión 2.1*: mejora del texto con **skills por motor**, **audio y subtítulos** en el Estudio, **cola** de
proyectos con **liberación de memoria** entre vídeos, carpeta de proyectos a elegir, pestaña **Voces**
(clonar y voces predefinidas en español de España e inglés), **Actualizar** desde la app y ayuda ilustrada.
*Versión 2.2*: **personajes con nombre** guardados en una biblioteca, que aparecen, interactúan según su
relación y **hablan con la boca sincronizada** en «Fotograma a fotograma», con asesor de imágenes de
referencia y coherencia de identidad (IC-LoRA *Ingredients*, DINOv2); idioma de la mejora del texto
(inglés o español).
*Versión 2.2.1*: pestaña **Avatares** con una **carpeta fija** común a todos los proyectos, botón de crear
avatar siempre visible en «Fotograma a fotograma» y la interfaz se renueva sola tras actualizar (sin caché vieja).
*Versión 2.2.2*: corregida la hoja de referencia de LTX (faltaba `ffprobe`) y DINOv2 se puede descargar desde el
Gestor de modelos y desde Personajes.
*Versión 2.3*: **personaje fiel**. En el Estudio puedes añadir un avatar a tu imagen con vista previa: FLUX.2 a
≈1 megapíxel con 3 vistas. La hoja *Ingredients* se usa como se entrenó (768×448, 5 s, texto en dos partes,
una pasada a resolución completa). Las opciones que mejor mantienen la identidad aparecen marcadas con
**★ Recomendado** y se aplican con un botón.
*Versión 2.3.1*: la hoja de referencia ya no se ve dentro del vídeo (receta oficial de Lightricks + detector y
repetición automática), **hasta 20 s** con la hoja en tramos de 5 s encadenados, y **selector de motor** en
Fotograma a fotograma (LTX-2.5 ★ o Wan2.2 A14B experimental).
*Versión 2.3.2*: **la misma cara de principio a fin** en *Animar imagen*: el vídeo empieza desde la hoja (tu
imagen como escenario, como se entrenó *Ingredients*), IC-LoRA a 1,3 (flujo oficial), hoja con la cara en
grande y el giro completo, **identidad facial** (YuNet + SFace) para verificar las fotos del avatar, completar
su kit y vigilar la cara en el vídeo, y relevo entre tramos por el fotograma con la cara más parecida.
Ver [CHANGELOG](CHANGELOG.md).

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

1. Descarga `AI-Cinema-Studio-V2.zip` y descomprímelo (doble clic): aparece la carpeta `AI-Cinema-Studio-V2-<versión>`.
2. Haz **clic derecho → Abrir** sobre **`Instalar ASCV2.command`** (la primera vez macOS pide
   confirmación porque el script no está firmado; si lo bloquea: *Ajustes del Sistema → Privacidad y
   seguridad → Abrir igualmente*).
3. Elige tu disco Thunderbolt. El instalador:
   - comprueba el Mac (chip, macOS) y el disco (APFS, espacio, si es interno);
   - crea `ASCV2/` con la estructura del plan y copia la app;
   - descarga **uv 0.11.32** y verifica su **SHA-256** fijado;
   - instala un **Python 3.12 autónomo** *dentro del disco* (python-build-standalone);
   - crea el entorno principal desde `uv.lock` (versiones exactas, reproducible);
   - crea **«Abrir ASCV2.command»** en el propio disco (sin cuarentena), lo excluye de Time Machine y de
     Spotlight, lo abre en Terminal y **comprueba que la interfaz responde** (si no, muestra el error).
4. En el navegador se abre el **asistente de 7 pasos** (semáforo del equipo → paquete
   Básico/Recomendado/Completo → licencias y token de Hugging Face en el Llavero → descargas
   reanudables y verificadas → preparación → prueba automática → listo).

A partir de ahí: **doble clic en «Abrir ASCV2»** dentro de la carpeta del disco. Se abre una ventana
de **Terminal** que arranca ASCV2 y el navegador; déjala abierta (⌘M para minimizarla). Cerrar esa
ventana, pulsar Ctrl+C en ella o *Ayuda → Cerrar ASCV2* cierra ASCV2.

**Actualizar desde 1.x o 2.0:** borra de *Descargas* las carpetas de versiones anteriores, descomprime el zip nuevo y abre `Instalar ASCV2.command` (o en Terminal: `bash ` y arrastra el archivo). La primera línea indica la versión que instala. Detecta tu
instalación en el disco externo, ofrece **«Actualizar»**, cierra ASCV2 si estaba abierto, sustituye
solo la carpeta `app/` y el lanzador, y conserva modelos, entornos, proyectos, configuración y token.
Los entornos cuyo `uv.lock` cambió se reinstalan solos en el siguiente arranque o uso. No hay que
desinstalar nada.

Estructura en el disco (sección 4 del plan):

```
ASCV2/
├── Abrir ASCV2.command  lanzador (ventana de Terminal; mientras esté abierta, ASCV2 funciona)
├── LEEME.txt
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
*Fotograma a fotograma*, *Cola*, *Proyectos*, *Voces*, *Gestor de modelos*, *Evaluación*, *Ajustes* y
*Ayuda* (dividida por herramientas, con capturas). Arrastra una foto,
describe el movimiento (en español; la mejora del texto lo adapta al motor), elige *Borrador* o
*Final*, la **proporción** (16:9, 9:16, 1:1, 4:5, 2:3, 21:9 o la de la foto, con las redes en las
que encaja), la **duración** y los **formatos de salida** (MP4 H.264/HEVC, ProRes, WebM, GIF) y pulsa
**Generar vídeo**. Todas las opciones avanzadas son deslizadores o listas con su valor recomendado
y una explicación.
Cada vídeo guarda junto a él un `video.json` con modelo, commit de los pesos, semilla, pasos,
resolución, tiempos, memoria pico, presión de memoria, swap y huellas SHA-256 de entrada/salida.

**Línea de comandos** (`ASCV2/envs/core/bin/ascv2`):

```
ascv2 animate --image foto.png --prompt "texto" [--engine wan5b|fastwan|ltx|wan14b] [--preset draft|final]
              [--seed 42] [--aspect 9:16] [--duration 5] [--resolution draft|final] [--steps S --guide G]
              [--export h264@1080 --export gif@480] [--enhance]
ascv2 animate --flf --image inicio.png --end-image fin.png --prompt "texto" --duration 6 [--end-strength 0.7]
ascv2 export projects/…/CARPETA h264@1080 hevc@1080   # exportar después (sin formatos: lista los disponibles)
ascv2 regenerate projects/…/video.json        # repite con los mismos parámetros y compara píxel a píxel
ascv2 lastframe projects/…/video.mp4 out.png  # último fotograma para encadenar planos
ascv2 doctor                                  # semáforo del equipo
ascv2 models list|download|verify|remove|prepare
ascv2 package recomendado [--with-llm]        # descarga un paquete (con --with-llm: Qwen3-VL para mejorar el texto)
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
[Fuentes](docs/FUENTES.md) ·
[Investigación de modelos (dic. 2026)](docs/INVESTIGACION_2026-12.md)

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

- **2.3.2**: 174 pruebas automáticas. La nueva `test_v232.py` comprueba:
  - `inicio` y `fuerza` (rango, Fotograma a fotograma siempre `imagen`) y el comando LTX sin `--image` en el
    fotograma 0 y con `--lora … 1.3`;
  - la hoja v2 (cara en grande, giro, escenario, recorte de la cara y su invalidación) y su descripción por
    posiciones;
  - `face_id.py` con un sustituto de YuNet/SFace (caja de recorte, curva del vídeo, últimos fotogramas) y
    `faceid` (veredicto, relevo, candidatas, resumen);
  - la unión de tramos recortada en el relevo;
  - de punta a punta: repetición por cara que deriva (y quedarse el primero si el reintento es peor) y
    tramos con relevo en el fotograma 116;
  - el asesor (inicio, fuerza, vigilar, kit) y la API (`/faces`, `/kit`, `starts`, `strength`).
- **2.3.1**: 158 pruebas automáticas. La nueva `test_v231.py` comprueba:
  - el reparto en tramos (5/10/15/20 s) y del texto por frases;
  - el detector de hoja (escenas frente a hoja copiada, con ruido o mezclada) y la racha mínima;
  - el comando LTX con `euler_ancestral_cfg_pp` y texto negativo, y la guía de contexto en el índice −8;
  - el texto de cada tramo (cierre solo en el último, entrada de personajes, hoja con todo el reparto);
  - de punta a punta con el motor de prueba: 10 s → 2 tramos y 241 fotogramas, fotograma final solo en el
    último tramo, y la repetición con otra semilla cuando la hoja aparece (o solo el aviso si se desactiva);
  - los parches de Wan2.2 A14B con fotograma final (con numpy) y su comando, y los motores admitidos.

  Interfaz comprobada con Playwright: selector de motor en Fotograma a fotograma (FastWan y Wan 5B
  desactivados) y un vídeo de prueba sin errores de consola.
- **2.3.0**: 145 pruebas automáticas. La nueva `test_v23.py` comprueba:
  - las recomendaciones con y sin hoja, voces guardadas y motor Wan, y que cada una cita su fuente;
  - las celdas latentes por cara;
  - el tamaño de entrenamiento 768×448 y el aviso de memoria;
  - las topologías `--single-stage` y `--stage-2-ic-lora`;
  - el texto en dos partes y los 121 fotogramas de *Ingredients*;
  - la composición a ≈1 MP con 3 vistas y vestuario fijo;
  - la API de recomendaciones, el personaje en el Estudio y la composición con vista previa.

  Interfaz comprobada con Playwright: personaje en el Estudio, vista previa, «Usar esta imagen», ★ y «Aplicar
  recomendaciones» (768×448, 121 fotogramas, una pasada), y Fotograma a fotograma con vestuario fijo.
- **2.2.2**: 134 pruebas automáticas. La nueva `test_v222.py` comprueba:
  - `ffprobe_lite` frente a la llamada exacta de ltx-2-mlx (H.264 con audio, NTSC, PNG);
  - el lanzador en `runtime/bin`: idempotente, no pisa un ffprobe real y usa rutas relativas;
  - la pista de error;
  - DINOv2 visible y descargable.
  Interfaz comprobada con Playwright: la fila de DINOv2 en el Gestor y el botón de descarga en Personajes.
- **2.2.1**: 129 pruebas automáticas (nueva `test_v221.py`: huella de versión en `index.html` y
  `Cache-Control: no-cache` en `/static`, `APP_VERSION` = versión del paquete, carpeta de avatares
  —cambiar, copiar sin sobrescribir, volver, rutas no válidas, disco desconectado— y selector solo en macOS).
  Interfaz comprobada con Playwright (Chromium): crear desde Fotograma a fotograma, pestaña Avatares,
  carpeta propia, «Usar en Fotograma a fotograma» y recarga única por versión distinta, sin errores de consola.
- **2.2**: 122 pruebas automáticas (`app/tests`, nuevas `test_v22.py` y `test_v22_revision.py`: biblioteca de
  personajes y asesor de referencias, planificador por nombres y relaciones, reparto en latentes, pista de
  diálogo sin solapes y rellenada hasta cubrir el clip, comandos `generate --segment`, `ic-lora` y `a2v` de
  ltx-2-mlx, generación y regeneración de punta a punta con el motor demo, idioma de la mejora). Revisión de
  código por un subagente independiente: 14 hallazgos (1 alto, 6 medios, 7 bajos), todos corregidos con
  pruebas de regresión. La inferencia real (LTX, FLUX.2, Qwen3-TTS, DINOv2 en MLX) solo se puede probar en el Mac.
- **2.1**: 98 pruebas automáticas (`app/tests`, incluidas las nuevas de `test_v21.py` y `test_v21_revision.py`: audio y subtítulos
  con ffmpeg real, cola, carpeta propia, voces con el modelo simulado, actualizador y ayuda) y la interfaz
  recorrida en un navegador headless para las capturas de la ayuda. La voz real (Qwen3-TTS/Whisper en
  MLX) solo se puede probar en el Mac.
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
