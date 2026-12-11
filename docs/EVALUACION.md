# Protocolo de evaluación comparativa (Etapa 5)

Objetivo del plan: elegir **con datos** el motor por defecto de *Borrador* y de *Final* en un M4 Pro de
24 GB, combinando coste (tiempo, memoria) y calidad (métricas objetivas + evaluación ciega humana).

## 1. Conjunto de prueba

10 imágenes propias (no incluidas por derechos de imagen) en `projects/benchmark/imagenes/`, con el
nombre de su caso:

| id | Caso | Formato |
|---|---|---|
| 01_retrato | Retrato | 9:16 |
| 02_plano_medio | Plano medio de persona | 16:9 |
| 03_producto | Producto sobre fondo | 16:9 |
| 04_interior | Interior | 16:9 |
| 05_paisaje | Exterior o paisaje | 16:9 |
| 06_ilustracion | Ilustración | 9:16 |
| 07_logo_texto | Logotipo o texto | 16:9 |
| 08_animal | Animal | 9:16 |
| 09_agua_humo | Escena con agua o humo | 16:9 |
| 10_baja_calidad | Foto de baja calidad | 16:9 |

Cada caso tiene un prompt **simple** (español, una frase) y uno **detallado** (inglés, cámara +
sujeto + ambiente), en `app/benchmark/prompts.json`. Semillas **42 y 1234**.

Matriz por defecto: `fastwan:draft`, `wan5b:draft`, `wan5b:final`, `ltx:draft`, `ltx:final`,
`wan14b:final` → hasta 6 × 10 × 2 × 2 = **240 vídeos** (solo para los motores instalados). La ejecución
es **reanudable** (estado por vídeo en `run.json`). Se puede reducir con `--items`, `--seeds`, `--kinds`.

## 2. Medidas de coste (por vídeo, automáticas)

| Medida | Fuente |
|---|---|
| Tiempo total y por paso | reloj de pared alrededor del subproceso; pasos leídos de la barra de progreso del motor |
| Memoria pico | `/usr/bin/time -l`: *maximum resident set size* y *peak memory footprint* (incluye memoria de GPU en memoria unificada) |
| Presión de memoria | `sysctl kern.memorystatus_vm_pressure_level` muestreado cada segundo (1 verde, 2 ámbar, 4 rojo) |
| Swap | `sysctl vm.swapusage` al inicio y pico; se registra el incremento |

## 3. Métricas objetivas (`engine_scripts/eval_metrics.py`, entorno `eval`)

Basadas en **VBench** (Huang et al., CVPR 2024) y **VBench++** (dimensiones I2V):

- **Fidelidad a la imagen (I2V)** — similitud coseno entre la imagen de entrada y los fotogramas
  primero, central y último, con embeddings **DINOv2** ViT-S/14 (token CLS; Oquab et al., 2023) y
  **CLIP** ViT-B/32 (Radford et al., 2021). Mide si el vídeo conserva el sujeto y la escena de la foto.
- **Consistencia del sujeto** (DINOv2) y **del fondo** (CLIP), fórmula de VBench:
  `S = 1/(T−1) · Σₜ ½·(cos(f₁, fₜ) + cos(fₜ₋₁, fₜ))`.
- **Parpadeo temporal**: `(255 − MAE(fₜ, fₜ₋₁)) / 255` promediado (VBench aplica además un filtro de
  vídeos estáticos; aquí se reporta sin filtrar).
- **Suavidad del movimiento (aproximada)**: VBench interpola el fotograma central con AMT (Li et al.,
  CVPR 2023); aquí se usa la interpolación lineal `½(fₜ₋₁ + fₜ₊₁)` y se reporta `(255 − MAE)/255`.
  Es una cota más severa con movimientos rápidos: útil para comparar motores entre sí, no con cifras
  publicadas de VBench.
- **Grado de movimiento (aproximado)**: VBench usa flujo óptico RAFT (Teed y Deng, ECCV 2020); aquí
  **Farnebäck** (2003, OpenCV) con el mismo criterio: lado corto reescalado a 256 px, media del 5 % de
  magnitudes mayores por par, umbral `6·(lado_corto/256)`, vídeo dinámico si lo superan
  ≥ `round(4·N/16)` pares. Sirve para no premiar vídeos casi estáticos (que puntúan alto en
  consistencia).

Las métricas *aproximadas* están marcadas así en el informe y **no deciden**: la decisión la toma la
evaluación humana ciega, como fija el plan.

## 4. Evaluación ciega

- Cada vídeo recibe un identificador anónimo `sha256(id_evaluación:índice)[:10]`; la interfaz no
  muestra motor, modelo, tiempo ni carpeta.
- Cada evaluador ve los vídeos en **orden aleatorio propio** (semilla derivada de su nombre),
  junto a la imagen de entrada y el prompt, y puntúa de **1 a 5**: *adherencia al texto* y *calidad
  visual* (+ notas).
- Se recomiendan **dos evaluadores** (plan); las puntuaciones se promedian por vídeo y luego por motor.

## 5. Regla de decisión (plan, sección 8)

Para cada preset (*draft*, *final*):

1. **Excluir** los motores con **presión de memoria roja** en algún vídeo o **swap > 5 GB**.
2. Entre los restantes, gana la **mayor calidad visual ciega media**.
3. **Empate** (diferencia < 0,1 puntos): gana el **más rápido** (tiempo medio).
4. Sin evaluación ciega todavía: elección *provisional* del más rápido que cumple la regla de memoria.

El informe (`projects/benchmark/runs/<id>/informe.md`, `tabla.csv`, `decision.json`) muestra la tabla
completa y la justificación; *Aplicar como motores por defecto* (o `ascv2 bench report --apply`) la
guarda en `config.json` con `defaults_source: "evaluacion"`.

## 6. Ejecutarlo

Interfaz: *Evaluación → Conjunto → Ejecutar → Calcular métricas → Evaluación ciega → Informe*.

CLI:

```
ascv2 bench init
ascv2 bench run --engines fastwan:draft wan5b:final ltx:final --name eval1
ascv2 bench metrics --run eval1
ascv2 bench report --run eval1 --apply
```

Referencias completas en [FUENTES](FUENTES.md).
