# MASCHINE CINEMA — 0.7 Standalone

Reproductor de vídeo independiente para **Maschine+**, desarrollado por Román Santana y probado en su equipo con **firmware 2.4.0 y Custom Resources 3.7.3**. Permite navegar por la SD y USB y reproducir vídeos sin ordenador ni internet una vez instalado.

[English instructions](#english)

## Instalación en Windows (ES)

### Antes de empezar
- Guarda el proyecto, haz una copia de seguridad de la tarjeta SD y sal de CINEMA si está abierto.
- Maschine+ en modo standalone, tarjeta SD insertada. Conecta el USB al PC y utiliza la conexión USB Ethernet con SSH ya habilitado y acceso autorizado. El instalador utiliza `root@192.168.199.1`; no es una dirección de Internet.
- Necesitas Windows con `ssh` y `tar` disponibles en CMD.
- La 0.7 **no es una instalación desde cero**: comprueba que la 0.6.2 está instalada, activa y que el Custom Resource coincide exactamente. El paquete 0.6.2 original, `MASCHINE_CINEMA_062_USB.zip`, no está incluido en este repositorio. La distribución pública de la base y los recursos de NI está pendiente de revisión.

### Instalar
1. Con la 0.6.2 ya activa, vuelve a la pantalla normal de Maschine.
2. Descarga y descomprime el paquete completo [MASCHINE_CINEMA_07_STANDALONE.zip](MASCHINE_CINEMA_07_STANDALONE.zip) (no ejecutar desde dentro del ZIP). Contiene el motor FFmpeg y sus fuentes/licencias; la carpeta de código `v0.7/` por sí sola no incluye el binario necesario.
3. Ejecuta `INSTALAR_07_USB.cmd` desde Windows. Espera a que indique `CINEMA 0.7 READY` y que la partición raíz vuelve a solo lectura. Si hay error, no reinicies todavía; revisa `VER_07_USB.cmd`.
4. En Maschine+, abre **Settings → System → Advanced → Custom Resources → ON → RELOAD**. Si ya está activo y funciona, no es necesario cambiarlo.
5. Prueba CINEMA antes de apagar. Apaga normalmente, desconecta el USB del PC y enciende. Espera a que Maschine cargue.

### Cómo abrir CINEMA en la máquina

**FILE → mantener pulsado SHIFT → botón superior 6 (segundo botón encima de la pantalla derecha, CINEMA).**

Sin SHIFT aparece STORAGE. Con SHIFT, la entrada cambia a CINEMA; pulsa el botón sin soltar SHIFT. Si indica OFFLINE, comprueba el servicio y que los Custom Resources están activos.

El explorador permite:
| Control | Función |
|---|---|
| Botón superior 2 (SD) | Abrir tarjeta SD |
| Botón superior 3 (USB) | Abrir unidad USB conectada |
| Rueda central | Mover selección |
| Pulsar rueda o botón superior 4 (OPEN) | Entrar en carpeta o reproducir archivo |
| Botón superior 5 (REFRESH) | Actualizar lista |
| Botón superior 7 (UP) | Subir carpeta |
| Botón superior 8 (BACK) | Volver a Maschine desde el explorador |

Archivos mostrados: MP4, MOV y M4V (la extensión no garantiza que el códec sea compatible). El vídeo aparece en la pantalla izquierda. PLAY pausa/reanuda y STOP vuelve al explorador según los controles previstos; la visualización de los controles de la pantalla derecha, avance/retroceso y captura REC todavía no están confirmados en 0.7. El programa musical se detiene temporalmente mientras Cinema está abierto.

### Recuperación
La instalación añade `/ni/maschine-cinema070` y una unidad systemd propia para iniciar el servicio al arrancar. Remonta temporalmente la raíz en escritura y la devuelve a solo lectura. No flashea el firmware ni sustituye binarios NI.
- `VER_07_USB.cmd`: estado y registro.
- `DESINSTALAR_07_USB.cmd`: desde la pantalla normal de Maschine, elimina servicio y carpeta de 0.7; conserva el Custom Resource 0.6.2. Para quitar la entrada, desactiva Custom Resources y recarga.
- Para regresar a 0.6.2, utiliza su instalador guardado; no borres la SD.
- No usar en otro modelo o firmware sin pruebas. Una actualización de firmware puede requerir una nueva adaptación.

## English

**Tested on Maschine+ firmware 2.4.0, Custom Resources 3.7.3.** Version 0.7 requires the exact working, active Cinema 0.6.2 installation. This repository does not yet include a self-contained first-time installation.

1. Back up your SD card and save your project. Exit Cinema and return to the normal Maschine interface.
2. Insert the SD card, connect your Windows PC with USB Ethernet and already-enabled, authorized SSH access. The installer uses `root@192.168.199.1`; Windows must have SSH and tar.
3. Extract the complete [0.7 ZIP](MASCHINE_CINEMA_07_STANDALONE.zip). Run `INSTALAR_07_USB.cmd`. Wait for `CINEMA 0.7 READY`; do not restart if installation fails. Use `VER_07_USB.cmd` for diagnostics.
4. Go to **Settings → System → Advanced → Custom Resources → ON → RELOAD** if not already enabled.
5. Press **FILE**, hold **SHIFT**, and press **top button 6** (second button above the right display, labelled CINEMA while Shift is held). Choose SD or USB, turn the central encoder to select a folder or video, press it or OPEN. UP goes back one folder; BACK exits the browser.
6. Test before powering off normally. After a normal reboot, Cinema runs without PC or internet. Video is shown on the left screen. Right-screen controls, seeking and recording still need hardware verification.
7. To uninstall: exit Cinema, connect the PC, run `DESINSTALAR_07_USB.cmd`. This removes the 0.7 service and directory, leaving the 0.6.2 overlay. Disable Custom Resources and reload to hide the launcher.

## Estado y licencias

Base funcional privada 0.7, con el reproductor y explorador de 0.6.2 sin cambios. No hay vídeos personales ni credenciales. El archivo completo `FilePageMK3.lua` incorpora código original de Native Instruments; no se presume autorización para redistribuirlo públicamente. Antes de publicar el paquete completo hay que verificar los permisos o generar el lanzador localmente a partir de los recursos que cada propietario obtiene legítimamente.

FFmpeg x86-64, sus fuentes y avisos de licencia se conservan en el ZIP. SHA-256 del paquete original: `55fa69ca7d649e233c48705db8c6df88c058a7904af2084dd69facd18fef62d3`. Proyecto independiente, no afiliado ni respaldado por Native Instruments.

Próximos pasos: controles de pantalla derecha, avance y retroceso, pausa/búsqueda temporal, verificación de REC/WAV. 
