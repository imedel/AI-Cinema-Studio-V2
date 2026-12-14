# Gestor de modelos

Aquí descargas, verificas, actualizas y borras los **modelos** (los «cerebros» de cada motor) y preparas los **entornos** de Python de cada uno. Todo queda en el disco de ASCV2.

![Gestor de modelos](img/modelos.webp)

## Paquetes

Tarjetas con conjuntos recomendados y su tamaño total:

- **Básico**: FastWan 5B + Wan 5B q4. Empezar con la descarga más pequeña.
- **Recomendado**: añade Wan 5B q8 (render final) y LTX-2.5 (sonido, hasta 20 s).
- **Completo**: añade Wan A14B (experimental) y LTX-2.3 int4 (respaldo).

**Instalar paquete** descarga lo que falte. Después pulsa **Preparar / reparar entornos**.

## Tabla de modelos

Cada fila: nombre, identificador, repositorio de origen (enlace), notas, **tamaño**, **licencia** (con aviso si requiere cuenta de Hugging Face) y **versión instalada** (commit exacto).

| Botón | Qué hace |
|---|---|
| **Descargar / Reanudar** | Descarga el modelo; si se cortó, continúa donde lo dejó. |
| **Verificar** | Comprueba la huella SHA-256 de cada fichero (detecta ficheros dañados). |
| **Actualizar** | Busca una versión más nueva del modelo en su repositorio y la descarga. |
| **Borrar** | Libera el espacio (habrá que descargarlo de nuevo para usarlo). |

Modelos para **personajes** (2.2, opcionales): **FLUX.2 [klein] 4B** (≈ 16 GB, Apache-2.0, sin cuenta) crea retratos y vistas de referencia y coloca personajes en los fotogramas; **LTX-2.5 IC-LoRA Ingredients** (1,3 GB, requiere aceptar la licencia en Hugging Face y LTX-2.5 q8) mantiene la identidad con la hoja de referencia. Ver [Personajes](#/ayuda/personajes).

Modelos de apoyo: **Qwen3-VL-4B** (mejora de texto mirando la foto, 3,1 GB), **Qwen3-4B** (mejora de texto sin ver la foto), **Qwen3-TTS Base / VoiceDesign** y **Whisper** (voces y subtítulos, ver [Voces](#/ayuda/voces)), tokenizador umT5 y Gemma 3 (codificadores de texto), DINOv2 y CLIP (métricas de evaluación).

**DINOv2-small** (0,1 GB, Apache-2.0) aparece en la lista desde la 2.2.2 con su botón **Descargar**. Lo usa **Comprobar la coherencia al terminar** en [Personajes](#/ayuda/personajes) y la pestaña [Evaluación](#/ayuda/evaluacion). El entorno «eval» se prepara solo la primera vez que se usa.

![DINOv2 en el Gestor de modelos](img/modelos-dinov2.webp)

## Tareas

Las descargas, verificaciones y preparaciones en curso, con barra de progreso, mensaje y **Cancelar**.

## Entornos y cuenta

- **Entornos** (`core`, `wan`, `ltx`, `enhance`, `eval`, `tts`, `image`): cada motor tiene su propio entorno con versiones exactas (`uv.lock`), para que una actualización de un motor no rompa otro. Estado *listo* o el motivo.
- **Preparar / reparar entornos**: instala o repara los entornos de los modelos instalados y hace las conversiones necesarias.
- **Token de Hugging Face**: necesario para modelos con licencia que hay que aceptar (LTX-2.5, Gemma). Se guarda en el **llavero de macOS**, nunca en un fichero. **Borrar** lo elimina.
- **Ejecutar prueba automática**: genera un vídeo mínimo con cada motor instalado para comprobar que todo funciona.
- **Abrir el asistente de nuevo**: repite el asistente de la primera vez (comprobaciones del sistema, paquete, descargas).

## Espacio en disco

Los ficheros idénticos entre modelos se guardan una sola vez (almacén por contenido). Si te falta espacio, borra los modelos que no uses (por ejemplo, Wan 5B q4 si ya tienes q8).
