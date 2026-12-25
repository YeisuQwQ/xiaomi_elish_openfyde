import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from threading import Event, Thread

import elish04_build as b
import elish04_efi_media as m
from elish04_efi_verify import BASELINE, PASSED, RAMLOG, RAMSIZE, changes, make_args, overlay, stats, wait
from probe_elish_r150_qmp_display import command, connect


BOOT_PREFIX = 'ELISH04-PARENT'
PROJECT_CFG = b.TOOLS/'elish-r150-recovery-20261221-222707-884/evidence/esp-EFI_BOOT_grub.cfg'
PROJECT_CFG_SHA = '7ad3be942ba51057cdf4488cab5f600401e68a30e097a0a2b136eaa202c8055d'


def line(serial, text):
    serial.sendall(text.encode('ascii') + b'\r')


def drain(tty, finished):
    while not finished.is_set():
        try:
            if not tty.recv(65536):
                return
        except TimeoutError:
            continue
        except OSError:
            return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('fixture', type=Path)
    parser.add_argument('--method', choices=('chain', 'config'), default='config')
    options = parser.parse_args()
    m.inputs()
    image = options.fixture.resolve(strict=True)
    b.require(image.is_file() and image.parent.parent == b.LAB and image.parent.name.startswith('c04-uefi.'), image)
    b.require(image.stat().st_size == m.NSECT*512, image)
    fixture_hash = b.sha(image)
    work = Path(tempfile.mkdtemp(prefix='c04-uefi.', dir=b.LAB))
    out = Path(tempfile.mkdtemp(prefix='chain-', dir=m.BASE))
    print('REPORT', out, flush=True)
    print('LAB', work, flush=True)
    tree = work/'parent-tree'
    (tree/'EFI/BOOT').mkdir(parents=True)
    shutil.copyfile(m.PARENT, tree/'EFI/BOOT/BOOTAA64.EFI')
    b.pin(tree/'EFI/BOOT/BOOTAA64.EFI', m.PARENT_SHA)
    b.pin(PROJECT_CFG, PROJECT_CFG_SHA)
    shutil.copyfile(PROJECT_CFG, tree/'EFI/BOOT/grub.cfg')
    parent = m.disk(work, tree, filename='project-grub-fixture.img', serial='E1051223')
    parent.chmod(0o400)
    internal = overlay(work, BASELINE, 'internal.qcow2')
    external = overlay(work, image, 'removable.qcow2')
    project = overlay(work, parent, 'project-grub.qcow2')
    code = work/'code.fd'
    vars_file = work/'vars.fd'
    for dest, src in [(code, m.FIRMWARE/'AAVMF_CODE.fd'), (vars_file, m.FIRMWARE/'AAVMF_VARS.fd')]:
        shutil.copyfile(src, dest)
        b.pin(dest, b.sha(src))
    vars_before = b.sha(vars_file)
    args = make_args(work, code, vars_file, external, internal)
    args[args.index('usb-storage,drive=removable,bus=usb.0,port=1,bootindex=1')] = 'usb-storage,drive=removable,bus=usb.0,port=1,bootindex=2'
    args += ['-drive', f'if=none,id=project,format=qcow2,file={project}', '-device', 'virtio-blk-pci,id=project-boot,drive=project,bootindex=1']
    env={'HOME':str(work), 'TMPDIR':str(work), 'PATH':'/usr/bin:/bin', 'LC_ALL':'C',
         'LD_LIBRARY_PATH':str(b.PREFIX/'usr/lib/x86_64-linux-gnu'), 'QEMU_MODULE_DIR':str(b.PREFIX/'usr/lib/x86_64-linux-gnu/qemu')}
    trace = work/'serial.log'
    ramlog = work/'ramoops.bin'
    flow = [f'search --no-floppy --fs-uuid --set=elish_usb {m.FAT_UUID}',
            f'echo "{BOOT_PREFIX}-VOLUME=$elish_usb"',
            (f'if [ -f "($elish_usb)/ELISH04/{m.MARKER}" ]; then if chainloader "($elish_usb)/EFI/BOOT/BOOTAA64.EFI"; then echo "{BOOT_PREFIX}-CHAIN-READY"; boot; fi; fi'
             if options.method=='chain' else f'if [ -f "($elish_usb)/ELISH04/{m.MARKER}" ]; then echo "{BOOT_PREFIX}-CONFIG-READY"; configfile "($elish_usb)/ELISH04/boot-direct.cfg"; fi')]
    (out/'tested-grub-commands.txt').write_text('\n'.join(flow)+'\n', encoding='ascii')
    b.run([m.BIN/'grub-script-check', out/'tested-grub-commands.txt'])
    with tempfile.TemporaryDirectory(prefix='e04-chain-', dir='/tmp') as directory, (out/'qemu.log').open('xb') as log:
        addr = Path(directory)
        args += ['-chardev',f'socket,id=tty,path={addr}/tty,server=on,wait=off,logfile={trace}', '-serial','chardev:tty',
                 '-qmp',f'unix:{addr}/qmp,server=on,wait=off']
        (out/'command.json').write_text(json.dumps(list(map(str,args)), indent=2)+'\n')
        proc = subprocess.Popen(list(map(str,args)), env=env, cwd=work, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        finished=Event()
        reader=None
        try:
            with connect(proc, addr/'tty') as tty, connect(proc, addr/'qmp') as sock, sock.makefile('rwb', buffering=0) as qmp:
                tty.settimeout(0.5)
                reader=Thread(target=drain, args=(tty,finished), daemon=True)
                reader.start()
                b.require('QMP' in json.loads(qmp.readline()), 'QMP greeting')
                command(qmp, 1, 'qmp_capabilities')
                menu=wait(proc,trace,lambda d: b'Windows 11' in d and b'Switch Slot & Reboot to Android' in d,120)
                b.require(b'GRUB' in menu and b'ELISH04-EFI BEGIN' not in menu,'not the project menu')
                tty.sendall(b'c')
                wait(proc,trace,lambda d: b'grub> ' in d,8)
                line(tty, flow[0])
                line(tty, flow[1])
                observed=wait(proc,trace,lambda d: re.search(rb'ELISH04-PARENT-VOLUME=hd[0-9]+,gpt1\b',d) is not None,15)
                name=re.search(rb'ELISH04-PARENT-VOLUME=(hd[0-9]+,gpt1)\b',observed)[1].decode('ascii')
                print('Project GRUB resolved external volume:', name, flush=True)
                line(tty, flow[2])
                data=wait(proc,trace,lambda d: any(x in d for x in (b'ELISH04 READY', b'ELISH04-EFI STOP', b'Kernel panic', b'Synchronous Exception')),180)
                b.require(f'ELISH04-PARENT-{options.method.upper()}-READY'.encode() in data and b'ELISH04-EFI VERIFIED' in data
                          and b'ELISH04 BEGIN root=ram' in data and all(('ELISH04 '+x).encode() in data for x in PASSED)
                          and b'root=PARTLABEL=linux' not in data and b'Mounted root (ext4 filesystem)' not in data,
                          f'project GRUB {options.method} did not reach RAM diagnostic: {data[-600:]!r}')
                command(qmp, 2, 'stop')
                block_stats = stats(qmp, 3, ['internal', 'removable', 'project'])
                command(qmp, 4, 'pmemsave', val=RAMLOG, size=RAMSIZE, filename=str(ramlog))
                command(qmp, 5, 'quit')
            b.require(proc.wait(timeout=12)==0, 'QEMU did not stop normally')
        finally:
            finished.set()
            if reader is not None:
                reader.join(2)
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=10)
                except subprocess.TimeoutExpired: proc.kill();proc.wait()
            if trace.is_file():
                shutil.copyfile(trace, out/'serial.log')
    extents={key:changes(f) for key, f in [('internal',internal),('removable',external),('project',project)]}
    b.require(all(not extents[key] and row['wr_bytes']==0 and row['wr_operations']==0 and row['unmap_operations']==0
                  for key,row in block_stats.items()),'unexpected disk writes')
    diag=[line.split('ELISH04 ',1)[1].strip() for line in trace.read_text(errors='replace').splitlines() if 'ELISH04 ' in line]
    buf=ramlog.read_bytes()
    b.require(diag and all(('ELISH04 '+x).encode() in buf for x in diag), 'incomplete ramoops')
    b.pin(image, fixture_hash)
    result={'case':'project-grub-'+options.method,'project_grub_sha256':m.PARENT_SHA,'vm_usb_sha256':fixture_hash,
            'project_cfg_present_sha256':PROJECT_CFG_SHA,
            'chain_device':name,'uefi_vars_changed':b.sha(vars_file)!=vars_before,'real_hardware':False,
            'block_stats':block_stats,'overlay_extents':extents,'diagnostic':diag,'ramoops_all':True,'ash_verified':False}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(f'Project GRUB {options.method} to verified RAM diagnostic passed; all three disks: 0 bytes written', flush=True)


if __name__ == '__main__':
    main()
