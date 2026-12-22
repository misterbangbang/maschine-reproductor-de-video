"""Install/remove the Cinema boot launcher. Never alters existing NI files."""
import hashlib, os, shutil, subprocess, sys, time, stat
from pathlib import Path
STAGE=Path(__file__).resolve().parent
BASE=Path('/ni/maschine-cinema070')
UNIT='maschine-cinema070.service'
UNITFILE=Path('/etc/systemd/system')/UNIT
LINK=UNITFILE.parent/'multi-user.target.wants'/UNIT
RUNTIME=Path('/run/cinema06')
OLD=('maschine-cinema062.service','maschine-cinema061.service','maschine-cinema06.service')
OVERLAY=Path('/run/media/mmcblk0p1/Native Instruments/Maschine Resources/Custom/3.7.3/Scripts/Maschine/MaschineMK3/Pages/FilePageMK3.lua')
FILES=('ffmpeg','player.py','cinema.py','browser.py','scan062.py','bridge070.py','install070.py','maschine-cinema070.service','FilePageMK3.lua')
ENGINE_SHA='ec71d155c8ad52feebc2b438b0ce0f0051d3091e2c67b96a5d0411929fb1c787'
HASHES={'ffmpeg': 'ec71d155c8ad52feebc2b438b0ce0f0051d3091e2c67b96a5d0411929fb1c787', 'player.py': '381048e811896d403aff2a0a419651c73ffc42eed8e72e4f4a95e24d78879e4f', 'cinema.py': 'fa6af618a91e43623e4cfd405017d492d97febdd0f8fcee3752b368923eef138', 'browser.py': '0e15de43f14785cdeb65f7978dafe67a167619c3d14031701daa9d6606c4d89a', 'scan062.py': 'd5f5941e8fe8e622664cd8f6bdde2605cd41e8fd246adc856dfcc586517829ed', 'bridge070.py': '6cd0c3e289cf92de0d3057ca4ce3474da4e431585d584fd5c6445c5edf6d4e86', 'maschine-cinema070.service': 'f3feaa2772c09fa84829b1585e2954fd9b0b2e55340f53bfef37ee005246d4b9', 'FilePageMK3.lua': '29dee8123144a214c18b5dcf2b107f9508c2c7de6d9dfa9502e0f544753be8b8'}
def run(*a,check=True):
    return subprocess.run(a,check=check)
def active(u):
    return subprocess.run(['systemctl','is-active','--quiet',u]).returncode==0
def mounts():
    return {f[1]:set(f[3].split(',')) for f in (l.split() for l in Path('/proc/mounts').read_text().splitlines()) if len(f)>=4}
def exists(p):return p.exists() or p.is_symlink()
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def readonly():
    return 'ro' in mounts().get('/',set())
def safe_root_dir(p):
    s=p.lstat()
    return stat.S_ISDIR(s.st_mode) and s.st_uid==0 and not (s.st_mode & 0o022)
def root_change(action):
    was_ro=readonly()
    if was_ro:run('mount','-o','remount,rw','/')
    try:
        if readonly():raise RuntimeError('Root partition is still read-only')
        action()
    finally:
        if was_ro:
            os.sync()
            run('mount','-o','remount,ro','/')
            if not readonly():raise RuntimeError('IMPORTANT: root read-only restoration failed')
def remove_unit():
    # Only delete our own named enable symlink and our exact unit.
    if exists(LINK):
        if not LINK.is_symlink() or LINK.resolve()!=UNITFILE:raise RuntimeError('Unexpected unit symlink')
        LINK.unlink()
    if exists(UNITFILE):
        if UNITFILE.is_symlink() or UNITFILE.read_bytes()!=(BASE/UNIT).read_bytes():
            raise RuntimeError('Unexpected unit contents; refusing to remove')
        UNITFILE.unlink()
def restore_old(prev):
    if not prev:return
    if not (RUNTIME/'bridge.py').is_file():return
    if active(prev):return
    if run('systemctl','start',prev,check=False).returncode:
        run('systemctl','reset-failed',prev,check=False)
        run('systemd-run','--unit='+prev.removesuffix('.service'),'--property=KillMode=mixed','--property=TimeoutStopSec=100',sys.executable,str(RUNTIME/'bridge.py'))
def check_ready():
    for _ in range(60):
        if active(UNIT) and (RUNTIME/'ready').is_file():return
        time.sleep(.25)
    raise RuntimeError('Launcher failed to become ready')
def install():
    if STAGE!=Path('/run/cinema070-stage'):raise RuntimeError('Use the USB installer')
    if not active('maschine.service'):raise RuntimeError('Exit CINEMA and return to Maschine first')
    if not readonly():raise RuntimeError('Root was not read-only before install; stop and inspect')
    if not safe_root_dir(Path('/ni')) or '/ni' not in mounts() or 'rw' not in mounts()['/ni']:
        raise RuntimeError('/ni is not the expected protected writable mount')
    if any(exists(p) for p in (BASE,UNITFILE,LINK)):raise RuntimeError('Cinema 0.7 already installed or incomplete; do not overwrite')
    if not OVERLAY.is_file() or digest(OVERLAY)!=digest(STAGE/'FilePageMK3.lua'):
        raise RuntimeError('Expected exact working 0.6.2 Custom Resource; reinstall 0.6.2 first')
    for name in FILES:
        if not (STAGE/name).is_file() or (STAGE/name).is_symlink():raise RuntimeError('Missing '+name)
    for name,expected in HASHES.items():
        if digest(STAGE/name)!=expected:raise RuntimeError('Hash mismatch: '+name)
    for name in FILES:
        if name.endswith('.py'):compile((STAGE/name).read_bytes(),name,'exec')
    (STAGE/'ffmpeg').chmod(0o755)
    run(sys.executable,str(STAGE/'cinema.py'),'--check')
    prev=next((u for u in OLD if active(u)),None)
    if prev!='maschine-cinema062.service':raise RuntimeError('Start working 0.6.2 before upgrade')
    BASE.mkdir(mode=0o755)
    try:
        for name in FILES:
            dest=BASE/name
            shutil.copyfile(STAGE/name,dest);os.chown(dest,0,0);os.chmod(dest,0o755 if name=='ffmpeg' else 0o644)
        # Exact new unit only; no vendor unit or script is changed.
        def add_unit():
            with UNITFILE.open('xb') as f:f.write((BASE/UNIT).read_bytes())
            UNITFILE.chmod(0o644)
            run('systemctl','enable','--no-reload',UNIT)
        root_change(add_unit)
        run('systemctl','daemon-reload')
        if prev:run('systemctl','stop',prev)
        run('systemctl','start',UNIT)
        check_ready()
        run('systemctl','is-enabled',UNIT)
        if not readonly():raise RuntimeError('Root did not return to read-only')
        print('CINEMA 0.7 READY - enabled at boot; root read-only; 0.6.2 overlay unchanged.')
    except BaseException:
        run('systemctl','stop',UNIT,check=False)
        try:
            if exists(UNITFILE) or exists(LINK):
                root_change(remove_unit)
                run('systemctl','daemon-reload')
            if readonly():shutil.rmtree(BASE)
        finally:
            restore_old(prev)
        raise
def uninstall():
    if STAGE!=BASE:raise RuntimeError('Use the installed uninstaller')
    if not active('maschine.service'):raise RuntimeError('Exit CINEMA first')
    if not safe_root_dir(BASE):raise RuntimeError('Unexpected install directory')
    if exists(UNITFILE) and (UNITFILE.is_symlink() or UNITFILE.read_bytes()!=(BASE/UNIT).read_bytes()):
        raise RuntimeError('Unit was modified; refusing removal')
    run('systemctl','stop',UNIT,check=False)
    root_change(remove_unit)
    run('systemctl','daemon-reload')
    shutil.rmtree(BASE)
    print('0.7 removed. 0.6.2 Custom Resource remains; reinstall 0.6.2 if you want Cinema again.')
if __name__=='__main__':
    if os.getuid()!=0:raise SystemExit('Root required')
    if len(sys.argv)==2 and sys.argv[1]=='uninstall':uninstall()
    elif len(sys.argv)==1:install()
    else:raise SystemExit('Unsupported argument')
