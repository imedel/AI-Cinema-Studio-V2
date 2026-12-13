# Primeros pasos

ASCV2 (AI Studio Cinema V2) convierte una **foto en un vídeo corto** con modelos de inteligencia artificial que se ejecutan **en tu Mac**, sin enviar tus imágenes a ningún servidor. Esta ayuda está dividida por herramientas: elige una en el menú de la izquierda. Cada sección explica **todos los parámetros**, qué hacen y para qué sirven.

![La pantalla principal: el Estudio](img/estudio.webp)

## Cómo se abre y se cierra

- **Abrir**: pulsa el icono **ASCV2** (claqueta morada) en el Dock, en Launchpad o en la carpeta *Aplicaciones*. Se abre una ventana de Terminal (el «motor» de ASCV2) y, unos segundos después, el navegador en `http://127.0.0.1:7861`.
- **Mientras lo usas**, deja abierta la ventana de Terminal. Si la cierras, ASCV2 se cierra.
- **Cerrar**: pestaña **Ajustes → Cerrar ASCV2**. Después puedes expulsar el disco desde el Finder.
- **Actualizar** a una versión nueva: **Ajustes → Actualizar ASCV2** y elige el ZIP. No hace falta desinstalar nada ni volver a descargar los modelos.

## Tu primer vídeo en 5 pasos

1. Ve a **Estudio** y arrastra una foto al recuadro **1 · Imagen**.
2. En **2 · ¿Qué debe pasar?** describe el movimiento en español: «la cámara se acerca lentamente mientras ella sonríe». Puedes pulsar los atajos (*Acercarse*, *Sonrisa*…).
3. Deja marcado **Mejorar el texto al generar**: ASCV2 reescribe tu idea con la *skill* del motor elegido (ver [Estudio](#/ayuda/estudio)).
4. Elige **⚡ Borrador** para probar en pocos minutos.
5. Pulsa **🎬 Generar vídeo**. El resultado aparece a la derecha; se guarda solo en la carpeta de proyectos.

Cuando te guste el movimiento, fija la **semilla** (Opciones avanzadas) y genera en **🎬 Final**.

## Las pestañas de ASCV2

| Pestaña | Para qué sirve |
|---|---|
| **Estudio** | Foto → vídeo. Texto, motor, formato, duración, audio, narración y subtítulos. |
| **Fotograma a fotograma** | Vídeo que va de una foto inicial a una foto final (motor LTX). |
| **Cola** | Ver, reordenar y cancelar los trabajos pendientes. |
| **Proyectos** | Todos tus vídeos: ver, descargar, exportar, regenerar, borrar. |
| **Voces** | Clonar voces y crear voces predefinidas en español de España e inglés. |
| **Gestor de modelos** | Descargar, verificar y borrar modelos; preparar entornos; token de Hugging Face. |
| **Evaluación** | Comparar motores con un protocolo objetivo y una evaluación a ciegas. |
| **Ajustes** | Carpeta de proyectos, preferencias, actualizar y cerrar. |

## Qué motor usar

| Motor | Cuándo | Duración máx. | Sonido |
|---|---|---|---|
| **FastWan 5B** | Borradores muy rápidos (3 pasos). | ≈ 5 s | No |
| **Wan2.2 TI2V 5B** | Motor principal: buena calidad en 24 GB. | ≈ 5 s | No |
| **LTX-2.5 / LTX-2.3** | Vídeos más largos y con **sonido generado**; *Fotograma a fotograma*. | hasta 20 s | Sí |
| **Wan2.2 I2V A14B** | Experimental, máxima calidad de movimiento, muy lento. | ≈ 5 s (16 fps) | No |

Si necesitas un vídeo más largo, usa **↪ Continuar desde el último fotograma** en el resultado: genera otro clip que empieza donde acabó el anterior.

## Requisitos y buenas prácticas

- Mac con chip Apple (recomendado M4 Pro con 24 GB o más) y el disco externo donde instalaste ASCV2 conectado.
- Cierra aplicaciones pesadas mientras generas: el vídeo usa la misma memoria que la GPU.
- La primera vez que se usa cada motor, ASCV2 prepara su entorno (unos minutos). Después arranca en segundos.
- Todos los vídeos llevan un `video.json` con lo necesario para **repetirlos idénticos**: modelo y versión exacta, semilla, pasos, texto usado, tiempos y memoria.

> Las voces y vídeos generados con IA deben identificarse como tales al publicarlos (Reglamento europeo de IA, art. 50). En la narración, ASCV2 marca el audio como «voz sintética» en el `video.json`.
