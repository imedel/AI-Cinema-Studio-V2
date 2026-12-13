# Voces

En **Voces** creas y guardas las voces con las que ASCV2 **narra** tus vídeos del Estudio. Hay dos caminos: **clonar** una voz real (la tuya o la de alguien que te dé permiso) o **crear voces predefinidas** en **español de España** e **inglés**, masculinas y femeninas. Todo se hace en tu Mac: ningún audio sale a internet.

![Voces: mis voces, clonar y predefinidas](img/voces.webp)

## Los modelos (una sola descarga, ≈ 7,8 GB)

| Modelo | Para qué | Tamaño | Licencia |
|---|---|---|---|
| **Qwen3-TTS 1.7B Base** (8 bits) | Clonar voces y **narrar** con cualquier voz guardada | 3,1 GB | Apache-2.0 |
| **Qwen3-TTS 1.7B VoiceDesign** (8 bits) | Crear voces a partir de una descripción (las predefinidas) | 3,1 GB | Apache-2.0 |
| **Whisper large-v3-turbo** | Transcribir la grabación al clonar y los **subtítulos automáticos** | 1,6 GB | MIT |

Si falta alguno, la pestaña muestra **Descargar los 3 modelos**. La primera vez que uses una voz, ASCV2 prepara su entorno (`tts`, unos minutos). Qwen3-TTS admite español, inglés y otros 8 idiomas; Apache-2.0 y MIT permiten uso comercial.

## Mis voces

Cada tarjeta muestra el **nombre**, el **idioma** (ES/EN), el **género**, el **tipo** (*clonada*, *predefinida* o *diseñada*), la duración de la referencia, un reproductor y la frase de referencia.

| Botón | Qué hace |
|---|---|
| **▶ Probar con un texto** | Narra la frase que escribas con esa voz (queda en la tarjeta para escucharla). |
| **Renombrar** | Cambia el nombre con el que aparece en el Estudio. |
| **Borrar** | Elimina la voz (no afecta a los vídeos ya narrados). |
| **Guardar** (borrador) | Conserva una voz recién creada. |
| **↻ Volver a crear** (borrador) | Genera otra variante de la misma descripción y descarta la anterior. |
| **Descartar** (borrador) | Elimina el borrador. |

## Clonar una voz

1. **Nombre**, **Idioma** (español o inglés) y **Género** (solo para organizarlas).
2. **Grabar con el micrófono** (el navegador pedirá permiso; máximo 20 s) o **Subir un audio**.
3. **Lo que se dice en la grabación**: escríbelo exactamente. Si tienes Whisper, puedes dejarlo vacío y se transcribe solo.
4. Marca la **confirmación de permiso** y pulsa **Clonar y guardar la voz**.

Cómo conseguir una buena clonación:

- **8–15 s** de **una sola persona**, hablando con naturalidad, en una habitación sin eco y **sin música**. Mínimo 3 s; se usan hasta 20 s.
- Frases completas, con entonación normal (no leas listas). Por ejemplo: «Hola, me llamo… Hoy os voy a enseñar cómo una foto se convierte en vídeo. Es más fácil de lo que parece.»
- ASCV2 convierte la grabación a 24 kHz mono, quita silencios al principio y al final y aplica un filtro de graves.

Por dentro, Qwen3-TTS Base usa la grabación y su transcripción como **ejemplo en contexto** (modo ICL) para imitar timbre, ritmo y acento.

## Voces predefinidas

Ocho voces listas para crear, con su uso recomendado:

| Voz | Idioma y acento | Género · edad | Uso |
|---|---|---|---|
| **Lucía** | Español de España (castellano) | Femenina · 30–40 | Narración cálida: documentales, presentaciones, servicios |
| **Carmen** | Español de España | Femenina · 50–60 | Serena y madura: salud y bienestar, institucional |
| **Javier** | Español de España | Masculina · 35–45 | Barítono cálido: cine, automoción, marcas premium |
| **Diego** | Español de España | Masculina · 20–30 | Joven y enérgico: redes sociales, moda, deporte |
| **Emma** | Inglés británico | Femenina · 30–40 | Elegante: lujo, belleza, documental |
| **Oliver** | Inglés británico | Masculina · 40–50 | Narrador grave: cine, motor, historia |
| **Grace** | Inglés americano | Femenina · 25–35 | Cercana: tutoriales, producto, redes |
| **Jack** | Inglés americano | Masculina · 30–40 | Seguro: tráileres, deporte, tecnología |

Pulsa **Crear esta voz**: VoiceDesign genera una frase con esa descripción. Escúchala y **Guardar** o **↻ Volver a crear** (cada creación sale algo distinta). Al guardarla, esa frase pasa a ser la **referencia** y la voz se usa con el modelo Base, igual que una clonada (flujo «Voice Design → Clone» recomendado por Qwen): así suena **siempre igual** en todos tus proyectos.

**Diseñar una voz a medida**: escribe una descripción (mejor en inglés): edad, género, acento («native Castilian Spanish speaker from Spain»), tono, timbre, ritmo y estilo.

## Usar una voz en un proyecto

En el **Estudio → 5 · Audio y subtítulos → Narración con una voz**: elige la voz, escribe el texto y genera. La narración se crea después del vídeo, se normaliza a −16 LUFS y se monta con las opciones de sonido y duración elegidas.

## Uso responsable

- Clona solo voces propias o con **permiso expreso** de la persona. ASCV2 lo guarda en la voz (`consent`).
- El Reglamento europeo de IA (art. 50) obliga a indicar que un audio es **sintético** cuando se publica. ASCV2 lo anota en el `video.json` (`synthetic: true`).
