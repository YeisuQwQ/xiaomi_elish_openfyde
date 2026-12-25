import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
import elish04_fdt_replay as f
from probe_elish_r150_qmp_display import command, connect

BUILD_DIR = c.BASE/'clean-stage0-wp4bk749'
IMAGE = BUILD_DIR/'Image-clean'


def main():
    b.pin(IMAGE, 'f04da153a3839a474ddc4ec8ed86f7cf24d9f813b9c5839b956bcf1c895aad20')
    dtb = Path(tempfile.mkdtemp(prefix='hvc-dtb.', dir=b.LAB))/'runtime-hvc.dtb'
    shutil.copyfile(c.BASE/'runtime-fdt-20261224-014723/runtime.dtb', dtb)
    b.run(['fdtput', '-ts', dtb, '/psci', 'method', 'hvc'])

    out = Path(tempfile.mkdtemp(prefix='clean-debug-hvc-', dir=BUILD_DIR))
    work = Path(tempfile.mkdtemp(prefix='c04-clean-dbg.', dir=b.LAB))
    print('OUT', out, flush=True)
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    env = {'HOME': str(work), 'TMPDIR': str(work), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C',
           'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu')}
    base = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg',
            '-cpu', 'cortex-a76', '-smp', '4', '-m', '8192', '-nodefaults', '-no-user-config', '-nic', 'none',
            '-display', 'none', '-monitor', 'none', '-no-reboot']
    serial = work/'serial.log'
    args = base + f.loader(f.trampoline(work, f.ABL_FDT), f.STUB, True) + f.loader(IMAGE, f.LOAD) + f.loader(dtb, f.ABL_FDT) + ['-serial', f'file:{serial}']
    with tempfile.TemporaryDirectory(prefix='e04-dbg-', dir='/tmp') as sd, (out/'qemu.log').open('xb') as qlog:
        endpoint = Path(sd)/'qmp'
        args += ['-qmp', f'unix:{endpoint},server=on,wait=off']
        proc = subprocess.Popen(list(map(str, args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
        try:
            with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as stream:
                json.loads(stream.readline())
                command(stream, 1, 'qmp_capabilities')
                command(stream, 2, 'cont')
                for i in range(6):
                    time.sleep(4)
                    regs = command(stream, 10+i, 'human-monitor-command', **{'command-line': 'info registers'})
                    pc = re.search(r'PC=([0-9a-fA-F]+)', regs)[1]
                    e04 = f.snapshot(stream, 100+i, 0xB0000000, 4096, work/f'e04-{i}.bin')
                    print(f't={4*(i+1)}s PC={pc} e04_head={e04[:32].hex()}', flush=True)
                command(stream, 30, 'stop')
                regs = command(stream, 31, 'human-monitor-command', **{'command-line': 'info registers'})
                (out/'registers.txt').write_text(regs)
                f.snapshot(stream, 32, 0xA0000000, 160*1024*1024, work/'phys.bin')
                command(stream, 33, 'quit')
            proc.wait(timeout=10)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)

    data = (work/'phys.bin').read_bytes()
    pos = data.rfind(b'Linux version 7.3.0-elish-arm64+')
    print('Linux version offset:', hex(pos) if pos >= 0 else None, flush=True)
    idxs = [m.start() for m in re.finditer(rb'\x01[0-7]\[\s*\d+\.\d+\]', data)]
    if idxs:
        start, end = min(idxs), min(len(data), max(idxs) + 8000)
        raw = data[start:end]
        text = re.sub(rb'\x01[0-7]', b'\n', raw)
        text = re.sub(rb'\[\s*\d+\.\d+\]\s*', b'', text)
        clean = ''.join(chr(ch) if 32 <= ch < 127 or ch == 10 else ' ' for ch in text)
        clean = re.sub(r'[ \t]{2,}', ' ', clean)
        (out/'kmsg-clean.txt').write_text(clean)
        lines = [l.strip() for l in clean.splitlines() if l.strip()]
        print('Extracted kmsg lines:', len(lines), flush=True)
        for l in lines[-90:]:
            print(l[:230], flush=True)


if __name__ == '__main__':
    main()
