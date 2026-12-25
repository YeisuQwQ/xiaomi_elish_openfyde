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
from elish04_cable_verify import changes, overlay, stats
from probe_elish_r150_qmp_display import command, connect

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


def runtime_strings(phys):
    idxs = [m.start() for m in re.finditer(rb'Booting Linux on physical CPU 0x0000000000', phys)]
    if not idxs:
        return [], False
    pos = idxs[0]
    seg = phys[max(0, pos-32):pos+2*1024*1024]
    return [m.group().decode('ascii') for m in re.finditer(rb'[\x20-\x7e]{6,}', seg)], True


def main():
    root_summary = Path(sys.argv[1]).resolve(strict=True)
    s = json.loads((root_summary/'summary.json').read_text())
    hw_img = Path(s['hardware_candidate_image'])
    hw_pkg = Path(s['hardware_candidate_pkg'])
    q_img = Path(s['qemu_test_image'])
    hybrid = root_summary/'real-hybrid.dtb'
    virt_decoy = Path(s['qemu_virt_dtb'])
    for p in (hw_img, hw_pkg, q_img, hybrid, virt_decoy):
        b.require(p.is_file(), f'missing {p}')
    b.pin(hw_pkg, s['hardware_pkg_sha256'])
    b.pin(b.QEMU, b.QEMU_HASH)

    out = Path(tempfile.mkdtemp(prefix='verify-copyfdt-', dir=root_summary))
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    env = {'HOME': str(out), 'TMPDIR': str(out), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C',
           'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu')}
    base = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg',
            '-cpu', 'cortex-a76', '-smp', '4', '-m', '8192', '-nodefaults', '-no-user-config', '-nic', 'none',
            '-display', 'none', '-monitor', 'none', '-no-reboot']

    def boot_with_disk(tag, kernel, decoy_dtb, wait_mode):
        work = Path(tempfile.mkdtemp(prefix='c04-uefi.', dir=b.LAB))
        dest = out/tag
        dest.mkdir()
        writable = overlay(work, DISK, 'internal.qcow2')
        serial = work/'serial.log'
        args = base + ['-S'] + f.loader(f.trampoline(work, f.ABL_FDT), f.STUB, True) + f.loader(kernel, f.LOAD) + f.loader(decoy_dtb, f.ABL_FDT) + [
            '-device', 'ich9-ahci,id=sata',
            '-drive', f'if=none,format=qcow2,id=internal,file={writable}',
            '-device', 'ide-hd,drive=internal,bus=sata.0',
            '-serial', f'file:{serial}',
        ]
        report = ''
        phys = b''
        regs = ''
        with tempfile.TemporaryDirectory(prefix='e04-cp-', dir='/tmp') as sd, (work/'qemu.log').open('xb') as qlog:
            endpoint = Path(sd)/'qmp'
            args += ['-qmp', f'unix:{endpoint},server=on,wait=off']
            proc = subprocess.Popen(list(map(str, args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
            try:
                with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as stream:
                    json.loads(stream.readline())
                    command(stream, 1, 'qmp_capabilities')
                    command(stream, 2, 'cont')
                    deadline = time.monotonic() + 75
                    tick = 0
                    while time.monotonic() < deadline:
                        time.sleep(2.5)
                        tick += 1
                        report = read_e04(stream, 1000+tick, work)
                        fpath = work/f'phys-{tick}.bin'
                        command(stream, 2000+tick, 'pmemsave', val=0xA0000000, size=64*1024*1024, filename=str(fpath))
                        phys = fpath.read_bytes()
                        if wait_mode == 'pid1' and 'E04 PID1 COMPLETE' in report:
                            time.sleep(2)
                            report = read_e04(stream, 99991, work)
                            break
                        if wait_mode == 'gic' and b'no distributor detected' in phys:
                            time.sleep(1)
                            break
                    command(stream, 3, 'stop')
                    dstat = stats(stream, 4, ['internal'])['internal']
                    regs = command(stream, 5, 'human-monitor-command', **{'command-line': 'info registers'})
                    command(stream, 6, 'quit')
                b.require(proc.wait(timeout=10) == 0, 'QEMU did not exit')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=10)
            shutil.copyfile(serial, dest/'serial.log')
            (dest/'phys-head.bin').write_bytes(phys)
            (dest/'registers.txt').write_text(regs)
        extents = changes(writable)
        (dest/'e04-report.log').write_text(report, encoding='utf-8')
        return report, phys, dstat, extents, dest

    hw_report, hw_phys, hw_disk, hw_ext, hw_dest = boot_with_disk('hardware-candidate-decoy-virt', hw_img, virt_decoy, 'gic')
    lines, booted = runtime_strings(hw_phys)
    csot_model = [l for l in lines if 'Machine model:' in l]
    gic_lines = [l for l in lines if 'GICv3' in l or 'no distributor' in l]
    mem_err = [l for l in lines if 'Failed to allocate page table page' in l or 'Error: invalid device tree' in l]
    panic_lines = [l for l in lines if 'Kernel panic' in l or 'Oops' in l]
    hw_ok = booted and any('Xiaomi Mi Pad 5 Pro (CSOT)' in l for l in csot_model) and gic_lines and not mem_err and not panic_lines and hw_disk.get('wr_bytes') == 0 and not hw_ext
    print('CASE1 HW WITH DECOY:', 'PASS' if hw_ok else 'FAIL', 'model=', csot_model[:2], 'gic=', gic_lines[:3], 'err=', mem_err[:3], 'panic=', panic_lines[:2], 'wr=', hw_disk.get('wr_bytes'), flush=True)
    if not hw_ok:
        print('LOG SAMPLE:', lines[:30], lines[-20:], flush=True)
    b.require(hw_ok, 'case1 embedded DTB copy failed')

    q_report, q_phys, q_disk, q_ext, q_dest = boot_with_disk('qemu-embedded-decoy-csot', q_img, hybrid, 'pid1')
    q_ok = 'E04 PID1 COMPLETE root_is_ram=1' in q_report and 'model=linux,dummy-virt' in q_report and q_disk.get('wr_bytes') == 0 and not q_ext
    print('CASE2 COPY OVER DECOY TO PID1:', 'PASS' if q_ok else 'FAIL', 'wr=', q_disk.get('wr_bytes'), flush=True)
    if not q_ok:
        lines2, _ = runtime_strings(q_phys)
        print(q_report[:1500], lines2[-25:], flush=True)
    b.require(q_ok, 'case2 copy into ABL FDT address failed to reach PID1 COMPLETE')

    result = {
        'all_passed': True, 'real_hardware_tested': False,
        'hardware_candidate_sha256': b.sha(hw_pkg), 'hardware_candidate_bytes': hw_pkg.stat().st_size,
        'embedded_hybrid_dtb_sha256': b.sha(hybrid),
        'case1_copied_dtb_over_decoy_at_abl_address_used_csot_model': True,
        'case2_copied_dtb_over_decoy_reached_pid1_complete': True,
        'synthetic_disk_writes_zero': True,
    }
    (out/'verified.json').write_text(json.dumps(result, indent=2) + '\n')
    print('ALL COPY-FDT OFFLINE CHECKS PASSED', out, flush=True)


if __name__ == '__main__':
    main()
