import argparse
import hashlib
import json
import stat
import struct
import subprocess
from pathlib import Path

import elish04_build as b


def check_sparse(f):
    with f.open('rb') as fp:
        magic,major,minor,header,chunk,block,nblk,num,_=struct.unpack('<I4H4I',fp.read(28))
        b.require((magic,major,minor,header,chunk,block,nblk)==(0xed26ff3a,1,0,28,12,4096,b.SIZE//4096),'sparse header')
        count=0; by={}
        for _ in range(num):
            kind,_,n,sz=struct.unpack('<HHII',fp.read(12))
            b.require(kind in (0xcac1,0xcac2) and n and sz==chunk+(block*n if kind==0xcac1 else 4),'unexpected chunk')
            fp.seek(sz-chunk,1);count+=n
            b.require(count<=nblk,'chunk out of range');by[hex(kind)]=by.get(hex(kind),0)+1
        b.require(count==nblk and fp.tell()==f.stat().st_size,'length mismatch')
    return {'bytes_expanded':count*block,'chunks':by,'block_size':block}


def check_archive(f,tree,compact):
    regular=set();links=set();seen=set();dev=[]
    expected={key for key in tree['files'] if not compact or not key.startswith('opt/google/chrome/') or key=='opt/google/chrome/chrome'}
    with subprocess.Popen(['zstd','-dc',f],stdout=subprocess.PIPE) as p:
        stream=p.stdout
        while True:
            h=stream.read(110);b.require(h[:6]==b'070701','newc header')
            fields=[int(h[x:x+8],16) for x in range(6,110,8)]
            _,mode,uid,gid,_,_,sz,_,_,rmaj,rmin,namelen,_=fields
            b.require(uid==gid==0 and not mode&0o6000 and 0<namelen<=4096,'ownership or name length')
            raw=stream.read(namelen);b.require(raw[-1:]==b'\0','bad filename')
            name=raw[:-1].decode();stream.read(-(namelen+110)%4)
            if name=='TRAILER!!!':break
            b.require(name not in seen and not name.startswith('/') and '..' not in Path(name).parts,name);seen.add(name)
            if stat.S_ISREG(mode):
                item=tree['files'][name];b.require(sz==item['size'] and oct(mode&0o777)==item['mode'],name)
                dig=hashlib.sha256();remaining=sz
                while remaining:
                    x=stream.read(min(remaining,1048576));b.require(x,name);dig.update(x);remaining-=len(x)
                b.require(dig.hexdigest()==item['sha256'],name);regular.add(name)
            elif stat.S_ISLNK(mode):
                b.require(stream.read(sz).decode()==tree['links'][name],name);links.add(name)
            elif stat.S_ISCHR(mode):dev.append((name,rmaj,rmin))
            else:b.require(stat.S_ISDIR(mode) and sz==0,name)
            stream.read(-sz%4)
        b.require(not stream.read().strip(b'\0') and p.wait()==0,'archive trailer')
    b.require(dev==[('dev/console',5,1)] and expected==regular and set(tree['links'])==links and 'sbin/init' in regular
              and tree['links']['init']=='sbin/init','invalid archive')
    return {'regular_files':len(regular),'symlinks':len(links),'char_devices':dev,'block_devices':0,'hashes_checked':True}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('bundle',type=Path);w=ap.parse_args().bundle.resolve(strict=True)
    b.require(w.parent==b.OUT and w.name.startswith('build-'),'invalid directory')
    manifest=json.loads((w/'build.json').read_text());tree=json.loads((w/'payload.json').read_text())
    for name,item in manifest['outputs'].items():
        b.require(Path(name).name==name and (w/name).stat().st_size==item['size'],name);b.pin(w/name,item['sha256'])
    results={'sparse':check_sparse(w/'elish04-diagnostic.sparse.img'),
             'full':check_archive(w/'elish04-initramfs.cpio.zst',tree,False),
             'compact':check_archive(w/'elish04-probe-only.cpio.zst',tree,True)}
    with (w/'format-verification.json').open('x') as fp:fp.write(json.dumps(results,indent=2)+'\n')
    print(results)


if __name__=='__main__':main()
