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
from elish04_real_fdt_test import make_tree
from probe_elish_r150_qmp_display import command, connect


V14 = c.BASE/'fastboot-stage0-early-v14-vly4rez1/Image-stage0-early10'


def run_case(out, root, base, env, name, image, tree, ext):
    work = root/name
    work.mkdir()
    dest = out/name
    dest.mkdir()
    serial = work/'serial.log'
    addr = f.ABL_FDT
    args = base+['-S', '-serial', f'file:{serial}']+f.loader(f.trampoline(work, addr), f.STUB, True)+f.loader(image, f.LOAD)+f.loader(ext, addr)
    with tempfile.TemporaryDirectory(prefix='elish-str-', dir='/tmp') as sd, (work/'qemu.log').open('xb') as qlog:
        endpoint = Path(sd)/'qmp'
        args += ['-qmp', f'unix:{endpoint},server=on,wait=off']
        proc = subprocess.Popen(list(map(str, args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
        try:
            with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as stream:
                json.loads(stream.readline())
                command(stream, 1, 'qmp_capabilities')
                command(stream, 2, 'cont')
                time.sleep(25)
                command(stream, 3, 'stop')
                regs = command(stream, 4, 'human-monitor-command', **{'command-line': 'info registers'})
                (dest/'registers.txt').write_text(regs)
                pc = int(re.search(r'PC=([0-9a-fA-F]+)', regs)[1], 16)
                f.snapshot(stream, 5, 0xA0000000, 128*1024*1024, work/'phys.bin')
                f.snapshot(stream, 6, 0xB0000000, 4*1024*1024, dest/'ramoops4m.bin')
                command(stream, 7, 'quit')
            proc.wait(timeout=8)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=8)
    data = (work/'phys.bin').read_bytes()
    strings = [s.decode('ascii') for s in re.findall(rb'[\x20-\x7e]{14,}', data)]
    interesting = [s for s in strings if any(k in s for k in (
        'ELISH04', 'Linux version', 'Machine model', 'Kernel command line', 'Error: invalid', 'panic', 'Call trace',
        'Kernel Offset', 'Memory:', 'Virtual kernel', 'Freeing unused kernel', 'Run /init', 'VFS:', 'ramoops', 'OF: reserved mem'))]
    seen, uniq = set(), []
    for s in interesting:
        if s not in seen:
            seen.add(s)
            uniq.append(s)
    (dest/'kernel-strings.txt').write_text('\n'.join(uniq)+'\n')
    result = {'case': name, 'pc': hex(pc), 'interesting_strings_count': len(uniq), 'strings': uniq[-60:]}
    print('CASE', name, 'PC', hex(pc), flush=True)
    for s in uniq[-35:]:
        print('  ', s[:240], flush=True)
    return result


def main():
    b.pin(V14, 'd7360a978494d4802c38754ccea0bcd858954367b6097c898879b3b1d4b475a3')
    b.pin(b.QEMU, b.QEMU_HASH)
    out = Path(tempfile.mkdtemp(prefix='offline-real-fdt-str-', dir=c.BASE))
    root = Path(tempfile.mkdtemp(prefix='c04-real-fdt-str.', dir=b.LAB))
    print('REPORT', out, flush=True)
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    env = {'HOME': str(root), 'TMPDIR': str(root), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C',
           'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu')}
    base = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg',
            '-cpu', 'cortex-a76', '-smp', '2', '-m', '8192', '-nodefaults', '-no-user-config', '-nic', 'none',
            '-display', 'none', '-monitor', 'none', '-no-reboot']
    cases = [
        ('real-marked-rm', make_tree(root/'m1.dtb', True, True), root/'m1.dtb'),
        ('real-unmarked-rm', make_tree(root/'m2.dtb', False, True), root/'m2.dtb'),
        ('real-marked-norm', make_tree(root/'m3.dtb', True, False), root/'m3.dtb'),
    ]
    res = [run_case(out, root, base, env, name, V14, data, ext) for name, data, ext in cases]
    (out/'summary.json').write_text(json.dumps(res, indent=2)+'\n')
    print('ALL DONE', out, flush=True)


if __name__ == '__main__':
    main()
