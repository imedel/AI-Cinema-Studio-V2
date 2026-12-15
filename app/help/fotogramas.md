# Fotograma a fotograma

Crea un vídeo que **empieza en una foto y termina en otra**. Es ideal para transiciones: un cambio de pose, un antes y después, un acercamiento de cámara entre dos encuadres o el paso del día a la noche. Desde la 2.3.1 **eliges el motor**: **LTX-2.5 ★** (recomendado: con sonido y personajes, de 5 a 20 s) o **Wan2.2 A14B** (experimental: sin sonido ni personajes, 5 s a 16 fps).

![Fotograma a fotograma](img/fotogramas.webp)

## Antes de empezar

- Necesitas el motor LTX. Si no está instalado, la pestaña ofrece dos opciones:
  - **LTX-2.3 int4** (≈ 29 GB, sin cuenta): solo modo destilado, más ligero.
  - **LTX-2.5 q8** (≈ 75 GB): más calidad; requiere aceptar su licencia en Hugging Face y guardar tu token en el Gestor de modelos.
- Funciona mejor con **dos fotos de la misma escena o del mismo sujeto**. Si son muy distintas, el modelo inventa una transformación y puede parecer un «morphing».

## 1 · Los dos fotogramas

- **Fotograma 1 · inicio** y **Fotograma 2 · final**: arrastra o haz clic en cada recuadro.
- **⇄ Intercambiar**: cambia el orden (el vídeo irá al revés).
- Si las fotos tienen distinta proporción, la final se adapta a la de la inicial.

## 2 · ¿Qué debe pasar entre los dos fotogramas?

Describe **el camino** de una imagen a la otra: «se levanta de la silla y camina hacia la ventana», «la cámara se acerca suavemente hasta el primer plano». Atajos: *Giro, Acercarse, Paso del tiempo, Transformación, Caminar*.

La mejora de texto usa la **skill «Fotograma a fotograma»**: compara las dos imágenes (con el modelo de visión), describe solo lo que cambia, explica el movimiento de cámara si el encuadre es distinto y termina exactamente en el último fotograma. Recibe la duración para repartir la transición por todo el clip.

### Idioma del texto mejorado

Debajo de la mejora eliges si el texto final va en **inglés** (recomendado: los modelos de vídeo se entrenaron con descripciones en inglés) o en **español** (más cómodo de leer y retocar; los modelos lo entienden, aunque pueden seguirlo algo peor). Lo que escribas entre comillas como diálogo se queda en su idioma. El valor por defecto se cambia en [Ajustes](#/ayuda/ajustes).

![Idioma del texto mejorado](img/mejorar-idioma.webp)

## Personajes (opcional)

Puedes añadir **personajes con nombre** guardados en tu biblioteca: aparecen en la transición, se mueven, interactúan según su relación y pueden **hablar con la boca sincronizada**. Con personajes, el texto de la casilla 2 es opcional: describe solo el lugar o el ambiente. Todo se explica en [Personajes](#/ayuda/personajes).

Desde la 2.3, con personajes aparece el panel **★ Opciones recomendadas**: marca con ★ lo que mejor mantiene la identidad (hoja de referencia, una pasada a resolución completa, colocar en los fotogramas con *Vestuario fijo*, 5 s…). Puedes aplicarlo todo con un botón. Ver [Personaje fiel](#/ayuda/fidelidad).

Desde la 2.2.1 el botón **＋ Crear avatar ahora** está siempre visible en este apartado, aunque la casilla *Añadir personajes* esté sin marcar. El avatar creado entra directamente en la escena y queda guardado en tu carpeta de avatares para otros proyectos. La biblioteca completa y la carpeta fija se gestionan en la pestaña [Avatares](#/ayuda/avatares).

## 3 · Motor, calidad y fidelidad

- **Motor de vídeo** (2.3.1). Solo aparecen activos los motores que admiten fotograma final:

| Motor | Qué hace | Cuándo elegirlo |
|---|---|---|
| **LTX-2.5 ★ recomendado** | Fotograma inicial y final como guías, con sonido, personajes y hoja de referencia. De 5 a 20 s. | Siempre que esté instalado. |
| **LTX-2.3 int4** | Igual, solo en modo destilado (sin hoja de referencia). | Si no tienes LTX-2.5. |
| **Wan2.2 A14B · experimental** | Mismo método que la plantilla oficial de ComfyUI *Wan 2.2 14B First-Last Frame to Video*: el último fotograma se añade a la condición del modelo, igual que el primero. **5 s a 16 fps, sin sonido y sin personajes.** | Para comparar con LTX en escenas sin personajes. Wan2.2 A14B no se entrenó específicamente para el fotograma final (Wan2.1 tuvo un modelo aparte), así que el final puede no coincidir del todo. En 24 GB es lento. |
| FastWan / Wan2.2 5B | — | Aparecen desactivados: **no admiten fotograma final**. Su método (mezcla con máscara en el primer fotograma) no sirve para el último por cómo comprime el tiempo su VAE. |

- **⚡ Borrador / 🎬 Final**: igual que en el Estudio.
- **¿Cuánto debe parecerse el último fotograma a tu imagen final?** (solo con LTX; Wan lo fija siempre al máximo)
  - **Alta (1,0)**: termina lo más cerca posible de tu imagen final. Recomendado.
  - **Media (0,7)**: deja más libertad al modelo para que el movimiento sea natural (el valor que usa Lightricks para inicio/final). El final se parecerá, pero no será idéntico.

## 4 · Formato y duración

Los mismos controles que el Estudio (proporción, duración, formatos de salida y opciones avanzadas). Diferencias:

- **Duración mínima 5 s**: con menos tiempo el modelo tiende a interpolar sin movimiento natural. Máximo 20 s con LTX; con Wan2.2 A14B, siempre 5 s.
- **Con personajes y la hoja de referencia, más de 5 s se hace en tramos de 5 s** (2.3.1): 10 s = 2 tramos, 15 s = 3, 20 s = 4. Cada tramo lleva la hoja (la identidad no se pierde). El primer tramo empieza en tu fotograma inicial, y tu fotograma final solo se usa en el último. Un aviso bajo la duración te dice cuántos tramos se harán. Tarda unas tantas veces lo de un tramo. Ver [Personaje fiel](#/ayuda/fidelidad).
- **Modo LTX** y **Ahorro de memoria**: ver la sección Estudio. Con LTX-2.3 int4 solo está el modo destilado.

## Resultado

Como en el Estudio: descargar, JSON, continuar desde el último fotograma, usar como fotograma 1, regenerar idéntico, exportar. La ficha indica *Fotograma a fotograma* y la fidelidad final usada; con personajes, también la vía usada, la hoja de referencia, la pista de diálogo y la comprobación de coherencia.

## Consejos

- Para un **antes y después** (por ejemplo, un tratamiento estético), usa dos fotos con la misma luz, el mismo encuadre y la misma pose: el resultado será una transición suave y creíble.
- Para un **cambio de encuadre**, usa la misma foto recortada (plano general → primer plano) y pide «la cámara se acerca suavemente».
- Si ves deformaciones a mitad del vídeo, prueba fidelidad **Media**, más duración o un texto que describa un camino físico más sencillo.
