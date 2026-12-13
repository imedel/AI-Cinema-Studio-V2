---
id: ltx23
nombre: LTX-2.3 (con sonido)
motores: ltx
modelos: ltx23-q4
flujo: i2v
base: ltx23_i2v.txt
palabras_min: 80
palabras_max: 200
max_tokens: 340
camara: si_se_pide
audio: si
resumen: Un párrafo cronológico en presente continuo (80–200 palabras) con la capa de sonido entrelazada; cámara solo si la pides.
---
# LTX-2.3 · con sonido

## Qué hace
Escribe **un único párrafo cronológico** en inglés y en presente continuo (*is walking*, *is turning*),
que empieza directamente por la acción y entrelaza el **sonido** (ambiente, efectos, voz o música)
con cada momento. No inventa movimientos de cámara: solo los incluye si los pides. Si pides que
alguien hable, pone las palabras exactas entre comillas, en su idioma, y ajusta su longitud a la
duración del clip.

## Fundamento
* Instrucciones oficiales del mejorador de LTX‑2.3 (Lightricks, incluidas en ltx‑2‑mlx): describir
  solo los cambios respecto a la imagen, verbos en presente continuo, conectores temporales, capa de
  sonido integrada y no al final, diálogos entre comillas, **no inventar movimiento de cámara**.
* Guía oficial «Prompting for LTX‑2» (Lightricks/LTX‑2): un único párrafo, empezar por la acción
  principal, cronológico, literal y preciso, **≤ 200 palabras**.
* Duración del habla: el ritmo medio de lectura en voz alta ronda 150 palabras por minuto en inglés
  (~2,5 palabras/s) y ~7–8 sílabas/s en español; ASCV2 limita el diálogo a ≈ 2,5 palabras por
  segundo de clip para que la sincronía labial sea creíble.
* Si en el Estudio añades narración o música propia, la skill **no escribe diálogos** y deja el
  ambiente en segundo plano para no competir con tu audio.
* Fuentes: github.com/Lightricks/LTX-2 (README, «Prompting for LTX‑2»); github.com/dgrauet/ltx-2-mlx
  (`gemma_i2v_system_prompt.txt`); Pellegrino, F., Coupé, C. y Marsico, E. (2011), *A cross-language
  perspective on speech information rate*, Language 87(3).

## Instrucciones para el modelo
- One single flowing paragraph, 80 to 200 words, present-progressive verbs, chronological order. Start directly with the main action.
- Weave the soundscape into the actions as they happen (specific sounds, matched to the action tempo), never as a list at the end.
- Camera: include a camera movement only if the user asked for one; otherwise do not mention camera motion at all.
- Speech: only if the user mentions speech, singing or conversation. Quote the exact words in their original language (e.g., Spanish stays in Spanish) and state the language and voice qualities. Keep the dialogue within the word budget given below so it fits the clip.
- Describe only what changes from the image; restrained, objective wording; no cuts, no timestamps.

## Ejemplos
Input: «el camarero sirve un café y dice "aquí tiene"»
Output: The waiter is lifting the small white cup from the espresso machine, the hiss of steam fading as he turns towards the counter. He sets the cup gently on its saucer with a soft clink and slides it forward, then looks up and says in a warm, clear voice in Spanish, "Aquí tiene." Behind him, quiet café chatter and the low hum of a refrigerator continue as he wipes his hands on a cloth.
