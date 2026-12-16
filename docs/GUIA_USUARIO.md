# Guía de usuario · ASCV2

Esta guía no requiere usar la terminal. Para la referencia técnica ver [ARQUITECTURA](ARQUITECTURA.md).

## 1. Abrir y cerrar

- **Abrir:** doble clic en **«Abrir ASCV2»** dentro de la carpeta `ASCV2` del disco. Se abre una
  ventana de **Terminal** que arranca ASCV2 y, a los pocos segundos, el navegador en
  `http://127.0.0.1:7861` (solo tu Mac puede acceder; no se expone a la red).
- La primera vez en otro Mac, o si el disco se monta con otro nombre, la app **se repara sola**
  (1–2 min) recreando el entorno desde `uv.lock`; no se vuelven a descargar modelos.
- **Deja abierta la ventana de Terminal** mientras uses ASCV2 (puedes minimizarla con ⌘M). Si cierras
  la pestaña del navegador, doble clic otra vez en «Abrir ASCV2»: como ya está abierto, solo abre el
  navegador y esa segunda ventana termina sola (con los ajustes normales de Terminal se cierra; si no, ciérrala).
- **Cerrar:** *Ayuda → Cerrar ASCV2* en la web, Ctrl+C en la ventana de Terminal o cerrar esa ventana.
  Después **expulsa el disco** antes de desconectarlo.
- **¿No arranca?** El error aparece en la propia ventana de Terminal y queda guardado en
  `logs/lanzador.log` y `logs/servidor.log`.
- **¿Por qué Terminal?** En la versión 1.0.1 el lanzador era una mini-app de AppleScript que en algunos
  Mac no llegaba a arrancar el servidor y no aparecía en *Privacidad y seguridad* para autorizarla.
  Terminal ya tiene permiso para leer el disco externo, así que desde 2.0 el lanzador usa ese camino
  (el mismo que el antiguo «Diagnóstico ASCV2», que sí funcionaba).

## 2. Asistente de primer arranque (7 pasos)

1. **Comprobación del equipo** con semáforo: chip, macOS, memoria, límite de memoria de GPU, formato
   del disco (APFS), bus (Thunderbolt/USB), espacio libre, velocidad de lectura, Spotlight/Time
   Machine y presión de memoria. En rojo = bloquea; en ámbar = funciona con limitaciones. Algunos
   ámbar tienen botón de arreglo (*Preparar disco*, *Ajustar* el límite de GPU; piden la contraseña de
   administrador y el ajuste de GPU se pierde al reiniciar, que es lo seguro).
2. **Paquete:** *Básico* (~41 GB: borrador FastWan + Wan 5B q4), *Recomendado* (~136 GB: + Wan 5B q8 y
   LTX-2.5 con audio) o *Completo* (~193 GB: + Wan A14B y LTX-2.3 int4). Opcional: la mejora del
   texto con el modelo de visión local Qwen3-VL-4B (3,1 GB), que mira tu foto.
3. **Licencias y token:** resumen en lenguaje llano de cada licencia, con enlace al texto completo. LTX-2.5
   es un repositorio *con acceso restringido*: acepta sus condiciones en la web de Hugging Face y pega
   aquí tu token (`hf_…`); se guarda en el **Llavero de macOS**, nunca en un archivo.
4. **Descargas:** reanudables (si se corta la conexión o cierras la app, continúan donde iban), con la
   revisión del repositorio **fijada** a un commit y **verificación SHA-256** de cada archivo. Los
   archivos idénticos entre modelos se guardan una sola vez.
5. **Preparación:** crea los entornos de cada motor y, si hace falta, convierte pesos a MLX.
6. **Prueba automática:** genera un clip corto con cada motor instalado. Si alguno falla verás la causa
   probable y qué hacer.
7. **Listo.**

Puedes volver a abrir el asistente desde *Gestor de modelos*.

## 3. Estudio: animar una foto

1. Arrastra una foto (JPG, PNG, HEIC, WebP…) o haz clic para elegirla.
2. Describe **qué se mueve y cómo se mueve la cámara**. Los botones rápidos añaden términos de cámara.
   **✨ Mejorar ahora y revisar** reescribe tu idea con las **instrucciones oficiales del motor
   elegido** y te deja usarla o retocarla:
   - **Wan 2.2** (FastWan, 5B, A14B): inglés, ≤ 100 palabras, solo el movimiento del sujeto y de la
     cámara, sin repetir lo que ya se ve en la foto (instrucciones `I2V_A14B_EN_SYS_PROMPT` de Wan2.2).
   - **LTX-2.3 / 2.5:** un párrafo cronológico en presente continuo con el **sonido** integrado y sin
     inventar movimientos de cámara (instrucciones del mejorador de LTX). LTX-2.5 prefiere
     descripciones largas (150–220 palabras).
   - Con el modelo de visión **Qwen3-VL-4B** instalado, la mejora **mira la foto** (como los
     mejoradores oficiales). Si no, usa el LLM de texto Qwen3-4B o una plantilla por motor. La casilla
     *Mejorar el texto al generar* hace lo mismo automáticamente al pulsar Generar.
3. **Borrador** (rápido, para probar ideas) o **Final** (calidad) y el **motor**.
4. **Formato y duración:**
   - **Proporción:** *Como la foto*, 16:9, 9:16, 1:1, 4:5, 2:3 o 21:9. Debajo verás en qué redes
     encaja (p. ej. 9:16 → TikTok, Reels, Shorts, Historias; 16:9 → YouTube; 4:5 → muro de
     Instagram/Facebook; 2:3 → Pinterest). El vídeo se **genera directamente** en esa proporción con
     el mismo número de píxeles que admite el modelo.
   - **Duración:** desde **3 s** hasta el máximo del modelo (Wan 5B y FastWan ≈ 5 s a 24 fps; Wan
     A14B ≈ 5 s a 16 fps; LTX **20 s**). Si eliges más de lo probado en 24 GB aparece un aviso de
     memoria (ámbar o rojo).
   - **Formatos de salida:** además del MP4 original, marca los que quieras: MP4 H.264 Full HD
     (todas las redes), HD 720, HEVC (Apple, mitad de tamaño), ProRes 422 HQ (edición), WebM VP9
     (webs) o GIF. Con una proporción de red, el Full HD sale exacto (p. ej. 1080×1920).
   - *Se generará:* muestra el tamaño, los fotogramas y los segundos exactos antes de generar.
5. **Opciones avanzadas** (todas con valor recomendado, explicación y botón *Restablecer*):
   - **Semilla:** Aleatoria o Fija. Misma semilla + mismos ajustes = mismo vídeo.
   - **Resolución:** Baja / Media / Alta (área en píxeles).
   - **Pasos de difusión** (deslizador, p. ej. 8–50 en Wan 5B): más = más detalle y más tiempo.
     FastWan (3) y LTX destilado (8+3) los fijan.
   - **Guía del texto (CFG)** (1–10): alto = más literal (puede saturar); bajo = más natural.
   - **Si la foto no tiene la proporción elegida:** automático, recortar o rellenar con la propia foto
     desenfocada.
   - **Modo LTX** y **ahorro de memoria**, y **texto negativo** (vacío = el oficial del modelo).
6. **Generar vídeo.** Verás el avance paso a paso y el tiempo. Puedes cancelar.

Resultado: reproducir, descargar, ver el JSON de trazabilidad, **exportar** a otros formatos y
proporciones (también más tarde, desde Proyectos), **continuar desde el último fotograma**, **usar como
fotograma 1** de un vídeo fotograma a fotograma, **regenerar** (misma semilla) y mostrar en Finder.

## 3 bis. Fotograma a fotograma (Fase 2)

Crea un vídeo que **empieza en una imagen y termina en otra**:

1. Sube el **fotograma 1** (inicio) y el **fotograma 2** (final). *Intercambiar* les da la vuelta.
   Funciona mejor si son de la misma escena o del mismo sujeto.
2. Describe qué pasa entre los dos («se gira hacia la cámara y sonríe»). La mejora del texto usa unas
   instrucciones específicas de transición y, con Qwen3-VL, **mira las dos imágenes**.
3. **Fidelidad al final:** *Alta (1,0)* termina lo más cerca posible de tu imagen final; *Media (0,7)*
   da más naturalidad al movimiento (valor de Lightricks para inicio/final).
4. Duración de **5 a 20 s**, proporción y formatos como en el Estudio.

Usa el motor **LTX** (es el que admite fotograma final). Si no lo tienes, la pestaña ofrece
descargarlo: **LTX-2.3 int4** (≈29 GB, sin cuenta) o **LTX-2.5 q8** (≈75 GB, requiere aceptar la
licencia en Hugging Face y guardar el token).

### Personajes (2.2)

Activa **Personajes** en la pestaña para añadir hasta 4 personajes con nombre guardados en tu
biblioteca. Cada uno tiene aspecto, papel, voz, relaciones con otros por nombre y unas fotos de
referencia; el **asesor** dice cuántas hacen falta (3–6 según lo que vaya a hacer) y revisa su calidad.
En la escena eliges cuándo aparece cada uno, qué hace y el diálogo por turnos; **Ver el plan de la
escena** muestra los tramos y el texto que recibe el modelo. Para la boca sincronizada con una voz
propia usa *Voces guardadas*. Detalle completo en la ayuda de la app (*Personajes*).

Desde la 2.2.1 el botón **＋ Crear avatar ahora** está siempre visible en este apartado (aunque la casilla
esté sin marcar) y el avatar creado entra directamente en la escena.

### Avatares (2.2.1)

La pestaña **Avatares** muestra todos tus avatares (personajes) y permite crearlos, editarlos, borrarlos y
llevarlos a la escena con **Usar en Fotograma a fotograma**. En **Carpeta de avatares** eliges una
**carpeta fija** (por ejemplo `/Volumes/DiscoExterno/Avatares`) común a todos los proyectos. Puedes copiar
allí los que ya tienes (sin borrar los originales) y volver cuando quieras a la predeterminada
`ASCV2/personajes`. Si el disco de esa carpeta no está conectado, ASCV2 lo avisa y no guarda en otro sitio.

### Consejos (24 GB)

- Cierra apps pesadas (navegadores con muchas pestañas, Photoshop) durante el render final.
- Si la presión de memoria llega a **rojo** o el swap crece más de 5 GB, el vídeo se marca: usa la
  versión q4, baja la resolución o los fotogramas, o usa el borrador.
- Las generaciones se ponen en **cola** (una a la vez en la GPU); las descargas van en paralelo.
- El Mac no se duerme mientras genera (`caffeinate`).

## 4. Proyectos

Todos los vídeos con su miniatura, motor, duración, semilla y tiempo, y un panel **Exportar** por vídeo.
Cada carpeta contiene `input.png` (original), `input_prepared.png` (lo que vio el modelo),
`end_prepared.png` (fotograma final, si lo hay), `video.mp4`, las exportaciones
(`video_h264_1080.mp4`, `video_gif_480.gif`…), `video.json` y `log.txt`.

## 5. Gestor de modelos

Estado de cada modelo (instalado, tamaño, commit), descargar/verificar/eliminar, paquetes, estado de
los entornos, token y prueba automática por motor.

## 6. Evaluación (Etapa 5 del plan)

Ver [EVALUACION](EVALUACION.md). En resumen: *Conjunto* (sube las 10 imágenes de prueba) →
*Ejecutar* (elige motores y semillas; reanudable) → *Calcular métricas* → *Evaluación ciega* (cada
evaluador puntúa 1–5 sin saber el motor) → *Informe* con la decisión y botón para aplicarla como
motores por defecto.

## 7. Actualizar ASCV2 (sin desinstalar)

**Desde 2.1, lo más sencillo:** *Ajustes → Actualizar ASCV2 → Elegir el ZIP…* (sin descomprimirlo) →
*Instalar*. ASCV2 comprueba el ZIP, se cierra, se actualiza y se vuelve a abrir. Si ya tienes la misma
versión, el instalador no vuelve a pedir que actualices: ofrece abrir ASCV2. Para abrirlo usa siempre el
icono **ASCV2** (Dock, Launchpad o Aplicaciones).

Con el instalador (método clásico):

1. En *Descargas*, borra (o renombra) las carpetas `AI-Cinema-Studio-V2…` de versiones anteriores.
   Así no abrirás por error el instalador viejo (macOS llama «… 2» a la segunda descarga).
2. Descarga el zip nuevo y descomprímelo: aparece `AI-Cinema-Studio-V2-2.0.1`.
3. Abre Terminal, escribe `bash ` (con un espacio al final), **arrastra** `Instalar ASCV2.command` a
   la ventana y pulsa Intro. Este camino no depende de Gatekeeper. (También vale doble clic →
   *Privacidad y seguridad → Abrir igualmente*.)
4. Comprueba que la primera línea dice **«Instalador de la versión 2.0.1»**.
5. El instalador encuentra tu ASCV2 (si está abierto se lo pregunta a él; si no, lo busca en los
   discos) y pregunta **«Actualizar»**. Si en su lugar pide *Elige tu disco*, elige la carpeta
   **ASCV2** o el disco que la contiene. Si los diálogos no aparecen, pregunta en la propia Terminal.
6. Se sustituye solo la aplicación (`app/`) y el lanzador. **Se conservan** modelos, entornos,
   proyectos, configuración y token. Los entornos que cambiaron se reinstalan solos (1–2 min) en el
   siguiente arranque o uso. El registro queda en `logs/actualizaciones.log`; todo lo que muestra el
   instalador, en `logs/instalacion.log` (o en `$TMPDIR/ascv2-instalacion.log` si falló antes de
   encontrar la carpeta).

## 7 · Novedades de la 2.3.2 (última)

- **Animar imagen mantiene la misma cara.** Con un avatar y la hoja de referencia, *Cómo empieza el vídeo* →
  **Desde la hoja ★**: tu imagen es el escenario y el vídeo nace del personaje de la hoja, como se entrenó
  *Ingredients*. Usa una imagen del lugar sin personas; no hace falta «Añadir a la imagen».
- **Fuerza de la hoja 1,3 ★** (la del flujo oficial). Si aparece la hoja dentro del vídeo, bájala a 1,1–1,2.
- **Avatares → Kit de identidad**: *Completar kit* crea las vistas que faltan (dos versiones por vista, se
  queda la más parecida) y *Analizar caras* comprueba que todas las fotos son la misma persona y recorta la
  cara para la hoja. Necesita *Identidad facial (YuNet + SFace)*, 39 MB, en el Gestor de modelos.
- **Vigilar la cara ★**: mide el parecido de la cara en el vídeo; si no es la misma persona, repite con otra
  semilla. La ficha muestra la curva y el tamaño de la cara (mejor ≥ 96 px de alto: plano medio o primer plano).
- En vídeos de 10–20 s el relevo entre tramos es el fotograma con la cara más parecida.

## 7 a. Novedades de la 2.3.1

- **La hoja de referencia no debería verse en el vídeo**: por defecto se usa la receta del flujo oficial de
  Lightricks (una pasada a resolución completa, muestreador `euler_ancestral_cfg_pp` y texto negativo). Si aun
  así aparece, ASCV2 lo detecta y repite una vez con otra semilla. La ficha del resultado lo dice.
- **Hasta 20 s con la hoja**: lo recomendado son 5 s, pero puedes subir la duración. Se hace en tramos de 5 s
  encadenados, cada uno con la hoja completa. Tarda unas tantas veces lo de un tramo.
- **Fotograma a fotograma → Motor de vídeo**: LTX-2.5 ★ (recomendado) o Wan2.2 A14B (experimental, 5 s, sin
  sonido ni personajes).
- **Caras**: en planos generales (personaje caminando de cuerpo entero) la cara ocupa pocas celdas del modelo
  y sale peor. Usa planos medios o primeros planos.

## 7 bis. Novedades de la 2.3: personaje fiel

- **Estudio → Personaje en la imagen**: marca *Añadir uno de mis avatares*, elige el avatar y escribe dónde
  está y qué hace. Pulsa **✨ Añadir a la imagen (vista previa)**. Si la cara no es la suya, pide **Otra
  versión**. Cuando te convenza, pulsa **✓ Usar esta imagen para el vídeo**.
- **★ Opciones recomendadas** (Estudio y Fotograma a fotograma): un panel explica qué opciones mantienen
  mejor la identidad. Cada control lleva una **★** junto a la recomendada. **★ Aplicar recomendaciones** las
  elige por ti, y puedes cambiarlas.
- Con la hoja *Ingredients*:
  - resolución **Personaje 768×448** y **5 s** (el tamaño y la duración con los que se entrenó);
  - **Refinado con la hoja**: una pasada a resolución completa, el flujo oficial de Lightricks. Tarda en
    torno al doble.
- **Vestuario fijo** en Fotograma a fotograma: el final se compone mirando el inicial.
- Explicación completa, con fuentes y límites, en la ayuda **Personaje fiel**.

## 8. Novedades de la 2.2.2

- Corregido el error «El motor terminó con error (código 1)» al usar personajes con la **hoja de referencia**
  (faltaba `ffprobe`; ASCV2 lo prepara solo).
- **DINOv2-small** aparece en el Gestor de modelos, y también se descarga con un botón junto a
  «Comprobar la coherencia al terminar».

## 8 a. Novedades de la 2.2.1

- Pestaña **Avatares** con carpeta fija común a todos los proyectos (sección 3 bis).
- **Crear avatar** siempre visible en *Fotograma a fotograma*.
- Corregido: tras actualizar, el navegador podía seguir usando la interfaz anterior al reabrir ASCV2 (las
  opciones nuevas «desaparecían»). Ahora la interfaz lleva la huella de su versión. Con versiones
  anteriores basta con **Cmd + Mayús + R**.

## 8 bis. Novedades de la 2.2

- **Personajes** en *Fotograma a fotograma* (ver la sección 3 bis y la ayuda *Personajes* de la app).
- **Idioma del texto mejorado**: inglés (recomendado) o español, en el Estudio y en Fotograma a
  fotograma; el valor por defecto se cambia en *Ajustes*.
- Modelos opcionales nuevos en el Gestor: **FLUX.2 [klein] 4B** (16 GB, crear imágenes de personajes) y
  **LTX-2.5 IC-LoRA Ingredients** (1,3 GB, identidad con hoja de referencia; requiere aceptar la licencia).

## 9. Novedades de la 2.1

La ayuda completa, por herramientas y con capturas, está dentro de la app (pestaña **Ayuda**) y en
`app/help/`. Resumen:

- **Skills por motor.** Al mejorar el texto se usa la skill del motor elegido (`app/skills/<motor>/SKILL.md`):
  longitud, número de acciones según la duración, política de cámara y ejemplos. «Ver skill» la muestra.
- **5 · Audio y subtítulos** (Estudio): narración con una voz guardada o audio propio; *Sustituir* o
  *Mezclar*; *Alargar vídeo* o *Recortar audio*; volumen (normalizado a −16 LUFS). Subtítulos
  automáticos (Whisper) o escritos, grabados en la imagen o como pista, más el `.srt`. Se crea
  `video_final.mp4` y se conserva el vídeo original del motor.
- **Cola.** «＋ Añadir a la cola» encadena proyectos; en la pestaña *Cola* se reordenan o cancelan. Entre
  un vídeo y el siguiente ASCV2 **libera la memoria** y espera a la presión verde.
- **Dónde guardar.** *Ajustes → Dónde se guardan los proyectos* (predeterminada o mi carpeta) y, por
  proyecto, «Guardar este proyecto en».
- **Voces.** Clona tu voz (8–15 s, con permiso), usa una de las 8 predefinidas (español de España e
  inglés, femeninas y masculinas) o diseña una nueva; quedan guardadas en `ASCV2/voces/`.

