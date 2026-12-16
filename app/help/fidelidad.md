# Personaje fiel (★ recomendado)

Desde la **2.3**, cuando usas un avatar en el **Estudio** o en **Fotograma a fotograma**, ASCV2 te dice qué opciones hacen que el personaje sea **el mismo** durante todo el vídeo: misma cara, pelo y ropa, sin deformarse y sin convertirse en otra persona. Las opciones recomendadas llevan el distintivo **★** en cada control. El botón **★ Aplicar recomendaciones** las elige por ti. Son solo sugerencias: puedes elegir cualquier otra opción y el vídeo se genera igual.

![Opciones recomendadas para un personaje fiel](img/estudio-recomendaciones.webp)

## Novedades de la 2.3.2

En la 2.3.1 la cara mejoraba poco y **el personaje podía cambiar a lo largo del vídeo**. La 2.3.2 ajusta *Animar imagen* (Estudio) para usar *Ingredients* **como se entrenó** y añade una medida real de identidad facial.

- **Cómo empieza el vídeo: desde la hoja (★).** La IC-LoRA *Ingredients* se entrenó **sin fijar el primer fotograma** (`first_frame_conditioning_p 0.0`, en su ficha). El flujo oficial de Lightricks tampoco ancla ninguna imagen: la hoja es la única referencia. Hasta la 2.3.1, ASCV2 fijaba tu imagen como fotograma 0. Si en tu imagen la persona era otra o salía pequeña, el modelo tenía que «convertirla» en el personaje y la cara acababa siendo una mezcla. Ahora, por defecto, **tu imagen va a la hoja como panel del escenario** (la ficha pide «one clean location panel») y el vídeo nace del personaje de la hoja **en ese lugar**. La opción *Exactamente tu imagen como primer fotograma* sigue disponible.
- **Fuerza de la IC-LoRA 1,3 (★).** Es la que usa el flujo oficial de ComfyUI de Lightricks para *Ingredients* (`LTXICLoRALoaderModelOnly`, `strength_model 1.3`). La ficha dice 1,0. Más fuerza pega más la cara, el pelo y la ropa a la hoja. Si aparece la hoja dentro del vídeo, bájala a 1,1–1,2. Rango: 0,8–1,6.
- **Hoja v2: la cara en grande y el giro completo.** La ficha de *Ingredients* recomienda, por personaje, «un primer plano de la cara + un giro (turnaround) del cuerpo». También dice que «los paneles grandes se transmiten mejor» y, ante la deriva de identidad, pide «un primer plano frontal limpio y un giro completo». Ahora la hoja pone:
  - la **cara en grande** (recorte de la cara a alta resolución, ≈2,3 veces el alto de la cara);
  - a su lado, el **giro**: cuerpo entero, tres cuartos, perfil y espalda;
  - con *Desde la hoja*, el **escenario** en la fila inferior.

  El texto describe cada panel por su posición, como en los ejemplos de la ficha («**Top Row Left (Character):** …»).
- **Kit de identidad del avatar (Avatares → ficha).** El kit es: frontal, tres cuartos, perfil, cuerpo entero y espalda. **Completar kit** crea las vistas que faltan con FLUX.2 [klein]. De cada vista hace **dos versiones** y se queda con la más parecida a tu primer plano (si tienes *Identidad facial*).
- **Identidad facial (YuNet + SFace, 39 MB, Gestor de modelos).** Usa un detector de caras y un modelo de reconocimiento facial abiertos (OpenCV):
  - **Analizar caras** comprueba que **todas las fotos del avatar son la misma persona**. El umbral es el de OpenCV para SFace: coseno ≥ 0,363. También prepara el recorte de la cara para la hoja.
  - **Vigilar la cara (★)** mide el parecido de la cara en el vídeo con sus fotos (2 fotogramas por segundo). Si la mediana queda por debajo del umbral, **repite una vez** con otra semilla y se queda con el intento más parecido.
  - La ficha del resultado muestra la **curva de parecido** a lo largo del vídeo y el **alto de la cara en píxeles**. Por debajo de 96 px, la cara ocupa menos de 3 celdas latentes y el modelo la inventa.
- **Tramos con relevo por la cara.** En vídeos de 10–20 s, cada tramo ya no termina obligatoriamente en su último fotograma. Entre los 9 últimos, ASCV2 elige el que tiene **la cara más parecida**, recorta ahí y el siguiente tramo empieza en ese fotograma. Así, un fotograma con la cara girada o borrosa no se propaga al resto del vídeo. Es la deriva que describe StreamingT2V al encadenar trozos solo con los últimos fotogramas.

**Qué hacer para el mejor resultado:**

1. Descarga *Identidad facial* (Gestor de modelos).
2. En la ficha del avatar pulsa **Completar kit** y después **Analizar caras**. Quita las fotos que salgan «no parece la misma persona».
3. En el Estudio sube una imagen del **lugar** (mejor sin personas), elige el avatar y pulsa **★ Aplicar recomendaciones**.
4. Escribe un **plano medio o un primer plano**.

## Novedades de la 2.3.1

- **La hoja de referencia ya no debería verse dentro del vídeo.** Si veías las fotos del personaje (la lámina con sus vistas) en mitad del vídeo, la causa era que el modelo trataba la hoja como si fuera un fotograma más. Pasaba más con los ajustes por defecto anteriores: refinado en *Dos etapas estándar* (la primera pasada a media resolución y el refinado sin la hoja) y el muestreador Euler sin texto negativo. Ahora, por defecto, se usa la **receta del flujo oficial de Lightricks**:
  - una pasada a resolución completa;
  - el muestreador **euler_ancestral_cfg_pp** con el texto negativo de la ficha más «reference sheet, collage, split screen, multiple panels…».
- **Detector de hoja visible.** Al terminar, ASCV2 compara cada fotograma con la hoja. Si la hoja aparece en 3 o más fotogramas seguidos, repite **una vez** con otra semilla y se queda el intento con menos hoja. El primer intento se guarda como `*_con_hoja.mp4` para que lo compares. El resultado lo dice en la ficha: *Hoja en el vídeo*.
- **Hasta 20 s sin perder la identidad.** Lo recomendado sigue siendo 5 s, porque *Ingredients* se entrenó con clips de 5 s. Si eliges más, ASCV2 hace **tramos de 5 s encadenados** (5, 10, 15 o 20 s = 1 a 4 tramos):
  - Cada tramo lleva la **hoja completa**, así que la identidad no se va perdiendo.
  - Cada tramo empieza en el último fotograma del anterior.
  - Cada tramo recibe además un **fotograma de contexto** (el de 1/3 s antes del final del tramo anterior) para que el movimiento siga en la misma dirección.
  - Tu texto se reparte por frases entre los tramos; el diálogo, según cuándo se dice.
  - Tu fotograma final solo se usa en el último tramo.
  - Al unirlos se quita el fotograma repetido.
- **Fotograma a fotograma: eliges el motor** (LTX-2.5 ★ o Wan2.2 A14B experimental). Ver [Fotograma a fotograma](#/ayuda/fotogramas).

## Por qué se deforma la cara o sale otra persona

| Causa | Qué pasa | Qué lo corrige |
|---|---|---|
| **Pocos píxeles por cara** | El VAE de LTX convierte cada bloque de 32×32 píxeles en una sola «celda». El modo destilado genera primero a **media** resolución. Con 512×320 la primera pasada trabaja a 256×160, y una cara que ocupe un cuarto del alto cae en ~1,3 celdas: el modelo **inventa** ojos y boca. | Más resolución, plano más cerrado, una pasada a resolución completa. |
| **Deriva de identidad** | En el modo normal la foto es solo el punto de partida. Después el modelo genera libremente hacia lo que dice el texto, y a partir de unos 4 s la persona cambia. | Hoja de referencia (*Ingredients*), clips cortos. |
| **El refinado no ve la hoja** | Con la hoja en dos etapas, el último paso (donde se forman ojos, boca y pelo) recarga el modelo limpio sin la hoja. | *Una pasada a resolución completa* o *Dos etapas con la hoja también en el refinado*. |
| **Fuera de lo entrenado** | La IC-LoRA *Ingredients* se entrenó a **768×448**, **121 fotogramas** (5 s), 24 fps y con un texto en dos partes. | Resolución *Personaje* y 5 s (o tramos de 5 s, cada uno con la hoja). El texto en dos partes lo escribe ASCV2 solo. |
| **La hoja se ve dentro del vídeo** | La lámina con las fotos se añade al modelo junto al vídeo. Si la IC-LoRA no «agarra» (media resolución, refinado sin la hoja, sin texto negativo), el modelo la copia como si fuera un fotograma. | Receta oficial (una pasada + cfg_pp + texto negativo) y repetición automática si se detecta. |
| **Ropa distinta entre planos** | Cada fotograma se compone por separado y el texto no dice qué ropa lleva. | *Vestuario fijo* y aspecto en inglés con la ropa. |

## Las recomendaciones, una a una

| ★ Recomendación | Por qué | Fuente |
|---|---|---|
| **Motor LTX** y **LTX-2.5 q8** | Es el motor de los personajes. El 2.5 q8 trae el modelo completo (necesario para la hoja y para *Dos etapas*). | ltx-2-mlx |
| **Hoja de referencia (IC-LoRA Ingredients)** | El modelo consulta las fotos del personaje en **todos** los fotogramas, no solo en el primero. | Ficha de *Ingredients* |
| **Refinado: una pasada a resolución completa** | Es la topología del flujo oficial de Lightricks para *Ingredients* (*Single Stage Distilled*): la hoja actúa en todos los pasos. Tarda en torno al **doble**. | Flujo de ComfyUI de Lightricks · ltx-2-mlx |
| **Resolución *Personaje* (768×448) y 5 s** | Es el tamaño y la duración con los que se entrenó *Ingredients*. Su referencia necesita al menos 121 fotogramas: ASCV2 alarga el vídeo a 5 s si pides menos. | Ficha de *Ingredients* |
| **Más de 5 s: tramos de 5 s con la hoja** (2.3.1) | Hasta 20 s. Cada tramo con la hoja completa, encadenado al anterior con su último fotograma y un fotograma de contexto. Tarda unas *n* veces lo de un tramo. | Ficha de *Ingredients* · ltx-2-mlx (guías en índices negativos) |
| **Muestreador euler_ancestral_cfg_pp + texto negativo** (2.3.1) | Es el del flujo oficial de Lightricks. El texto negativo («reference sheet, collage, split screen…») actúa en cada paso contra la hoja visible. Hace dos pasadas por paso (≈2× tiempo). | Flujo de ComfyUI de Lightricks · ltx-2-mlx |
| **Repetir si la hoja aparece** (2.3.1) | Correlación cruzada normalizada de cada fotograma con la hoja (de luminancia y de bordes). Si supera 0,6 en 3 o más fotogramas seguidos, se repite con otra semilla. | Lewis (1995) |
| **Empezar desde la hoja: tu imagen como escenario** (2.3.2, Estudio) | *Ingredients* se entrenó sin fijar el primer fotograma y el flujo oficial no ancla ninguna imagen. Tu imagen entra en la hoja como panel del escenario y el personaje no tiene que «transformarse» desde otra persona. | Ficha de *Ingredients* (entrenamiento) · flujo de ComfyUI de Lightricks |
| **Fuerza de la IC-LoRA 1,3** (2.3.2) | La del flujo oficial de Lightricks para *Ingredients*. Más fuerza, más fidelidad a la hoja; si la hoja aparece, 1,1–1,2. | Flujo de ComfyUI de Lightricks · ficha de *Ingredients* |
| **Vigilar la cara** (2.3.2) | YuNet localiza la cara y SFace la compara con sus fotos. Si no es la misma persona (coseno < 0,363), repite con otra semilla. En tramos, elige el fotograma de relevo con la cara más parecida. | Zhong et al. (2021) · Wu et al. (2023) · Henschel et al. (2024) |
| **Kit: cara + giro completo y fotos verificadas** (2.3.2) | La ficha de *Ingredients* pide, ante la deriva de identidad, un primer plano frontal limpio y un giro completo. «Analizar caras» quita fotos de otra persona que confunden al modelo. | Ficha de *Ingredients* · SFace |
| **Sin hoja: modo *Dos etapas*, Alta (704×448), ≤ 4 s** | El modelo completo con guía es el que respeta con más fidelidad las imágenes ancla. Clips cortos derivan menos. Tarda unas **2,5 veces** más que el destilado. | ltx-2-mlx |
| **Plano medio o primer plano** | Cálculo orientativo: la cara debe ocupar al menos ~3 celdas latentes en la primera pasada. El panel te dice el porcentaje mínimo del alto con tus ajustes. | LTX-Video (HaCohen et al., 2024) |
| **Añadir a la imagen con vista previa** (Estudio) / **Colocar en los fotogramas** (Fotograma a fotograma) | FLUX.2 [klein] compone a **≈1 megapíxel** con **3 vistas** del personaje y luego reduce al tamaño del vídeo, sin perder detalle. | FLUX.2 · DreamBooth · PhotoMaker |
| **Vestuario fijo** | El fotograma final se compone mirando también el inicial ya compuesto. Así no cambian la ropa ni el peinado. | FLUX.2 |
| **Frontal, cuerpo entero y tres cuartos** | Varias vistas del mismo personaje dan más información de identidad que una sola. | DreamBooth · PhotoMaker |
| **Aspecto en inglés con la ropa** | El texto del modelo nombra al personaje por su aspecto. Si la ropa y sus colores están escritos, el modelo no los cambia. | Ficha de *Ingredients* |
| **Comprobar la coherencia** | DINOv2 mide el parecido con las fotos a lo largo del vídeo y marca los instantes en que deriva. | DINOv2 |
| ⚠ **Voces guardadas** | Ese modo (audio a vídeo) no admite la hoja de referencia. Si prima la identidad, usa la voz de LTX o *Sin diálogo*. | ltx-2-mlx |

Los iconos del panel: **✓** ya lo usas · **★** recomendado y aún no aplicado · **⚠** aviso · **⬇** hay que instalar algo (con botón para descargarlo).

## En la práctica

1. **Estudio**: sube la imagen, marca *Añadir uno de mis avatares*, elige el avatar y escribe dónde está y qué hace. Pulsa **✨ Añadir a la imagen (vista previa)**. Si la cara no es la suya, pulsa **Otra versión**. Cuando te convenza, pulsa **✓ Usar esta imagen para el vídeo**. Después, **★ Aplicar recomendaciones** y **Generar**. Detalles en [Estudio](#/ayuda/estudio).
2. **Fotograma a fotograma**: marca los personajes y pulsa **★ Aplicar recomendaciones**. Activa *Colocar en los fotogramas* y *Vestuario fijo*. Detalles en [Personajes](#/ayuda/personajes).
3. Para escenas largas con la hoja, sube la duración (hasta 20 s): ASCV2 hace los tramos solo. Sin hoja, encadena **planos cortos** con *Usar como fotograma 1*: cada plano corto deriva menos que uno largo.
4. Para que la **cara se vea bien**: plano medio o primer plano. En un plano general caminando la cara ocupa muy pocas celdas latentes (cada una son 32×32 píxeles) y el modelo la inventa, aunque la hoja sea perfecta.

## Límites (honestos)

- 768×448 con la hoja en una pasada **no está medido por ASCV2 en un Mac de 24 GB**. Por eso aparece el aviso de carga. ltx-2-mlx documenta IC-LoRA a 1280×704×97 con *Ahorro de memoria* en 32 GB. Si se queda sin memoria, elige *Dos etapas con la hoja también en el refinado* o la estándar.
- *Ingredients* se entrenó **sin** fijar el primer fotograma. Desde la 2.3.2 lo recomendado es *Desde la hoja*. El vídeo no empieza **exactamente** en tu imagen: empieza en ese lugar, con el personaje. *Exactamente tu imagen como primer fotograma* sigue disponible, pero es una combinación que Lightricks no documenta y la cara puede quedar a medio camino.
- **Identidad facial (2.3.2):** YuNet y SFace son modelos pequeños, entrenados sobre todo con fotos reales. Con personajes muy estilizados (dibujo, 3D) pueden no ver la cara o puntuar bajo. Entonces el aviso es orientativo y no se repite nada. La comprobación se probó con funciones simuladas, no con estos dos modelos en un Mac: el análisis real se hace en tu equipo al descargarlos. Vigilar la cara puede **duplicar el tiempo** si repite.
- **Fuerza 1,3 (2.3.2):** viene del flujo oficial de ComfyUI, no de una medida de ASCV2. Si ves la hoja dentro del vídeo con 1,3, bájala.
- El umbral de «3 celdas por cara» es **orientativo**: sirve para comparar ajustes, no es un límite exacto.
- La puntuación de parecido (DINOv2) compara imágenes enteras y recortes, sin detector de caras. Úsala para **elegir entre versiones**, no como prueba de identidad.
- **Tramos (2.3.1):** no están medidos en un Mac de 24 GB. Cada tramo usa la memoria de uno de 5 s, pero el tiempo se multiplica por el número de tramos. En las uniones puede notarse un leve cambio de luz o de color, y el movimiento puede frenar un instante. Los tramos encadenados no son algo que Lightricks documente para *Ingredients*: es la forma de no salir de lo entrenado.
- **Detector de hoja (2.3.1):** comprobado con la hoja de prueba y con fotos reales (escenas normales ≤ 0,18; hoja copiada, con ruido, desenfocada o mezclada al 30–50 % ≥ 0,86). Puede no ver una hoja muy deformada o en un rincón pequeño del fotograma. Solo repite **una vez** para no duplicar el tiempo más de lo necesario.
- El muestreador **cfg_pp** solo existe en una pasada y duplica el coste de cada paso.

## Fuentes

- Lightricks, ficha de [Ingredients](https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients), apartados *Training* (`first_frame_conditioning_p 0.0`, 768×448, 121 fotogramas) y *Tips* (primer plano + giro, paneles grandes, panel del escenario). Flujo `LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled.json`: `LTXICLoRALoaderModelOnly` a **1,3**, sin imagen de inicio.
- Zhong, Y. et al. (2021), [SFace: Sigmoid-Constrained Hypersphere Loss for Robust Face Recognition](https://doi.org/10.1109/TIP.2021.3056222), IEEE TIP 30:2587–2598 · [modelo de OpenCV](https://huggingface.co/opencv/face_recognition_sface) (umbral de coseno 0,363).
- Wu, W., Peng, H. y Yu, S. (2023), [YuNet: A Tiny Millisecond-level Face Detector](https://doi.org/10.1007/s11633-023-1423-y), Machine Intelligence Research 20(5):656–665 · [modelo de OpenCV](https://huggingface.co/opencv/face_detection_yunet).
- Henschel, R. et al. (2024), [StreamingT2V](https://arxiv.org/abs/2403.14773): al encadenar trozos condicionando solo con los últimos fotogramas se acumula la deriva de aspecto.

- HaCohen et al. (2024), [LTX-Video: Realtime Video Latent Diffusion](https://arxiv.org/abs/2501.00103) (VAE con compresión 32×32×8).
- Lightricks, [LTX-2.5 IC-LoRA Ingredients](https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients) (768×448, 121 fotogramas, texto «Reference sheet / Generated video», paneles grandes) y [flujos de ComfyUI](https://github.com/Lightricks/ComfyUI-LTXVideo).
- [ltx-2-mlx](https://github.com/dgrauet/ltx-2-mlx): `docs/PIPELINES.md` y `CLAUDE.md` (destilado a media resolución, anclas, «Static-scene I2V recipe (preserve identity)», `ic-lora --single-stage` y `--stage-2-ic-lora`).
- Black Forest Labs, [FLUX.2 [klein] 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) (edición con varias imágenes).
- Ruiz et al. (CVPR 2023), [DreamBooth](https://arxiv.org/abs/2208.12242) · Li et al. (CVPR 2024), [PhotoMaker](https://arxiv.org/abs/2312.04461).
- Oquab et al. (2023), [DINOv2](https://arxiv.org/abs/2304.07193).
- Lightricks, flujo `LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled.json` en [ComfyUI-LTXVideo](https://github.com/Lightricks/ComfyUI-LTXVideo): transformer destilado + Ingredients, `euler_ancestral_cfg_pp`, CFG 1, 8 pasos, la hoja **no** es el primer fotograma.
- [ltx-2-mlx](https://github.com/dgrauet/ltx-2-mlx) `docs/PIPELINES.md`: `--sampler euler_ancestral_cfg_pp` y `--negative-prompt` en `ic-lora --single-stage`; guías `--image` en **índices negativos** (antes del fotograma 0) para dar contexto de movimiento.
- Lewis, J. P. (1995), [Fast Normalized Cross-Correlation](http://scribblethink.org/Work/nvisionInterface/nip.html) (base del detector de hoja visible).
