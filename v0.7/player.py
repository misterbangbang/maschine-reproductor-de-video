#!/usr/bin/env python3
"""Experimental Maschine+ dual framebuffer player. No external Python modules."""
import argparse, ctypes as C, glob, os, select, struct, sys, termios, time, tty, wave, zlib
from pathlib import Path
W,H,FPS,RATE=480,272,24,48000
FRAME=W*H*4
SAMPLES=RATE//FPS
PCM=SAMPLES*4
MAGIC=b'MPCIN01\0'

class Media:
    def __init__(self,path):
        self.f=open(path,'rb')
        if self.f.read(8)!=MAGIC: raise ValueError('Formato no reconocido: usa convertir.py')
        self.n=struct.unpack('<I',self.f.read(4))[0]
        if not 0<self.n<=FPS*3600*12: raise ValueError('Duracion invalida')
        self.index=[]
        end=os.fstat(self.f.fileno()).st_size
        for _ in range(self.n):
            off=self.f.tell()
            hdr=self.f.read(4)
            if len(hdr)!=4: raise ValueError('Video incompleto')
            size=struct.unpack('<I',hdr)[0]
            if not 0<size<=FRAME+1024 or off+4+size+PCM>end: raise ValueError('Frame invalido')
            self.index.append((off+4,size))
            self.f.seek(size+PCM,1)
    def frame(self,i):
        off,size=self.index[i]; self.f.seek(off)
        d=zlib.decompressobj()
        img=d.decompress(self.f.read(size),FRAME+1)
        if len(img)!=FRAME or not d.eof or d.unused_data: raise ValueError('Frame corrupto')
        return img,self.f.read(PCM)
    def close(self): self.f.close()

class Screen:
    def __init__(self,which,dump=None):
        self.dump=dump
        if dump:
            self.path=Path(dump)/('left.bgrx' if which=='l' else 'right.bgrx')
            self.fd=None
            return
        expected='ni_mh1071_dsp_'+which
        choices=[p for p in glob.glob('/sys/class/graphics/fb*/name') if Path(p).read_text().strip()==expected]
        if len(choices)!=1: raise RuntimeError('No se encuentra pantalla '+expected)
        base=Path(choices[0]).parent
        if (base/'virtual_size').read_text().strip()!='480,272' or (base/'bits_per_pixel').read_text().strip()!='32': raise RuntimeError('Geometria inesperada')
        self.fd=os.open('/dev/'+base.name,os.O_WRONLY)
    def put(self,buf):
        if self.dump:
            self.path.write_bytes(buf)
        else:
            os.lseek(self.fd,0,os.SEEK_SET)
            view=memoryview(buf)
            while view:
                n=os.write(self.fd,view)
                if n<=0: raise OSError('framebuffer write')
                view=view[n:]
    def close(self):
        if self.fd is not None: os.close(self.fd)

class Audio:
    def __init__(self,device,ch):
        self.ch=ch
        self.lib=C.CDLL('libasound.so.2')
        l=self.lib
        for name,args,rest in [
          ('snd_pcm_open',[C.POINTER(C.c_void_p),C.c_char_p,C.c_int,C.c_int],C.c_int),
          ('snd_pcm_format_value',[C.c_char_p],C.c_int),
          ('snd_pcm_set_params',[C.c_void_p,C.c_int,C.c_int,C.c_uint,C.c_uint,C.c_int,C.c_uint],C.c_int),
          ('snd_pcm_writei',[C.c_void_p,C.c_void_p,C.c_ulong],C.c_long),
          ('snd_pcm_recover',[C.c_void_p,C.c_int,C.c_int],C.c_int),
          ('snd_pcm_drop',[C.c_void_p],C.c_int),('snd_pcm_prepare',[C.c_void_p],C.c_int),
          ('snd_pcm_close',[C.c_void_p],C.c_int),('snd_strerror',[C.c_int],C.c_char_p)]:
            f=getattr(l,name);f.argtypes=args;f.restype=rest
        self.p=C.c_void_p()
        self.check(l.snd_pcm_open(C.byref(self.p),device.encode(),0,0))
        try: self.check(l.snd_pcm_set_params(self.p,l.snd_pcm_format_value(b'S16_LE'),3,ch,RATE,1,100000))
        except BaseException: l.snd_pcm_close(self.p); raise
    def check(self,n):
        if n<0: raise RuntimeError(self.lib.snd_strerror(n).decode(errors='replace'))
        return n
    def play(self,pcm):
        if self.ch==4:
            # Feed main 1/2 only, silence 3/4.
            out=bytearray(SAMPLES*8)
            for i in range(SAMPLES): out[i*8:i*8+4]=pcm[i*4:i*4+4]
            pcm=bytes(out)
        b=C.create_string_buffer(pcm);left=SAMPLES;off=0;attempts=0
        while left:
            n=self.lib.snd_pcm_writei(self.p,C.cast(C.byref(b,off*self.ch*2),C.c_void_p),left)
            if n<=0:
                attempts+=1
                if n<0: self.check(self.lib.snd_pcm_recover(self.p,int(n),1))
                if attempts>4: raise RuntimeError('Audio bloqueado')
                continue
            left-=n;off+=n
    def reset(self):
        self.check(self.lib.snd_pcm_drop(self.p));self.check(self.lib.snd_pcm_prepare(self.p))
    def close(self):
        self.lib.snd_pcm_drop(self.p);self.lib.snd_pcm_close(self.p)

# Original compact bitmap font; one 5-bit row per digit/letter.
GLYPHS={
'A':[14,17,17,31,17,17,17],'B':[30,17,17,30,17,17,30],'C':[14,17,16,16,16,17,14],
'D':[30,17,17,17,17,17,30],'E':[31,16,16,30,16,16,31],'F':[31,16,16,30,16,16,16],
'G':[14,17,16,23,17,17,15],'H':[17,17,17,31,17,17,17],'I':[14,4,4,4,4,4,14],
'J':[7,2,2,2,18,18,12],'K':[17,18,20,24,20,18,17],'L':[16,16,16,16,16,16,31],
'M':[17,27,21,21,17,17,17],'N':[17,25,21,19,17,17,17],'O':[14,17,17,17,17,17,14],
'P':[30,17,17,30,16,16,16],'Q':[14,17,17,17,21,18,13],'R':[30,17,17,30,20,18,17],
'S':[15,16,16,14,1,1,30],'T':[31,4,4,4,4,4,4],'U':[17,17,17,17,17,17,14],
'V':[17,17,17,17,17,10,4],'W':[17,17,17,21,21,27,17],'X':[17,17,10,4,10,17,17],
'Y':[17,17,10,4,4,4,4],'Z':[31,1,2,4,8,16,31],
'0':[14,17,19,21,25,17,14],'1':[4,12,4,4,4,4,14],'2':[14,17,1,2,4,8,31],
'3':[30,1,1,14,1,1,30],'4':[2,6,10,18,31,2,2],'5':[31,16,16,30,1,1,30],
'6':[14,16,16,30,17,17,14],'7':[31,1,2,4,8,8,8],'8':[14,17,17,14,17,17,14],
'9':[14,17,17,15,1,1,14],':':[0,4,4,0,4,4,0],'.':[0,0,0,0,0,4,4],
'-':[0,0,0,31,0,0,0],'/':[1,1,2,4,8,16,16],' ':[0]*7}
def pixel(rgb): return bytes((rgb[2],rgb[1],rgb[0],255))
def rect(b,x,y,w,h,c):
    x=max(0,x);y=max(0,y);w=min(w,W-x);h=min(h,H-y)
    if w<=0 or h<=0:return
    p=pixel(c)*w
    for yy in range(y,y+h):
        off=(yy*W+x)*4;b[off:off+w*4]=p
def txt(b,s,x,y,scale=2,c=(230,235,240)):
    for ch in s.upper():
        for j,row in enumerate(GLYPHS.get(ch,GLYPHS[' '])):
            for i in range(5):
                if row&(1<<(4-i)):rect(b,x+i*scale,y+j*scale,scale,scale,c)
        x+=6*scale
        if x>=W:break
def clock(f): return '%02d:%02d'% (f//FPS//60,f//FPS%60)
def panel(name,i,n,paused,rec,mute):
    b=bytearray(pixel((16,21,30))*(W*H))
    rect(b,0,0,W,5,(56,177,150))
    txt(b,'MASCHINE PLAY CINEMA',14,16,3,(96,224,193))
    txt(b,name[:35],14,51,2)
    txt(b,clock(i)+' / '+clock(n),14,78,3)
    rect(b,14,112,452,12,(56,65,78));rect(b,14,112,int(452*min(i/n,1)),12,(79,198,150))
    txt(b,'PAUSE' if paused else 'PLAY',14,141,3,(250,181,70) if paused else (79,219,135))
    txt(b,'REC' if rec else 'REC OFF',200,141,3,(244,89,82) if rec else (137,145,157))
    if mute:txt(b,'MUTE',370,142,2,(250,181,70))
    txt(b,'P PLAY / PAUSE     A D SEEK',14,192,2)
    txt(b,'R REC   M MUTE   Q EXIT',14,218,2)
    txt(b,'V0.1 EXPERIMENTAL',14,246,2,(137,145,157))
    return b

def capture(path):
    path.mkdir(parents=True,exist_ok=True)
    name=path/('Cinema_'+time.strftime('%Y%m%d_%H%M%S')+'_'+str(time.time_ns())+'.wav')
    f=wave.open(str(name),'wb');f.setnchannels(2);f.setsampwidth(2);f.setframerate(RATE)
    print('REC:',name,flush=True)
    return f

def run(a):
    med=Media(a.media); left=right=audio=rec=None; old=None
    n=med.n; i=0;paused=False;mute=False;deadline=time.monotonic()
    try:
        if a.dump: Path(a.dump).mkdir(parents=True,exist_ok=True)
        left=Screen('l',a.dump);right=Screen('r',a.dump)
        if not(a.silent or a.dump):
            audio=Audio(a.device,a.channels)
        interactive=sys.stdin.isatty() and not a.dump
        if interactive:
            old=termios.tcgetattr(sys.stdin);tty.setcbreak(sys.stdin.fileno())
        print('P pausa/reproduce | A/D +/-5 segundos | R grabar | M silenciar | Q salir',flush=True)
        while i<n:
            if interactive and select.select([sys.stdin],[],[],0)[0]:
                key=os.read(sys.stdin.fileno(),1).lower()
                if key==b'q' or not key:break
                if key in (b'p',b' '):
                    paused=not paused
                    if audio:audio.reset()
                    deadline=time.monotonic()
                if key in (b'a',b'd'):
                    i=max(0,min(n-1,i+(-5 if key==b'a' else 5)*FPS))
                    if audio:audio.reset()
                    deadline=time.monotonic()
                if key==b'm':
                    mute=not mute
                    if audio:audio.reset()
                if key==b'r':
                    if rec:rec.close();rec=None;print('WAV guardado',flush=True)
                    else:rec=capture(Path(a.samples))
            img,pcm=med.frame(i)
            left.put(img)
            right.put(panel(Path(a.media).stem,i,n,paused,rec is not None,mute))
            if a.dump and i+1>=min(n,a.frames):break
            if paused:
                time.sleep(.08);continue
            if audio: audio.play(bytes(PCM) if mute else pcm)
            if rec:rec.writeframesraw(pcm)
            i+=1
            deadline+=1/FPS
            if not a.dump:time.sleep(max(0,deadline-time.monotonic()))
    finally:
        if old is not None:termios.tcsetattr(sys.stdin,termios.TCSADRAIN,old)
        if rec:rec.close()
        if audio:audio.close()
        if left:left.close()
        if right:right.close()
        med.close()
def main():
    p=argparse.ArgumentParser()
    p.add_argument('media');p.add_argument('--device',default='default');p.add_argument('--channels',type=int,choices=[2,4],default=2)
    p.add_argument('--samples',default=str(Path(__file__).parent/'Samples'));p.add_argument('--silent',action='store_true')
    p.add_argument('--dump');p.add_argument('--frames',type=int,default=3)
    a=p.parse_args()
    try:run(a)
    except KeyboardInterrupt:return 0
    except Exception as e:print('ERROR:',e,file=sys.stderr);return 1
    return 0
if __name__=='__main__':sys.exit(main())
