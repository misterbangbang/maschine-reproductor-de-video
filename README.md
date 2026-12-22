# Maschine reproductor de vídeo (MASCHINE CINEMA)

**Repositorio privado — base funcional 0.7 Standalone.**

Probado por Román en Maschine+ con firmware 2.4.0, recursos 3.7.3. Reproduce vídeos y navega por SD/USB de forma autónoma después de apagar y arrancar, sin PC ni Internet. El motor y navegador se conservan exactamente de 0.6.2.

## Instalación y recuperación

El directorio `v0.7/` conserva los scripts del paquete probado. Consultar `v0.7/LEEME_07.txt`. El paquete original completo incluye FFmpeg x86-64, su fuente y sus licencias. SHA-256 del ZIP original: `55fa69ca7d649e233c48705db8c6df88c058a7904af2084dd69facd18fef62d3`.

La instalación añade una unidad systemd y archivos bajo /ni; remonta temporalmente el sistema raíz y lo devuelve a solo lectura. No flashea firmware ni sustituye binarios NI. El desinstalador elimina la unidad y carpeta propias. No usar en otro modelo o firmware sin pruebas. Guardar el proyecto y salir de CINEMA primero.

## Próxima versión

- Mostrar controles en la pantalla derecha (en la prueba sigue mostrándose el menú previo).
- Verificar y mejorar avance y retroceso, pausa y búsqueda temporal. El motor ya contiene saltos de diez segundos; todavía no confirmados en el equipo.
- Verificar REC y WAV de captura.
- Mantener esta base como referencia, sin publicar el repositorio.

No hay vídeos personales ni credenciales en este repositorio. Los archivos de recursos de Maschine son para uso privado con el dispositivo del propietario; respetar los derechos y las licencias correspondientes antes de publicar.
