# Personajes

Novedad de la versión 2.2. En **Fotograma a fotograma** puedes añadir **personajes con nombre** al vídeo de transición: aparecen, se mueven, se relacionan entre ellos e incluso **hablan con la boca sincronizada**. Cada personaje (avatar) se crea una vez y queda **guardado** en tu biblioteca para usarlo en otros vídeos y proyectos. Desde la 2.2.1 la biblioteca tiene su propia pestaña, [Avatares](#/ayuda/avatares), con una **carpeta fija** que puedes elegir (por ejemplo en tu disco externo).

![Personajes en la escena](img/personajes-escena.webp)

## Cómo funciona, en cuatro pasos

1. **Crea el personaje** (o elige uno guardado): nombre, aspecto y unas fotos de referencia.
2. **Ponlo en la escena**: marca *En la escena* (hasta **4** personajes), di cuándo aparece y qué hace.
3. **Escribe el diálogo** (opcional): una frase por turno, cada una de un personaje.
4. Pulsa **🗺 Ver el plan de la escena** para revisar los tramos y, si te convence, genera el vídeo.

## 1 · Crear un personaje

Hay dos sitios para crearlo, y los dos guardan en la misma carpeta de avatares:

- **Fotograma a fotograma → Personajes → ＋ Crear avatar ahora**. El botón está siempre a la vista, aunque la casilla *Añadir personajes* esté sin marcar. El avatar entra directamente en la escena.
- **Pestaña [Avatares](#/ayuda/avatares) → ＋ Crear avatar**. Para preparar la biblioteca con calma, sin ningún vídeo abierto.

Escribe el nombre. Los nombres no se pueden repetir, porque las relaciones se guardan por nombre.

![Crear personaje](img/personajes-nuevo.webp)

En la ficha del personaje:

| Campo | Para qué sirve |
|---|---|
| **Nombre** | Para ti y para decidir cómo se relaciona con los demás. El modelo de vídeo **no conoce los nombres**: en el texto que recibe, «Ana» se sustituye por su aspecto. |
| **Aspecto** y **Aspecto en inglés** | Cómo es y qué ropa lleva: «mujer de unos 35 años, pelo castaño rizado, bata blanca». Es lo que el modelo lee en lugar del nombre. Rellena también la versión en inglés si el texto del vídeo va en inglés (lo recomendado). |
| **Papel** | Protagonista, presentador/a, profesional, cliente… Quien presenta, atiende o protagoniza **lleva la conversación** si no hay otra pista. |
| **Voz** | Una voz guardada de la pestaña [Voces](#/ayuda/voces). Solo hace falta para el modo *Voces guardadas*. |
| **Personalidad** | Opcional: cómo se comporta («cercana, sonríe a menudo»). |
| **Relación con otros personajes** | Por nombre: amigos, pareja, familia, compañeros, *le atiende (es su profesional)*, *es su cliente*, jefe/a, profesor/a, rivales o desconocidos. Define cómo se saludan, la distancia y quién habla primero. |
| **¿Qué va a hacer en los vídeos?** | Habla, camina, se gira, interactúa, se le ve de espaldas. Con esto el asesor calcula cuántas fotos de referencia necesita. |
| **Permiso** | Si es una persona real, confirma que tienes su permiso para usar su imagen (y su voz). Sin esta casilla no se pueden subir fotos. |

![Ficha del personaje](img/personajes-editor.webp)

## 2 · ¿Cuántas imágenes de referencia necesita?

El **asesor de referencias** (columna derecha de la ficha) dice cuántas imágenes conviene subir y **qué vista** debe tener cada una, según lo que va a hacer el personaje:

| Lo que hará | Vistas que pide |
|---|---|
| Siempre | **Primer plano frontal**: fija la cara. Es la imagen más importante. |
| Habla | Frontal + **tres cuartos** (y una imagen más, por ejemplo otra expresión, para la boca). |
| Entra o sale andando, se ve entero | **Cuerpo entero**: fija ropa, complexión y altura. |
| Se gira o se ve de lado | Tres cuartos + **perfil**. |
| Interactúa con otros | Tres cuartos + cuerpo entero. |
| Se le ve de espaldas | **De espaldas**. |

- **Mínimo 1** (el primer plano frontal), **recomendadas entre 3 y 6** según los usos, **máximo 6**.
- Por qué 3–6: los métodos de personalización de identidad trabajan con **3–5 imágenes por sujeto** (DreamBooth, Ruiz et al., CVPR 2023) y varias fotos distintas de la misma persona mejoran la fidelidad (PhotoMaker, Li et al., CVPR 2024). La guía de Lightricks para *Ingredients* pide un **primer plano frontal + vistas giradas** sobre fondo negro. Por encima de 6 no caben con detalle en la hoja de referencia.

El asesor también **revisa cada foto**:

- **Tamaño**: lo ideal es al menos **768 px** de lado corto; por debajo de 384 px no sirve.
- **Nitidez**: mide la varianza del laplaciano (Pech-Pacheco et al., ICPR 2000); por debajo de 100 la foto parece movida o desenfocada.
- **Duplicados**: compara una huella de cada imagen (*dHash*); si dos son casi iguales, la segunda no aporta información.

![Asesor de referencias](img/personajes-asesor.webp)

**Consejos para las fotos:** fondo liso y sin texto ni marcas de agua, una sola persona por foto, luz uniforme, cara despejada (sin gafas de sol ni pelo que la tape) y **la misma ropa que llevará en el vídeo**. Mejor pocas fotos variadas que muchas casi iguales.

### Crear las imágenes con IA (opcional)

Si instalas **FLUX.2 [klein] 4B** en el [Gestor de modelos](#/ayuda/modelos) (≈ 16 GB, licencia Apache-2.0, sin cuenta):

- **✨ Crear retrato desde el aspecto**: genera el primer plano frontal a partir de la descripción.
- **✨ Crear las vistas que faltan**: a partir de tus fotos, crea las vistas que pide el asesor (tres cuartos, perfil, cuerpo entero…) manteniendo la misma persona y la misma ropa.

Las imágenes creadas así se marcan como **IA** en la ficha. Todo se hace en tu Mac.

## 3 · Ponerlos en la escena

Marca **En la escena** en cada personaje que quieras (hasta 4). Para cada uno:

- **¿Cuándo aparece?** Está en el fotograma inicial · en el final (aparece durante el vídeo) · en los dos · entra en escena durante el vídeo · está al principio y sale.
- **Qué hace** (opcional): «sits down facing Ana». Puedes usar los nombres; se sustituyen por su aspecto.

**Diálogo**: pulsa **＋ Añadir frase**, elige quién habla y escribe la frase. Las frases se dicen **en el orden de la lista**, una por turno.

**¿Cómo interactúan?** (opcional): describe la interacción con tus palabras («Luis entra, saluda a Ana y ella le enseña el resultado en el espejo»). Si lo dejas vacío, **ASCV2 decide por los nombres**: busca la relación guardada entre cada pareja y aplica su estilo (por ejemplo, *profesional y cliente*: «la profesional atiende con trato tranquilo y profesional mientras el cliente escucha y asiente»). Quién lleva la conversación sale de la relación (quien atiende, dirige o enseña) o, si no la hay, del papel.

> Escribe las acciones y la interacción **en el idioma del texto** del vídeo (lo eliges en *Mejorar el texto*; inglés por defecto), porque se copian tal cual dentro del texto que recibe el modelo.

### Voz

![Voz y coherencia](img/personajes-opciones.webp)

| Opción | Qué pasa | Cuándo usarla |
|---|---|---|
| **Sin diálogo (solo gestos)** | No hay voz; las frases no se usan. | Escenas mudas o con música después. |
| **Voz generada por LTX** | LTX genera a la vez la voz y el movimiento de la boca a partir de la frase entre comillas (sincronía nativa). | Rápido; suena mejor **en inglés**. |
| **Voces guardadas + sincronía labial** | Cada frase se dice con la voz asignada en la ficha del personaje (pestaña Voces); ASCV2 monta una pista de diálogo y el vídeo se genera **guiado por ese audio** (modo *audio a vídeo* de LTX), así la boca sigue la voz. | Para una voz fiel en español o una voz clonada. |

Con varios personajes que hablan, el modelo no garantiza que mueva **solo** la boca de quien habla: funciona mejor con planos donde quien habla está de cara a cámara. Si el diálogo no cabe en la duración elegida: con *Voces guardadas* el vídeo se alarga lo justo para que quepa la pista (hasta el máximo de 20 s); en los demás modos el plan te avisa y propone una duración.

### Coherencia de los personajes

Mantener la misma cara, pelo y ropa durante todo el vídeo es lo más difícil. ASCV2 combina tres medidas:

1. **El nombre se sustituye por la descripción completa** en un texto global que se aplica a todo el vídeo, con la frase «cada personaje mantiene exactamente la misma cara, peinado, complexión y ropa durante todo el plano».
2. **Fotogramas inicial y final** como anclas (los personajes deberían aparecer en ellos).
3. **Hoja de referencia (IC-LoRA «Ingredients» de Lightricks)**: une las fotos de todos los personajes en una lámina sobre fondo negro (una columna por personaje: primer plano arriba, otras vistas abajo, sin texto) y el modelo la consulta durante todo el vídeo. Necesita **LTX-2.5 q8** y la IC-LoRA *Ingredients* (1,3 GB, requiere aceptar su licencia en Hugging Face). Para leer la hoja, el motor usa `ffprobe`. ASCV2 lo prepara solo desde la 2.2.2 (antes fallaba con «ffprobe not found on PATH»).

Opciones: **Automático** (usa la hoja de referencia si está instalada), **Hoja de referencia** u **Fotogramas + descripción** (cualquier LTX).

- **Colocar a los personajes en los fotogramas con FLUX.2**: si tus fotos de inicio o fin no incluyen a los personajes, FLUX.2 [klein] los coloca en ellas según cuándo aparece cada uno.
- **Comprobar la coherencia al terminar**: compara cada personaje con sus referencias a lo largo del vídeo (DINOv2, 2 muestras por segundo) y marca los momentos en que se parece menos. Es una **medida aproximada** que sirve para detectar cambios bruscos, no una prueba de identidad. Necesita **DINOv2-small** (0,1 GB, Apache-2.0). Si no lo tienes, al lado de la casilla aparece **Descargar DINOv2-small · 0,1 GB**. Al terminar la descarga, la casilla se activa sola. También está en el [Gestor de modelos](#/ayuda/modelos). La primera comprobación prepara el entorno «eval» (1–2 min).

  ![Descargar DINOv2 desde Personajes](img/personajes-dinov2.webp)

### ★ Opciones recomendadas (2.3)

En cuanto hay un personaje en la escena aparece el panel **★ Opciones recomendadas para un personaje fiel**. Cada control muestra **★** junto a la opción que mejor mantiene la cara y la ropa. **★ Aplicar recomendaciones** las elige por ti. Puedes cambiar después lo que quieras.

![Opciones recomendadas en Fotograma a fotograma](img/fotogramas-recomendaciones.webp)

Lo nuevo de la 2.3 en este apartado:

- **Refinado con la hoja**: *Una pasada a resolución completa* (★, el flujo oficial de Lightricks), *Dos etapas con la hoja también en el refinado* o *Dos etapas estándar* (más rápido, pero el último paso no ve la hoja).
- **La hoja usa el texto en dos partes** con el que se entrenó *Ingredients* (`Reference sheet: …` / `Generated video: …`) y al menos **121 fotogramas** (5 s). Si pides menos, ASCV2 alarga el vídeo.
- **Colocar con FLUX.2** compone ahora a **≈1 megapíxel** con **3 vistas** de cada personaje (antes: al tamaño del vídeo y una sola foto). Después reduce la imagen al tamaño del vídeo.
- **Vestuario fijo**: el fotograma final se compone mirando también el inicial ya compuesto, para que no cambien la ropa ni el peinado.

![Refinado con la hoja y vestuario fijo](img/fotogramas-personaje.webp)

El porqué de cada recomendación, con sus fuentes, está en [Personaje fiel](#/ayuda/fidelidad).

## 4 · El plan de la escena

**🗺 Ver el plan de la escena** muestra, sin generar nada, lo que recibirá el modelo:

![Plan de la escena](img/personajes-plan.webp)

- **Vía elegida** (hoja de referencia, audio a vídeo o normal) y por qué.
- **Interacción** de cada pareja y quién lleva la conversación.
- **Tramos**: tiempo, quién habla y el texto exacto. En el modo normal cada tramo se aplica solo a su franja del vídeo (*Prompt Relay* de LTX), así «Ana habla» y «Luis responde» no se mezclan. En los otros modos los tramos se encadenan en un párrafo («Primero… Después… Por último…»).
- **Duración necesaria**: el habla se calcula a ≈ 2,5 palabras por segundo más 0,4 s entre turnos. Si no cabe, el botón **Usar N s** ajusta la duración.

## Resultado

La ficha del vídeo indica los personajes, la vía usada y enlaces a la **hoja de referencia** y a la **pista de diálogo**. Si pediste la comprobación, la línea *Coherencia* resume el parecido de cada personaje con sus referencias y los momentos en que baja. *Regenerar idéntico* reutiliza la misma hoja, la misma pista y los mismos fotogramas.

## Dónde se guardan

En `ASCV2/personajes/<id>/`: una ficha `meta.json` y las imágenes `ref_*.png`. Borrar un personaje borra su carpeta; los vídeos ya generados no cambian.

## Fuentes

- Lightricks · [LTX-2.5 IC-LoRA Ingredients](https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients) (hoja de referencia) y [cómo mantener la coherencia de personajes](https://ltx.io/blog/how-to-maintain-character-consistency-in-ai-video).
- [ltx-2-mlx](https://github.com/dgrauet/ltx-2-mlx): modos *generate* (con `--segment`, Prompt Relay), *ic-lora* y *a2v* (audio a vídeo).
- Ruiz et al. (CVPR 2023), [DreamBooth](https://arxiv.org/abs/2208.12242) · Li et al. (CVPR 2024), [PhotoMaker](https://arxiv.org/abs/2312.04461).
- Pech-Pacheco et al. (ICPR 2000), [nitidez por varianza del laplaciano](https://doi.org/10.1109/ICPR.2000.903548) · Krawetz (2013), *dHash*.
- Oquab et al. (2023), [DINOv2](https://arxiv.org/abs/2304.07193) (comprobación de coherencia).
- [mflux](https://github.com/mflux-community/mflux) y [FLUX.2 [klein] 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) (imágenes de referencia en el Mac).
