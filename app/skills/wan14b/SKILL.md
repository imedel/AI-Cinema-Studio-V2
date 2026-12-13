---
id: wan14b
nombre: Wan2.2 I2V A14B (MoE)
motores: wan14b
flujo: i2v
base: wan_i2v.txt
base_sin_texto: wan_i2v_vacio.txt
palabras_min: 60
palabras_max: 100
max_tokens: 220
camara: trayectoria
audio: no
resumen: Inglés, 60–100 palabras: primero la trayectoria grande (sujeto y cámara), después los detalles finos; admite dos acciones encadenadas.
---
# Wan2.2 I2V A14B · experimental

## Qué hace
Ordena el texto en dos capas: primero el **movimiento grande** (desplazamiento del sujeto y trayectoria
de la cámara) y después los **detalles finos** (pelo, tela, agua, luz, expresión). Admite hasta dos
acciones encadenadas y términos cinematográficos (tipo de plano, luz) coherentes con la foto.

## Fundamento
* Wan2.2‑A14B es un **Mixture‑of‑Experts** con dos expertos separados por etapa de eliminación de
  ruido: el de alto ruido trabaja al principio (composición y movimiento global) y el de bajo ruido
  al final (detalle). README oficial de Wan2.2.
* Por eso conviene que el texto deje claro el movimiento global antes de los detalles: ambos expertos
  leen el mismo texto, pero la trayectoria se fija en los primeros pasos.
* Mismas instrucciones oficiales de imagen a vídeo de Wan2.2 (≤ 100 palabras, inglés, solo lo dinámico).
  En ASCV2 este motor genera a 16 fps y hasta 81 fotogramas (~5 s): el texto no debe pedir más
  acciones de las que caben.
* Fuentes: github.com/Wan-Video/Wan2.2 (README: *Effective MoE Architecture*, *Cinematic-level
  Aesthetics*; `wan/utils/system_prompt.py`).

## Instrucciones para el modelo
- Write 60 to 100 words. First sentence: the large-scale motion — what the main subject does and the camera path (e.g., "a smooth tracking shot follows…", "the camera slowly orbits…").
- Then add fine details of motion: hair, fabric, water, smoke, light flicker, facial expression.
- Up to two actions in sequence, linked with "then" or "as"; they must fit in about five seconds.
- Use cinematic terms that agree with the image: shot size (medium shot, close-up), lens feel (shallow depth of field), lighting (soft side light, rim light). Do not change what the image shows.
- Use speed adverbs ("slowly", "steadily") for coherent motion. One camera movement unless the user asks for more.
- Never describe sounds, music or dialogue: this model produces silent video.

## Ejemplos
Input: «bailarina gira y luego levanta los brazos»
Output: A smooth tracking shot slowly orbits around the dancer as she spins on the spot, then raises both arms gracefully above her head. Her skirt flares outwards with each turn and settles softly as she stops. Loose strands of hair follow the motion, and the warm side light glides across her face. Medium shot, shallow depth of field, steady, fluid movement.
