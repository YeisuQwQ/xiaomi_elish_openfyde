import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
import elish04_fdt_replay as f

SRC = c.BASE/'runtime-fdt-20261224-014723/runtime.dtb'
V14 = c.BASE/'fastboot-stage0-early-v14-vly4rez1/Image-stage0-early10'


def make_tree(dst, marker=True, with_ramoops=True):
    shutil.copyfile(SRC, dst)
    if marker:
        b.run(['fdtput', '-ts', dst, '/', c.MARKER, c.VALUE])
    if with_ramoops:
        kids = b.run(['fdtget', '-l', dst, '/reserved-memory']).splitlines()
        node = '/reserved-memory/ramoops@b0000000'
        if 'ramoops@b0000000' not in kids:
            b.run(['fdtput', '-c', dst, node])
        b.run(['fdtput', '-ts', dst, node, 'compatible', 'ramoops'])
        b.run(['fdtput', '-tx', dst, node, 'reg', '0', 'b0000000', '0', '400000'])
        b.run(['fdtput', '-tx', dst, node, 'record-size', '0'])
        b.run(['fdtput', '-tx', dst, node, 'console-size', '200000'])
        b.run(['fdtput', '-tx', dst, node, 'pmsg-size', '200000'])
        b.run(['fdtput', '-tx', dst, node, 'ecc-size', '0'])
        b.run(['fdtput', dst, node, 'no-map'])
    return dst.read_bytes()


def main():
    b.pin(SRC, '21ad682d0cfe43e56ea4c491017cc29a7b6ebcf78e63c1c5e36920e7468a211c')
    b.pin(V14, 'd7360a978494d4802c38754ccea0bcd858954367b6097c898879b3b1d4b475a3')
    b.pin(b.QEMU, b.QEMU_HASH)
    out = Path(tempfile.mkdtemp(prefix='offline-real-fdt-', dir=c.BASE))
    root = Path(tempfile.mkdtemp(prefix='c04-real-fdt.', dir=b.LAB))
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
    results = [f.trial(out, root, base, env, name, V14, f.ABL_FDT, data, ext) for name, data, ext in cases]
    (out/'summary.json').write_text(json.dumps(results, indent=2)+'\n')
    print('DONE', out, flush=True)


if __name__ == '__main__':
    main()
