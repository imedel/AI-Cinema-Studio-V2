---
id: flf
nombre: Fotograma a fotograma (transición)
motores: ltx
flujo: flf
base: flf.txt
palabras_min: 60
palabras_max: 160
max_tokens: 340
camara: explicar_cambio
audio: si
resumen: Narra el camino del fotograma 1 al 2 (60–160 palabras): qué cambia, cómo se mueve la cámara para explicar el cambio de encuadre y cómo termina exactamente en el último fotograma.
---
# Fotograma a fotograma · transición

## Qué hace
Describe la **transición** entre tus dos fotogramas: qué permanece (identidad, lugar, estilo), qué
cambia (pose, posición, expresión, encuadre, luz) y el **camino físico** que los une. Si el encuadre es
distinto, describe el movimiento de cámara que lo explica; si es igual, dice que la cámara está fija.
La última frase llega exactamente al fotograma final.

## Fundamento
* El modo de LTX con fotograma inicial y final condiciona el primer y el último fotograma del vídeo
  (ltx‑2‑mlx, `--image … last`): el texto solo tiene que explicar el recorrido; si describe algo
  incompatible con el último fotograma, aparecen deformaciones (*morphing*) o cortes.
* Reglas de LTX (presente continuo, cronología, sonido integrado, lenguaje objetivo) aplicadas a dos
  imágenes; instrucciones escritas para ASCV2 (`app/prompts/flf.txt`).
* Mínimo recomendado de 5 s: con menos tiempo el modelo tiende a interpolar sin movimiento natural.
* Fuentes: github.com/dgrauet/ltx-2-mlx; github.com/Lightricks/LTX-2 («Prompting for LTX‑2»).

## Instrucciones para el modelo
- Compare both frames first: list mentally what stays and what changes. Describe only the changes and the path between them.
- If framing or viewpoint differ, name the camera move that explains it (dolly in, pan, orbit); if they match, say the camera remains static.
- Pace the transition across the whole clip duration given below; no sudden jumps.
- The last sentence must describe the scene arriving exactly at the last frame.

## Ejemplos
Input: «se levanta de la silla y se acerca a la ventana»
Output: The man is placing both hands on the armrests and rising slowly from the chair, the wooden legs scraping softly on the floor. He turns towards the window and walks across the room with unhurried steps, his footsteps muffled on the rug, as the camera slowly pans to the right to follow him. Daylight grows brighter on his face as he approaches the glass, the faint sound of street traffic becoming clearer. He stops in front of the window with one hand resting on the frame, arriving exactly at the final composition.
