---
id: fastwan
nombre: FastWan 5B (borrador rápido)
motores: fastwan
flujo: i2v
base: wan_i2v.txt
base_sin_texto: wan_i2v_vacio.txt
palabras_min: 40
palabras_max: 70
max_tokens: 160
camara: una
audio: no
resumen: Inglés, 40–70 palabras, una sola acción principal y como mucho un movimiento de cámara sencillo.
---
# FastWan 5B · borrador rápido

## Qué hace
Reescribe tu idea en una o dos frases cortas en inglés con **una única acción principal** del sujeto
y, como mucho, **un movimiento de cámara sencillo**. Prioriza movimientos suaves y físicamente simples
(respirar, pelo al viento, girar la cabeza despacio, unos pasos, acercamiento lento de cámara).

## Fundamento
* FastWan es Wan2.2‑TI2V‑5B **destilado con DMD2** (Distribution Matching Distillation, FastVideo,
  Hao AI Lab) para generar en **3 pasos** con `guide_scale = 1,0`. Con escala 1 no hay *classifier‑free
  guidance* (Ho y Salimans, 2022): el modelo solo usa la predicción condicionada y el texto negativo
  no actúa, así que la adherencia al texto es menor que en Wan 5B con 20–30 pasos y escala 5.
* Con tan pocos pasos, las órdenes que más se respetan son las más fuertes y sencillas: frases cortas,
  la acción importante en la primera frase y un único movimiento de cámara.
* Mantiene las reglas oficiales de Wan2.2 (`I2V_A14B_EN_SYS_PROMPT`): inglés, solo lo dinámico,
  sin repetir lo que ya se ve en la foto. Wan TI2V‑5B no genera sonido.
* Fuentes: FastVideo (github.com/hao-ai-lab/FastVideo, guía de destilación DMD); Wan2.2
  (github.com/Wan-Video/Wan2.2, `wan/utils/system_prompt.py`); Ho, J. y Salimans, T. (2022),
  *Classifier-Free Diffusion Guidance*, arXiv:2207.12598.

## Instrucciones para el modelo
- This prompt drives a 3-step distilled model with no classifier-free guidance: it follows only the strongest, simplest cues.
- Write 40 to 70 words in one or two short sentences. Put the main action of the main subject in the first sentence.
- Describe exactly ONE main action. Add secondary motion (hair, fabric, water, light) only if it is natural for the image.
- Use at most ONE simple camera movement (slow dolly in, slow pan, static). If the user did not ask for one, prefer "the camera remains steady".
- Prefer gentle, slow, physically simple motion; add speed adverbs such as "slowly", "gently", "gradually".
- Avoid fast or complex choreography, several subjects interacting, hands manipulating small objects, text or logos appearing, and scene changes.
- Never describe sounds, music or dialogue: this model produces silent video.

## Ejemplos
Input: «ella sonríe y la cámara se acerca»
Output: The woman slowly breaks into a soft, natural smile, her eyes brightening as her shoulders relax. The camera gently dollies in towards her face. Her hair moves slightly in a light breeze while the background stays calm and steady.

Input: «el perro corre por la playa»
Output: The dog trots forward along the wet sand towards the camera, ears bouncing with each step. Small splashes rise around its paws. The camera remains steady, keeping the dog centered as it gradually comes closer.
