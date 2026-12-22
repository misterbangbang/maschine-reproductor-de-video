"""Filesystem worker; runs as ni-maschine, not root, in a separate process."""
import json, os, re, sys, stat
from pathlib import Path
SD=Path('/run/media/mmcblk0p1')
MEDIA=Path('/run/media')
EXT={'.mp4','.m4v','.mov'}
def unescape(s):
    return re.sub(r'\\([0-7]{3})',lambda m:chr(int(m.group(1),8)),s)
def mounts():
    result=[]
    with open('/proc/mounts') as f:
        for line in f:
            fields=line.split()
            if len(fields)<2:continue
            dev,path=fields[:2];path=unescape(path)
            if dev.startswith('/dev/sd') and path.startswith('/run/media/') and path!=str(SD):
                result.append({'kind':'root','name':Path(path).name,'path':path})
    return sorted(result,key=lambda r:r['name'].casefold())
def scan(path,base=MEDIA):
    base=Path(base).resolve();p=Path(path).resolve(strict=True)
    if base not in p.parents:raise ValueError('Not a removable-media path')
    result=[];truncated=False
    with os.scandir(p) as entries:
        for i,e in enumerate(entries):
            if i>=3000 or len(result)>=1000:truncated=True;break
            if any(ord(c)<32 for c in e.name) or e.is_symlink():continue
            if e.is_dir(follow_symlinks=False):kind='dir'
            elif Path(e.name).suffix.lower() in EXT and e.is_file(follow_symlinks=False):kind='video'
            else:continue
            result.append({'kind':kind,'name':e.name,'path':e.path})
    result.sort(key=lambda r:(r['kind']!='dir',r['name'].casefold()))
    return {'items':result,'truncated':truncated}
def main():
    try:
        if sys.argv[1]=='usb':out={'items':mounts(),'truncated':False}
        else:out=scan(sys.argv[2])
    except Exception as e:out={'error':str(e)}
    print(json.dumps(out,ensure_ascii=True),flush=True)
if __name__=='__main__':main()
