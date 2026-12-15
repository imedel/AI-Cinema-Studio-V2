# Personaje fiel (★ recomendado)

Desde la **2.3**, cuando usas un avatar en el **Estudio** o en **Fotograma a fotograma**, ASCV2 te dice qué opciones hacen que el personaje sea **el mismo** durante todo el vídeo: misma cara, pelo y ropa, sin deformarse y sin convertirse en otra persona. Las opciones recomendadas llevan el distintivo **★** en cada control. El botón **★ Aplicar recomendaciones** las elige por ti. Son solo sugerencias: puedes elegir cualquier otra opción y el vídeo se genera igual.

![Opciones recomendadas para un personaje fiel](img/estudio-recomendaciones.webp)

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
- *Ingredients* se entrenó **sin** fijar el primer fotograma, y ASCV2 lo usa además con tu imagen como ancla (para que el vídeo empiece en tu escena). Funciona, pero es una combinación que Lightricks no documenta.
- El umbral de «3 celdas por cara» es **orientativo**: sirve para comparar ajustes, no es un límite exacto.
- La puntuación de parecido (DINOv2) compara imágenes enteras y recortes, sin detector de caras. Úsala para **elegir entre versiones**, no como prueba de identidad.
- **Tramos (2.3.1):** no están medidos en un Mac de 24 GB. Cada tramo usa la memoria de uno de 5 s, pero el tiempo se multiplica por el número de tramos. En las uniones puede notarse un leve cambio de luz o de color, y el movimiento puede frenar un instante. Los tramos encadenados no son algo que Lightricks documente para *Ingredients*: es la forma de no salir de lo entrenado.
- **Detector de hoja (2.3.1):** comprobado con la hoja de prueba y con fotos reales (escenas normales ≤ 0,18; hoja copiada, con ruido, desenfocada o mezclada al 30–50 % ≥ 0,86). Puede no ver una hoja muy deformada o en un rincón pequeño del fotograma. Solo repite **una vez** para no duplicar el tiempo más de lo necesario.
- El muestreador **cfg_pp** solo existe en una pasada y duplica el coste de cada paso.

## Fuentes

- HaCohen et al. (2024), [LTX-Video: Realtime Video Latent Diffusion](https://arxiv.org/abs/2501.00103) (VAE con compresión 32×32×8).
- Lightricks, [LTX-2.5 IC-LoRA Ingredients](https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients) (768×448, 121 fotogramas, texto «Reference sheet / Generated video», paneles grandes) y [flujos de ComfyUI](https://github.com/Lightricks/ComfyUI-LTXVideo).
- [ltx-2-mlx](https://github.com/dgrauet/ltx-2-mlx): `docs/PIPELINES.md` y `CLAUDE.md` (destilado a media resolución, anclas, «Static-scene I2V recipe (preserve identity)», `ic-lora --single-stage` y `--stage-2-ic-lora`).
- Black Forest Labs, [FLUX.2 [klein] 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) (edición con varias imágenes).
- Ruiz et al. (CVPR 2023), [DreamBooth](https://arxiv.org/abs/2208.12242) · Li et al. (CVPR 2024), [PhotoMaker](https://arxiv.org/abs/2312.04461).
- Oquab et al. (2023), [DINOv2](https://arxiv.org/abs/2304.07193).
- Lightricks, flujo `LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled.json` en [ComfyUI-LTXVideo](https://github.com/Lightricks/ComfyUI-LTXVideo): transformer destilado + Ingredients, `euler_ancestral_cfg_pp`, CFG 1, 8 pasos, la hoja **no** es el primer fotograma.
- [ltx-2-mlx](https://github.com/dgrauet/ltx-2-mlx) `docs/PIPELINES.md`: `--sampler euler_ancestral_cfg_pp` y `--negative-prompt` en `ic-lora --single-stage`; guías `--image` en **índices negativos** (antes del fotograma 0) para dar contexto de movimiento.
- Lewis, J. P. (1995), [Fast Normalized Cross-Correlation](http://scribblethink.org/Work/nvisionInterface/nip.html) (base del detector de hoja visible).
