# Proyectos

Aquí están **todos tus vídeos**, del más reciente al más antiguo, de la **carpeta predeterminada** y de **tu carpeta propia** (si la tienes configurada en Ajustes).

![Proyectos](img/proyectos.webp)

## Cada tarjeta

- **Vídeo** con controles (se reproduce el vídeo final: con tu audio y subtítulos si los añadiste).
- **Texto** original del proyecto.
- **Marcas**: 📁 *mi carpeta* (guardado en tu carpeta propia), 🔊 *audio*, 💬 *.srt* (descarga los subtítulos), *fotograma a fotograma*, motor, calidad (Borrador/Final), tamaño, duración, semilla, tiempo de generación y un punto de color con la **presión de memoria máxima** (verde, ámbar, rojo).
- El identificador del proyecto (carpeta) al pie.

## Botones

| Botón | Qué hace |
|---|---|
| **⬇ MP4** | Descarga el vídeo (final). |
| **JSON** | Abre la trazabilidad completa (modelo y versión exacta, parámetros, texto usado, tiempos, memoria, audio, subtítulos, exportaciones). |
| **↪ Continuar** | Lleva el último fotograma al Estudio como imagen nueva. |
| **Regenerar** | Repite el vídeo con los mismos parámetros y semilla, y lo compara con el original (idéntico bit a bit, píxeles idénticos o PSNR). La narración y los subtítulos no se repiten. |
| **Borrar** | Elimina la carpeta del proyecto (vídeo, exportaciones, audio, JSON). No se puede deshacer. |
| **⇪ Exportar…** | Crea copias en otros formatos o proporciones (ver abajo). |

## Exportar después

Despliega **⇪ Exportar para redes sociales u otros formatos**:

- **Proporción final**: si eliges una distinta a la del vídeo, se recorta al centro (por ejemplo, de 16:9 a 9:16 para Reels).
- **Formatos**: MP4 H.264 (Full HD, HD, nativo), HEVC, ProRes 422 HQ, WebM VP9 y GIF. Los no disponibles en el ffmpeg de tu Mac aparecen atenuados.
- **Exportar**: se hace en segundo plano (no ocupa la cola de la GPU). Al terminar aparece un botón ⬇ por formato.

## Dónde están los ficheros

Cada proyecto es una carpeta `AAAA-MM-DD/HHMMSS_motor_calidad_sSEMILLA` con:

- `video.mp4` — el vídeo tal como lo creó el motor (nunca se modifica).
- `video_final.mp4` — con tu audio, narración o subtítulos (si los pediste).
- `subtitulos.srt`, `narracion.wav` o `audio_original.*` — según el caso.
- `video_<formato>.*` — exportaciones.
- `input.*`, `input_prepared.png` — tu foto y su versión ajustada.
- `video.json` y `log.txt` — trazabilidad y registro del motor.

Los proyectos de la carpeta propia aparecen con el prefijo `@propia/` en su identificador.
