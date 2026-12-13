# Instrucciones para mejorar el texto (prompts de sistema)

ASCV2 2.0 reescribe la idea del usuario con las **instrucciones oficiales del motor elegido**,
porque cada modelo se entrenó con descripciones de un estilo distinto y rinde mejor si el
texto se parece a ellas:

| Fichero | Motor | Procedencia | Licencia |
|---|---|---|---|
| `wan_i2v.txt` | Wan 2.2 (5B, FastWan, A14B) con texto del usuario | `I2V_A14B_EN_SYS_PROMPT` de [Wan-Video/Wan2.2](https://github.com/Wan-Video/Wan2.2) `wan/utils/system_prompt.py` (rama main, consultado el 12/12/2026) | Apache-2.0 |
| `wan_i2v_vacio.txt` | Wan 2.2 sin texto del usuario | `I2V_A14B_EMPTY_EN_SYS_PROMPT`, mismo fichero | Apache-2.0 |
| `ltx23_i2v.txt` | LTX-2.3 (codificador Gemma 3) | `gemma_i2v_system_prompt.txt` de [dgrauet/ltx-2-mlx](https://github.com/dgrauet/ltx-2-mlx) commit `fb838fb` (texto original de Lightricks para su mejorador de prompts) | MIT (licencia de ltx-2-mlx) |
| `ltx25_i2v.txt` | LTX-2.5 (codificador Gemma 4) | `gemma4_i2v_system_prompt.txt`, mismo repositorio y commit | MIT (licencia de ltx-2-mlx) |
| `flf.txt` | «Fotograma a fotograma» (LTX, Fase 2) | Escrito para ASCV2 siguiendo las reglas de `ltx23_i2v.txt` y aplicadas a dos fotogramas | MIT (ASCV2) |

Los dos *prompt extenders* oficiales (Wan2.2 y LTX) trabajan **mirando la imagen** con un modelo de
visión y lenguaje; ASCV2 hace lo mismo en local con **Qwen3-VL-4B-Instruct (MLX, 4 bits)**
(`prompt-vlm` en el Gestor de modelos). Si no está instalado, usa el LLM de texto `prompt-llm`
(sin ver la foto) y, si tampoco está, una plantilla por motor. La decodificación es voraz
(temperatura 0): el mismo texto y la misma foto dan siempre el mismo resultado.

## 2.1 · Skills por motor

Desde la versión 2.1 estas instrucciones oficiales son la **base** de una *skill* por motor
(`app/skills/<id>/SKILL.md`). La skill añade la longitud ideal, la política de cámara, el número de
acciones según la duración del vídeo, si se permiten diálogos (no, cuando el vídeo llevará audio
externo) y ejemplos, con su fundamento y fuentes. Ver `app/skills/README.md`.

