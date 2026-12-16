# Estudio

El **Estudio** convierte **una foto** en un vídeo. La pantalla tiene dos columnas: a la izquierda preparas el proyecto en cinco bloques numerados y a la derecha ves el progreso y el resultado.

![Estudio: imagen, texto, calidad y motor](img/estudio.webp)

## 1 · Imagen

- **Qué es**: el primer fotograma del vídeo. El modelo conserva a la persona, el objeto y el lugar de la foto y los pone en movimiento.
- **Formatos**: JPG, PNG, HEIC (fotos del iPhone), WEBP, TIFF, BMP. Hasta 60 MB.
- **Consejos**: foto nítida, bien iluminada y con el sujeto completo. Evita textos y logotipos pequeños: los modelos de vídeo los deforman.
- ASCV2 guarda una copia en el proyecto (`input.*`) y la versión ajustada al tamaño del modelo (`input_prepared.png`).

## 🎭 Personaje en la imagen (2.3, opcional)

Pon **uno de tus avatares** dentro de la foto y que sea **él** durante todo el vídeo, sin deformarse.

![Elegir el avatar y dónde está](img/estudio-personaje.webp)

1. Sube la imagen (bloque 1) y marca **Añadir uno de mis avatares a esta imagen**.
2. Marca **Usar** en el avatar (hasta 4). En **Dónde está y qué hace** escribe, en el idioma del texto, dónde colocarlo y qué hace: *«sitting on the left sofa, looks at the camera and smiles»*.
3. Pulsa **✨ Añadir a la imagen (vista previa)**. FLUX.2 [klein] lo coloca a **≈1 megapíxel** con **3 vistas** suyas (frontal, cuerpo entero y tres cuartos), una pasada por personaje, y conserva el resto de la escena. Tarda alrededor de un minuto por personaje.

   ![Vista previa: original y con el personaje](img/estudio-vista-previa.webp)

4. Compara la **original** con la **compuesta**. Si tienes DINOv2, verás el **parecido** con sus fotos: sirve para elegir entre versiones (más alto, más fiel). Si la cara no es la suya, pulsa **Otra versión** (otra semilla). Si ninguna convence, añade vistas al avatar.
5. Pulsa **✓ Usar esta imagen para el vídeo**. Esa imagen pasa a ser la del vídeo. **↩ Volver a la imagen original** deshace el cambio.
6. Revisa el panel **★ Opciones recomendadas** y pulsa **★ Aplicar recomendaciones**. Por ejemplo: motor LTX, hoja de referencia, *una pasada a resolución completa*, resolución *Personaje* 768×448 y 5 s. Todo se explica en [Personaje fiel](#/ayuda/fidelidad).

   ![Refinado con la hoja y colocar en la imagen](img/estudio-personaje-opciones.webp)

**2.3.2 · Cómo empieza el vídeo.** Con la hoja de referencia aparece la opción **Cómo empieza el vídeo**:

- **Desde la hoja (★):** tu imagen es el **escenario**. Va a la hoja como panel del lugar y el vídeo nace del personaje de la hoja en ese sitio. Así se entrenó *Ingredients* y es lo que mantiene la misma cara de principio a fin. En este modo **no hace falta** «Añadir a la imagen»: mejor una imagen del lugar **sin personas**.
- **Exactamente tu imagen:** el fotograma 0 es tu imagen (por ejemplo, la compuesta con la vista previa). La cara puede parecerse menos.

Junto a ella están **Fuerza de la hoja** (★ 1,3) y **Vigilar la cara** (★, necesita *Identidad facial*). Con *Vigilar la cara*, ASCV2 mide si el personaje sigue siendo él y, si no, repite con otra semilla. La ficha del resultado muestra la curva de parecido. Antes, completa el kit y analiza las caras del avatar en [Avatares](#/ayuda/avatares).

Con personaje, el texto del bloque 2 es opcional: describe el ambiente o la cámara. ASCV2 añade la descripción del personaje por su aspecto (el modelo no sabe quién es «Ana», pero sí cómo es). Si no quieres vista previa, marca **O colocarlo automáticamente al generar**. Los personajes necesitan el motor **LTX**.

## 2 · ¿Qué debe pasar? (texto)

Describe **el movimiento**, no la foto: el modelo ya ve lo que hay. Funciona bien la fórmula **sujeto + acción + cámara + ambiente**: «la mujer sonríe y gira la cabeza, la cámara se acerca despacio, luz cálida de atardecer».

- **Atajos** (*Acercarse, Alejarse, Paneo, Órbita, Sonrisa, Viento, Agua, Fija*): añaden frases de movimiento probadas.
- **Mejorar el texto al generar**: antes de generar, ASCV2 reescribe tu idea (en inglés o en español, según elijas) con las instrucciones **oficiales del motor** y una **skill específica del motor** (ver abajo). La etiqueta muestra qué vía se usará:
  - *mira tu foto · Qwen3-VL*: un modelo de visión **mira la imagen** (como los mejoradores oficiales de Wan y LTX). Es la mejor opción.
  - *LLM de texto · Qwen3*: reescribe sin ver la foto.
  - *plantilla sin IA*: reglas fijas, siempre disponible.
- **Idioma del texto mejorado** (nuevo en 2.2): **Inglés** (recomendado, es el idioma con el que se entrenaron los modelos de vídeo) o **Español** (para leer y retocar el texto con comodidad; los modelos lo entienden, aunque pueden seguirlo algo peor). El diálogo entre comillas se queda en su idioma. El valor por defecto se elige en [Ajustes](#/ayuda/ajustes).
- **✨ Mejorar ahora y revisar**: hace la mejora sin generar, para que leas el resultado. **Usar este texto** lo pone en la casilla (y desmarca la mejora automática para que se envíe tal cual).
- **Skill del motor** y **Ver skill**: muestra la skill que se aplicará, su fundamento y las instrucciones completas que recibe el modelo.

### Skills de mejora por motor

Cada motor se entrenó con descripciones de un estilo distinto, y un texto parecido a esos datos se sigue mejor. Por eso la mejora usa una skill distinta por motor:

| Skill | Motor | Palabras | Cámara | Sonido |
|---|---|---|---|---|
| FastWan | FastWan 5B (3 pasos, sin guía) | 40–70 | un solo movimiento sencillo | no |
| Wan 5B | Wan2.2 TI2V 5B | 50–100 | movimiento + cámara con vocabulario de cine | no |
| Wan A14B | Wan2.2 I2V A14B (MoE) | 60–100 | primero la trayectoria global, luego el detalle | no |
| LTX-2.3 | LTX-2.3 | 80–200 | solo si la pides | sí, entrelazado |
| LTX-2.5 | LTX-2.5 | 150–220 | plano, cámara y punto de vista siempre | sí, completo |
| Fotograma a fotograma | LTX con dos imágenes | 60–160 | explica el cambio de encuadre | sí |

Además, la skill recibe la **duración** del clip (para no pedir más acciones de las que caben: 1 acción hasta 4 s, 2 hasta 7 s…) y, en LTX, un **límite de palabras habladas** (≈ 2,5 palabras por segundo). Si añades **audio propio o narración** (bloque 5), las skills con sonido **no escriben diálogos** para no competir con tu audio. Las skills están en `ASCV2/app/skills/` y citan sus fuentes.

## 3 · Calidad y motor

- **⚡ Borrador**: resolución media y menos pasos. Para probar ideas en minutos.
- **🎬 Final**: más resolución y pasos. Úsalo cuando el movimiento te guste (con la misma semilla).
- **Motor**: *Automático* usa el motor por defecto de cada calidad (lo decide la evaluación comparativa o la recomendación de fábrica). La línea de debajo indica modelo, fps, duración máxima y si genera sonido.

## 4 · Formato y duración

![Opciones avanzadas desplegadas](img/estudio-avanzadas.webp)

Con un personaje, la **Resolución** ofrece además **Personaje · 768×448**: el tamaño con el que se entrenó la hoja de referencia *Ingredients*. Junto a la duración y en cada lista aparece **★ recomendado con personaje**.

![Resolución Personaje recomendada](img/estudio-resolucion-personaje.webp)

- **Proporción del vídeo**:
  - *Como la foto*: no recorta nada.
  - *16:9 horizontal*: YouTube, televisión, ordenador, LinkedIn, X.
  - *9:16 vertical*: TikTok, Reels, Shorts, Historias, WhatsApp Estados.
  - *1:1 cuadrado* y *4:5 vertical de muro*: muro de Instagram y Facebook (4:5 es el que más ocupa sin recortarse).
  - *2:3 vertical*: pines de vídeo de Pinterest.
  - *21:9 panorámico cine*: estética de cine; en la mayoría de pantallas se verá con bandas.
- **Duración**: deslizador en segundos. Debajo ves los fotogramas y los fps. El máximo es el del modelo (Wan ≈ 5 s; LTX hasta 20 s). Más duración = más memoria: si aparece un aviso ámbar o rojo, baja la duración o la resolución.
- **Formatos de salida**: copias que se crean al terminar (el MP4 original siempre se guarda):
  - *MP4 · H.264 · Full HD / HD / tamaño nativo*: el formato universal para todas las redes.
  - *MP4 · HEVC (H.265)*: la mitad de tamaño con la misma calidad; ideal para iPhone, Fotos y Keynote.
  - *MOV · ProRes 422 HQ*: para editar en Final Cut, DaVinci Resolve o Premiere.
  - *WebM · VP9*: para webs.
  - *GIF animado*: para WhatsApp, Slack o correo (sin sonido).
- **Se generará**: resumen exacto de píxeles, fotogramas y segundos.

### Opciones avanzadas (todas tienen un valor recomendado)

- **Semilla**: el «azar» de la generación. *Aleatoria* da un vídeo distinto cada vez; *Fija* repite exactamente el mismo vídeo con la misma foto, texto y ajustes. Fíjala cuando un borrador te guste y genera en Final.
- **Resolución**: *Baja / Media / Alta*, como área en píxeles; ancho y alto se calculan para la proporción y el múltiplo que exige el modelo (32 en Wan). Más resolución = más detalle, tiempo y memoria.
- **Pasos de difusión**: cuántas veces se refina el vídeo partiendo de ruido. Por encima del recomendado la mejora es pequeña y el tiempo crece en proporción; por debajo aparecen manchas. FastWan (3) y LTX destilado (8 + 3) usan pasos fijos.
- **Guía del texto (CFG)**: cuánto obedece al texto frente a lo que «cree» natural. Alto = literal (puede saturar colores o crear artefactos); bajo = más natural (puede ignorar partes del texto). Wan 5B recomienda 5.
- **Si la foto no tiene la proporción elegida**: *Automático* recorta si la diferencia es ≤ 20 % y si no rellena; *Recortar los bordes*; *Rellenar con la propia foto desenfocada* (no corta nada).
- **Modo LTX** (solo LTX): *Destilado* (rápido, recomendado), *Dos etapas* (más detalle, más lento), *Una etapa* (permite elegir pasos), *Dos etapas HQ* (máxima calidad, muy lento). **Ahorro de memoria**: lee el modelo del disco por partes; más lento pero evita quedarse sin memoria en 24 GB.
- **Texto negativo**: lo que no quieres ver. Vacío = el oficial del modelo (Wan). En LTX solo se usa en los modos no destilados. *Usar sugerencia* rellena uno de uso general.
- **↺ Restablecer valores recomendados**: vuelve a los valores de fábrica.

## 5 · Audio y subtítulos (opcional)

![Audio, narración y subtítulos](img/estudio-audio.webp)

Todo se monta **después** de generar el vídeo, cuando el motor ya ha liberado la memoria. El vídeo original del motor se conserva y se crea `video_final.mp4`.

- **Añadir audio al vídeo**:
  - **🗣 Narración con una voz**: elige una voz guardada en [Voces](#/ayuda/voces) (español de España o inglés) y escribe el texto. Debajo verás cuántos segundos durará (≈ 150 palabras por minuto).
  - **🎵 Subir un audio**: WAV, MP3, M4A, AAC, FLAC, OGG o AIFF (voz en español o inglés, música…). Indica el **idioma** si vas a pedir subtítulos automáticos.
  - **Sonido original del vídeo**: *Sustituir* (solo se oye tu audio) o *Mezclar* (si el motor generó sonido —LTX—, se mantiene debajo y **baja automáticamente** cuando suena tu audio).
  - **Si el audio dura más que el vídeo**: *Alargar vídeo* congela el último fotograma hasta que acaba el audio (máximo +60 s); *Recortar audio* lo corta con un fundido de 0,3 s.
  - **Volumen**: el audio se normaliza a **−16 LUFS** (nivel estándar en redes y móviles, medido según ITU-R BS.1770) y después se aplica este porcentaje.
- **Añadir subtítulos** (siempre se guarda también `subtitulos.srt`):
  - **Automáticos**: transcribe el audio con Whisper large-v3-turbo, con marcas de tiempo. Si narras con una voz y no tienes Whisper, reparte el texto de la narración.
  - **Escribirlos yo**: ASCV2 los divide en bloques y los reparte a lo largo del audio (o del vídeo).
  - Normas de legibilidad: líneas de **≤ 42 caracteres**, **≤ 2 líneas**, entre 1 y 7 s por bloque, sin solapes (guías de estilo profesionales de subtitulado).
  - **Grabarlos en la imagen**: imprescindible para Instagram, TikTok y Shorts, que no muestran pistas de subtítulos. Se colocan en la **zona segura** (más altos en vertical, para no quedar bajo los botones). Sin marcar, van como **pista** dentro del MP4 que se activa en el reproductor.

## Guardar, generar y encadenar proyectos

- **Guardar este proyecto en** (si tienes una carpeta propia en Ajustes): *Carpeta predeterminada* o *Mi carpeta*.
- **🎬 Generar vídeo**: lo pone en marcha y muestra el progreso a la derecha (fase, paso, tiempo). **Cancelar** detiene el motor al momento.
- **＋ Añadir a la cola**: lo pone en la [Cola](#/ayuda/cola) y **deja el Estudio libre** con la misma configuración para que prepares el siguiente proyecto (nueva foto, nuevo texto). Los trabajos se hacen de uno en uno y entre uno y otro ASCV2 **libera la memoria**.

## El resultado

![Vídeo terminado con su ficha técnica](img/estudio-resultado.webp)

- **⬇ Descargar MP4** (el final, con audio y subtítulos si los pediste) y **JSON** (trazabilidad completa).
- **↪ Continuar desde el último fotograma**: el último fotograma pasa a ser la imagen del siguiente clip (para vídeos más largos).
- **⇢ Usar como fotograma 1**: lo lleva a *Fotograma a fotograma*.
- **Regenerar idéntico**: repite el vídeo con los mismos parámetros y lo compara bit a bit / PSNR con el original.
- **Mostrar en Finder** y **⇪ Exportar para redes sociales u otros formatos** (también después).
- **Ficha**: motor y versión exacta del modelo, tamaño, fotogramas, fps, semilla, pasos, guía, tiempo total y por paso, pico de memoria, presión de memoria, swap y el texto realmente usado.
