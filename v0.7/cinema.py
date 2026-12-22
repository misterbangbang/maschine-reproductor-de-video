"""Cinema 0.6.1: raw frame decoder and independent audio clock."""
import argparse, array, ctypes as C, importlib.machinery, importlib.util
import os, pwd, re, select, signal, struct, subprocess, sys, time, threading, queue
from pathlib import Path
import player as old
FPS=15
RATE=48000
SAMPLES=1024
PCM=SAMPLES*4
FRAME=old.W*old.H*4
old.FPS,old.SAMPLES,old.PCM=FPS,SAMPLES,PCM
BASE=Path(__file__).resolve().parent
ENGINE=BASE/'ffmpeg'
STOP=False
def inherited_user():
    if os.getuid()!=0:return {}
    u=pwd.getpwnam('ni-maschine')
    return dict(user=u.pw_uid,group=u.pw_gid,extra_groups=os.getgrouplist(u.pw_name,u.pw_gid))

def probe(path):
    r=subprocess.run([str(ENGINE),'-hide_banner','-nostdin','-i',str(path)],
        stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=12,**inherited_user())
    t=r.stderr.decode(errors='replace')
    if 'Video:' not in t:raise ValueError('No supported video stream: '+t[-300:])
    a=re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)',t)
    duration=sum(float(v)*m for v,m in zip(a.groups(),(3600,60,1))) if a else 0
    return duration,'Audio:' in t

def ni_reference():
    loader=importlib.machinery.SourceFileLoader('ni_reference','/usr/bin/ni-maschine-plus-demo')
    spec=importlib.util.spec_from_loader(loader.name,loader)
    module=importlib.util.module_from_spec(spec);loader.exec_module(module)
    return module

class Controls:
    def __init__(self,ni):
        self.ni=ni;self.hid=ni.HidInterface()
        try:
            self.hid.write_report(ni.REPORT_COMMAND,ni.STANDALONE_MODE)
            self.prev=self.hid.get_input_report(ni.REPORT_CONTROLS,ni.CONTROLS_LENGTH)
            if len(self.prev)<42:raise ValueError('Short control report')
        except BaseException:self.hid.close();raise
    def get(self):
        actions=[]
        names={45:'toggle',47:'exit',46:'rec',41:'restart',64:'toggle',65:'exit',66:'prev',67:'next',68:'rec',7:'exit',
               59:'prev',50:'next',0:'toggle'}
        for _ in range(16):
            p=self.hid.read_report(1)
            if not p:break
            if p[0]!=1 or len(p)<42:continue
            for bit,name in names.items():
                mask=1<<(bit%8);idx=1+bit//8
                if p[idx]&mask and not self.prev[idx]&mask:actions.append(name)
            n,o=p[11]&15,self.prev[11]&15
            diff=(n-o+8)%16-8
            if diff:actions.append('next' if diff>0 else 'prev')
            k,prior=struct.unpack_from('<H',p,12)[0],struct.unpack_from('<H',self.prev,12)[0]
            delta=(k-prior+500)%1000-500
            if delta:actions.append(('volume',delta))
            self.prev=p
        return actions
    def lights(self,paused,recording):
        ni=self.ni
        leds=bytearray(ni.NUM_LEDS)
        for name in ('BUTTON_1','BUTTON_2','BUTTON_3','BUTTON_4','BUTTON_5','BUTTON_8','PLAY','STOP','REC'):
            leds[ni.LEDS[name]]=ni.led_byte(31,ni.BRIGHT if name not in ('PLAY','REC') or (name=='PLAY' and not paused) or (name=='REC' and recording) else ni.DIM)
        self.hid.write_report(ni.REPORT_LEDS_1,leds[:ni.LED_REPORT_SPLIT])
        self.hid.write_report(ni.REPORT_LEDS_2,leds[ni.LED_REPORT_SPLIT:])
    def close(self):self.hid.close()

def panel(name,pos,duration,paused,rec,volume,audio):
    b=bytearray(old.pixel((13,20,29))*(old.W*old.H))
    old.rect(b,0,0,480,4,(55,183,166))
    for label,x in [('PLAY',5),('STOP',123),('-10S',245),('+10S',365)]:
        old.txt(b,label,x,12,2,(231,238,240))
    old.txt(b,'MASCHINE CINEMA',14,45,3,(82,224,190))
    old.txt(b,name[:37],14,76,2)
    clock=lambda seconds:f'{int(seconds)//3600:02d}:{int(seconds)//60%60:02d}:{int(seconds)%60:02d}'
    old.txt(b,clock(pos)+' / '+(clock(duration) if duration else '--:--:--'),14,110,2)
    old.rect(b,14,137,452,11,(49,62,76));old.rect(b,14,137,int(452*min(1,pos/duration)) if duration else 0,11,(54,191,148))
    old.txt(b,'PAUSE' if paused else 'PLAY',14,166,3,(250,183,60) if paused else (79,219,135))
    old.txt(b,'REC' if rec else 'REC OFF',220,168,2,(240,80,74))
    old.txt(b,'VOL '+str(volume)+' / 100',14,207,2)
    if not audio:old.txt(b,'NO AUDIO',260,207,2,(250,183,60))
    old.txt(b,'REC / KNOB 1 VOL / STOP EXIT',14,246,2)
    return b

def scale_pcm(pcm,volume):
    if volume==100:return pcm
    a=array.array('h');a.frombytes(pcm)
    return array.array('h',(v*volume//100 for v in a)).tobytes()

class FourChannelAudio:
    """NI documented hw:Plus four-channel S32_LE fallback."""
    def __init__(self,ni):
        self.dev=ni.AlsaOutput(1024)
    def play(self,pcm):
        samples=array.array('h');samples.frombytes(pcm)
        out=array.array('i')
        for i in range(0,len(samples),2):
            l,r=int(samples[i])<<16,int(samples[i+1])<<16
            out.extend((l,r,l,r))
        self.dev.write(out.tobytes(),len(samples)//2)
    def reset(self):
        self.dev._check(self.dev.lib.snd_pcm_drop(self.dev.pcm))
        self.dev._check(self.dev.lib.snd_pcm_prepare(self.dev.pcm))
    def close(self):self.dev.close()


class PipeReader:
    def __init__(self,args,size,depth):
        self.size=size;self.q=queue.Queue(depth);self.done=False;self.error=None;self.stop=threading.Event()
        self.process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=None,bufsize=0,**inherited_user())
        self.thread=threading.Thread(target=self.worker,daemon=True);self.thread.start()
    def worker(self):
        try:
            fd=self.process.stdout.fileno()
            while not self.stop.is_set():
                data=bytearray();deadline=time.monotonic()+12
                while len(data)<self.size and not self.stop.is_set():
                    if time.monotonic()>deadline:raise TimeoutError('Decoder stopped responding')
                    if not select.select([fd],[],[],.1)[0]:continue
                    b=os.read(fd,self.size-len(data))
                    if not b:break
                    data.extend(b)
                if self.stop.is_set() or not data:break
                while not self.stop.is_set():
                    try:self.q.put(bytes(data),timeout=.1);break
                    except queue.Full:pass
                if len(data)<self.size:break
            if not self.stop.is_set() and self.process.wait(timeout=3):
                raise RuntimeError('Decoder returned '+str(self.process.returncode))
        except Exception as e:
            if not self.stop.is_set():self.error=e
        finally:self.done=True
    def close(self):
        self.stop.set()
        if self.process.poll() is None:self.process.terminate()
        try:self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        self.thread.join(timeout=2)
        self.process.stdout.close()

class Recorder:
    def __init__(self):
        self.rec=old.capture(Path('/run/media/mmcblk0p1/Samples'))
        self.q=queue.Queue(256);self.stop=threading.Event();self.error=None
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def run(self):
        buf=bytearray()
        try:
            while not self.stop.is_set() or not self.q.empty():
                try:buf.extend(self.q.get(timeout=.1))
                except queue.Empty:pass
                if len(buf)>=65536 or (buf and self.stop.is_set()):
                    self.rec.writeframesraw(buf);buf.clear()
            if buf:self.rec.writeframesraw(buf)
        except Exception as e:self.error=e
        finally:self.rec.close()
    def feed(self,pcm):
        if self.stop.is_set() or self.error:return
        try:self.q.put_nowait(pcm)
        except queue.Full:self.error=RuntimeError('SD recording too slow');self.stop.set()
    def close(self):
        self.stop.set();self.thread.join(timeout=5)

class AudioWorker:
    def __init__(self,reader,audio,settings):
        self.reader=reader;self.audio=audio;self.settings=settings
        self.stop=threading.Event();self.done=False;self.error=None
        self.written=0;self.audible=0;self.updated=time.monotonic();self.underruns=0
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()
    def delay(self):
        if self.audio is None:return 0
        if isinstance(self.audio,FourChannelAudio):return max(0,self.audio.dev.delay())
        delay=C.c_long()
        l=self.audio.lib
        l.snd_pcm_delay.argtypes=[C.c_void_p,C.POINTER(C.c_long)]
        return max(0,delay.value) if l.snd_pcm_delay(self.audio.p,C.byref(delay))>=0 else 0
    def run(self):
        pause_seen=False
        try:
            while not self.stop.is_set():
                if self.settings['paused']:
                    if not pause_seen and self.audio:self.audio.reset()
                    pause_seen=True;time.sleep(.02);continue
                pause_seen=False
                try:data=self.reader.q.get(timeout=.1)
                except queue.Empty:
                    if self.reader.error:raise self.reader.error
                    if self.reader.done:break
                    self.underruns+=1;continue
                actual=len(data)//4;data=data.ljust(PCM,b'\0')
                if self.audio:self.audio.play(scale_pcm(data,self.settings['volume']))
                else:time.sleep(actual/RATE)
                rec=self.settings.get('rec')
                if rec:rec.feed(data[:actual*4])
                self.written+=actual
                self.audible=max(self.audible,self.written-self.delay())
                self.updated=time.monotonic()
            if not self.stop.is_set() and self.audio:
                # Let the final queued audio finish while the video reaches EOF.
                delay=self.delay()
                if delay>0:self.stop.wait(min(delay/RATE,.3))
                self.audible=self.written;self.updated=time.monotonic()
        except Exception as e:self.error=e
        finally:
            self.done=True
            print('audio blocks finished; queue waits:',self.underruns,flush=True)
    def clock(self):
        if self.settings['paused']:return self.audible/RATE
        return min(self.written/RATE,self.audible/RATE+max(0,time.monotonic()-self.updated))
    def close(self):
        self.stop.set();self.thread.join(timeout=3)
        if self.thread.is_alive():raise RuntimeError('Audio writer did not stop')
        if self.audio:self.audio.reset()

class Session:
    def __init__(self,path,start,has_audio,device,settings):
        self.start=start;self.v=self.a=self.worker=None
        self.device=device;self.settings=settings;self.index=0;self.wall=time.monotonic();self.pause_clock=None
        common=[str(ENGINE),'-v','error','-nostdin','-ss',str(start),'-threads','2','-i',str(path)]
        try:
            self.v=PipeReader(common+['-an','-map','0:v:0','-vf',
                'fps=15,scale=480:272:force_original_aspect_ratio=decrease,pad=480:272:(ow-iw)/2:(oh-ih)/2',
                '-pix_fmt','bgr0','-threads','1','-c:v','rawvideo','-f','rawvideo','pipe:1'],FRAME,6)
            if has_audio:
                self.a=PipeReader(common+['-vn','-map','0:a:0','-ac','2','-ar',str(RATE),'-c:a','pcm_s16le','-f','s16le','pipe:1'],PCM,32)
            until=time.monotonic()+12
            while not STOP and time.monotonic()<until:
                if self.v.error:raise self.v.error
                if self.a and self.a.error:raise self.a.error
                if (self.v.q.qsize()>=4 or self.v.done) and (not self.a or self.a.q.qsize()>=20 or self.a.done):break
                time.sleep(.025)
            if STOP:raise InterruptedError('Stopped')
            if self.v.q.empty():raise RuntimeError('No video frames buffered')
            self.wall=time.monotonic()
            if self.a:self.worker=AudioWorker(self.a,device,settings)
        except BaseException:self.close();raise
    def position(self):
        if self.pause_clock is not None:return self.pause_clock
        if self.worker:
            if self.worker.error:raise self.worker.error
            if self.worker.done:
                return self.start+self.worker.written/RATE+max(0,time.monotonic()-self.worker.updated)
            return self.start+self.worker.clock()
        return self.start+time.monotonic()-self.wall
    def set_pause(self,state):
        if state and self.pause_clock is None:self.pause_clock=self.position()
        elif not state and self.pause_clock is not None:
            self.wall=time.monotonic()-(self.pause_clock-self.start);self.pause_clock=None
        self.settings['paused']=state
    def next_due(self,position):
        if self.v.error:raise self.v.error
        wanted=int(max(0,position-self.start)*FPS)
        latest=None
        # Drop stale frames, never stall the audio writer on a late video frame.
        while self.index<=wanted:
            try:frame=self.v.q.get_nowait()
            except queue.Empty:break
            if len(frame)!=FRAME:raise RuntimeError('Incomplete raw video frame')
            latest=frame;self.index+=1
        return latest
    def ended(self,position):
        return self.v.done and self.v.q.empty() and (not self.worker or self.worker.done) and position>=self.start+self.index/FPS-.04
    def close(self):
        try:
            if self.worker:self.worker.close()
        finally:
            if self.v:self.v.close()
            if self.a:self.a.close()

def playback(path):
    signal.signal(signal.SIGTERM,lambda *_:globals().__setitem__('STOP',True))
    signal.signal(signal.SIGINT,lambda *_:globals().__setitem__('STOP',True))
    duration,has_audio=probe(path);ni=ni_reference()
    left=right=keys=audio=session=None
    settings={'paused':False,'volume':80,'rec':None}
    last_panel=0;dirty=True
    try:
        left=old.Screen('l');right=old.Screen('r');keys=Controls(ni)
        if has_audio:
            try:audio=old.Audio('default',2)
            except Exception as e:
                print('Default ALSA:',e,flush=True)
                try:audio=FourChannelAudio(ni)
                except Exception as e:print('Audio unavailable:',e,flush=True)
        right.put(panel(path.stem,0,duration,False,False,80,audio is not None))
        session=Session(path,0,has_audio,audio,settings)
        keys.lights(False,False)
        while not STOP:
            pos=session.position()
            for a in keys.get():
                if a=='exit':return
                elif a=='toggle':
                    session.set_pause(not settings['paused']);dirty=True
                elif a in ('prev','next','restart'):
                    target=0 if a=='restart' else max(0,pos+(-10 if a=='prev' else 10))
                    if duration:target=min(target,max(0,duration-1/FPS))
                    session.close();session=Session(path,target,has_audio,audio,settings)
                    if settings['paused']:session.pause_clock=target
                    dirty=True
                elif a=='rec':
                    if settings['rec']:
                        r=settings['rec'];settings['rec']=None;r.close()
                    elif has_audio:settings['rec']=Recorder()
                    dirty=True
                elif isinstance(a,tuple):
                    settings['volume']=max(0,min(100,settings['volume']+a[1]));dirty=True
            pos=session.position()
            if settings['rec'] and settings['rec'].error:
                r=settings['rec'];settings['rec']=None;r.close();print('REC failed:',r.error,flush=True);dirty=True
            if dirty or time.monotonic()-last_panel>=1:
                right.put(panel(path.stem,pos,duration,settings['paused'],settings['rec'] is not None,settings['volume'],audio is not None))
                if dirty:keys.lights(settings['paused'],settings['rec'] is not None)
                dirty=False;last_panel=time.monotonic()
            if not settings['paused']:
                frame=session.next_due(pos)
                if frame:left.put(frame)
                if session.ended(pos):break
            time.sleep(.008)
    finally:
        if session:
            try:session.close()
            except Exception as e:print('Session cleanup:',e,flush=True)
        if settings['rec']:settings['rec'].close()
        if audio and not (session and session.worker and session.worker.thread.is_alive()):audio.close()
        if keys:keys.close()
        if left:left.close()
        if right:right.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('path',nargs='?');p.add_argument('--check',action='store_true');a=p.parse_args()
    if a.check:
        r=subprocess.run([str(ENGINE),'-hide_banner','-encoders'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=True)
        assert b'rawvideo' in r.stdout and b'pcm_s16le' in r.stdout
        print('RAW engine OK');sys.exit(0)
    playback(Path(a.path))
