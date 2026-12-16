# Cambios

## 2.3.2 · Animar imagen: la misma cara de principio a fin (inicio desde la hoja, fuerza 1,3, hoja v2, identidad facial) (2026-12-16)

Motivo: en la 2.3.1 la cara mejoraba poco y **el personaje cambiaba a lo largo del vídeo** en *Animar imagen*
(Estudio). Se revisó cómo se entrenó y cómo usa Lightricks la IC-LoRA *Ingredients* y se midió la identidad con
un modelo de reconocimiento facial. Fuentes en `docs/FUENTES.md` (51–55).

- **Diagnóstico**:
  - *Ingredients* se entrenó **sin** condicionar el primer fotograma (`first_frame_conditioning_p 0.0`, ficha,
    «Training»). El flujo oficial de ComfyUI no ancla ninguna imagen: la hoja va con `LTXAddVideoICLoRAGuide`
    y el *bypass* activado. ASCV2 fijaba la imagen del usuario como fotograma 0 (`--image … 0 1`). Si en esa
    imagen había otra persona o el personaje compuesto pequeño, el modelo partía de una cara distinta y la iba
    «mezclando».
  - El flujo oficial carga la IC-LoRA con **`strength_model 1.3`** (`LTXICLoRALoaderModelOnly`); ASCV2 usaba 1,0.
  - La hoja ponía cada vista en un panel pequeño, con la cara ocupando poco. La ficha pide «a face close-up +
    body turnaround», dice que «bigger panels carry over better» y, contra la deriva de identidad, «a clean,
    front-facing close-up and full turnaround».
  - En los tramos (10–20 s), un último fotograma con la cara girada o borrosa se propagaba al tramo siguiente
    (deriva al encadenar solo con los últimos fotogramas, StreamingT2V).
- **Cómo empieza el vídeo** (`characters.inicio`): **`referencia` ★** (Estudio): la imagen del usuario entra en
  la hoja como **panel del escenario** («one clean location panel») y no se pasa `--image` en el fotograma 0
  (`extra["start_anchor"] = False`). `imagen`: como antes. En Fotograma a fotograma siempre `imagen`. Sin el
  campo, el servidor usa `imagen` (compatibilidad); la interfaz y el asesor recomiendan `referencia`.
- **Fuerza de la IC-LoRA** (`characters.fuerza`, 0,8–1,6, ★ 1,3) → `ic-lora --lora RUTA 1.3`.
- **Hoja v2** (`characters.sheet_layout`/`build_sheet`, `layout: "v2"`):
  - por personaje, la **cara en grande** (recorte de `faceid`, ≈2,3× el alto de la cara, 3:4, o el mejor
    primer plano) y el **giro** (cuerpo, tres cuartos, perfil, espalda) empaquetado en filas justificadas;
  - con `referencia`, el **escenario** en la fila inferior (34 % del alto, recorte central ≤ 2,4:1);
  - el texto «Reference sheet» nombra cada panel por su posición («**Top Row Left (Character):** …»,
    «**Bottom Row (Setting):** …»), como los ejemplos de la ficha.
- **Identidad facial** (nuevo modelo opcional *Identidad facial (YuNet + SFace)*, 39 MB, entorno `eval`,
  `engine_scripts/face_id.py` + `ascv2/faceid.py`): detector YuNet (MIT) y reconocimiento SFace (Apache 2.0)
  de OpenCV. Umbral de misma persona: coseno ≥ 0,363 (OpenCV).
  - **Avatares → Analizar caras** (`POST /api/characters/{id}/faces`, cola de la CPU): parecido de cada
    foto con el primer plano, aviso de fotos de otra persona y recorte `cara_hoja.png` para la hoja.
  - **Avatares → Completar kit** (`POST /api/characters/{id}/kit`, GPU): crea con FLUX.2 las vistas del kit
    que faltan (frontal, tres cuartos, perfil, cuerpo, espalda), **dos candidatas por vista** y se queda la
    más parecida; después analiza las caras.
  - **Vigilar la cara ★** (`characters.vigilar`): mide el vídeo (2 fotogramas/s). Si la mediana de algún
    personaje queda por debajo del umbral, **repite una vez** con `semilla + 7919` y conserva el intento con
    menos hoja y, a igualdad, más parecido (`runner._guard`, que sustituye a `_leak_guard`).
  - Resultado: curva de parecido, alto de la cara en píxeles (aviso por debajo de 96 px = 3 celdas latentes)
    y veredicto; traza `characters.identity`.
- **Relevo entre tramos por la cara**: entre los 9 últimos fotogramas de cada tramo se elige el de cara más
  parecida (a igualdad ±0,02, el más tardío). El tramo se recorta ahí (`concat … end_frame`) y el siguiente
  empieza en ese fotograma (`tramo_k_relevo.png`). Del segundo tramo en adelante el fotograma de relevo sí
  es ancla.
- Asesor ★: *Empezar desde la hoja*, *Fuerza 1,3*, *Vigilar la cara*, *Kit de identidad* y *Fotos
  verificadas* por avatar; «Añadir a la imagen» pasa a opcional con *Desde la hoja*.
- Ayuda *Personaje fiel*, *Estudio*, *Avatares* y *Solución de problemas* actualizadas.
- 174 pruebas (nueva `test_v232.py`). YuNet y SFace no se pudieron ejecutar en el entorno de desarrollo: su
  código se prueba con un sustituto; el análisis real se hace en el Mac al descargarlos.

## 2.3.1 · Hoja de referencia sin verse en el vídeo, personaje fiel hasta 20 s y motor a elegir en Fotograma a fotograma (2026-12-15)

Motivo: en vídeos con personaje aparecían las fotos de la hoja de referencia dentro del vídeo y la cara se veía
mal en un plano general caminando. Además se pedían vídeos de más de 5 s sin perder la identidad y poder elegir
motor en Fotograma a fotograma. Fuentes en `docs/FUENTES.md` (47–50).

- **La hoja de referencia ya no se cuela en el vídeo** (receta oficial por defecto):
  - Topología por defecto **una pasada a resolución completa** (`ic-lora --single-stage`). Antes, si la
    interfaz no la enviaba, el servidor usaba «estándar»: primera pasada a media resolución y refinado sin la
    hoja, justo donde la IC-LoRA agarra peor y el modelo copia la hoja como si fuera un fotograma.
  - Muestreador **`euler_ancestral_cfg_pp`** con texto negativo (el de la ficha de *Ingredients* + «reference
    sheet, character turnaround sheet, collage, split screen, multiple panels…»), como el flujo oficial
    `LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled.json`. Opción *Muestreador* en Personajes (Euler más
    rápido sigue disponible).
  - **Detector de hoja visible** (`ascv2/longvideo.py`): correlación cruzada normalizada de cada fotograma
    (96 px) con la hoja, en luminancia y en gradiente. Umbral 0,6 con ≥ 3 fotogramas seguidos. Comprobado con
    fotos reales: escenas ≤ 0,18; hoja copiada/con ruido/desenfocada/mezclada al 30–50 % ≥ 0,86.
  - Si la detecta, **repite una vez** con otra semilla (`semilla + 7919`) y se queda el intento con menos hoja.
    El primero se guarda como `*_con_hoja.mp4`. Opción *Repetir si la hoja aparece* (activada).
  - La ficha del resultado dice **Hoja en el vídeo** (y en qué tramo).
- **Hasta 20 s con la hoja sin perder la identidad** (Estudio y Fotograma a fotograma):
  - Más de 5 s se hace en **tramos de 121 fotogramas** (5/10/15/20 s → 1/2/3/4 tramos, 121/241/361/481
    fotogramas), cada uno con la **hoja completa**: no se sale de lo entrenado.
  - El tramo *k* empieza en el último fotograma del anterior y recibe como guía, en el **índice −8**, el
    fotograma de 1/3 s antes (guías antes del fotograma 0, ltx-2-mlx `docs/PIPELINES.md`): el movimiento sigue.
  - El fotograma final del usuario solo en el último tramo. El texto se reparte por frases; el diálogo, según
    su instante; la entrada y salida de cada personaje, al primer o último tramo; el cierre «termina en el
    fotograma final» solo en el último.
  - Unión con ffmpeg quitando el fotograma repetido y con un fundido de audio de 10 ms en cada unión.
  - Aviso en la duración con el número de tramos; traza `chain` y `characters.chain_plan` en `video.json`.
- **Fotograma a fotograma: selector de motor**:
  - **LTX-2.5 ★** (con sonido, personajes y hoja; 5–20 s).
  - **Wan2.2 I2V-A14B · experimental** (`engine_scripts/wan_flf.py`): añade el último fotograma a la
    condición del modelo como la referencia de Wan2.1 FLF2V y el nodo `WanFirstLastFrameToVideo` de la
    plantilla oficial de ComfyUI *Wan 2.2 14B First-Last Frame to Video*. El último fotograma va en el vídeo
    que codifica la VAE y su máscara en el canal 3 del último paso latente. 5 s a 16 fps, sin sonido ni
    personajes.
  - FastWan y Wan2.2 5B aparecen desactivados («no admite fotograma final»).
- Asesor ★: también en Fotograma a fotograma (motor), duración por tramos, muestreador y repetición.
- Ayuda *Personaje fiel*, *Fotograma a fotograma* y *Solución de problemas* actualizadas.
- 158 pruebas (nueva `test_v231.py`).

## 2.3.0 · Personaje fiel: añadir un avatar a una imagen en el Estudio y opciones ★ recomendadas (2026-12-15)

Objetivo: que el personaje sea **el mismo** durante todo el vídeo, sin caras deformadas ni otra persona, y que
la app diga qué opciones dan el mejor resultado. Las fuentes están en `docs/FUENTES.md` (44–46).

- **Estudio · «Personaje en la imagen»** (nuevo):
  - Eliges uno o varios avatares y escribes dónde están y qué hacen.
  - **✨ Añadir a la imagen (vista previa)** los coloca con FLUX.2 [klein] (`POST /api/characters/compose`,
    tarea de la GPU, `cast_pipeline.compose_preview`).
  - Comparas la original y la compuesta. Con DINOv2 instalado ves el **parecido** con sus fotos.
  - Pides **Otra versión** (otra semilla) hasta que sea él, y **✓ Usar esta imagen para el vídeo** la convierte
    en la imagen del vídeo. **↩ Volver a la imagen original** lo deshace.
  - Los personajes ya funcionan en el Estudio (antes solo en Fotograma a fotograma) con el motor LTX:
    capacidad `characters` en `models.json`.
- **Composición de alta fidelidad** (Estudio y Fotograma a fotograma):
  - Se compone a **≈1 megapíxel** con el encuadre del vídeo y después se reduce con Lanczos. Antes se componía
    a 512×320 y FLUX inventaba la cara.
  - **Un personaje por pasada con 3 vistas** suyas (frontal, cuerpo entero, tres cuartos). Antes era una sola
    foto por personaje.
  - **Vestuario fijo**: el fotograma final se compone mirando también el inicial ya compuesto, para que no
    cambien la ropa ni el peinado.
- **Hoja de referencia (IC-LoRA Ingredients), tal como se entrenó** (ficha de Lightricks):
  - Texto en dos partes: `Reference sheet: <paneles>` / `Generated video: <acción>`.
  - Mínimo **121 fotogramas** (el vídeo se alarga a 5 s si pides menos).
  - Nueva resolución **Personaje · 768×448** (preajuste `personaje`, marcado `untested`: no cuenta como
    «probado» en el aviso de memoria).
  - Nuevo **Refinado con la hoja**:
    - *Una pasada a resolución completa* (`ic-lora --single-stage`, la topología del flujo oficial de Lightricks);
    - *Dos etapas con la hoja también en el refinado* (`--stage-2-ic-lora`, como upstream);
    - *Dos etapas estándar*.
- **★ Opciones recomendadas para un personaje fiel** (`ascv2/fidelity.py`, `POST /api/characters/recommend`):
  - Panel con cada recomendación, su porqué y su fuente.
  - **★** junto a la opción recomendada en cada control (resolución, modo LTX, motor, duración, coherencia,
    refinado, colocar, vestuario, comprobar).
  - Botón **★ Aplicar recomendaciones**. Puedes elegir otra cosa después.
  - Incluye un cálculo de **celdas latentes por cara** según resolución y modo (VAE de LTX 32×32) y avisos:
    voces guardadas sin hoja, avatar sin vistas completas, aspecto en inglés sin ropa.
- Ayuda nueva **Personaje fiel (★ recomendado)**; *Estudio*, *Personajes*, *Fotograma a fotograma* y
  *Solución de problemas* actualizadas con capturas.
- 145 pruebas (nueva `test_v23.py`).

## 2.2.2 · Correcciones: hoja de referencia de LTX (ffprobe) y DINOv2 en el Gestor de modelos (2026-12-14)

- **Corregido: «El motor terminó con error (código 1)» al generar con personajes y la hoja de referencia**
  (IC-LoRA *Ingredients*). En el registro aparecía `RuntimeError: ffprobe not found on PATH`.
  - Causa: ltx-2-mlx (`ltx_core_mlx.utils.ffmpeg.probe_video_info`) lee la hoja con `ffprobe`, y el ffmpeg
    portátil de ASCV2 (imageio-ffmpeg) solo trae `ffmpeg`.
  - Solución: ASCV2 escribe `runtime/bin/ffprobe`, un lanzador de `engine_scripts/ffprobe_lite.py`. Es un
    ffprobe mínimo, solo con la biblioteca estándar, que responde en el formato JSON de ffprobe con
    `streams` (tipo, códec, ancho, alto, `r_frame_rate`, `nb_frames` contados con `-c copy -f framecrc`) y
    `format` (duración).
  - Las rutas son relativas al disco, así que sigue funcionando si el disco se monta en otra ruta.
  - Se prepara al instalar, al abrir ASCV2 y antes de cada vídeo. Un `ffprobe` real puesto ahí no se toca.
  - Comprobado contra ffprobe 6.1 (H.264, NTSC 30000/1001, VP9, PNG y WAV) y con la propia
    `probe_video_info` de ltx-2-mlx usando solo el ffmpeg portátil.
  - El mensaje de error ahora explica qué hacer si vuelve a faltar.
- **DINOv2-small visible en el Gestor de modelos** (`show_in_manager` en `models.json`). Antes lo ocultaba el
  filtro de modelos auxiliares, así que «Comprobar la coherencia al terminar» lo pedía y no se podía descargar.
  - En Fotograma a fotograma → Personajes hay un botón **Descargar DINOv2-small · 0,1 GB**, y la casilla se
    activa sola al terminar la descarga.
- Ayuda: *Personajes*, *Gestor de modelos* y *Solución de problemas* actualizadas con capturas. 134 pruebas
  (nueva `test_v222.py`).

## 2.2.1 · Pestaña Avatares con carpeta fija y la interfaz siempre al día tras actualizar (2026-12-14)

**Corrección: «tras actualizar veía crear personaje y al reabrir desapareció»**
- Causa: el navegador guardaba en caché `/static/app.js` (URL fija, sin `Cache-Control`), así que al
  reabrir ASCV2 podía usar la interfaz de la versión anterior aunque el servidor ya fuera la 2.2.
  Los navegadores aplican caché heurística a respuestas sin cabeceras de frescura (RFC 9111 §4.2.2).
- `index.html` se sirve con la **huella** de `app.js` y `styles.css` (`?v=<sha256 12 hex>`), y todo
  `/static` lleva `Cache-Control: no-cache` (el navegador revalida con ETag antes de usarlo).
- La interfaz conoce su versión (`APP_VERSION`): si el servidor es de otra versión, recarga una vez.
- Solución inmediata en versiones anteriores: **Cmd + Mayús + R** en la ventana de ASCV2.

**Avatares**
- Pestaña nueva **Avatares**: biblioteca de todos los avatares (personajes) con miniatura, estado de las
  referencias, voz y papel; crear, editar, borrar y **Usar en Fotograma a fotograma**.
- **Carpeta fija de avatares** (`config.json → characters_dir`), común a todos los proyectos: elegir con el
  selector de macOS o escribiendo la ruta, copiar los avatares existentes (sin borrar los originales ni
  sobrescribir los que ya estén), volver a la predeterminada (`ASCV2/personajes`) y abrir en el Finder.
- Si la carpeta propia no está disponible (disco desconectado), no se usa otra en silencio: se avisa en
  las dos pestañas y crear avatares falla con un mensaje claro.
- En **Fotograma a fotograma** el botón **＋ Crear avatar ahora** está siempre visible (aunque la casilla
  *Añadir personajes* esté sin marcar); el avatar creado entra directamente en la escena.
- Carpetas elegidas por el usuario (proyectos y avatares): si la ruta es `/Volumes/<disco>/…` y el disco
  no está conectado, se rechaza en lugar de crear la carpeta en el disco interno.
- API: `GET/POST /api/characters/folder`, `POST /api/characters/folder/open`; `GET /api/characters`
  devuelve `folder` y `folder_error`; `POST /api/settings/choose-folder` acepta `{"para": "avatares"}`.
- Ayuda: sección nueva *Avatares*; *Personajes*, *Fotograma a fotograma* y *Solución de problemas*
  actualizadas. 129 pruebas (nueva `test_v221.py`). Fuente: RFC 9111 (FUENTES 43).

## 2.2.0 · Personajes con nombre en «Fotograma a fotograma» e idioma de la mejora del texto (2026-12-14)

**Personajes (Fotograma a fotograma)**
- Biblioteca de **personajes guardados** (`ASCV2/personajes/<id>/`): nombre único, aspecto (español e
  inglés), papel, personalidad, voz de la pestaña Voces, **relaciones por nombre** (amigos, pareja,
  familia, compañeros, profesional↔cliente, jefe↔empleado, profesor↔alumno, rivales, desconocidos),
  usos previstos y permiso de imagen (obligatorio para subir fotos, comprobado también en el servidor).
- **Asesor de referencias**: cuántas imágenes necesita cada personaje (mínimo 1, recomendadas 3–6 según
  lo que vaya a hacer; DreamBooth, PhotoMaker y la guía de *Ingredients*), qué vista falta y por qué, y
  control de calidad de cada foto: tamaño (≥ 768 px de lado corto), nitidez (varianza del laplaciano
  ≥ 100) y duplicados (dHash, Hamming ≤ 6).
- **Crear imágenes de referencia con FLUX.2 [klein] 4B** (opcional, Apache-2.0, `mflux` 0.24.0 en el
  entorno nuevo `image`): retrato desde la descripción y vistas que faltan a partir de las fotos.
- Hasta **4 personajes** por escena: cuándo aparece cada uno (inicio, final, ambos, entra, sale), qué
  hace, **diálogo por turnos** y una interacción libre. Si no se describe, la interacción se **decide por
  los nombres**: relación guardada entre cada pareja → estilo (saludo, distancia, gestos) y quién lleva
  la conversación.
- **Plan de la escena** antes de generar: tramos con tiempos, quién habla y el texto exacto que recibe
  el modelo; aviso y botón «Usar N s» si el diálogo no cabe (≈ 2,5 palabras/s + 0,4 s por turno).
- Tres vías con LTX (`ltx-2-mlx` fb838fb): **Prompt Relay** (`generate --segment`, un texto por franja de
  tiempo), **hoja de referencia** (`ic-lora` con la IC-LoRA *Ingredients* de LTX-2.5 y una lámina de
  personajes sobre negro) y **audio a vídeo** (`a2v`) con una pista de diálogo sintetizada con las voces
  guardadas para la **sincronía labial**. Voz de LTX nativa como alternativa.
- **Coherencia**: nombres sustituidos por la descripción en un texto global para todo el vídeo,
  fotogramas como anclas, hoja de referencia, colocación opcional de los personajes en los fotogramas
  con FLUX.2 y **comprobación** final con DINOv2 (parecido con las referencias a lo largo del vídeo).
- Regenerar idéntico reutiliza hoja, pista de diálogo y fotogramas compuestos. Todo queda en `video.json`.

**Mejorar el texto**
- Nuevo selector **Idioma del texto mejorado: Inglés (recomendado) / Español** en el Estudio y en
  Fotograma a fotograma (plantilla, LLM y modelo de visión), con valor por defecto en *Ajustes*.

**Ayuda y documentación**
- Sección nueva **Personajes** en la ayuda de la app, con capturas; actualizadas *Fotograma a fotograma*,
  *Estudio*, *Ajustes*, *Gestor de modelos* y *Solución de problemas*. Nuevo documento Word
  «Ayuda ASCV2 v2.2».
- Revisión de código por un subagente independiente: 14 hallazgos, todos corregidos con pruebas de regresión
  (`app/tests/test_v22_revision.py`). Los principales: la pista de diálogo se rellena con silencio hasta cubrir
  todo el clip (a2v exige audio ≥ vídeo); regenerar una regeneración copia la pista y la hoja al trabajo nuevo;
  sustitución de nombres en una sola pasada, sin distinguir tildes y también en el texto de la escena; la
  mejora del texto no pide «solo sonido ambiente» cuando LTX genera el diálogo; la comprobación de coherencia
  se puede cancelar; con 4 personajes FLUX.2 los coloca en dos pasadas; bloqueo al escribir las fichas.

## 2.1.0 · Skills por motor, audio y subtítulos, cola, voces y actualizar desde la app (2026-12-13)

**Instalador e icono**
- Si ya está instalada la **misma versión**, el instalador ya no pide actualizar: avisa de que está al
  día y ofrece **Abrir ASCV2** (por defecto), **Reparar** o Cancelar.
- Crea la aplicación **ASCV2.app** con icono propio en la carpeta ASCV2 y en `~/Applications`
  (Launchpad, Spotlight) y la añade al **Dock**. Es el ejecutable para abrir ASCV2 las siguientes veces.
- Botón **Actualizar** en *Ajustes*: se elige el ZIP de la nueva versión (sin descomprimir), ASCV2 lo
  valida (estructura, versión más nueva, rutas peligrosas, enlaces simbólicos, tamaño) y al pulsar
  *Instalar* se cierra, se actualiza solo y se vuelve a abrir conservando modelos, proyectos, voces y ajustes.

**Mejora del texto basada en skills por motor**
- Nueva carpeta `app/skills/`: una skill por motor (FastWan, Wan 5B, Wan A14B, LTX-2.3, LTX-2.5 y
  Fotograma a fotograma) con su fundamento y fuentes, instrucciones para el modelo, longitud ideal,
  política de cámara y ejemplos. Se combina con las instrucciones oficiales de cada motor.
- La skill tiene en cuenta la **duración** (número de acciones según los segundos) y si el vídeo
  llevará **audio externo** (entonces no se piden diálogos). Botón «Ver skill» en el Estudio.

**Estudio**
- Bloque **5 · Audio y subtítulos**: narración con una voz guardada (español o inglés) o audio subido;
  sustituir o mezclar con el sonido del motor (con *ducking*); alargar el vídeo (congelando el último
  fotograma, máx. +60 s) o recortar el audio; volumen con normalización a −16 LUFS (EBU R128).
- **Subtítulos** automáticos (Whisper large-v3-turbo) o escritos a mano, con normas de legibilidad
  (≤ 42 caracteres por línea, 2 líneas, 1–7 s, ≤ 17 caracteres/s), grabados en la imagen en la zona
  segura o como pista; siempre se guarda el `.srt`. Resultado en `video_final.mp4` (se conserva el original).
- **＋ Añadir a la cola** y pestaña **Cola**: varios proyectos seguidos, reordenables y cancelables.
- **Liberar memoria entre vídeos**: tras cada trabajo de GPU se comprueba que no queda ningún motor
  vivo y se espera a que la presión de memoria vuelva a verde (máx. 60 s); queda en `memory_release`.
- **Dónde guardar los proyectos**: carpeta predeterminada o una carpeta propia (Ajustes o por proyecto).

**Voces (pestaña nueva)**
- Clonar una voz (grabando con el micrófono o subiendo un audio, con consentimiento explícito),
  guardarla y usarla en cualquier proyecto. 8 voces predefinidas: español de España e inglés
  (británico y americano), femeninas y masculinas. Diseño de voces a medida con una descripción.
- Modelos: Qwen3-TTS 12 Hz 1,7 B Base y VoiceDesign (8 bit, Apache-2.0) y Whisper large-v3-turbo
  (MIT), con `mlx-audio` 0.6.10 en el entorno nuevo `tts`.

**Ayuda**
- Ayuda por herramientas (Primeros pasos, Estudio, Fotograma a fotograma, Cola, Proyectos, Voces,
  Gestor de modelos, Evaluación, Ajustes y Solución de problemas), con capturas reales y todos los
  parámetros explicados.

**Investigación**
- `docs/INVESTIGACION_2026-12.md`: revisión de modelos de vídeo del último mes (ninguno nuevo mejora a
  Wan 2.2/LTX-2.5 en 24 GB con MLX; candidatos para la Fase 3: LoRA oficiales de LTX-2.5 y
  LongCat-Video-Avatar-1.6) y elección del modelo de voz.

**Correcciones de la revisión de código (subagente)**
- Grabaciones del micrófono en WebM (Chrome) sin duración: se convierten a WAV antes de usarlas.
- Audio final siempre a 48 kHz estéreo (antes una voz mono a 24 kHz podía dejar el vídeo con audio
  mono o con un salto de frecuencia); fundido final también cuando el audio es más largo que el máximo.
- ASCV2.app: ya no recorre lanzadores de discos desconectados; el instalador detecta bien la carpeta
  ASCV2 elegida directamente y no duplica el icono del Dock.
- La narración con voz se puede cancelar de verdad (se detiene el proceso del modelo) y tiene tiempo
  máximo; los textos que empiezan por «-» ya no se confunden con opciones.
- Subtítulos automáticos: el idioma lo detecta Whisper si no se indica.
- Liberar memoria: no espera 60 s cuando la presión de memoria ya es estable.
- Actualizar: un ZIP dañado o un disco lleno dan un mensaje claro y no dejan restos; la instalación
  espera también a las descargas en curso.
- Carpeta propia de proyectos: se rechazan carpetas del sistema (/Applications, /System, /Library,
  ~/Library…) y un disco entero; nunca se puede borrar la carpeta raíz de proyectos.
- Valores no válidos (volumen, voz a sustituir) devuelven un error claro en lugar de un fallo
  interno; las grabaciones de clonaciones canceladas antes de empezar se limpian solas.
- Regenerar guarda el nuevo vídeo en la misma ubicación (predeterminada o propia) que el original.

## 2.0.1 · Actualización más robusta (2026-12-12)

**Instalador / actualizar (Paso 7 de la guía)**
- El instalador muestra al empezar qué versión instala y desde qué carpeta, para no ejecutar por
  error el instalador viejo (macOS llama «AI-Cinema-Studio-V2 2» a la segunda descarga). El zip trae
  ahora la carpeta con la versión en el nombre: `AI-Cinema-Studio-V2-2.0.1`.
- Detección de la instalación anterior más amplia: pregunta primero a un ASCV2 abierto (puertos
  7861–7865) dónde está instalado, y luego busca `ASCV2` hasta tres niveles dentro de cada disco y en
  la carpeta de usuario. Si no la encuentra, avisa de que hay que elegir la carpeta ASCV2 o su disco.
- Si los diálogos de macOS no se pueden mostrar, las preguntas se hacen en la propia ventana de
  Terminal (sí/no, ruta escrita o arrastrada).
- Ningún fallo termina en silencio: cualquier error muestra la línea y el motivo, y todo lo que
  ocurre queda en `ASCV2/logs/instalacion.log` (o en `$TMPDIR/ascv2-instalacion.log` si aún no hay
  carpeta).
- Si `rsync` falla, la copia del programa se hace con `ditto` en una carpeta nueva y se intercambia
  al terminar: nunca queda un programa a medio copiar. Espera a que ASCV2 se cierre antes de copiar.

## 2.0.0 · Mejoras de la Fase 1 y Fase 2 «Fotograma a fotograma» (2026-12-12)

**Arranque**
- «Abrir ASCV2» es ahora `Abrir ASCV2.command`: abre Terminal y arranca ASCV2 en primer plano (el
  camino que funcionaba con «Diagnóstico ASCV2»). El applet AppleScript de 1.0.1 no arrancaba en
  algunos Mac y no aparecía en *Privacidad y seguridad*. Al actualizar se borran los lanzadores antiguos.
- Con ASCV2 ya abierto, el lanzador solo abre el navegador (código 10) y su ventana termina sola.
- `estado` usa `ps -ww`: con rutas largas la detección de «arrancando» fallaba.

**Actualización sin desinstalar**
- El instalador detecta `/Volumes/*/ASCV2`, ofrece «Actualizar», cierra ASCV2 si está abierto y
  conserva modelos, entornos, proyectos, configuración y token. Registro en `logs/actualizaciones.log`.

**Opciones avanzadas comprensibles**
- Sin casillas numéricas «auto»: semilla Aleatoria/Fija, resolución Baja/Media/Alta, deslizadores de
  pasos y guía con rango del motor y valor recomendado, explicación de cada opción y botón
  «Restablecer valores recomendados». Validación de rangos también en el servidor.
- **Duración** de 3 s al máximo del modelo (Wan 5B/FastWan 5,04 s, Wan A14B 5,06 s, LTX 20 s), con
  aviso de riesgo de memoria. Resumen «Se generará: W×H · fotogramas · segundos».
- **Proporción**: como la foto, 16:9, 9:16, 1:1, 4:5, 2:3, 21:9, indicando las redes en que encaja; se
  genera directamente en esa proporción.
- **Formatos de salida** (`formats.json`, `export.py`): MP4 H.264 (1080/720/nativo), HEVC, ProRes 422
  HQ, WebM VP9 y GIF, con detección de codificadores y alternativa por hardware (VideoToolbox).
  Exportación al generar o después (Estudio y Proyectos; `ascv2 export`).

**Mejora del texto según el motor**
- Instrucciones oficiales de cada motor (Wan2.2 I2V; LTX-2.3 y LTX-2.5) y unas propias para
  fotograma a fotograma (`app/prompts/`, con procedencia y licencias).
- Nuevo modelo opcional **Qwen3-VL-4B** (3,1 GB, `prompt-vlm`) que **mira la foto** como los
  mejoradores oficiales; si no está, Qwen3-4B de texto o plantilla por motor. Botón «Mejorar ahora y
  revisar» con «Usar este texto». Se descarga desde el Estudio; el entorno `enhance` se actualiza solo.

**Fase 2 · Fotograma a fotograma**
- Nueva pestaña: fotograma inicial + final + descripción → vídeo de 5 a 20 s con LTX
  (`--image fin last <fuerza> guide`), fidelidad Alta (1,0) o Media (0,7), proporción y formatos.
  Si falta LTX, la pestaña ofrece descargar LTX-2.3 int4 (≈29 GB, sin cuenta) o LTX-2.5 q8.
- «Usar como fotograma 1» desde cualquier vídeo; CLI `ascv2 animate --flf`.
- Traza: `workflow`, `end_strength`, `aspect`, `duration_s`, `memory_risk`, `exports`.

**Correcciones de la revisión de código (subagente)**
- Cerrar la ventana de Terminal (SIGHUP), «Cerrar ASCV2» o actualizar detienen también el motor en
  marcha (corre en su propia sesión y antes podía seguir ocupando la GPU y el disco).
- En modo Terminal los registros `logs/lanzador.log` y `logs/servidor.log` se siguen escribiendo (`tee`).
- «Aleatoria» en la semilla ya no la sustituye la política global de semilla fija; la opción inicial
  sigue esa política. La casilla «Mejorar el texto» y los formatos por defecto se envían como se ven.
- Estudio y Fotograma a fotograma ya no muestran las tareas de la otra pestaña.
- `video.json` se actualiza bajo un único cerrojo; exportar un vídeo borrado no recrea la carpeta.
- Entradas malformadas (guía «abc», duración infinita, formatos no textuales) → error 400 claro.
- Audio de las exportaciones con alternativa (libopus → libvorbis → sin sonido) según el ffmpeg.
- El entorno de mejora se reinstala una sola vez (cerrojo) y en segundo plano al arrancar tras actualizar.
- El lanzador distingue «ya abierto» (10) de «ya se está iniciando» (11).


## 1.0.1 · Corrección del arranque (2026-12-11)

- **«Abrir ASCV2» no arrancaba la interfaz** (`127.0.0.1:7861` no respondía). Causa: el lanzador
  separaba el servidor con `nohup … &` y terminaba; al acabar el proceso principal de una app,
  launchd mata el resto de su grupo de procesos, servidor incluido. Ahora el servidor es hijo del
  lanzador y «Abrir ASCV2.app» es un applet AppleScript que permanece abierto (Dock): reabrir →
  navegador; Salir → apagado ordenado; apagado desde la web → el applet se cierra solo.
- `ascv2.sh estado|cerrar`; el servidor escribe `runtime/servidor.pid` y `runtime/servidor.port`.
- Nuevo «Diagnóstico ASCV2.command» (arranque en Terminal con el error en pantalla).
- El instalador espera a que la interfaz responda y, si no, muestra las últimas líneas de los registros.
- Errores de arranque del servidor ahora avisan con una alerta y quedan en `logs/servidor.log`.

## 1.0.0 · Fase 1 completa (2026-12-11)

- Etapa 0 · Instalación portátil en disco Thunderbolt APFS: instalador `.command`, uv 0.11.32 con
  SHA-256, Python 3.12 autónomo, entornos desde `uv.lock`, lanzador «Abrir ASCV2.app» autorreparable.
- Etapa 1 · Motor principal Wan 2.2 TI2V 5B (q8/q4 + respaldo de conversión local) con CLI
  `ascv2 animate` y trazabilidad `video.json`.
- Etapa 2 · Borrador FastWan 5B en 3 pasos (planificador DMD sobre mlx-video).
- Etapa 3 · LTX-2.5 q8 `--low-ram` con audio y fotograma final; respaldo LTX-2.3 int4 + Gemma-3.
  Wan 2.2 I2V A14B q4 experimental.
- Etapa 4 · Interfaz web local en español, modo oscuro: asistente de 7 pasos, estudio, proyectos,
  gestor de modelos (descargas reanudables, commit fijado, SHA-256, deduplicación), cola de tareas.
- Etapa 5 · Protocolo de evaluación: conjunto de 10 casos, ejecución reanudable, métricas
  VBench/VBench++ (DINOv2, CLIP, parpadeo, suavidad y grado de movimiento aproximados), evaluación
  ciega, regla de decisión e informe.
- Revisión de código (subagente) y correcciones: reparación real de modelos dañados (antes se
  reutilizaba el blob dañado), conversión automática de `wan5b-q4-conv`, endpoints largos fuera del
  bucle de eventos, segundo doble clic en «Abrir ASCV2» reabre el navegador, imágenes de evaluación
  normalizadas a PNG, descargas de paquetes solapadas, fotograma final oculto, línea del motor en
  vivo, tokenizador umT5 local y fijado, tamaño de fotos cuadradas, LTX-2.3 solo destilado, nombres de
  evaluación validados, Spotlight según `mdutil`, prueba de velocidad solo por POST, plantilla de
  prompts por palabras completas, estado de tareas seguro entre hilos.
- Etapa 6 · Documentación, pruebas automáticas (pytest) y preparación para fases futuras
  (encadenado por último fotograma, audio, escalado, firma).
