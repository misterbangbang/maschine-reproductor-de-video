@echo off
setlocal
cd /d "%~dp0"
echo CINEMA 0.7 - Guarda el proyecto y sal de CINEMA.
echo Requiere 0.6.2 activa. SD dentro de Maschine+.
echo Anade un servicio de arranque, sin cambiar archivos originales de NI.
tar -cf - player.py cinema.py browser.py scan062.py bridge070.py install070.py maschine-cinema070.service FilePageMK3.lua ffmpeg | ssh root@192.168.199.1 "umask 022; mkdir -p /run/cinema070-stage && tar -o -C /run/cinema070-stage -xf - && python3 /run/cinema070-stage/install070.py"
if errorlevel 1 (
echo INSTALACION NO VERIFICADA. Envia la captura. No reinicies aun.
pause
exit /b 1
)
echo Instalacion verificada. Prueba CINEMA antes de apagar.
pause
