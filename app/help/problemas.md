# Solución de problemas

Si algo falla, el mensaje en pantalla suele decir el motivo. Si no basta, los registros están en:

| Registro | Qué contiene |
|---|---|
| `ASCV2/logs/instalacion.log` | Instalación y actualizaciones |
| `ASCV2/logs/lanzador.log` | Arranque de la aplicación |
| `ASCV2/logs/servidor.log` | Servidor web (todas las pestañas) |
| `log.txt` en la carpeta de cada vídeo | Todo lo que hizo el motor en ese vídeo |
| `trace.json` en la carpeta de cada vídeo | Ajustes exactos, tiempos, memoria y liberación de memoria |

## Instalación, icono y actualización

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| macOS no deja abrir `Instalar ASCV2.command` | Script descargado de internet sin firmar (Gatekeeper) | Clic derecho → **Abrir**. O *Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente*. |
| El instalador pide **actualizar** cada vez que lo abro | Versiones anteriores a 2.1 no distinguían «misma versión» | Desde la 2.1 detecta la misma versión y abre ASCV2. Para abrir ASCV2 no uses el instalador: usa el icono **ASCV2** del Dock o Aplicaciones. |
| No aparece el icono **ASCV2** | Se borró, o la instalación era anterior a 2.1 | Ejecuta el instalador y elige **Reparar**, o `bash ASCV2/app/lanzador/crear_app.sh`. El icono se crea en `~/Applications/ASCV2.app` y se añade al Dock. |
| **Actualizar** dice que el ZIP no es válido | ZIP incompleto, de otra app, o descomprimido y vuelto a comprimir | Descarga de nuevo el ZIP original y elígelo **sin descomprimir**. |
| **Actualizar** dice «no es más nueva» | El ZIP es la misma versión o una anterior | Comprueba el número de versión del ZIP. |
| Tras actualizar **no veo las opciones nuevas** (p. ej. crear avatar) o vuelven a desaparecer al reabrir | El navegador usaba la interfaz guardada de la versión anterior (caché) | Pulsa **Cmd + Mayús + R** en la ventana de ASCV2 para recargar sin caché. Desde la 2.2.1 la interfaz lleva la huella de su versión y se recarga sola si no coincide, así que no vuelve a pasar. |
| Tras actualizar no se abre | Fallo durante la instalación | Mira la ventana de Terminal y `logs/instalacion.log`. Puedes repetir con `Instalar ASCV2.command` → *Actualizar*: no se pierde nada. |
| macOS pregunta si **Terminal** puede acceder a un volumen extraíble | Protección de privacidad para discos externos | Pulsa **Permitir**. Si lo denegaste: *Privacidad y seguridad → Archivos y carpetas → Terminal → Volúmenes extraíbles*. |
| «El disco está en formato exFAT» | exFAT no admite bien enlaces ni permisos | Formatea el disco como **APFS** en *Utilidad de Discos* (copia antes tus datos) y reinstala. |

## Generación de vídeo

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| Presión de memoria **roja**, swap alto o el Mac va a tirones | El modelo no cabe holgado en la memoria | Cierra otras apps; usa *Borrador* o versiones q4; baja duración o resolución. |
| `Insufficient Memory` (Metal) | Límite de memoria de la GPU alcanzado | Igual que arriba. *Gestor de modelos → Ajustar* sube el límite hasta reiniciar. |
| El vídeo sale casi quieto | El texto no describe movimiento | Usa **Mejorar el texto**, describe una acción y un movimiento de cámara, prueba otra semilla. |
| El sujeto cambia de cara | Movimiento demasiado grande para la duración | Pide menos cosas (un gesto, una cámara) o alarga la duración. La skill de cada motor ya limita las acciones según los segundos. |
| La mejora del texto tarda la primera vez | Se carga el modelo de lenguaje | Normal: 1–3 minutos la primera vez y segundos después. |
| «Fotograma a fotograma» desactivado | Falta el motor LTX | Instala LTX desde esa pestaña o desde el Gestor de modelos. |
| El siguiente vídeo de la cola tarda en empezar | ASCV2 espera a que se **libere la memoria** del anterior | Normal (hasta 60 s). En `trace.json` → `memory_release` verás cuánto esperó. |

## Audio, subtítulos y voces

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| El vídeo final no tiene sonido | El volumen del audio está muy bajo o el fichero no tiene sonido | Revisa el volumen del bloque «Audio y subtítulos» y prueba el audio en otro reproductor. Si hubo un error al montar el audio, el resultado lo indica y se conserva el vídeo original. |
| La narración se corta | Modo **Cortar** con un audio más largo que el vídeo | Usa **Alargar el vídeo** (congela el último fotograma, máximo 60 s) o acorta la narración. |
| La voz del vídeo y la narración se pisan | Modo **Mezclar** con un motor que genera voz (LTX) | Usa **Sustituir**, o deja Mezclar: baja el sonido original automáticamente cuando habla la narración (*ducking*). |
| Subtítulos automáticos: «Para subtítulos automáticos instala Whisper…» | No está instalado Whisper | Descárgalo desde el aviso «Modelos de voz pendientes» de la pestaña *Voces* o desde el *Gestor de modelos* (Whisper large-v3-turbo). O escribe el texto de los subtítulos tú mismo. |
| Los subtítulos no salen en el reproductor | Subtítulos **no incrustados** y el reproductor no los activa | Activa los subtítulos en el reproductor, usa el `.srt` que se guarda al lado o marca **Incrustar en la imagen**. |
| Clonar voz: «La grabación útil dura X s: hacen falta al menos 3 s…» | Menos de 3 s de voz útil (se quitan los silencios) | Graba 8–15 s de voz clara, sin música ni eco. |
| La voz clonada suena distinta | Grabación con ruido o texto de referencia incorrecto | Graba en un sitio silencioso y revisa que el texto escrito coincide exactamente con lo que se dice. |
| El idioma de la voz suena raro | El idioma del texto no coincide con el elegido | Elige **Español** o **English** según el texto de la narración. |

## Personajes (2.2)

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| «Ya existe un personaje llamado…» | Los nombres son únicos porque las relaciones se guardan por nombre | Usa otro nombre o edita el personaje existente. |
| No me deja subir fotos | Falta marcar el **permiso** de uso de la imagen | Marca la casilla de permiso en la ficha y guarda. |
| El asesor dice «parece movida o desenfocada» | Nitidez (varianza del laplaciano) por debajo de 100 | Usa una foto enfocada, con buena luz y sin filtros de suavizado. |
| «Hoja de referencia» desactivada | Falta LTX-2.5 q8 o la IC-LoRA **Ingredients** | Instálalas en el *Gestor de modelos* (Ingredients requiere aceptar su licencia en Hugging Face) o usa *Fotogramas + descripción*. |
| El personaje cambia de cara o de ropa a mitad del vídeo | Pocas referencias, poco parecidas a los fotogramas, o personaje ausente de los fotogramas | Completa las vistas que pide el asesor, usa la hoja de referencia, pon al personaje en los fotogramas (o marca *Colocar con FLUX.2*) y activa la comprobación de coherencia. |
| Habla el personaje que no es, o mueven la boca los dos | Con varios personajes el modelo no siempre sabe qué boca mover | Que quien habla mire a cámara o esté en primer término; separa las frases en turnos; prueba con menos personajes. |
| La voz de LTX en español suena rara | La voz generada por LTX funciona mejor en inglés | Usa **Voces guardadas** con una voz de la pestaña *Voces*. |
| «Voces guardadas» pide asignar voz | Un personaje que habla no tiene voz en su ficha | Asigna una voz en la ficha (pestaña *Voces* para crearla) e instala Qwen3-TTS Base. |
| Aparecen palabras en español dentro de un texto en inglés | Las acciones e interacción se copian tal cual | Escríbelas en el idioma del texto (inglés por defecto). |
| «El motor terminó con error (código 1)» y en el registro `ffprobe not found on PATH` | El ffmpeg portátil de ASCV2 no incluía `ffprobe`, que LTX usa para leer la hoja de referencia (*Ingredients*). Fallaba en 2.2.0 y 2.2.1 | Actualiza a la **2.2.2**: crea `runtime/bin/ffprobe` sola al abrir ASCV2 y antes de cada vídeo. No hace falta Homebrew. Mientras tanto, elige *Fotogramas + descripción* en *Coherencia de los personajes*. |
| «Comprobar la coherencia» desactivada: «necesita DINOv2» | DINOv2-small no está instalado (antes de la 2.2.2 no aparecía en el Gestor de modelos) | Pulsa **Descargar DINOv2-small · 0,1 GB** junto a la casilla, o descárgalo en el *Gestor de modelos*. |
| **Se ven las fotos de referencia (la hoja con las vistas del personaje) dentro del vídeo** | El modelo copió la hoja como si fuera un fotograma. Pasaba sobre todo con *Dos etapas estándar* y el muestreador Euler (los valores por defecto antes de la 2.3.1) | Actualiza a la **2.3.1**. Por defecto usa la receta oficial (una pasada + `euler_ancestral_cfg_pp` + texto negativo) y repite sola con otra semilla si detecta la hoja. Si aún aparece: elige *Una pasada* y el muestreador recomendado (★), activa *Repetir si la hoja aparece*, prueba otra semilla y menos movimiento de cámara. La ficha del resultado dice si se vio (*Hoja en el vídeo*). Si sigue, envía el `video.json` y el `log.txt` del proyecto. |
| **El personaje cambia a lo largo del vídeo** (otra cara a mitad) | Tu imagen fijaba el fotograma 0, algo para lo que *Ingredients* no se entrenó; o la hoja tenía la cara pequeña o fotos de otra persona; o, en tramos, un fotograma malo pasaba al siguiente | Actualiza a la **2.3.2** y pulsa **★ Aplicar recomendaciones**: *Desde la hoja*, fuerza 1,3 y *Vigilar la cara*. En la ficha del avatar: **Completar kit** y **Analizar caras**. Usa una imagen del lugar sin personas y un plano medio o un primer plano. |
| «No parece la misma persona» en Analizar caras | Esa foto es de otra persona, está muy girada, tiene gafas de sol o es de otro estilo | Bórrala o sustitúyela. Si es la espalda o el perfil y no se detecta la cara, es normal. |
| «Vigilar la cara» desactivado | Falta *Identidad facial (YuNet + SFace)* | Descárgala en el *Gestor de modelos* (39 MB) o con el botón junto a la casilla. |
| La ficha del resultado dice que la cara mide menos de 96 px | La cara es muy pequeña en el encuadre: el modelo tiene menos de 3 celdas latentes para los rasgos | Plano medio o primer plano; con *Desde la hoja*, describe en el texto «medium shot» o «close-up». |
| Con la fuerza 1,3 aparece la hoja en el vídeo | Más fuerza pega más el vídeo a la hoja | Baja la fuerza a 1,1–1,2. *Repetir si la hoja aparece* sigue activo. |
| El vídeo no empieza exactamente en mi imagen | Con *Desde la hoja* (2.3.2) tu imagen es el escenario, no el fotograma 0 | Es lo recomendado para la identidad. Si necesitas ese fotograma exacto, elige *Exactamente tu imagen como primer fotograma* (la cara puede parecerse menos). |
| La cara se ve mal en un plano general caminando | La cara ocupa pocas celdas latentes (cada una son 32×32 píxeles): el modelo la inventa | Plano medio o primer plano, resolución *Personaje* (768×448) y una pasada a resolución completa. Puedes hacer el recorrido en varios planos más cerrados (tramos o *Usar como fotograma 1*). |
| Quiero más de 5 s con la hoja de referencia | *Ingredients* se entrenó con 5 s | Sube la duración (hasta 20 s): desde la 2.3.1 se hace en tramos de 5 s, cada uno con la hoja. |
| «Este motor no admite fotograma final» o «no admite Fotograma a fotograma» | FastWan y Wan2.2 5B no pueden usar un último fotograma | Elige LTX-2.5 (★) o Wan2.2 A14B (experimental) en *Motor de vídeo*. |
| Con Wan2.2 A14B el final no se parece a mi imagen | Wan2.2 A14B no se entrenó para el fotograma final; es experimental | Usa LTX-2.5. Con Wan, que las dos fotos sean de la misma escena y la transición sencilla. |
| La cara se deforma o sale otra persona | Cara pequeña para la resolución, modo destilado a media resolución, clip largo o sin hoja de referencia | Pulsa **★ Aplicar recomendaciones**. Usa un plano medio o un primer plano, compón con vista previa y pide *Otra versión* hasta que sea él. Explicación en [Personaje fiel](#/ayuda/fidelidad). |
| La ropa cambia entre el principio y el final | Cada fotograma se componía por separado | Activa **Vestuario fijo** (2.3) y escribe la ropa en el *aspecto en inglés* del avatar. |
| Aviso de carga con la resolución *Personaje* | 768×448 con la hoja no está medido en 24 GB | Cierra otras apps. Si se queda sin memoria, elige *Dos etapas con la hoja también en el refinado* o la estándar, o la resolución Alta. |
| «Los personajes necesitan el motor LTX» en el Estudio | El motor elegido es Wan | Elige LTX en *Motor* o pulsa **★ Aplicar recomendaciones**. |
| El vídeo dura 5 s aunque pedí menos | La hoja *Ingredients* necesita al menos 121 fotogramas | Es lo esperado. Para clips más cortos usa *Fotogramas + descripción*. |
| En un vídeo de 10–20 s con la hoja se nota la unión entre tramos | Cada tramo se genera aparte (con la hoja y el final del anterior); puede cambiar un poco la luz o frenar el movimiento | Escribe la acción en frases (una por tramo) con movimientos continuos; evita giros bruscos de cámara justo en los 5, 10 o 15 s. Los tramos están en la carpeta del proyecto (`tramo_1.mp4`…). |
| Falta memoria con la hoja de referencia | LTX-2.5 + IC-LoRA pide más memoria | Activa *Ahorro de memoria*, usa *Borrador*, baja duración o resolución, o cambia a *Fotogramas + descripción*. |

## Proyectos y carpetas

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| Mis proyectos de «Mi carpeta» no aparecen | El disco está desconectado o la carpeta se movió | Conéctalo. En *Ajustes* debe decir **disponible**. |
| «No se puede usar esta carpeta» | Es una carpeta protegida (ver *Ajustes*) o no se puede escribir | Elige otra carpeta, por ejemplo una nueva dentro de un disco de datos. |
| Cerré la pestaña del navegador | ASCV2 sigue funcionando | Pulsa otra vez el icono **ASCV2**: abre de nuevo la interfaz. |

## Empezar de cero sin perder modelos

Borra `ASCV2/config.json` y vuelve a abrir ASCV2: reaparece el asistente de primer arranque. Para rehacer un entorno de Python concreto: `ascv2 envs sync <entorno> --force`.

Más detalles técnicos en `docs/SOLUCION_PROBLEMAS.md`.

## Avatares

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| «La carpeta de avatares no está disponible» | La carpeta propia está en un disco que no está conectado | Conecta el disco y recarga. O, en [Avatares](#/ayuda/avatares), pulsa **Volver a la predeterminada**. No se ha borrado nada. |
| «El disco … no está conectado» al elegir carpeta | La ruta empieza por `/Volumes/<disco>` y ese disco no está montado | Conecta el disco antes de elegir la carpeta. |
| No veo en un proyecto un avatar que creé | Se creó cuando estaba activa otra carpeta de avatares | Elige esa carpeta en [Avatares](#/ayuda/avatares), o vuelve a la actual con *Copiar los avatares que ya tengo* marcado. Así se juntan en una sola carpeta. |

