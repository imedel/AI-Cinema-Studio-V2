# Skills de mejora del texto (ASCV2 2.1)

Una *skill* es el conjunto de reglas que ASCV2 usa para reescribir tu idea **para un motor de vídeo
concreto**. Cada motor se entrenó con descripciones de un estilo distinto (longitud, idioma, cámara,
sonido), y un texto que se parece a esos datos de entrenamiento se sigue mejor.

Cada carpeta contiene un `SKILL.md` con:

* **Cabecera** (entre `---`): motores y modelos a los que se aplica, instrucciones oficiales de base
  (`app/prompts/…`), límites de palabras, tokens, política de cámara y si el motor genera sonido.
* `## Qué hace` y `## Fundamento` (en español, se muestran en la app): qué cambia respecto a las
  demás skills y en qué fuentes se basa.
* `## Instrucciones para el modelo` y `## Ejemplos` (en inglés, porque los modelos de vídeo
  se entrenaron con descripciones en inglés): se **añaden** a las instrucciones oficiales del motor
  cuando la mejora la hace un modelo local (Qwen3‑VL mirando la foto o Qwen3 de texto).

Sin modelo instalado, la vía «plantilla» también respeta la skill (longitud y política de cámara).

ASCV2 añade además dos datos de la generación: la **duración** del clip (para no meter más acciones
de las que caben) y si el vídeo llevará **audio externo** (narración o música del Estudio), en cuyo
caso las skills de LTX no escriben diálogos.

| Skill | Motor | Palabras | Cámara | Sonido |
|---|---|---|---|---|
| `fastwan` | FastWan 5B (3 pasos, sin CFG) | 40–70 | 1 movimiento simple | no |
| `wan5b` | Wan2.2 TI2V 5B | 50–100 | se enfatiza | no |
| `wan14b` | Wan2.2 I2V A14B (MoE) | 60–100 | trayectoria al principio | no |
| `ltx23` | LTX‑2.3 | 80–200 | solo si la pides | sí |
| `ltx25` | LTX‑2.5 | 150–220 | siempre explícita | sí |
| `flf` | Fotograma a fotograma (LTX) | 60–160 | explica el cambio de encuadre | sí |

Puedes editar estos ficheros: ASCV2 los lee en cada mejora (una actualización los sustituye por los
de la nueva versión; guarda una copia si los personalizas).
