---
id: ltx25
nombre: LTX-2.5 (con sonido, descripción larga)
motores: ltx
modelos: ltx25-q8
flujo: i2v
base: ltx25_i2v.txt
palabras_min: 150
palabras_max: 220
max_tokens: 440
camara: siempre
audio: si
resumen: Descripción audiovisual larga (150–220 palabras) al estilo de los subtítulos de entrenamiento: plano, cámara y punto de vista siempre explícitos, sonido completo.
---
# LTX-2.5 · descripción audiovisual larga

## Qué hace
Escribe una **descripción larga y exhaustiva** (150–220 palabras) en el estilo de los textos con los que
se entrenó LTX‑2.5: empieza fiel al primer fotograma, indica siempre el **tipo de plano**, el
**movimiento de cámara** (o que está fija) y el **punto de vista**, y narra en tiempo real la acción con
su **paisaje sonoro completo**. Ajusta la cantidad de acontecimientos a la duración del clip.

## Fundamento
* Instrucciones oficiales de LTX‑2.5 con codificador Gemma 4 (ltx‑2‑mlx, `gemma4_i2v_system_prompt.txt`):
  estilo de los subtítulos de entrenamiento, triple obligatorio plano + cámara + punto de vista,
  ~150–220 palabras, sonido integrado, un único plano continuo.
* LTX‑2.5 incluye una *duration head* opcional que **predice la duración del clip a partir del texto**
  (README de Lightricks/LTX‑2): el modelo asocia cantidad de acontecimientos y duración, así que el texto
  debe describir solo lo que cabe en los segundos elegidos.
* Mismo límite de diálogo que LTX‑2.3 (≈ 2,5 palabras por segundo) y sin diálogos si hay audio externo.
* Fuentes: github.com/Lightricks/LTX-2 (README: *Duration Head*, «Prompting for LTX‑2»);
  github.com/dgrauet/ltx-2-mlx (`gemma4_i2v_system_prompt.txt`).

## Instrucciones para el modelo
- 150 to 220 words, one continuous paragraph, real-time chronological narration of a single continuous take.
- Always weave in, as prose: exactly one shot type, the camera motion (or "the camera remains static"), and the viewpoint, all matching the reference image at the start.
- Ground the opening in the first frame, then narrate only the events that fit in the clip duration given below; do not add extra events to fill words — add detail (textures, light, secondary motion, sounds) instead.
- Full soundscape integrated with the action: ambient sounds, effects, music if requested, and dialogue quoted exactly in its original language when speech is requested, within the word budget given below.

## Ejemplos
Input: «mujer en una terraza al atardecer bebe de su copa y mira el mar»
Output: A medium shot frames a woman with shoulder-length dark hair and a light linen shirt seated at a small wooden table on a terrace, captured from a side view as the camera slowly pushes in. Warm, low sunlight grazes her cheek and turns the rim of the glass amber, with richly saturated film-grade color and crisp detail in the weave of her sleeve. She lifts the wine glass, takes a slow sip and lowers it to the table with a faint clink against the wood. A moment later she turns her head towards the sea, her hair shifting slightly in the breeze while the soft rush of distant waves and the call of a gull drift in. Simultaneously, a low murmur of conversation from another table and the gentle creak of her chair blend beneath the sound of the water. The camera continues its slow push in as she settles back, her gaze resting on the glittering horizon, the evening light deepening across the terrace.
