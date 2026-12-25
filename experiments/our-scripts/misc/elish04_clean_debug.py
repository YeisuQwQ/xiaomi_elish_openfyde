import json
import re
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
DTB = c.BASE/'runtime-fdt-20261224-014723/runtime.dtb'


def main():
    b.pin(IMAGE, 'f04da153a3839a474ddc4ec8ed86f7cf24d9f813b9c5839b956bcf1c895aad20')
    b.pin(DTB, '21ad682d0cfe43e56ea4c491017cc29a7b6ebcf78e63c1c5e36920e7468a211c')
    out = Path(tempfile.mkdtemp(prefix='clean-debug-', dir=BUILD_DIR))
    work = Path(tempfile.mkdtemp(prefix='c04-clean-dbg.', dir=b.LAB))
    print('OUT', out, flush=True)
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    env = {'HOME': str(work), 'TMPDIR': str(work), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C',
           'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu')}
    base = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg',
            '-cpu', 'cortex-a76', '-smp', '4', '-m', '8192', '-nodefaults', '-no-user-config', '-nic', 'none',
            '-display', 'none', '-monitor', 'none', '-no-reboot']
    serial = work/'serial.log'
    args = base + f.loader(f.trampoline(work, f.ABL_FDT), f.STUB, True) + f.loader(IMAGE, f.LOAD) + f.loader(DTB, f.ABL_FDT) + ['-serial', f'file:{serial}']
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
                    print(f't={4*(i+1)}s PC={pc}', flush=True)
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
    strings = [s.decode('ascii') for s in re.findall(rb'[\x20-\x7e]{10,}', data)]
    keys = ('Linux version', 'Machine model', 'Command line', 'Early memory', 'Zone ranges', 'Initmem', 'memory: ',
            'Virtual kernel', 'Memory:', 'OF: ', 'reserved mem', 'reserved-memory', 'Kernel panic', 'BUG:', 'Call trace',
            'Unable to', 'Out of memory', 'KASLR', 'relocat', 'bootmem', 'memblock', 'initcall', 'SMP', 'CPU1', 'e04mark')
    hits = []
    seen = set()
    for s in strings:
        if any(k.lower() in s.lower() for k in keys):
            if s not in seen:
                seen.add(s)
                hits.append(s)
    (out/'phys-strings.txt').write_text('\n'.join(hits) + '\n')
    print('Total matching strings:', len(hits), flush=True)
    for s in hits[-80:]:
        print(s[:230], flush=True)


if __name__ == '__main__':
    main()
