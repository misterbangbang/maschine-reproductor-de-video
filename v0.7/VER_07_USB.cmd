@echo off
ssh root@192.168.199.1 "systemctl is-enabled maschine-cinema070.service; systemctl is-active maschine-cinema070.service; grep ' / ' /proc/mounts; journalctl -u maschine-cinema070.service -n 40 --no-pager"
pause
