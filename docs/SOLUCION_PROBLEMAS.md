# Solución de problemas

Registros: `ASCV2/logs/lanzador.log` (arranque) y `log.txt` dentro de cada carpeta de vídeo.

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| macOS no deja abrir `Instalar ASCV2.command` | Script sin firmar descargado de internet (Gatekeeper) | Clic derecho → Abrir. O *Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente*. |
| «El disco está en formato exFAT» | exFAT no admite bien enlaces ni permisos | Copia tus datos, formatea el disco como **APFS** en *Utilidad de Discos* y reinstala. |
| «Abrir ASCV2» tarda 1–2 min en arrancar | Primer uso en este Mac o el disco se montó con otro nombre: se recrea el entorno | Normal; ocurre una vez por ubicación. Requiere internet solo si falta algo en la caché. |
| No arranca y aparece un aviso | Ver `logs/lanzador.log` | Si dice que falta `uv`, ejecuta de nuevo el instalador (no borra modelos). |
| Descarga de LTX-2.5 falla con «acceso restringido» | No has aceptado la licencia en Hugging Face o el token no es válido | Acepta las condiciones en la página del modelo, crea un token *read* y pégalo en *Gestor de modelos → Token*. |
| Descarga interrumpida | Red o cierre de la app | Vuelve a pulsar *Descargar*: continúa donde iba (`.part` + cabecera Range). |
| «La huella SHA-256 no coincide» / *Verificar* marca ficheros dañados | Archivo dañado | Pulsa *Descargar* en ese modelo: se borran y vuelven a bajar exactamente los ficheros dañados. CLI: `ascv2 models verify ID` y `ascv2 models download ID`. |
| Cerraste la pestaña del navegador | ASCV2 sigue abierto en segundo plano | Doble clic otra vez en «Abrir ASCV2»: abre de nuevo la interfaz. |
| Prueba automática de Wan 5B q4 falla con error de claves/pesos | La cuantización publicada no encaja con esta versión de mlx-video | Instala el respaldo **wan5b-q4-conv** (pesos oficiales convertidos en tu Mac) desde el Gestor de modelos, o usa wan5b-q8. |
| Presión de memoria **roja** / swap > 5 GB / el Mac va a tirones | El modelo no cabe holgado en 24 GB | Cierra apps; usa q4; baja resolución o fotogramas; con LTX deja `--low-ram`; amplía el límite de GPU (*Ajustar*) hasta reiniciar. |
| `[METAL] Command buffer execution failed: Insufficient Memory` | Límite de memoria de GPU alcanzado | Igual que arriba; `ascv2 gpu-limit` muestra el valor sugerido. |
| El vídeo sale casi estático | Prompt sin verbo de movimiento o guía baja | Describe la acción y la cámara («la cámara se acerca», «el pelo se mueve con el viento»); prueba otra semilla. |
| Regenerar no sale idéntico bit a bit | No determinismo de la GPU (orden de sumas en Metal) | Es esperable; la comparación muestra PSNR y diferencia media. > 40 dB es visualmente idéntico. |
| El puerto 7861 está ocupado | Otra app lo usa | ASCV2 busca el siguiente libre automáticamente. |
| Quiero empezar de cero sin perder modelos | — | Borra `config.json` y vuelve a abrir: reaparece el asistente. Para rehacer entornos: `ascv2 envs sync <env> --force`. |
