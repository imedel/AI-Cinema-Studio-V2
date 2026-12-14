# Ajustes y actualizar

La pestaña **Ajustes** reúne lo que afecta a toda la aplicación: **dónde se guardan los proyectos**, el botón para **actualizar ASCV2** con un ZIP, las **preferencias** de generación y el botón para **cerrar** ASCV2.

![Ajustes: carpeta de proyectos, actualizar, preferencias y cerrar](img/ajustes.webp)

## 📁 Dónde se guardan los proyectos

| Opción | Qué hace |
|---|---|
| **Carpeta predeterminada** | Guarda los vídeos en `ASCV2/projects/`, dentro del disco de ASCV2. Siempre disponible. |
| **Mi carpeta** | Guarda los vídeos en una carpeta tuya (otro disco, una carpeta de clientes…). Se activa cuando eliges una. |
| **Elegir carpeta…** | Abre el selector de carpetas de macOS. |
| **Campo de ruta + Usar esta carpeta** | Escribe la ruta a mano (p. ej. `/Volumes/Proyectos/Videos`). |
| **Quitar** | Olvida tu carpeta (los vídeos que ya estén en ella **no** se borran). |

Lo que elijas aquí es lo que el Estudio usa **por defecto**. En cada proyecto puedes cambiarlo en **«Guardar este proyecto en»** (bloque de opciones del Estudio), por ejemplo para guardar un trabajo concreto en la carpeta de un cliente.

**Normas de seguridad.** ASCV2 rechaza carpetas que podrían causar problemas: rutas relativas, la raíz del disco, tu carpeta personal entera, las carpetas internas de ASCV2 (app, modelos, entornos, voces, registros), una carpeta dentro de la predeterminada o una que contenga a ASCV2. También comprueba que se puede escribir en ella.

**Si desconectas el disco** de tu carpeta, la etiqueta pasa a **no disponible**: los proyectos de esa carpeta no se ven en *Proyectos* y los vídeos nuevos que pidan «Mi carpeta» darán un aviso. Vuelve a conectar el disco y todo reaparece.

Los vídeos ya creados **no se mueven** al cambiar de carpeta. La pestaña *Proyectos* muestra los de las dos ubicaciones, con una etiqueta que indica dónde está cada uno.

## ⬆ Actualizar ASCV2

Para instalar una versión nueva **sin desinstalar** ni perder nada:

1. Descarga el ZIP de la nueva versión (Drive o GitHub). **No hace falta descomprimirlo.**
2. Pulsa **Elegir el ZIP…** y selecciónalo.
3. ASCV2 lo **comprueba**:
   - que es un ZIP de ASCV2 completo (instalador, aplicación y versión);
   - que la versión es **más nueva** que la instalada (si es igual o anterior, lo indica y no sigue);
   - que no contiene rutas peligrosas (por ejemplo, ficheros que intenten escribir fuera de su carpeta o enlaces simbólicos) ni un tamaño anómalo.
4. Verás la versión nueva y un resumen. Pulsa **Instalar la versión X**.
5. Se abre una ventana de **Terminal**: ASCV2 se cierra, se actualiza solo y se vuelve a abrir. Tarda 1–3 minutos.

**Qué se conserva:** modelos descargados, proyectos, voces, ajustes, evaluaciones y el token de Hugging Face (que está en el llavero de macOS, no en el disco).

**Qué se cambia:** el código de la aplicación, los entornos de Python si cambian sus dependencias, y el icono **ASCV2** del Dock y de Aplicaciones.

> No se puede actualizar mientras se genera un vídeo: espera a que la Cola termine o cancela el trabajo.

### Alternativa: el instalador

También puedes descomprimir el ZIP y abrir **Instalar ASCV2.command**. Si detecta una versión anterior, ofrece **Actualizar**. Si detecta **la misma versión**, ya no vuelve a pedir que actualices: abre ASCV2 directamente (o te deja reparar la instalación si la eliges en el menú).

## Preferencias

| Opción | Qué hace | Cuándo cambiarla |
|---|---|---|
| **Carpeta de ASCV2** | Solo informativo: dónde está instalado. | — |
| **Motores por defecto** | Motor de *Borrador* y de *Final*, y de dónde sale la elección (fábrica o *Evaluación*). | Se cambian desde *Evaluación → Informe*. |
| **Semilla: Aleatoria** | Cada vídeo usa una semilla distinta: resultados variados. | Normal para explorar ideas. |
| **Semilla: Fija** + **Semilla fija** | Todos los vídeos usan el mismo número: mismo resultado con los mismos ajustes. | Para comparar cambios de texto o de ajustes sin que influya el azar. |
| **Mejorar el texto al generar (por defecto)** | Marca la casilla «Mejorar el texto» del Estudio al entrar. La mejora usa la **skill** del motor elegido. | Desactívala si siempre escribes tus textos a mano en inglés. |
| **Idioma del texto mejorado (por defecto)** | Idioma con el que se abre el selector de la mejora: **Inglés** (recomendado) o **Español**. Se puede cambiar en cada vídeo. | Elige Español si prefieres leer y retocar los textos en tu idioma. |

**Guardar preferencias** aplica los cambios.

## Cerrar ASCV2

**Cerrar ASCV2** detiene el servidor y los motores que estén funcionando. Hazlo **antes de desconectar el disco** externo y después expúlsalo desde el Finder.

Para volver a abrir ASCV2: icono **ASCV2** del **Dock**, **Launchpad** o la carpeta **Aplicaciones**. Ese icono lo crea el instalador; si lo has borrado, vuelve a ejecutar el instalador y elige *Reparar*, o ejecuta `bash ASCV2/app/lanzador/crear_app.sh`.
