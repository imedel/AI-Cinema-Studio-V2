# Evaluación

La pestaña **Evaluación** sirve para decidir **con datos** qué motor usar por defecto en *Borrador* y en *Final* en **tu** Mac. Genera la misma batería de vídeos con cada motor instalado, mide tiempo y memoria, calcula métricas objetivas y te deja puntuar los vídeos **a ciegas** (sin saber qué motor hizo cada uno). Al final propone los motores por defecto y puedes aplicarlos con un clic.

No es obligatoria: ASCV2 ya trae unos motores por defecto razonables. Úsala si has instalado varios motores y quieres saber cuál rinde mejor con tus fotos.

![Evaluación: pestaña Ejecutar con las combinaciones motor · preset](img/evaluacion.webp)

Tiene cuatro subpestañas que se recorren en orden.

## 1 · Conjunto

Aquí subes las **10 imágenes de prueba**, una por categoría. Cubren los casos que más diferencian a los modelos:

| Caso | Formato | Por qué está |
|---|---|---|
| Retrato | 9:16 | Caras: identidad y ojos |
| Plano medio de persona | 16:9 | Manos y cuerpo en movimiento |
| Producto sobre fondo | 16:9 | Formas rígidas, reflejos |
| Interior | 16:9 | Perspectiva y paralaje |
| Exterior o paisaje | 16:9 | Movimiento de cámara amplio |
| Ilustración | 9:16 | Estilo no fotográfico |
| Logotipo o texto | 16:9 | Las letras suelen deformarse |
| Animal | 9:16 | Pelo y movimiento natural |
| Agua o humo | 16:9 | Fluidos: el caso más difícil |
| Foto de baja calidad | 16:9 | Ruido y compresión |

- **Subir / Cambiar**: elige la imagen de esa categoría. Se guarda en `ASCV2/projects/benchmark/imagenes/`.
- **Prompts**: despliega los dos textos de ese caso: uno **sencillo** (una frase en español) y otro **detallado** (en inglés, con cámara, sujeto y ambiente).

> Usa fotos tuyas o con derechos: no se incluyen imágenes de ejemplo por derechos de autor.

## 2 · Ejecutar

| Opción | Qué hace |
|---|---|
| **Combinaciones motor · preset** | Qué motores y calidades se prueban (p. ej. *FastWan · Borrador*, *Wan 5B · Final*). Solo aparecen los motores instalados. |
| **Prompt sencillo / detallado** | Prueba cada imagen con uno o los dos textos. Con los dos se ve cuánto depende cada motor de un buen texto. |
| **Semillas (42 y 1234)** | Cada semilla es un «tiro» distinto. Dos semillas reducen el efecto de la suerte. |
| **Calcular** | Dice cuántos vídeos saldrán: combinaciones × imágenes × textos × semillas (hasta 240). |
| **Ejecutar evaluación** | Lo pone en la **Cola**. Puede tardar muchas horas. |

En **Evaluaciones** verás cada ejecución con su progreso:

- **Reanudar**: si la cancelaste o se cerró ASCV2, continúa en el vídeo donde iba (cada vídeo guarda su estado).
- **Calcular métricas**: calcula las métricas objetivas (ver abajo). Necesita el entorno *eval*.
- **Evaluar a ciegas**: salta a la subpestaña 3 con esa evaluación.

Entre vídeo y vídeo se **libera la memoria** igual que en la Cola, para que un motor no perjudique la medida del siguiente.

## 3 · Evaluación ciega

1. Elige la **evaluación** y escribe **tu nombre** (para separar las puntuaciones de cada persona).
2. Pulsa **Empezar**. Verás la imagen de entrada, el texto pedido y el vídeo, **sin** motor, tiempo ni carpeta. El orden es aleatorio y distinto para cada evaluador.
3. Puntúa de **1 (muy mal) a 5 (excelente)**:
   - **¿Hace lo que pide el texto?** (adherencia).
   - **Calidad visual**: artefactos, manos y caras, bandas, parpadeos.
4. **Notas** (opcional) y **Guardar y siguiente**. **← Anterior** vuelve atrás.

Se recomiendan **dos personas**: las puntuaciones se promedian.

## 4 · Informe y decisión

**Generar tabla y decisión** crea una tabla con una fila por motor y preset:

| Columna | Significado |
|---|---|
| **Vídeos** | Cuántos salieron bien |
| **Tiempo (s)** | Tiempo medio por vídeo |
| **Pico (GB)** | Memoria máxima usada (incluye la GPU, porque la memoria es unificada) |
| **Swap (GB)** | Cuánto creció el *swap*: si es alto, el Mac se quedó corto de memoria |
| **Presión roja** | Si en algún momento la presión de memoria llegó a rojo |
| **Fid. DINOv2 / Fid. CLIP** | Fidelidad a la foto: cuánto se parecen los fotogramas a la imagen de entrada |
| **Cons. sujeto** | Si el sujeto sigue siendo el mismo durante el vídeo |
| **Sin parpadeo** | Estabilidad entre fotogramas seguidos (1 = sin parpadeo) |
| **Dinámicos** | Proporción de vídeos con movimiento real (evita premiar vídeos casi quietos) |
| **Ciego texto / Ciego calidad** | Media de las puntuaciones humanas |
| **Excluido** | Motivo si no puede ganar (memoria) |

**Regla de decisión**, para cada preset:

1. Se **excluyen** los motores con presión de memoria **roja** o **swap > 5 GB**.
2. Gana la mayor **calidad visual ciega** media.
3. Si hay **empate** (diferencia < 0,1), gana el **más rápido**.
4. Sin evaluación ciega todavía: decisión **provisional** por velocidad.

- **Usar como motores por defecto**: guarda la decisión; el Estudio la usará en *Borrador* y *Final*.
- **Informe .md** y **Tabla .csv**: para guardarlo o abrirlo en una hoja de cálculo.

## Base científica de las métricas

Las métricas siguen **VBench** (Huang et al., CVPR 2024) y su extensión I2V **VBench++**: fidelidad con embeddings **DINOv2** (Oquab et al., 2023) y **CLIP** (Radford et al., 2021), consistencia del sujeto, parpadeo temporal y grado de movimiento con flujo óptico (Farnebäck, 2003). Las métricas marcadas como *aproximadas* sirven para comparar motores entre sí, pero no para comparar con cifras publicadas. **Lo que decide es la evaluación humana ciega**, porque las métricas automáticas no capturan bien la calidad percibida. Detalle completo en `docs/EVALUACION.md`.
