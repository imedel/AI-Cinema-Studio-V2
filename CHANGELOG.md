# Cambios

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
