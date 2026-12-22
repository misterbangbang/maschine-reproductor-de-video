"""Independent, responsive SD/USB browser. Scans never run on UI thread."""
import os, json, signal, struct, subprocess, sys, tempfile, time, unicodedata
from pathlib import Path
import cinema
import player as ui
BASE=Path(__file__).resolve().parent
SD='/run/media/mmcblk0p1'
STOP=False
JOBS=[]
def halt(*args):
    global STOP
    STOP=True
def reap():
    JOBS[:]=[p for p in JOBS if p.poll() is None]
class Scan:
    def __init__(self,mode,path=''):
        reap()
        if len(JOBS)>=2:raise RuntimeError('USB busy - unplug safely after exit')
        self.out=tempfile.TemporaryFile()
        try:
            self.p=subprocess.Popen([sys.executable,str(BASE/'scan062.py'),mode,path],
                stdout=self.out,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,**cinema.inherited_user())
        except BaseException:self.out.close();raise
        self.start=time.monotonic();self.closed=False;JOBS.append(self.p)
    def poll(self):
        if self.p.poll() is None:
            if time.monotonic()-self.start>7:
                self.close();return {'error':'USB read timeout - REFRESH or BACK'}
            return None
        self.out.seek(0)
        data=self.out.read(1024*1024)
        self.close()
        try:return json.loads(data)
        except Exception:return {'error':'Folder read failed'}
    def close(self):
        if self.closed:return
        self.closed=True
        if self.p.poll() is None:
            try:self.p.kill()
            except ProcessLookupError:pass
        self.out.close()
        reap()

class BrowserKeys(cinema.Controls):
    def get(self):
        actions=[]
        names={64:'home',65:'sd',66:'usb',67:'open',68:'refresh',70:'up',7:'exit',
               45:'open',47:'exit',0:'open',59:'up',50:'open',2:'prev',4:'next'}
        for _ in range(16):
            p=self.hid.read_report(1)
            if not p:break
            if p[0]!=1 or len(p)<42:continue
            for bit,name in names.items():
                mask=1<<(bit%8);idx=1+bit//8
                if p[idx]&mask and not self.prev[idx]&mask:actions.append(name)
            n,o=p[11]&15,self.prev[11]&15
            diff=(n-o+8)%16-8
            if diff:actions.append(('move',diff))
            self.prev=p
        return actions
    def lights_browser(self):
        n=self.ni;b=bytearray(n.NUM_LEDS)
        for name in ('BUTTON_1','BUTTON_2','BUTTON_3','BUTTON_4','BUTTON_5','BUTTON_7','BUTTON_8','PLAY','STOP'):
            b[n.LEDS[name]]=n.led_byte(31,n.BRIGHT)
        self.hid.write_report(n.REPORT_LEDS_1,b[:n.LED_REPORT_SPLIT])
        self.hid.write_report(n.REPORT_LEDS_2,b[n.LED_REPORT_SPLIT:])

def safe_text(s,n=37):
    return unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode()[:n].upper()
def base_screen():
    b=bytearray(ui.pixel((13,20,29))*(ui.W*ui.H));ui.rect(b,0,0,480,4,(55,183,166))
    return b
class Browser:
    def __init__(self):
        self.items=[];self.index=0;self.mode='home';self.folder=None;self.root=None
        self.job=None;self.status='';self.dirty=True;self.home()
    def cancel(self):
        if self.job:self.job.close();self.job=None
    def home(self):
        self.cancel();self.mode='home';self.folder=self.root=None;self.index=0
        self.items=[{'kind':'sd','name':'SD CARD','path':SD},{'kind':'usb','name':'USB DRIVES','path':''}]
        self.status='SELECT SD OR USB';self.dirty=True
    def begin(self,mode,path=''):
        self.cancel();self.items=[];self.index=0;self.mode=mode
        self.folder=path if mode=='folder' else None;self.status='READING FOLDER...';self.dirty=True
        try:self.job=Scan(mode,path)
        except Exception as e:self.status=str(e)
    def usb(self):self.root=None;self.begin('usb')
    def sd(self):self.root=SD;self.begin('folder',SD)
    def tick(self):
        if not self.job:return
        result=self.job.poll()
        if result is None:return
        self.job=None;self.items=result.get('items',[]);self.index=0
        self.status=result.get('error') or ('LIST LIMIT - 1000' if result.get('truncated') else ('SELECT FILE OR FOLDER' if self.items else 'NO VIDEOS OR FOLDERS'))
        self.dirty=True
    def refresh(self):
        if self.mode=='home':self.home()
        else:self.begin(self.mode,self.folder or '')
    def up(self):
        if self.mode!='folder':self.home()
        elif self.folder==self.root:
            if self.root==SD:self.home()
            else:self.usb()
        else:
            parent=str(Path(self.folder).parent)
            if parent==self.root or parent.startswith(self.root+'/'):self.begin('folder',parent)
            else:self.home()
    def move(self,n):
        if self.items:self.index=max(0,min(len(self.items)-1,self.index+n));self.dirty=True
    def open(self):
        if not self.items or self.job:return None
        item=self.items[self.index];k=item['kind']
        if k=='sd':self.sd()
        elif k=='usb':self.usb()
        elif k=='root':self.root=item['path'];self.begin('folder',self.root)
        elif k=='dir':self.begin('folder',item['path'])
        elif k=='video':return item['path']
        return None
    def render(self,left,right):
        l=base_screen();r=base_screen()
        for x,t in [(8,'CINEMA'),(130,'SD'),(250,'USB'),(367,'OPEN')]:ui.txt(l,t,x,16,2)
        for x,t in [(8,'REFRESH'),(255,'UP'),(370,'BACK')]:ui.txt(r,t,x,16,2)
        ui.rect(l,0,42,480,2,(59,77,91));ui.rect(r,0,42,480,2,(59,77,91))
        title='STORAGE' if self.mode=='home' else ('USB DRIVES' if self.mode=='usb' else Path(self.folder).name)
        ui.txt(l,safe_text(title,38),12,53,2,(82,224,190))
        offset=max(0,self.index-6)
        for row,item in enumerate(self.items[offset:offset+7]):
            y=78+row*25;active=offset+row==self.index
            if active:ui.rect(l,7,y-4,466,23,(36,91,99))
            kind='VID ' if item['kind']=='video' else 'DIR '
            if item['kind'] in ('sd','usb','root'):kind=''
            ui.txt(l,safe_text(kind+item['name'],38),12,y,2)
        ui.txt(l,f'{self.index+1 if self.items else 0} / {len(self.items)}',12,255,1,(149,167,176))
        ui.txt(r,'MASCHINE CINEMA',14,63,3,(82,224,190))
        ui.txt(r,'0.6.2 BROWSER',14,100,2)
        if self.items:
            name=safe_text(self.items[self.index]['name'],73)
            ui.txt(r,name[:37],14,132,2);ui.txt(r,name[37:],14,151,2)
        for j in range(0,min(74,len(self.status)),37):
            ui.txt(r,safe_text(self.status[j:j+37]),14,184+(j//37)*18,2,(245,195,98))
        ui.txt(r,'WHEEL MOVE / PUSH OPEN',14,235,2)
        ui.txt(r,'BACK RETURNS TO MASCHINE',14,254,1)
        left.put(l);right.put(r);self.dirty=False

def main():
    global STOP
    signal.signal(signal.SIGTERM,halt);signal.signal(signal.SIGINT,halt)
    ni=cinema.ni_reference()
    left=right=keys=None
    browser=Browser()
    def acquire():
        nonlocal left,right,keys
        left=ui.Screen('l');right=ui.Screen('r');keys=BrowserKeys(ni);keys.lights_browser()
    def release():
        nonlocal left,right,keys
        if keys:keys.close();keys=None
        if left:left.close();left=None
        if right:right.close();right=None
    try:
        acquire()
        while not STOP:
            browser.tick()
            for a in keys.get():
                if a=='exit':return
                elif a=='home':browser.home()
                elif a=='sd':browser.sd()
                elif a=='usb':browser.usb()
                elif a=='refresh':browser.refresh()
                elif a=='up':browser.up()
                elif a=='prev':browser.move(-1)
                elif a=='next':browser.move(1)
                elif isinstance(a,tuple):browser.move(a[1])
                elif a=='open':
                    path=browser.open()
                    if path:
                        print('PLAY',Path(path).name,flush=True)
                        release()
                        child=subprocess.Popen([sys.executable,str(BASE/'cinema.py'),path])
                        try:
                            while child.poll() is None and not STOP:time.sleep(.12)
                        finally:
                            if child.poll() is None:
                                child.terminate()
                                try:child.wait(timeout=8)
                                except subprocess.TimeoutExpired:child.kill();child.wait()
                        if STOP:return
                        acquire();browser.status='PLAYBACK ENDED' if child.returncode==0 else 'PLAYBACK ERROR - CHECK LOG'
                        browser.dirty=True
            if browser.dirty:browser.render(left,right)
            time.sleep(.025)
    finally:
        browser.cancel();release()
if __name__=='__main__':main()
