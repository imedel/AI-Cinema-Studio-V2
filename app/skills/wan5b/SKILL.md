---
id: wan5b
nombre: Wan2.2 TI2V 5B
motores: wan5b, demo
flujo: i2v
base: wan_i2v.txt
base_sin_texto: wan_i2v_vacio.txt
palabras_min: 50
palabras_max: 100
max_tokens: 220
camara: enfatizar
audio: no
resumen: Inglés, 50–100 palabras: acción del sujeto + movimiento de cámara con vocabulario cinematográfico preciso; sin sonido.
---
# Wan2.2 TI2V 5B · motor principal

## Qué hace
Convierte tu idea en un texto en inglés de 50–100 palabras con la fórmula **movimiento del sujeto +
movimiento de cámara**, usando el vocabulario de cámara con el que se entrenó Wan (*dolly in*, *pan*,
*tilt*, *tracking shot*, *orbit*…) y adverbios de velocidad que estabilizan el movimiento. No repite
lo que ya se ve en la foto y no describe sonidos (Wan 5B genera vídeo mudo).

## Fundamento
* Instrucciones oficiales de Wan2.2 para imagen a vídeo (`I2V_A14B_EN_SYS_PROMPT`): conservar y
  enfatizar los movimientos de cámara, centrarse en la acción del sujeto, ≤ 100 palabras, en inglés.
* Guía de prompts de Wan de Alibaba Cloud Model Studio para imagen a vídeo: el sujeto y la escena ya
  están en la imagen, así que el texto debe aportar **movimiento + movimiento de cámara**.
* Wan2.2 se entrenó con datos estéticos etiquetados (iluminación, composición, contraste, tono de
  color; README oficial): esos términos se pueden usar, pero solo si pides un cambio de estilo, para
  no contradecir la foto.
* Fuentes: github.com/Wan-Video/Wan2.2 (README y `wan/utils/system_prompt.py`); documentación de
  Alibaba Cloud Model Studio, «Wan: guía de prompts de imagen a vídeo».

## Instrucciones para el modelo
- Follow the formula: subject motion + camera movement. The image already defines subject, scene and style.
- Write 50 to 100 words. Lead with the main subject's action, then secondary natural motion, then the camera.
- Camera vocabulary (use exactly one of these unless the user asks for more): "the camera slowly dollies in / pulls back", "the camera pans left / right", "the camera tilts up / down", "a smooth tracking shot follows the subject", "the camera slowly orbits around the subject", "the camera cranes up", "handheld camera", "the camera remains static".
- Add speed and intensity adverbs ("slowly", "gently", "steadily", "gradually") to keep motion temporally coherent.
- Up to two actions in sequence, linked with "then"; keep them physically plausible for the clip length.
- Mention lighting, color or lens terms (soft light, golden hour, shallow depth of field) only if the user asks for a style or mood change, and keep them consistent with the image.
- Never describe sounds, music or dialogue: this model produces silent video.

## Ejemplos
Input: «la modelo gira la cabeza hacia la cámara y sonríe, plano que se acerca»
Output: The woman slowly turns her head towards the camera, her hair sweeping softly over her shoulder, then she breaks into a relaxed, natural smile. Her eyelids blink gently and her posture stays calm. The camera slowly dollies in from a medium shot to a close-up, keeping her face sharply in focus while the background softly blurs. Smooth, steady, natural motion.

Input: «coche deportivo en carretera de montaña»
Output: The red sports car drives steadily along the winding mountain road, its wheels turning smoothly as it takes the gentle curve. Dust lifts lightly behind the rear tires. A smooth tracking shot follows the car from the side at the same speed, then the camera gradually pans to reveal the road ahead.
