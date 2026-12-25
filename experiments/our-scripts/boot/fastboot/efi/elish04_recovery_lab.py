import hashlib
import json
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

import elish04_build as b
from run_elish_r150_display_probe import record


RELEASE = b.OUT/'build-hsdid__z'
SCRATCH = b.LAB/'c04-build.ips_8n65/tree'
DEST = b.TOOLS/'elish-r150-cable'
PAYLOAD = RELEASE/'payload.json'
PAYLOAD_SHA = '1fa5964975a6394ca7efac348ba72ff6f30dc3a4edf7e7d04a976222547434fa'
CHROME = 'opt/google/chrome/chrome'
CHECK = 'sbin/elish04-check'
ARGS = ('console=ttyAMA0,115200 rdinit=/init init=/elish04-no-disk-root root=/dev/ram0 rootfstype=ramfs ro '
        'panic=0 acpi=off loglevel=7')
SUCCESS = (
    'ELISH04-REC isolated RAM tree; uid=1000; socket denied; no graphical session',
    'Chromium 150.0.7871.208',
    'ELISH04-REC EXIT probe=chrome-version status=0 signal=0 timed=0',
    'immediate-load=12/12',
    'ELISH04-REC EXIT probe=libraries status=0 signal=0 timed=0',
    'ELISH04-REC DONE status=0',
)


def files(work):
    root = work/'tree'
    root.mkdir()
    (root/'tmp').mkdir(mode=0o1777)
    (root/'tmp').chmod(0o1777)
    info = json.loads(PAYLOAD.read_text())
    for name, item in sorted(info['files'].items()):
        if name not in (CHROME, CHECK) and not name.startswith(('lib64/', 'usr/lib64/')):
            continue
        source = SCRATCH/name
        b.require(source.resolve().is_relative_to(SCRATCH), name)
        b.pin(source, item['sha256'])
        target = root/name
        b.require(target.resolve().is_relative_to(root) and not target.exists(), name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        target.chmod(int(item['mode'], 8) & 0o755)
        b.pin(target, item['sha256'])
    for name, dest in sorted(info['links'].items()):
        if not name.startswith(('lib/', 'lib64/', 'usr/lib64/')):
            continue
        target = root/name
        b.require(target.resolve().is_relative_to(root) and not target.exists() and not target.is_symlink() and not Path(dest).is_absolute(), name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(dest)
        b.require(target.resolve(strict=True).is_relative_to(root) and target.is_file(), name)
    b.pin(root/CHROME, b.CHROME_HASH)
    b.pin(root/CHECK, info['files'][CHECK]['sha256'])
    return root


def emit_tar(root, dest):
    with tarfile.open(dest, 'x:gz', format=tarfile.USTAR_FORMAT, compresslevel=3) as out:
        for f in sorted(root.rglob('*')):
            name = str(f.relative_to(root))
            entry = out.gettarinfo(f, arcname=name)
            entry.uid = entry.gid = entry.mtime = 0
            entry.uname = entry.gname = ''
            b.require(entry.type in (tarfile.REGTYPE, tarfile.DIRTYPE, tarfile.SYMTYPE) and f.resolve().is_relative_to(root), name)
            if entry.isfile():
                with f.open('rb') as q:
                    out.addfile(entry, q)
            else:
                out.addfile(entry)
    with tarfile.open(dest, 'r:gz') as out:
        expected = {str(f.relative_to(root)) for f in root.rglob('*')}
        b.require(set(out.getnames()) == expected and len(out.getnames()) == len(expected), 'archive paths')
        for item in out:
            f = root/item.name
            b.require(item.uid == item.gid == 0 and item.mode == stat.S_IMODE(f.lstat().st_mode), item.name)
            if item.isfile():
                with out.extractfile(item) as src:
                    b.require(hashlib.file_digest(src, 'sha256').hexdigest()==b.sha(f), item.name)
            elif item.issym():
                b.require(item.linkname == os.readlink(f), item.name)
            else:
                b.require(item.isdir(), item.name)


def fixture(root, supervisor, dest):
    with dest.open('xb') as out:
        out.write(record(1, 'dev', 0o40755))
        out.write(record(2, 'dev/console', 0o20600, rdev=(5, 1)))
        out.write(record(3, 'init', 0o100755, supervisor.read_bytes()))
        out.write(record(4, 'payload', 0o40755))
        for ino, f in enumerate(sorted(root.rglob('*')), 5):
            name = 'payload/'+str(f.relative_to(root))
            b.require(f.lstat().st_mode & 0o170000 in (0o040000, 0o100000, 0o120000), name)
            if f.is_symlink():
                data = os.fsencode(os.readlink(f))
            else:
                data = f.read_bytes() if f.is_file() else b''
            out.write(record(ino, name, f.lstat().st_mode, data))
        out.write(record(0, 'TRAILER!!!', 0))


def run_vm(work, ramdisk):
    serial = work/'serial.log'
    env = {'HOME':str(work), 'TMPDIR':str(work), 'PATH':'/usr/bin:/bin', 'LC_ALL':'C',
           'LD_LIBRARY_PATH':str(b.PREFIX/'usr/lib/x86_64-linux-gnu'), 'QEMU_MODULE_DIR':str(b.PREFIX/'usr/lib/x86_64-linux-gnu/qemu')}
    args = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg,thread=multi',
            '-cpu', 'cortex-a76', '-m', '1536', '-smp', '2', '-nodefaults', '-no-user-config', '-nic', 'none',
            '-display', 'none', '-monitor', 'none', '-no-reboot', '-kernel', b.KERNEL, '-initrd', ramdisk,
            '-append', ARGS, '-serial', f'file:{serial}']
    (work/'command.json').write_text(json.dumps(list(map(str, args)), indent=2)+'\n')
    with (work/'qemu.log').open('xb') as log:
        proc = subprocess.Popen(list(map(str,args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+150
            while True:
                text=serial.read_text(errors='replace') if serial.is_file() else ''
                if any(x in text for x in ('ELISH04-REC DONE', 'Kernel panic')):
                    break
                b.require(proc.poll() is None and time.monotonic()<deadline, f'VM terminated or timed out: {text[-3000:]}')
                time.sleep(0.25)
            print('\n'.join(line for line in text.splitlines() if any(k in line for k in ('ELISH04-REC', 'Chromium', 'immediate-load='))), flush=True)
            b.require(all(x in text for x in SUCCESS) and 'ELISH04-REC STOP' not in text, f'RAM probe did not pass: {text[-2800:]}')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=5)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait()
    return serial


def main():
    b.require(os.geteuid()!=0 and SCRATCH.resolve(strict=True)==SCRATCH and DEST.resolve(strict=True)==DEST and
              shutil.disk_usage('/mnt/d').free>9*1024**3 and shutil.disk_usage('/mnt/e').free>5*1024**3, 'workspace or host reserve')
    b.pin(PAYLOAD, PAYLOAD_SHA)
    b.pin(b.KERNEL, b.KERNEL_HASH)
    b.pin(b.QEMU, b.QEMU_HASH)
    work=Path(tempfile.mkdtemp(prefix='c04-recovery.', dir=b.LAB))
    out=Path(tempfile.mkdtemp(prefix='ram-probe-', dir=DEST))
    print('WORK',work,'REPORT',out,flush=True)
    root=files(work)
    supervisor=work/'elish04-recovery-probe'
    b.run(['aarch64-linux-gnu-gcc','-static','-O2','-march=armv8.2-a+norcpc','-Wall','-Wextra','-Werror',
           '-D_FORTIFY_SOURCE=2','-fstack-protector-strong','-Wl,-z,relro,-z,now','-s',
           b.TOOLS/'elish04_recovery_probe.c','-o',supervisor], log=work/'compile.log')
    b.require(not b.elf_deps(supervisor), 'probe supervisor is not static')
    archive=work/'elish04-recovery-payload.tar.gz'
    emit_tar(root, archive)
    initial=work/'test.cpio'
    fixture(root, supervisor, initial)
    ramdisk=work/'test.cpio.zst'
    b.run(['zstd', '-q', '-T2', '-3', initial, '-o', ramdisk])
    serial=run_vm(work, ramdisk)
    names=(archive.name, supervisor.name, serial.name, 'command.json', 'qemu.log', 'compile.log')
    for name in names:
        shutil.copyfile(work/name, out/name)
        b.pin(out/name, b.sha(work/name))
    manifest={'scope':'cable recovery RAM probe only, no boot or flash image','real_hardware_tested':False,
              'test':{'cpu':'Cortex-A76 TCG', 'kernel_sha256':b.KERNEL_HASH, 'block_devices_attached':False,
                      'network_interface_attached':False, 'expected_markers':list(SUCCESS)},
              'required_real_device':'elish OrangeFox with executable /tmp tmpfs and existing enforcing policy',
              'outputs':{name:{'bytes':(out/name).stat().st_size,'sha256':b.sha(out/name)} for name in names}}
    (out/'verified.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Verified isolated RAM runtime:',out,flush=True)


if __name__=='__main__':
    main()
