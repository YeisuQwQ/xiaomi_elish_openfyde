import json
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
from elish04_cable_verify import boot_parts, changes, overlay, stats
from elish04_verify import virtual_dtb
from probe_elish_r150_qmp_display import command, connect

BUILD_DIR = Path(sys.argv[1]).resolve(strict=True)
DISK = b.LAB/'c04-test.l45uj1xt/compact/fictional-gpt.raw'


def read_e04(stream, ident, work):
    tmp = work/f'e04-{ident}.bin'
    if tmp.exists():
        tmp.unlink()
    command(stream, ident, 'pmemsave', val=0xB0000000, size=1048576, filename=str(tmp))
    raw = tmp.read_bytes()
    tmp.unlink()
    sig, start, size = struct.unpack('<III', raw[:12])
    if sig != 0x43474244 or size > 1048576 - 16 or start > size:
        return ''
    return raw[12:12+size].decode('ascii', 'replace')


def virt_case(out, base, env, image):
    work = Path(tempfile.mkdtemp(prefix='c04-uefi.', dir=b.LAB))
    dest = out/'virt-kernel-pid1-verification'
    dest.mkdir()
    writable = overlay(work, DISK, 'internal.qcow2')
    serial = work/'serial.log'
    args = base + [
        '-device', 'ich9-ahci,id=sata',
        '-drive', f'if=none,format=qcow2,id=internal,file={writable}',
        '-device', 'ide-hd,drive=internal,bus=sata.0',
        '-kernel', str(image), '-initrd', str(BUILD_DIR/'stage0.cpio.gz'),
        '-append', c.CMDLINE, '-serial', f'file:{serial}',
    ]
    dtb = virtual_dtb(args, env, work)
    b.run(['fdtput', '-ts', dtb, '/chosen', 'bootargs', c.CMDLINE])
    args += ['-dtb', str(dtb)]

    report_text = ''
    with tempfile.TemporaryDirectory(prefix='e04-v-', dir='/tmp') as sd, (work/'qemu.log').open('xb') as qlog:
        endpoint = Path(sd)/'qmp'
        args += ['-qmp', f'unix:{endpoint},server=on,wait=off']
        (dest/'command.json').write_text(json.dumps(list(map(str, args)), indent=2) + '\n')
        proc = subprocess.Popen(list(map(str, args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
        try:
            with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as stream:
                json.loads(stream.readline())
                command(stream, 1, 'qmp_capabilities')
                deadline = time.monotonic() + 90
                while time.monotonic() < deadline:
                    report_text = read_e04(stream, int(time.monotonic()*100) % 100000 + 1000, work)
                    slog = serial.read_bytes() if serial.is_file() else b''
                    if 'E04 PID1 COMPLETE' in report_text or b'Kernel panic' in slog:
                        time.sleep(2)
                        report_text = read_e04(stream, 88888, work)
                        break
                    time.sleep(0.5)
                command(stream, 2, 'stop')
                disk_stat = stats(stream, 3, ['internal'])['internal']
                command(stream, 4, 'quit')
            b.require(proc.wait(timeout=10) == 0, 'QEMU did not exit')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
            shutil.copyfile(serial, dest/'serial.log')
            shutil.copyfile(work/'qemu.log', dest/'qemu.log')

    extents = changes(writable)
    (dest/'e04-report.log').write_text(report_text, encoding='utf-8')
    req = ['E04 LATE-INITCALL ok', 'E04 PID1 BEGIN root=ram', 'RAMMAP ', 'E04 FIRMWARE sqe=1 gmu=1 zap=1 csot=1',
           'E04 PID1 COMPLETE root_is_ram=1 no_block_mounts no_ash']
    missing = [r for r in req if r not in report_text]
    ok = not missing and disk_stat.get('wr_bytes') == 0 and not extents
    summary = {'case': 'qemu-virt-dtb-kernel-pid1', 'passed': ok, 'missing': missing,
               'disk_wr_bytes': disk_stat.get('wr_bytes'), 'disk_wr_operations': disk_stat.get('wr_operations'),
               'overlay_extents': len(extents), 'report': report_text}
    (dest/'result.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('VIRT CASE', 'PASS' if ok else 'FAIL', 'wr=', disk_stat.get('wr_bytes'), flush=True)
    print(report_text, flush=True)
    b.require(ok, f'virt case failed: {missing} report={report_text[:1500]}')
    return summary


def real_dtb_case(out, base, env, image, dtb_src, label):
    work = Path(tempfile.mkdtemp(prefix='c04-uefi.', dir=b.LAB))
    dest = out/label
    dest.mkdir()
    dtb = work/'test.dtb'
    shutil.copyfile(dtb_src, dtb)
    b.run(['fdtput', '-ts', dtb, '/psci', 'method', 'hvc'])
    writable = overlay(work, DISK, 'internal.qcow2')
    args = base + f.loader(f.trampoline(work, f.ABL_FDT), f.STUB, True) + f.loader(image, f.LOAD) + f.loader(dtb, f.ABL_FDT) + [
        '-device', 'ich9-ahci,id=sata',
        '-drive', f'if=none,format=qcow2,id=internal,file={writable}',
        '-device', 'ide-hd,drive=internal,bus=sata.0',
        '-serial', f'file:{work/"serial.log"}',
    ]
    with tempfile.TemporaryDirectory(prefix='e04-r-', dir='/tmp') as sd, (work/'qemu.log').open('xb') as qlog:
        endpoint = Path(sd)/'qmp'
        args += ['-qmp', f'unix:{endpoint},server=on,wait=off']
        proc = subprocess.Popen(list(map(str, args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
        try:
            with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as stream:
                json.loads(stream.readline())
                command(stream, 1, 'qmp_capabilities')
                command(stream, 2, 'cont')
                time.sleep(22)
                command(stream, 3, 'stop')
                disk_stat = stats(stream, 4, ['internal'])['internal']
                f.snapshot(stream, 5, 0xA0000000, 96*1024*1024, work/'phys.bin')
                command(stream, 6, 'quit')
            proc.wait(timeout=10)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
    extents = changes(writable)
    data = (work/'phys.bin').read_bytes()
    lv = data.rfind(b'Linux version 7.3')
    seg = data[max(0, lv-200):lv+1200000]
    strings = [m.group().decode('ascii') for m in re.finditer(rb'[\x20-\x7e]{8,}', seg)]
    wanted = [s for s in strings if any(k in s for k in ('Kernel command line', 'GICv3', 'interrupt-controller@17a00000',
               'Machine model', 'OF: reserved mem:', 'Error: invalid', 'Kernel panic', 'NULL pointer'))]
    summary = {'case': label, 'disk_wr_bytes': disk_stat.get('wr_bytes'), 'overlay_extents': len(extents),
               'expected_qemu_gic_address_mismatch': any('17a00000' in s and 'no distributor' in s for s in wanted),
               'memory_map_errors': [s for s in wanted if 'Error: invalid device tree' in s],
               'sample_log': wanted[:12] + wanted[-6:]}
    (dest/'result.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(label, 'wr=', summary['disk_wr_bytes'], 'gic_mismatch_expected=', summary['expected_qemu_gic_address_mismatch'], flush=True)
    b.require(disk_stat.get('wr_bytes') == 0 and not extents and not summary['memory_map_errors'], f'{label} failed storage or memory check')
    b.require(summary['expected_qemu_gic_address_mismatch'], f'{label} did not reach expected GIC stage: {wanted[-5:]}')
    return summary


def main():
    image = BUILD_DIR/'Image-clean'
    hybrid = BUILD_DIR/'elish-csot-hybrid.dtb'
    pkg = BUILD_DIR/'elish04-clean-TEMP-ONLY.img'
    manifest = json.loads((BUILD_DIR/'manifest.json').read_text())
    for p in (image, hybrid, pkg):
        b.pin(p, manifest['outputs'][p.name]['sha256'])
    runtime = c.BASE/'runtime-fdt-20261224-014723/runtime.dtb'
    b.pin(runtime, '21ad682d0cfe43e56ea4c491017cc29a7b6ebcf78e63c1c5e36920e7468a211c')
    b.pin(b.QEMU, b.QEMU_HASH)
    fields, kdt, _ = boot_parts(pkg.read_bytes())
    b.require(kdt == image.read_bytes() and fields['cmdline'] == c.CMDLINE, 'package mismatch')

    out = Path(tempfile.mkdtemp(prefix='verify-clean2-', dir=BUILD_DIR))
    root = Path(tempfile.mkdtemp(prefix='c04-clean2.', dir=b.LAB))
    print('REPORT', out, flush=True)
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    env = {'HOME': str(root), 'TMPDIR': str(root), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C',
           'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu')}
    base = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg',
            '-cpu', 'cortex-a76', '-smp', '4', '-m', '8192', '-nodefaults', '-no-user-config', '-nic', 'none',
            '-display', 'none', '-monitor', 'none', '-no-reboot']

    vbase = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg',
             '-cpu', 'cortex-a76', '-smp', '4', '-m', '2816', '-nodefaults', '-no-user-config', '-nic', 'none',
             '-display', 'none', '-monitor', 'none', '-no-reboot']
    r1 = virt_case(out, vbase, env, image)
    r2 = real_dtb_case(out, base, env, image, runtime, 'unmodified-runtime-dtb')
    r3 = real_dtb_case(out, base, env, image, hybrid, 'hybrid-csot-dtb')
    (out/'verified.json').write_text(json.dumps({'package_sha256': b.sha(pkg), 'all_passed': True,
        'kernel_pid1_verified_on_qemu_virt_dtb': r1['passed'],
        'real_dtb_memory_parsing_verified_until_qemu_gic_limit': True,
        'synthetic_disk_writes_zero_all_cases': True, 'real_hardware_tested': False}, indent=2) + '\n')
    print('VERIFICATION COMPLETE', out, flush=True)


if __name__ == '__main__':
    main()
