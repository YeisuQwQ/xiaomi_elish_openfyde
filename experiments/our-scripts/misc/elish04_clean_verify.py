import json
import os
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
from elish04_cable_verify import boot_parts, changes, overlay, stats
from probe_elish_r150_qmp_display import command, connect

DISK = b.LAB/'c04-test.l45uj1xt/compact/fictional-gpt.raw'
RUNTIME = c.BASE/'runtime-fdt-20261224-014723/runtime.dtb'


def read_e04(stream, ident, work):
    tmp = work/f'e04-{ident}.bin'
    if tmp.exists():
        tmp.unlink()
    command(stream, ident, 'pmemsave', val=0xB0000000, size=1048576, filename=str(tmp))
    raw = tmp.read_bytes()
    tmp.unlink()
    sig, start, size = struct.unpack('<III', raw[:12])
    if sig != 0x43474244 or size > 1048576 - 16:
        return ''
    if start > size:
        return ''
    return raw[12:12 + size].decode('ascii', 'replace')


def qemu_tree(src, dst):
    shutil.copyfile(src, dst)
    b.run(['fdtput', '-ts', dst, '/psci', 'method', 'hvc'])
    return dst


def case_run(out, base, env, name, image, dtb_file, dtb_bytes):
    dtb_file = qemu_tree(dtb_file, out/(name+'.qemu.dtb'))
    work = Path(tempfile.mkdtemp(prefix='c04-uefi.', dir=b.LAB))
    dest = out/name
    dest.mkdir()
    writable = overlay(work, DISK, 'internal.qcow2')
    serial = work/'serial.log'
    image_args = f.loader(image, f.LOAD)
    dtb_args = f.loader(dtb_file, f.ABL_FDT)
    stub_args = f.loader(f.trampoline(work, f.ABL_FDT), f.STUB, True)
    args = base+stub_args+image_args+dtb_args+[
        '-device', 'ich9-ahci,id=sata',
        '-drive', f'if=none,format=qcow2,id=internal,file={writable}',
        '-device', 'ide-hd,drive=internal,bus=sata.0',
        '-serial', f'file:{serial}']

    report_text = ''
    disk_stat = {}
    extents = []
    with tempfile.TemporaryDirectory(prefix='e04-clean-qmp-', dir='/tmp') as sd, (work/'qemu.log').open('xb') as qlog:
        endpoint = Path(sd)/'qmp'
        args += ['-qmp', f'unix:{endpoint},server=on,wait=off']
        (dest/'command.json').write_text(json.dumps(list(map(str, args)), indent=2) + '\n')
        proc = subprocess.Popen(list(map(str, args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
        try:
            with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as stream:
                b.require('QMP' in json.loads(stream.readline()), 'QMP greeting')
                command(stream, 1, 'qmp_capabilities')
                deadline = time.monotonic() + 90
                while time.monotonic() < deadline:
                    report_text = read_e04(stream, int(time.monotonic()*10) % 100000 + 100, work)
                    slog = serial.read_bytes() if serial.is_file() else b''
                    if 'E04 PID1 COMPLETE' in report_text:
                        time.sleep(2)
                        report_text = read_e04(stream, 999999, work)
                        break
                    if b'Kernel panic' in slog:
                        break
                    time.sleep(1.0)
                command(stream, 2, 'stop')
                disk_stat = stats(stream, 3, ['internal'])['internal']
                command(stream, 4, 'quit')
            b.require(proc.wait(timeout=10) == 0, 'QEMU did not exit cleanly')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
            for p in (serial, work/'qemu.log'):
                if p.is_file():
                    (dest/p.name).write_bytes(p.read_bytes())

    extents = changes(writable)
    (dest/'e04-console.log').write_text(report_text, encoding='utf-8')
    required = ['E04 LATE-INITCALL ok', 'E04 PID1 BEGIN root=ram', 'RAMMAP ', 'E04 FIRMWARE sqe=1 gmu=1 zap=1 csot=1',
                'E04 PID1 COMPLETE root_is_ram=1 no_block_mounts no_ash']
    missing = [x for x in required if x not in report_text]
    summary = {
        'case': name, 'passed': not missing, 'missing': missing,
        'disk_wr_bytes': disk_stat.get('wr_bytes'), 'disk_wr_operations': disk_stat.get('wr_operations'),
        'overlay_extents': len(extents),
        'report': report_text,
    }
    (dest/'result.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('CASE', name, 'PASS' if summary['passed'] else 'FAIL', 'wr_bytes=', disk_stat.get('wr_bytes'),
          'overlay_extents=', len(extents), flush=True)
    for line in report_text.splitlines():
        if line.startswith(('E04 ', 'DRM ', 'CONNECTOR ', 'INPUT SUMMARY')):
            print('  ' + line, flush=True)
    b.require(summary['passed'], f'{name} missing markers: {missing}; got: {report_text[:1500]}')
    b.require(disk_stat.get('wr_bytes') == 0 and disk_stat.get('wr_operations') == 0 and not extents, f'{name} disk written')
    return summary


def main():
    build_dir = Path(sys.argv[1]).resolve(strict=True)
    manifest = json.loads((build_dir/'manifest.json').read_text())
    image = build_dir/'Image-clean'
    hybrid = build_dir/'elish-csot-hybrid.dtb'
    pkg = build_dir/'elish04-clean-TEMP-ONLY.img'
    for p in (image, hybrid, pkg):
        b.pin(p, manifest['outputs'][p.name]['sha256'])
    b.pin(RUNTIME, '21ad682d0cfe43e56ea4c491017cc29a7b6ebcf78e63c1c5e36920e7468a211c')
    b.pin(b.QEMU, b.QEMU_HASH)
    b.require(DISK.is_file(), 'synthetic disk fixture missing')

    fields, kdt, rd = boot_parts(pkg.read_bytes())
    b.require(kdt == image.read_bytes(), 'package kernel payload mismatch')
    b.require(fields['cmdline'] == c.CMDLINE, 'cmdline field')

    out = Path(tempfile.mkdtemp(prefix='verify-clean-', dir=build_dir))
    root = Path(tempfile.mkdtemp(prefix='c04-clean-root.', dir=b.LAB))
    print('REPORT', out, flush=True)
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    env = {'HOME': str(root), 'TMPDIR': str(root), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C',
           'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu')}
    base = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg',
            '-cpu', 'cortex-a76', '-smp', '4', '-m', '8192', '-nodefaults', '-no-user-config', '-nic', 'none',
            '-display', 'none', '-monitor', 'none', '-no-reboot']

    results = [
        case_run(out, base, env, 'unmodified-runtime-dtb', image, RUNTIME, RUNTIME.read_bytes()),
        case_run(out, base, env, 'hybrid-csot-dtb', image, hybrid, hybrid.read_bytes()),
    ]
    (out/'verified.json').write_text(json.dumps({'package_sha256': b.sha(pkg), 'all_passed': True,
        'qemu_only_dtb_adjustment': '/psci/method set from smc to hvc to match QEMU EL2 PSCI handler; no DTB shipped for tablet',
        'synthetic_disk_writes_zero': True, 'real_hardware_tested': False, 'results': results}, indent=2) + '\n')
    print('ALL OFFLINE CHECKS PASSED', out, flush=True)


if __name__ == '__main__':
    main()
