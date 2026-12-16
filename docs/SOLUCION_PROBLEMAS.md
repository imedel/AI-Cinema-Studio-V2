# Solución de problemas

Registros: `ASCV2/logs/instalacion.log` (instalador), `ASCV2/logs/lanzador.log` (arranque), `ASCV2/logs/servidor.log` (servidor web) y `log.txt` dentro de cada carpeta de vídeo.

**Si ASCV2 no se abre:** mira la ventana de Terminal que abre «Abrir ASCV2»: el error aparece ahí mismo. Mientras esa ventana siga abierta, ASCV2 funciona en `http://127.0.0.1:7861`. Comando equivalente: `bash /Volumes/TU_DISCO/ASCV2/app/lanzador/ascv2.sh`.

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| macOS no deja abrir `Instalar ASCV2.command` | Script sin firmar descargado de internet (Gatekeeper) | Clic derecho → Abrir. O *Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente*. |
| El Paso 7 «Actualizar» no hace nada, se cierra o no ofrece «Actualizar» | Se abrió el instalador de una versión anterior (carpeta «… 2» en Descargas), Gatekeeper lo bloqueó o la instalación no estaba donde se buscaba | Borra las carpetas viejas de Descargas, ejecuta `bash ` + arrastrar `Instalar ASCV2.command` en Terminal y comprueba que dice «versión 2.0.1». Si pide *Elige tu disco*, elige la carpeta ASCV2. Si falla, el motivo está en pantalla y en `logs/instalacion.log`. |
| «El disco está en formato exFAT» | exFAT no admite bien enlaces ni permisos | Copia tus datos, formatea el disco como **APFS** en *Utilidad de Discos* y reinstala. |
| «Abrir ASCV2» tarda 1–2 min en arrancar | Primer uso en este Mac o el disco se montó con otro nombre: se recrea el entorno | Normal; ocurre una vez por ubicación. Requiere internet solo si falta algo en la caché. |
| No arranca y aparece un aviso | Ver `logs/lanzador.log` | Si dice que falta `uv`, ejecuta de nuevo el instalador (no borra modelos). |
| «Abrir ASCV2» (la mini-app de 1.0.x) no hace nada y no aparece en *Privacidad y seguridad* | El applet de AppleScript de 1.0.1 no obtenía en algunos Mac el permiso para el disco externo | Corregido en 2.0: actualiza con `Instalar ASCV2.command` (opción **Actualizar**). El nuevo «Abrir ASCV2» abre Terminal, que ya tiene ese permiso. |
| macOS pregunta si **Terminal** puede acceder a archivos de un volumen extraíble | Protección de privacidad (TCC) para discos externos | Pulsa **Permitir**. Si lo denegaste: *Ajustes del Sistema → Privacidad y seguridad → Archivos y carpetas → Terminal* y activa «Volúmenes extraíbles». |
| Al hacer doble clic en «Abrir ASCV2» se abre y se cierra una ventana | ASCV2 ya estaba abierto (en otra ventana de Terminal) | Normal: solo abre el navegador. |
| «Fotograma a fotograma» tiene el botón desactivado | Falta el motor LTX | Pulsa *LTX-2.3 int4* (≈29 GB, sin cuenta) en esa pestaña o instala LTX-2.5 desde el Gestor de modelos. |
| Aviso rojo de memoria al subir la duración | La carga estimada supera con mucho lo probado en 24 GB | Baja a Borrador, acorta la duración o usa «Continuar desde el último fotograma» para alargar por partes. |
| Un formato de salida aparece como «no disponible» | El ffmpeg de ASCV2 no trae ese codificador | Usa MP4 H.264 (siempre disponible). ASCV2 prueba también el codificador por hardware de Apple (VideoToolbox). |
| La mejora del texto tarda la primera vez | Se instala `mlx-vlm` en el entorno *enhance* y se carga el modelo | Normal una vez (1–3 min); después tarda segundos. |
| Descarga de LTX-2.5 falla con «acceso restringido» | No has aceptado la licencia en Hugging Face o el token no es válido | Acepta las condiciones en la página del modelo, crea un token *read* y pégalo en *Gestor de modelos → Token*. |
| Descarga interrumpida | Red o cierre de la app | Vuelve a pulsar *Descargar*: continúa donde iba (`.part` + cabecera Range). |
| «La huella SHA-256 no coincide» / *Verificar* marca ficheros dañados | Archivo dañado | Pulsa *Descargar* en ese modelo: se borran y vuelven a bajar exactamente los ficheros dañados. CLI: `ascv2 models verify ID` y `ascv2 models download ID`. |
| Cerraste la pestaña del navegador | ASCV2 sigue abierto (ventana de Terminal) | Doble clic otra vez en «Abrir ASCV2»: abre de nuevo la interfaz. |
| Prueba automática de Wan 5B q4 falla con error de claves/pesos | La cuantización publicada no encaja con esta versión de mlx-video | Instala el respaldo **wan5b-q4-conv** (pesos oficiales convertidos en tu Mac) desde el Gestor de modelos, o usa wan5b-q8. |
| Presión de memoria **roja** / swap > 5 GB / el Mac va a tirones | El modelo no cabe holgado en 24 GB | Cierra apps; usa q4; baja resolución o fotogramas; con LTX deja `--low-ram`; amplía el límite de GPU (*Ajustar*) hasta reiniciar. |
| `[METAL] Command buffer execution failed: Insufficient Memory` | Límite de memoria de GPU alcanzado | Igual que arriba; `ascv2 gpu-limit` muestra el valor sugerido. |
| El vídeo sale casi estático | Prompt sin verbo de movimiento o guía baja | Describe la acción y la cámara («la cámara se acerca», «el pelo se mueve con el viento»); prueba otra semilla. |
| Regenerar no sale idéntico bit a bit | No determinismo de la GPU (orden de sumas en Metal) | Es esperable; la comparación muestra PSNR y diferencia media. > 40 dB es visualmente idéntico. |
| El puerto 7861 está ocupado | Otra app lo usa | ASCV2 busca el siguiente libre automáticamente. |
| Quiero empezar de cero sin perder modelos | — | Borra `config.json` y vuelve a abrir: reaparece el asistente. Para rehacer entornos: `ascv2 envs sync <env> --force`. |
| El instalador pide actualizar cada vez | Versiones anteriores a 2.1 | Desde 2.1 detecta la misma versión y ofrece **Abrir ASCV2**. Para abrirlo usa el icono **ASCV2** (Dock, Launchpad, Aplicaciones). |
| No aparece el icono ASCV2 | Instalación anterior a 2.1 o se borró | Instalador → **Reparar**, o `bash ASCV2/app/lanzador/crear_app.sh`. |
| *Ajustes → Actualizar* rechaza el ZIP | ZIP incompleto, de otra app, misma versión o anterior | Descarga de nuevo el ZIP original y elígelo sin descomprimir. |
| Subtítulos automáticos: «instala Whisper» | Falta `stt-whisper` | Pestaña **Voces** → descargar modelos, o escribe tú el texto de los subtítulos. |
| Clonar voz: «hacen falta al menos 3 s» | Grabación corta o con silencios | Graba 8–15 s de voz clara, sin música ni eco. |
| El siguiente vídeo de la cola tarda en empezar | ASCV2 espera a que se libere la memoria | Normal (máx. 60 s); ver `memory_release` en `video.json`. |
| «Mi carpeta» aparece como no disponible | Disco desconectado | Conéctalo; los vídeos de esa carpeta vuelven a verse en *Proyectos*. |

## Personajes (2.2)

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| El personaje cambia de cara o de ropa | Pocas referencias o personaje ausente de los fotogramas | Completa las vistas del asesor, usa la hoja de referencia (*Ingredients* + LTX-2.5) o *Colocar con FLUX.2*, y activa la comprobación de coherencia. |
| Mueve la boca quien no habla | Con varios personajes el modelo no siempre sabe qué boca mover | Quien habla, de cara a cámara y en primer término; menos personajes; frases en turnos separados. |
| «Hoja de referencia» desactivada | Falta LTX-2.5 q8 o la IC-LoRA *Ingredients* (acceso restringido) | Acepta la licencia en Hugging Face e instálalas desde el Gestor, o usa *Fotogramas + descripción*. |
| No se aceptan fotos del personaje | Falta el permiso de uso de la imagen | Márcalo en la ficha y guarda. |
| Falta memoria con personajes | `ic-lora` o `a2v` con LTX-2.5 en 24 GB | *Ahorro de memoria*, *Borrador*, menos duración o resolución. |

## Avatares e interfaz tras actualizar (2.2.1)

| Síntoma | Causa | Qué hacer |
|---|---|---|
| Tras actualizar no aparecen las opciones nuevas, o aparecen y al reabrir desaparecen | El navegador usaba el `app.js` guardado de la versión anterior | **Cmd + Mayús + R** en la ventana de ASCV2. Desde la 2.2.1 no vuelve a pasar: la interfaz lleva la huella de su versión y se recarga sola. |
| «La carpeta de avatares no está disponible» | La carpeta propia está en un disco desconectado | Conecta el disco y recarga, o *Avatares → Volver a la predeterminada*. No se borra nada. |
| «El disco … no está conectado» al elegir carpeta | Ruta `/Volumes/<disco>/…` con el disco sin montar | Conecta el disco antes de elegirla. |
| Falta un avatar en un proyecto | Se creó con otra carpeta de avatares activa | Elige esa carpeta, o vuelve a la actual con *Copiar los avatares que ya tengo*. |

## Personaje fiel (2.3)

| Síntoma | Causa | Qué hacer |
|---|---|---|
| Cara deformada u otra persona | Pocos píxeles por cara (destilado a media resolución, VAE 32×32), clip largo, sin hoja | **★ Aplicar recomendaciones**, plano medio o primer plano, vista previa con *Otra versión*. |
| La ropa cambia entre principio y final | Fotogramas compuestos por separado | **Vestuario fijo** y ropa escrita en el *aspecto en inglés*. |
| Aviso de carga con *Personaje 768×448* | Tamaño no medido por ASCV2 en 24 GB con la hoja en una pasada | Cierra apps. Si falta memoria: *Dos etapas con la hoja también en el refinado*, la estándar o resolución Alta. |
| «Los personajes necesitan el motor LTX» | Motor Wan elegido en el Estudio | Motor LTX o **★ Aplicar recomendaciones**. |
| El vídeo dura 5 s aunque pedí menos | *Ingredients* necesita ≥ 121 fotogramas | Esperado. Para menos, *Fotogramas + descripción*. |
| «Añadir a la imagen» desactivado | Falta FLUX.2 [klein] 4B o no hay imagen | Descárgalo (botón en el propio panel) y sube la imagen. |

## Hoja visible, vídeos largos y motor de Fotograma a fotograma (2.3.1)

| Síntoma | Causa | Qué hacer |
|---|---|---|
| Se ven las fotos de referencia (la hoja) dentro del vídeo | El modelo copia la hoja como un fotograma: más probable con *Dos etapas estándar* (antes por defecto en el servidor) y Euler sin negativo | 2.3.1: receta oficial por defecto y repetición automática. Si sigue: *Una pasada* + muestreador ★, otra semilla, menos movimiento de cámara. Envía `video.json` y `log.txt`. |
| Cara mal en un plano general caminando | Pocas celdas latentes por cara (32×32 px cada una) | Plano medio o primer plano, 768×448, una pasada. |
| Se nota la unión entre tramos (10–20 s) | Cada tramo se genera aparte | Acciones continuas, una frase por tramo, sin giros bruscos en los 5/10/15 s. Los tramos quedan como `tramo_k.mp4`. |
| «Este motor no admite Fotograma a fotograma» | FastWan o Wan 5B | LTX-2.5 ★ o Wan2.2 A14B (experimental). |
| Wan2.2 A14B no termina en mi imagen final | Wan2.2 A14B no se entrenó para el fotograma final | LTX-2.5, o fotos de la misma escena y transición sencilla. |

## Identidad del personaje en Animar imagen (2.3.2)

| Síntoma | Causa | Qué hacer |
|---|---|---|
| El personaje cambia a lo largo del vídeo | Imagen fijada como fotograma 0 (fuera de lo entrenado por *Ingredients*), cara pequeña en la hoja, fotos de otra persona o relevo malo entre tramos | *Desde la hoja* ★, fuerza 1,3 ★, *Vigilar la cara* ★; en Avatares, *Completar kit* y *Analizar caras*; plano medio o primer plano. |
| «No parece la misma persona» en una foto del avatar | Otra persona, muy girada, gafas de sol u otro estilo | Bórrala o sustitúyela (espalda o perfil sin cara detectada es normal). |
| *Vigilar la cara* desactivado | Falta *Identidad facial (YuNet + SFace)* | Gestor de modelos (39 MB). |
| La cara mide menos de 96 px en el vídeo | Menos de 3 celdas latentes para los rasgos | Plano medio o primer plano; escribe «medium shot» o «close-up». |
| La hoja aparece con fuerza 1,3 | Más fuerza pega más el vídeo a la hoja | 1,1–1,2. |
| El vídeo no empieza exactamente en mi imagen | Con *Desde la hoja* la imagen es el escenario | Elige *Exactamente tu imagen* si necesitas ese fotograma (la cara puede parecerse menos). |
| Analizar caras no ve caras en un avatar dibujado o 3D | YuNet/SFace se entrenaron con fotos reales | El aviso es orientativo; revisa las fotos a ojo. |

## Personajes: errores corregidos en la 2.2.2

| Síntoma | Causa | Qué hacer |
|---|---|---|
| «El motor terminó con error (código 1)» y `ffprobe not found on PATH` en `log.txt` | ltx-2-mlx lee la hoja de referencia con `ffprobe`, y el ffmpeg portátil no lo trae | Actualiza a la 2.2.2: crea `runtime/bin/ffprobe` solo. Mientras tanto, usa *Fotogramas + descripción*. |
| «Comprobar la coherencia» pide DINOv2 y no está en el Gestor | Filtro de modelos auxiliares (antes de la 2.2.2) | 2.2.2: botón **Descargar DINOv2-small** junto a la casilla o en el Gestor de modelos. |

