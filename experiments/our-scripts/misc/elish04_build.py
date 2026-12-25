import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from elftools.elf.elffile import ELFFile


TOOLS = Path(__file__).resolve().parent
PORT = Path('/home/yeisu/chromaos-port')
PROJECT = PORT / 'xiaomi-elish-linux'
BUILD = PORT / 'platform2-build-r150'
LAB = BUILD / 'stateful-lab'
GOOD = LAB / 'ab-chrome-okmu2rx4'
SOURCE = PROJECT / 'dist/firmware-candidate-03-r150/rootfs.img'
SOURCE_HASH = '50c5fa4c5db391c9acbcc3aa926331bbc29b252efd0bdef719b60304718063c3'
KERNEL = PROJECT / 'build/kernel-out/esp/Image'
KERNEL_HASH = '0e923b1d3aa564301bef7f1fc35c01790a158e669857c1a338097f5e0eace3bb'
LAB_KERNEL = BUILD / 'native-d-build/kernel-display.ew1oHglz/stage/Image'
LAB_KERNEL_HASH = '6cf34a69bd97f19f8145b2795b72c2359a19ded54400061c4757b893f6dbf96f'
CHROME_HASH = 'a07ef44b086540cdeac0950af6cdf7ce67edb2fc03df51da9bc7b08f7e37b921'
OUT = TOOLS / 'elish-r150-candidate04'
PREFIX = LAB / 'qemu-local'
QEMU = PREFIX / 'usr/bin/qemu-system-aarch64'
QEMU_HASH = '2e7fe3008a900980493a85e606036793fd162153edac0228477579988c53e1f5'
SIZE = 2351955968
STAGE = Path('opt/google/chrome')
FIRMWARE = ['lib/firmware/qcom/a650_sqe.fw', 'lib/firmware/qcom/a650_gmu.bin',
            'lib/firmware/qcom/sm8250/xiaomi/elish/a650_zap.mbn','lib/firmware/novatek/nt36523-csot.bin']


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(f):
    with f.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def pin(f, expected):
    require(f.resolve(strict=True) == f and stat.S_ISREG(f.lstat().st_mode) and sha(f)==expected, f)


def run(argv, cwd=None, log=None, timeout=180, env=None):
    r=subprocess.run([str(a) for a in argv],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                     timeout=timeout,cwd=cwd,env=env,text=True,errors='replace')
    if log is not None:
        log.write_text(r.stdout)
    require(r.returncode==0,f'{argv[0]} failed ({r.returncode}): {r.stdout[-2000:]}')
    return r.stdout


@contextmanager
def readonly(image, path):
    require(image.is_file() and image.resolve(strict=True)==image and not path.exists(),image)
    path.mkdir()
    run(['sudo','-n','mount','-t','ext4','-o','loop,ro,noload,nosuid,nodev,noexec',image,path])
    try:
        dev=run(['findmnt','-n','-o','SOURCE','--mountpoint',path]).strip()
        require(re.fullmatch('/dev/loop[0-9]+',dev) and os.statvfs(path).f_flag & os.ST_RDONLY,dev)
        require(run(['sudo','-n','losetup','-n','-O','BACK-FILE',dev]).strip()==str(image),'wrong loop file')
        yield path
    finally:
        run(['sudo','-n','umount','--',path])


def compile_probes(root, dest):
    inc=BUILD/'native-d-build/sdk/extracted/sysroot/usr/include'
    flags=['aarch64-linux-gnu-gcc','-O2','-march=armv8.2-a+norcpc','-Wall','-Wextra','-Werror',
           '-fstack-protector-strong','-D_FORTIFY_SOURCE=2','-Wl,-z,relro,-z,now','-s']
    run([*flags,'-static','-I'+str(inc/'libdrm'),TOOLS/'elish04_init.c','-o',dest/'init'])
    run([*flags,'-idirafter',inc,TOOLS/'elish04_check.c','-Wl,-rpath-link,'+str(root/'usr/lib64'),
         '-Wl,-rpath-link,'+str(root/'lib64'),root/'usr/lib64/libgbm.so.1',root/'usr/lib64/libEGL.so.1',
         '-ldl','-o',dest/'elish04-check'])


def elf_deps(f):
    with f.open('rb') as stream:
        elf=ELFFile(stream)
        require(elf.elfclass==64 and elf['e_machine']=='EM_AARCH64',f)
        dyn=elf.get_section_by_name('.dynamic')
        return [] if not dyn else [tag.needed for tag in dyn.iter_tags('DT_NEEDED')]


def populate(source, baseline, tree, receipt, work):
    for d in ('dev','run','tmp','proc','sys','sbin','lib','lib64','usr/lib64'):
        (tree/d).mkdir(parents=True,exist_ok=True)
    records={}
    def copy(rel, f, mode=0o644):
        rel=Path(rel)
        require(not rel.is_absolute() and '..' not in rel.parts and f.resolve(strict=True)==f and f.is_file(),f)
        target=tree/rel
        require(not target.exists() and not target.is_symlink() and target.resolve().is_relative_to(tree),rel)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(f,target)
        target.chmod(mode)
        h=sha(target)
        require(h==sha(f),target)
        records[str(rel)]={'size':target.stat().st_size,'sha256':h,'mode':oct(mode)}

    compile_probes(source,work)
    copy('sbin/init',work/'init',0o755)
    copy('sbin/elish04-check',work/'elish04-check',0o755)
    (tree/'init').symlink_to('sbin/init')
    require(not elf_deps(tree/'sbin/init'),'PID1 must be static')
    entries=json.loads((GOOD/'staged-files.json').read_text())
    require(len(entries)==729,'missing Chrome staging records')
    libs=[]
    for e in entries:
        rel=STAGE/e['path'];f=GOOD/'chrome-stage'/e['path']
        require(f.stat().st_size==e['bytes'] and rel.is_relative_to(STAGE) and '..' not in rel.parts,rel)
        if e['elf']:
            pin(f,e['sha256']); libs.append(rel)
        copy(rel,f,0o755 if e['elf'] else 0o644)
        require(sha(baseline/rel)==records[str(rel)]['sha256'],f'Chrome staging versus previous verified rootfs: {rel}')
    pin(tree/STAGE/'chrome',CHROME_HASH)
    print('729/729 staged files match the verified lab rootfs',flush=True)
    for group,folder in [('mojo_sha256',LAB/'ab-mojo-ftstxpzz/mojo-libs'),('openssl_sha256',LAB/'openssl-lab.RneIqJff/stage'),
                         ('glib_sha256',BUILD/'glib-r150.6GYIGHtM/stage')]:
        for name,digest in receipt[group].items():
            rel=Path('usr/lib64')/name
            pin(folder/name,digest); pin(baseline/rel,digest)
            copy(rel,folder/name,0o755);libs.append(rel)
    for f in FIRMWARE:
        copy(f,source/f)
    for rel in ('usr/lib64/libEGL.so.1.0.0','usr/lib64/libminigbm.so.1.0.0','usr/lib64/libgallium-26.1.8.so',
                'usr/lib64/libGLESv2.so.2.0.0','lib64/ld-linux-aarch64.so.1'):
        copy(rel,source/rel,0o755); libs.append(Path(rel))
    for name in ('virgl_dri.so','svga_dri.so'):
        rel=Path('usr/lib64/dri')/name
        require((source/rel).readlink()==Path('../libgallium-26.1.8.so'),rel)
        (tree/rel).parent.mkdir(exist_ok=True);(tree/rel).symlink_to('../libgallium-26.1.8.so')
    (tree/'lib/ld-linux-aarch64.so.1').symlink_to('../lib64/ld-linux-aarch64.so.1')
    queue=libs+[Path('sbin/elish04-check')]
    checked=set()
    def resolve(name):
        require(re.fullmatch(r'[A-Za-z0-9_.+-]+',name),name)
        for location in ('lib64','usr/lib64'):
            path=Path(location)/name
            if (tree/path).is_file():
                return (tree/path).resolve().relative_to(tree)
            if not (source/path).is_file(): continue
            real=(source/path).resolve(strict=True).relative_to(source)
            require(real.parent in (Path('lib64'),Path('usr/lib64')),real)
            if not (tree/real).is_file():copy(real,source/real,0o755)
            if path!=real:(tree/path).symlink_to(os.path.relpath(real,path.parent))
            return real
        raise RuntimeError(f'unavailable SONAME {name}')
    for name in ['libglib-2.0.so.0','libgobject-2.0.so.0','libgmodule-2.0.so.0','libgthread-2.0.so.0',
                 'libgio-2.0.so.0','libGLESv2.so.2','libgbm.so.1','libEGL.so.1']:
        queue.append(resolve(name))
    while queue:
        f=queue.pop()
        if f in checked:continue
        checked.add(f)
        for name in elf_deps(tree/f):queue.append(resolve(name))
    require(not any((tree/p).exists() for p in ('etc/init','bin/sh','sbin/chromeos_startup','usr/sbin/expand-partition.sh',
                'usr/sbin/expand-stateful-early.sh','sbin/clobber-state','sbin/session_manager','usr/bin/rootdev')),'unexpected boot program')
    links={}
    for f in tree.rglob('*'):
        require(f.resolve(strict=True).is_relative_to(tree),f)
        if f.is_symlink():links[str(f.relative_to(tree))]=str(f.readlink())
    print('AArch64 runtime closure:',len(checked),'dynamic objects;',len(records),'regular files',flush=True)
    return records,links


def cpio(tree,out,compact=False):
    counter=0
    with (out/'ramfs.cpio').open('xb') as sink:
        def emit(name,mode,payload=None,device=(0,0)):
            nonlocal counter
            counter+=1
            label=name.encode()+b'\0'
            size=payload.stat().st_size if isinstance(payload,Path) else len(payload or b'')
            words=(counter,mode,0,0,2 if stat.S_ISDIR(mode) else 1,0,size,0,0,*device,len(label),0)
            header=('070701'+''.join(f'{x:08x}' for x in words)).encode('ascii')+label
            sink.write(header);sink.write(bytes(-len(header)%4))
            if isinstance(payload,Path):
                with payload.open('rb') as src:shutil.copyfileobj(src,sink,1024**2)
            else:sink.write(payload or b'')
            sink.write(bytes(-size%4))
        for f in sorted(tree.rglob('*')):
            name=str(f.relative_to(tree)); mode=f.lstat().st_mode
            if compact and f.relative_to(tree).is_relative_to(STAGE) and f.relative_to(tree) not in (STAGE,STAGE/'chrome'):
                continue
            if f.is_symlink():emit(name,mode,str(f.readlink()).encode())
            elif f.is_dir():emit(name,0o40755)
            else:emit(name,mode,f)
        emit('dev/console',0o20600,device=(5,1))
        emit('TRAILER!!!',0)
        sink.write(bytes(-sink.tell()%512))
    run(['zstd','-q','-T2','-12' if compact else '-4',out/'ramfs.cpio','-o',out/'elish04-initramfs.cpio.zst'])
    run(['zstd','-tq',out/'elish04-initramfs.cpio.zst'])


def make_ext(tree, out, records, links):
    raw=out/'elish04-diagnostic.ext4'
    with raw.open('xb') as stream:stream.truncate(SIZE)
    require(raw.is_file() and raw.resolve()==raw and raw.stat().st_nlink==1 and not raw.samefile(SOURCE),raw)
    run(['fakeroot','--','/bin/sh','-eu','-c',
         'chown -hR 0:0 "$1"; mknod -m 0600 "$1/dev/console" c 5 1; exec /usr/sbin/mke2fs -q -t ext4 -b 4096 -m 0 -O ^has_journal -L linux -U 14e50400-2612-4ce4-9ea1-2040c0760011 -E root_owner=0:0,lazy_itable_init=0,nodiscard -d "$1" "$2"',
         'elish04',tree,raw],log=out/'make-ext.log',timeout=420)
    run(['e2fsck','-fn',raw],log=out/'e2fsck.log')
    with readonly(raw,out/'readback') as root:
        console=(root/'dev/console').lstat()
        require(stat.S_ISCHR(console.st_mode) and console.st_rdev==os.makedev(5,1),'console node')
        for rel,e in records.items():
            f=root/rel; st=f.lstat()
            require(stat.S_ISREG(st.st_mode) and st.st_uid==st.st_gid==0 and oct(stat.S_IMODE(st.st_mode))==e['mode'] and sha(f)==e['sha256'],rel)
        for rel,target in links.items():
            require(str((root/rel).readlink())==target and (root/rel).resolve(strict=True).is_relative_to(root),rel)
        for rel in ('/sbin/init','/init','/sbin/elish04-check'):
            require((root/rel[1:]).is_file(),rel)
        require(not (root/'etc/init').exists(),'Upstart configs present')
        print('Readback complete: all regular files, symlinks and console',flush=True)
    return raw


def main():
    require(TOOLS==Path('/mnt/e/AI2/tmp') and not os.getuid()==0 and not os.geteuid()==0,'wrong directory or uid')
    require(shutil.disk_usage('/mnt/e').free>12*1024**3 and shutil.disk_usage('/mnt/d').free>10*1024**3,'host storage')
    os.environ['LC_ALL']='C'
    os.umask(0o022)
    OUT.mkdir(exist_ok=True)
    require(OUT.resolve()==OUT,'workspace alias')
    work=Path(tempfile.mkdtemp(prefix='build-',dir=OUT))
    print('WORK',work,flush=True)
    pin(SOURCE,SOURCE_HASH);pin(KERNEL,KERNEL_HASH);pin(LAB_KERNEL,LAB_KERNEL_HASH);pin(QEMU,QEMU_HASH)
    require(SOURCE.stat().st_size==SIZE,SOURCE)
    pin(GOOD/'disk-layouts.json','25dae822b04e5bbc618212abc05c8c7ed203c4b4b60c908a2850843731a678e0')
    pin(GOOD/'staged-files.json','f792cde0ee9a8677adc615b6c57090202f802151be41a68e5066aff82710c2a8')
    receipt=json.loads((GOOD/'disk-layouts.json').read_text());ref=GOOD/'instrumented-rootfs.img'
    pin(ref,receipt['cases']['layout-state']['root_sha256'])
    scratch=Path(tempfile.mkdtemp(prefix='c04-build.',dir=LAB)); tree=scratch/'tree';tree.mkdir()
    print('SCRATCH',scratch,flush=True)
    with readonly(SOURCE,scratch/'origin') as source, readonly(ref,scratch/'prev') as baseline:
        records,links=populate(source,baseline,tree,receipt,scratch)
    (work/'payload.json').write_text(json.dumps({'files':records,'links':links},indent=2,sort_keys=True)+'\n')
    cpio(tree,scratch)
    archive=work/'elish04-initramfs.cpio.zst';shutil.copyfile(scratch/archive.name,archive)
    require(sha(archive)==sha(scratch/archive.name),'archive copy')
    compact=scratch/'compact';compact.mkdir()
    cpio(tree,compact,True)
    small=work/'elish04-probe-only.cpio.zst';shutil.copyfile(compact/archive.name,small)
    require(sha(small)==sha(compact/archive.name),'compact copy')
    print('RAM kit for version, libraries and display:',small.stat().st_size,'bytes',flush=True)
    raw=make_ext(tree,scratch,records,links)
    for n in ('e2fsck.log','make-ext.log'):shutil.copyfile(scratch/n,work/n)
    sparse=work/'elish04-diagnostic.sparse.img'
    run(['img2simg',raw,sparse,'4096'])
    roundtrip=scratch/'roundtrip.ext4'
    run(['simg2img',sparse,roundtrip]);run(['cmp','-s',raw,roundtrip]);pin(SOURCE,SOURCE_HASH)
    for name in ('elish04_init.c','elish04_check.c','elish04_build.py'):
        shutil.copyfile(TOOLS/name,work/name)
    info={'type':'diagnostic only, no ChromeOS services','device':'elish CSOT','project_kernel_sha256':KERNEL_HASH,
          'source_sha256':SOURCE_HASH,'chrome_sha256':CHROME_HASH,'scratch':str(scratch),'raw_sha256':sha(raw),
          'raw_bytes':raw.stat().st_size,'regular_files':len(records),'symlinks':len(links),'e2fsck':'passed',
          'sparse_roundtrip':'identical','device_tested':False,'authorized_to_flash':False,
          'outputs':{x.name:{'sha256':sha(x),'size':x.stat().st_size} for x in work.iterdir() if x.is_file()}}
    (work/'build.json').write_text(json.dumps(info,indent=2)+'\n');print('local build passed',work,raw.stat().st_size,sparse.stat().st_size,archive.stat().st_size,flush=True)


if __name__=='__main__':
    main()
