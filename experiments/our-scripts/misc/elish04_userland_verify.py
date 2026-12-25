import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
import elish04_fdt_replay as f
from elish04_cable_verify import changes, overlay, stats
from probe_elish_r150_qmp_display import command, connect

DISK = b.LAB/'c04-test.l45uj1xt/compact/fictional-gpt.raw'


def main():
    root_summary = Path(sys.argv[1]).resolve(strict=True)
    s = json.loads((root_summary/'manifest.json').read_text())
    img = root_summary/'Image-userland-qemu'
    b.pin(img, s['qemu_image_sha256'])
    b.pin(b.QEMU, b.QEMU_HASH)
    hyd = Path(tempfile.mkdtemp(prefix='ul-hyd-', dir=c.BASE))
    qenv = {**os.environ, 'HOME': str(hyd), 'TMPDIR': str(hyd), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C',
            'LD_LIBRARY_PATH': str(b.PREFIX/'usr/lib/x86_64-linux-gnu'), 'QEMU_MODULE_DIR': str(b.PREFIX/'usr/lib/x86_64-linux-gnu/qemu')}
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    env = {'HOME': str(hyd), 'TMPDIR': str(hyd), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C',
           'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu')}
    vdtb = hyd/'qemu-virt.dtb'
    b.run([b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', f'virt,gic-version=3,dumpdtb={vdtb}',
           '-m', '2816', '-nodefaults', '-nic', 'none', '-serial', 'none'], env=env, timeout=60)

    work = Path(tempfile.mkdtemp(prefix='c04-uefi.', dir=b.LAB))
    dest = root_summary/'verify-qemu-virt'
    dest.mkdir(exist_ok=True)
    writable = overlay(work, DISK, 'internal.qcow2')
    serial = work/'serial.log'
    args = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg',
            '-cpu', 'cortex-a76', '-smp', '4', '-m', '8192', '-nodefaults', '-no-user-config', '-nic', 'none',
            '-display', 'none', '-monitor', 'none', '-no-reboot', '-S'] + \
            f.loader(f.trampoline(work, f.ABL_FDT), f.STUB, True) + f.loader(img, f.LOAD) + f.loader(hyd/'dummy.dtb', f.ABL_FDT) + [
        '-device', 'ich9-ahci,id=sata',
        '-drive', f'if=none,format=qcow2,id=internal,file={writable}',
        '-device', 'ide-hd,drive=internal,bus=sata.0',
        '-serial', f'file:{serial}',
    ]
    hyd_dummy = hyd/'dummy.dtb'
    shutil.copyfile(vdtb, hyd_dummy)

    report = []
    with tempfile.TemporaryDirectory(prefix='ul-v-', dir='/tmp') as sd, (work/'qemu.log').open('xb') as qlog:
        endpoint = Path(sd)/'qmp'
        args += ['-qmp', f'unix:{endpoint},server=on,wait=off']
        (dest/'command.json').write_text(json.dumps(list(map(str, args)), indent=2) + '\n')
        proc = subprocess.Popen(list(map(str, args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
        last_ram = ''
        exited = False
        ram = work/'e04.bin'
        try:
            with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as stream:
                json.loads(stream.readline())
                command(stream, 1, 'qmp_capabilities')
                command(stream, 2, 'cont')
                deadline = time.monotonic() + 150
                tick = 0
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        exited = True
                        break
                    time.sleep(0.5)
                    tick += 1
                    if tick % 4 == 0 or (serial.is_file() and b'REBOOT bootloader' in serial.read_bytes()):
                        try:
                            if ram.exists():
                                ram.unlink()
                            command(stream, 2000 + tick, 'pmemsave', val=0xB0000000, size=1048576, filename=str(ram))
                            raw = ram.read_bytes()
                            if raw[:4] == b'DBGC':
                                sig, start, size = struct.unpack('<III', raw[:12])
                                if size < 1048576 - 16:
                                    last_ram = raw[12:12+size].decode('ascii', 'replace')
                        except Exception:
                            pass
                        if 'U04 REBOOT bootloader' in last_ram or 'U04 STOP' in last_ram:
                            break
                if not exited:
                    grace = time.monotonic() + 12
                    while time.monotonic() < grace and proc.poll() is None:
                        time.sleep(0.2)
                    exited = proc.poll() is not None
                if not exited:
                    command(stream, 3, 'stop')
                    command(stream, 4, 'quit')
            proc.wait(timeout=15)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
            for p in (serial, work/'qemu.log'):
                if p.is_file():
                    (dest/p.name).write_bytes(p.read_bytes())

    (dest/'report.log').write_text(last_ram)
    lines = last_ram.splitlines()
    print('exited=', exited, 'report lines=', len(lines), flush=True)
    for l in lines:
        print(l[:300], flush=True)
    serialtext = serial.read_text(errors='replace') if serial.exists() else ''
    (dest/'summary.json').write_text(json.dumps({'exited': exited, 'report_tail': lines[-20:]}, indent=2) + '\n')
    b.require(exited, 'QEMU did not exit after new U04 init reboot')
    b.require('U04 NO-ASH DIAGNOSTIC BEGIN' in last_ram, 'new init did not start')
    print('VERIFY DONE', root_summary, flush=True)


if __name__ == '__main__':
    main()
