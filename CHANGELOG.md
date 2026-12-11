# Cambios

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
