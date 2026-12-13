# Cola

La **Cola** muestra los trabajos que usan la GPU (vídeos, voces, pruebas) y en qué orden se harán. Sirve para **encadenar varios proyectos del Estudio** y dejarlos trabajando, por ejemplo durante la noche.

![La cola con un trabajo en marcha y dos en espera](img/cola.webp)

## Por qué se hacen de uno en uno

En un Mac con chip Apple, la CPU y la GPU comparten la misma memoria (24 GB en un M4 Pro). Un modelo de vídeo puede ocupar casi toda. Si se generaran dos vídeos a la vez, el sistema recurriría al *swap* (disco) y ambos irían muchísimo más lentos o fallarían. Por eso ASCV2 tiene una cola única para la GPU.

## Cómo se añaden trabajos

- En el **Estudio**, pulsa **＋ Añadir a la cola**. El proyecto entra en la cola y el Estudio queda libre, con la misma configuración, para preparar el siguiente (nueva foto y nuevo texto).
- **🎬 Generar vídeo**, *Regenerar*, crear o probar **voces** y la *Prueba automática* también entran en esta cola.
- El número morado junto a la pestaña **Cola** indica cuántos trabajos esperan.

## Qué ves en cada trabajo

- **Miniatura** de la foto, **tipo** (🎬 vídeo, 🎞 fotograma a fotograma, 🗣 voz) y el **texto**.
- **Motor**, y marcas si lleva **🔊 audio**, **💬 subtítulos** o se guarda en **📁 mi carpeta**.
- En el que está **en marcha**: barra de progreso y la última línea del motor.

## Botones

| Botón | Qué hace |
|---|---|
| **⤒** | Lo pone el primero de los que esperan. |
| **↑ / ↓** | Lo sube o baja un puesto. |
| **Cancelar** | Si espera, lo quita de la cola. Si está en marcha, detiene el motor de inmediato (el vídeo a medias no se guarda). |
| **Ver** (terminados) | Abre Proyectos. |

El trabajo **en marcha** no se puede mover: solo los que esperan.

## Liberación de memoria entre trabajos

Al terminar cada trabajo —bien, con error o cancelado— ASCV2:

1. Comprueba que no queda ningún proceso del motor vivo (cada modelo corre en un **proceso propio**; cuando termina, macOS recupera toda su memoria, incluida la de la GPU) y detiene cualquiera que quede.
2. Limpia la memoria del propio servidor.
3. **Espera** a que la presión de memoria vuelva a **verde** y la memoria disponible deje de crecer (máximo 60 s).

Verás la fase *Liberando memoria* y, en el registro de la tarea y en el `video.json` (`memory_release`), una línea como «Memoria liberada: 17,8 GB disponibles, presión verde, 3 s».

## Terminados hace poco

La columna derecha muestra los últimos 15 trabajos con su resultado (✓ terminado, ✗ error con el motivo, o cancelado) y su duración.

## Consejos

- Prepara varios borradores con distintas semillas o textos y déjalos en cola; después elige el mejor y genéralo en Final.
- Mientras la cola trabaja puedes seguir usando el Mac para tareas ligeras. ASCV2 evita que el Mac se duerma mientras genera.
- Si cierras ASCV2, la cola se vacía (los trabajos terminados se conservan en Proyectos).
