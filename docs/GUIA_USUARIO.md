# Guía de usuario · ASCV2

Esta guía no requiere usar la terminal. Para la referencia técnica ver [ARQUITECTURA](ARQUITECTURA.md).

## 1. Abrir y cerrar

- **Abrir:** doble clic en **«Abrir ASCV2»** dentro de la carpeta `ASCV2` del disco. Se abre el
  navegador en `http://127.0.0.1:7861` (solo tu Mac puede acceder; no se expone a la red).
- La primera vez en otro Mac, o si el disco se monta con otro nombre, la app **se repara sola**
  (1–2 min) recreando el entorno desde `uv.lock`; no se vuelven a descargar modelos.
- Mientras ASCV2 está abierto verás su **icono en el Dock**. Si cierras la pestaña del navegador,
  haz clic en ese icono (o doble clic otra vez en «Abrir ASCV2») para volver.
- **Cerrar:** clic derecho en el icono del Dock → **Salir**, o *Ayuda → Cerrar ASCV2* en la web.
  Después **expulsa el disco** antes de desconectarlo.
- **¿No se abre?** Doble clic en **«Diagnóstico ASCV2»**: arranca en Terminal y muestra el error.

## 2. Asistente de primer arranque (7 pasos)

1. **Comprobación del equipo** con semáforo: chip, macOS, memoria, límite de memoria de GPU, formato
   del disco (APFS), bus (Thunderbolt/USB), espacio libre, velocidad de lectura, Spotlight/Time
   Machine y presión de memoria. En rojo = bloquea; en ámbar = funciona con limitaciones. Algunos
   ámbar tienen botón de arreglo (*Preparar disco*, *Ajustar* el límite de GPU; piden la contraseña de
   administrador y el ajuste de GPU se pierde al reiniciar, que es lo seguro).
2. **Paquete:** *Básico* (~41 GB: borrador FastWan + Wan 5B q4), *Recomendado* (~136 GB: + Wan 5B q8 y
   LTX-2.5 con audio) o *Completo* (~193 GB: + Wan A14B y LTX-2.3 int4). Opcional: el LLM local de
   mejora de prompts (2,3 GB).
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
2. Describe **qué se mueve y cómo se mueve la cámara**. Los botones rápidos añaden términos de cámara
   (acercamiento, paneo, travelling…). *Mejorar prompt* propone una versión en inglés más detallada
   (con el LLM local si está instalado; si no, con una plantilla) y puedes editarla antes de usarla.
3. **Borrador** (rápido, para probar ideas) o **Final** (calidad). El motor por defecto de cada uno sale
   de la configuración o de la evaluación comparativa.
4. *Opciones avanzadas*: motor, semilla, resolución, fotogramas, pasos, guía, prompt negativo,
   ajuste de la imagen (*auto*: recorta si la proporción difiere < 20 %, si no rellena con fondo
   desenfocado). Con LTX: **fotograma final** opcional.
5. **Generar vídeo.** Verás el avance paso a paso y el tiempo. Puedes cancelar.

Resultado: reproducir, descargar, ver el JSON de trazabilidad, **continuar desde el último fotograma**
(encadenar planos), **regenerar** (repite con la misma semilla y comprueba si sale idéntico) y
mostrar en Finder.

### Consejos (24 GB)

- Cierra apps pesadas (navegadores con muchas pestañas, Photoshop) durante el render final.
- Si la presión de memoria llega a **rojo** o el swap crece más de 5 GB, el vídeo se marca: usa la
  versión q4, baja la resolución o los fotogramas, o usa el borrador.
- Las generaciones se ponen en **cola** (una a la vez en la GPU); las descargas van en paralelo.
- El Mac no se duerme mientras genera (`caffeinate`).

## 4. Proyectos

Todos los vídeos con su miniatura, motor, semilla y tiempo. Cada carpeta contiene `input.png`
(original), `input_prepared.png` (lo que vio el modelo), `video.mp4`, `video.json` y `log.txt`.

## 5. Gestor de modelos

Estado de cada modelo (instalado, tamaño, commit), descargar/verificar/eliminar, paquetes, estado de
los entornos, token y prueba automática por motor.

## 6. Evaluación (Etapa 5 del plan)

Ver [EVALUACION](EVALUACION.md). En resumen: *Conjunto* (sube las 10 imágenes de prueba) →
*Ejecutar* (elige motores y semillas; reanudable) → *Calcular métricas* → *Evaluación ciega* (cada
evaluador puntúa 1–5 sin saber el motor) → *Informe* con la decisión y botón para aplicarla como
motores por defecto.
