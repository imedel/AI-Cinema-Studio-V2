# Avatares

Novedad de la versión 2.2.1. La pestaña **Avatares** reúne todos tus personajes (avatares) en **una biblioteca común a todos los proyectos**, guardada en **una carpeta fija** que puedes elegir tú. Así un avatar creado hoy para un vídeo sirve mañana para cualquier otro proyecto, sin volver a subir fotos ni a escribir su aspecto.

![Pestaña Avatares](img/avatares.webp)

## Qué puedes hacer aquí

| Acción | Qué hace |
|---|---|
| **＋ Crear avatar** | Nombre único y, después, la ficha completa: aspecto (en español y en inglés), papel, voz, personalidad, relaciones por nombre y fotos de referencia. La ficha es la misma que se explica en [Personajes](#/ayuda/personajes). |
| **Editar** | Abre la ficha: añade o cambia fotos, crea las vistas que faltan con FLUX.2, cambia la voz o las relaciones. |
| **Borrar** | Borra el avatar y sus imágenes de la carpeta de avatares (pide confirmación). |
| **Usar en Fotograma a fotograma** | Lo pone en la escena (activa *Añadir personajes*, como máximo 4) y te lleva a esa pestaña. |

Cada tarjeta muestra cuántas imágenes de referencia tiene frente a las recomendadas (verde, ámbar o rojo, según el asesor), si tiene voz asignada (🗣) y si ya está en la escena.

## También desde Fotograma a fotograma

No hace falta salir del vídeo que estás preparando. En **Fotograma a fotograma → Personajes** está siempre el botón **＋ Crear avatar ahora** (aunque la casilla *Añadir personajes* esté sin marcar) y el enlace a esta pestaña. El avatar que creas allí **entra directamente en la escena** y queda guardado en la misma carpeta, disponible para los demás proyectos.

![Crear un avatar desde Fotograma a fotograma](img/avatares-fotogramas.webp)

## La carpeta fija de avatares

![Carpeta de avatares](img/avatares-carpeta.webp)

| Opción | Qué hace |
|---|---|
| **Predeterminada** | `ASCV2/personajes`, dentro de tu instalación (en tu disco externo si instalaste allí). |
| **Elegir carpeta…** | Abre el selector de carpetas de macOS. También puedes escribir la ruta y pulsar **Usar esta carpeta**. Si la carpeta no existe pero sí su carpeta superior, se crea. |
| **Copiar a la carpeta nueva los avatares que ya tengo** | Marcada por defecto. Copia los avatares de la carpeta actual que no estén ya en la nueva. Los **originales no se borran**. Si en la nueva ya hay un avatar con el mismo nombre, se conserva el de la carpeta nueva (no se sobrescribe nada). |
| **Volver a la predeterminada** | Deja de usar la carpeta propia (con la casilla marcada, copia también los avatares que falten). |
| **Abrir en el Finder** | Muestra la carpeta en el Finder. |

Cada avatar es una subcarpeta con su `meta.json` y sus imágenes PNG. Por eso puedes hacer copia de seguridad de la carpeta entera o llevarla a otro Mac con ASCV2 y elegirla allí.

**Reglas de la carpeta.** Tiene que ser una ruta absoluta y una carpeta tuya en la que puedas escribir. No vale una carpeta del sistema, ni la raíz de un disco (`/Volumes/Datos` a secas; usa `/Volumes/Datos/Avatares`). Tampoco vale una carpeta interna de ASCV2 ni una que esté dentro de la carpeta de proyectos o de la predeterminada.

**Disco desconectado.** Si eliges una carpeta de un disco externo y el disco no está conectado, ASCV2 **no guarda los avatares en otro sitio a escondidas**. Lo avisa en esta pestaña y en Fotograma a fotograma. Conecta el disco y recarga, o pulsa **Volver a la predeterminada**. Tus avatares no se han borrado.

## Buenas prácticas

- **Una carpeta para todo.** Elige la carpeta una vez (por ejemplo `/Volumes/DiscoExterno/Avatares`) y crea siempre allí tus avatares. Cualquier proyecto los verá.
- **Fotos de referencia variadas.** Lo recomendado es frontal, tres cuartos, perfil y cuerpo entero, según lo que vaya a hacer el avatar. Las razones y las fuentes están en [Personajes → ¿Cuántas imágenes de referencia necesita?](#/ayuda/personajes).
- **Permiso.** Si el avatar es una persona real, necesitas su permiso para usar su imagen y su voz. La ficha lo pide antes de subir fotos.
