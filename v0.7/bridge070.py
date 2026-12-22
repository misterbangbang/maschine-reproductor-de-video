"""Persistent Cinema bridge; only accepts a fixed local browser request."""
import os, grp, signal, stat, subprocess, sys, time
from pathlib import Path
BASE=Path(__file__).resolve().parent
RUNTIME=Path('/run/cinema06')
REQUEST=RUNTIME/'request'
READY=RUNTIME/'ready'
STOP=False
def halt(*args):
    global STOP
    STOP=True
def run(*a,timeout=60):
    return subprocess.run(a,check=True,timeout=timeout)
def play(path):
    if subprocess.run(['systemctl','is-active','--quiet','maschine.service']).returncode:
        print('Maschine not active, refusing',flush=True);return
    child=None;changed=False;console=Path('/sys/class/vtconsole/vtcon1/bind');detached=False
    try:
        changed=True
        run('ni-mh1071-display','on','dual')
        if console.exists() and console.read_text().strip()=='1':
            console.write_text('0');detached=True
        child=subprocess.Popen([sys.executable,str(BASE/'browser.py')])
        while child.poll() is None and not STOP:time.sleep(.15)
        if child.poll() is None:
            child.terminate()
            try:child.wait(timeout=12)
            except subprocess.TimeoutExpired:child.kill();child.wait()
        print('player exit',child.returncode,flush=True)
    finally:
        if child and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=12)
            except subprocess.TimeoutExpired:child.kill();child.wait()
        if detached:
            try:console.write_text('1')
            except OSError as e:print('console:',e,flush=True)
        if changed:
            try:run('ni-mh1071-display','off')
            except Exception as e:print('RESTORE FAILED:',e,flush=True)
def get_request():
    with REQUEST.open('r+b') as f:
        data=f.read(4097)
        if not data:return None
        if not data.endswith(b'\n') and len(data)<=4096:return None
        f.seek(0);f.truncate()
    if data==b'browser\n':return "browser"
    print("Ignoring non-browser request",flush=True)
    return None
def init_runtime():
    RUNTIME.mkdir(mode=0o755,exist_ok=True)
    st=RUNTIME.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode & 0o022:
        raise RuntimeError('Unsafe runtime directory')
    for file in (REQUEST, READY):
        if file.is_symlink():raise RuntimeError('Unsafe runtime link')
        if file.exists():
            st=file.lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=0:raise RuntimeError('Unsafe runtime file')
    READY.unlink(missing_ok=True)
    fd=os.open(str(REQUEST),os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o660)
    try:
        os.fchown(fd,0,grp.getgrnam('ni-maschine').gr_gid)
        os.fchmod(fd,0o660)
    finally:os.close(fd)

def main():
    init_runtime()
    signal.signal(signal.SIGTERM,halt);signal.signal(signal.SIGINT,halt)
    READY.write_text('ready\n')
    print('CINEMA 0.7 READY - awaiting FILE + SHIFT + button 6',flush=True)
    try:
        while not STOP:
            try:
                path=get_request()
                if path:
                    print('OPEN CINEMA BROWSER',flush=True)
                    play(path)
            except Exception as e:print('Cinema error:',e,flush=True)
            time.sleep(.15)
    finally:READY.unlink(missing_ok=True)
if __name__=='__main__':main()
