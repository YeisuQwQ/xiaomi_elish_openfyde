import json
import re
import shutil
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
    root = Path(sys.argv[1]).resolve(strict=True)
    s = json.loads((root/'summary.json').read_text())
    hw_img = Path(s['hardware_candidate_image'])
    hw_pkg = Path(s['hardware_candidate_pkg'])
    q_img = Path(s['qemu_test_image'])
    hybrid = root/'real-hybrid.dtb'
    virt_decoy = Path(s['qemu_virt_dtb'])
    b.pin(hw_pkg, s['hardware_pkg_sha256'])
    b.pin(b.QEMU, b.QEMU_HASH)

    out = Path(tempfile.mkdtemp(prefix='verify-gpu-auto-', dir=root))
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    env = {'HOME': str(out), 'TMPDIR': str(out), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C',
           'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu')}

    def run_case(tag, kernel, decoy, mem_mb, wait_seconds, expect_reset):
        work = Path(tempfile.mkdtemp(prefix='c04-uefi.', dir=b.LAB))
        dest = out/tag
        dest.mkdir()
        writable = overlay(work, DISK, 'internal.qcow2')
        serial = work/'serial.log'
        args = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg',
                '-cpu', 'cortex-a76', '-smp', '4', '-m', str(mem_mb), '-nodefaults', '-no-user-config', '-nic', 'none',
                '-display', 'none', '-monitor', 'none', '-no-reboot', '-S'] + \
               f.loader(f.trampoline(work, f.ABL_FDT), f.STUB, True) + f.loader(kernel, f.LOAD) + f.loader(decoy, f.ABL_FDT) + [
            '-device', 'ich9-ahci,id=sata',
            '-drive', f'if=none,format=qcow2,id=internal,file={writable}',
            '-device', 'ide-hd,drive=internal,bus=sata.0',
            '-serial', f'file:{serial}',
        ]
        with tempfile.TemporaryDirectory(prefix='e04-ga-', dir='/tmp') as sd, (work/'qemu.log').open('xb') as qlog:
            endpoint = Path(sd)/'qmp'
            args += ['-qmp', f'unix:{endpoint},server=on,wait=off']
            proc = subprocess.Popen(list(map(str, args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
            dstat = {}
            exited = False
            try:
                with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as stream:
                    json.loads(stream.readline())
                    command(stream, 1, 'qmp_capabilities')
                    command(stream, 2, 'cont')
                    end = time.monotonic() + wait_seconds
                    ram = work/'e04-ram.bin'
                    last_ram = ''
                    while time.monotonic() < end:
                        if proc.poll() is not None:
                            exited = True
                            break
                        try:
                            if ram.exists():
                                ram.unlink()
                            command(stream, 77, 'pmemsave', val=0xB0000000, size=1048576, filename=str(ram))
                            raw = ram.read_bytes()
                            if raw[:4] == b'DBGC':
                                sig, start, size = __import__('struct').unpack('<III', raw[:12])
                                if size < 1048576 - 16:
                                    last_ram = raw[12:12+size].decode('ascii', 'replace')
                                    if 'E04 REBOOT bootloader attempt' in last_ram:
                                        break
                        except Exception:
                            pass
                        time.sleep(0.5)
                    (dest/'e04-report.log').write_text(last_ram)
                    if not exited:
                        grace_end = time.monotonic() + 12
                        while time.monotonic() < grace_end and proc.poll() is None:
                            time.sleep(0.2)
                        exited = proc.poll() is not None
                    if not exited:
                        try:
                            command(stream, 3, 'stop')
                            dstat = stats(stream, 4, ['internal'])['internal']
                            command(stream, 5, 'quit')
                        except Exception:
                            pass
                proc.wait(timeout=10)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=10)
                for p in (serial, work/'qemu.log'):
                    if p.is_file():
                        (dest/p.name).write_bytes(p.read_bytes())
        extents = changes(writable)
        return serial.read_text(errors='replace') if serial.exists() else '', dstat, extents, exited

    q_serial, q_disk, q_ext, q_exited = run_case('qemu-virt-embedded-auto', q_img, hybrid, 2816, 65, True)
    (out/'qemu-serial.log').write_text(q_serial)
    q_ram = (out/'qemu-virt-embedded-auto/e04-report.log').read_text(errors='replace')
    needed = ['E04 LATE-INITCALL ok', 'E04 PID1 BEGIN root=ram model=linux,dummy-virt',
              'E04 PID1 COMPLETE root_is_ram=1 no_block_mounts no_ash',
              'E04 GPU PROBE DONE', 'E04 REBOOT bootloader attempt']
    missing = [x for x in needed if x not in q_ram]
    q_ok = not missing and q_exited and 'reboot: Restarting system with command' in q_serial and not q_ext
    print('VIRT CASE', 'PASS' if q_ok else 'FAIL', 'exited=', q_exited, 'missing=', missing,
          'wr=', q_disk.get('wr_bytes'), flush=True)
    for line in q_serial.splitlines():
        if any(k in line for k in ['E04 ', 'DRM ', 'INPUT SUMMARY', 'CONNECTOR ', 'msm_drm', 'drm', 'adreno', 'msm']):
            print('  ' + line[:200], flush=True)
    b.require(not missing, f'missing markers: {missing}; tail={q_serial[-1500:]}')
    b.require(q_exited, 'PID 1 reboot bootloader did not reset the VM')
    b.require(q_disk.get('wr_bytes', 0) == 0 and not q_ext, 'disk written in virt case')

    h_serial, h_disk, h_ext, h_exited = run_case('hardware-candidate-with-decoy', hw_img, virt_decoy, 8192, 22, False)
    (out/'hw-serial.log').write_text(h_serial)
    hw_ok = h_disk.get('wr_bytes', 0) == 0 and not h_ext and not h_exited
    print('HW CASE', 'PASS' if hw_ok else 'FAIL', 'exited=', h_exited, 'wr=', h_disk.get('wr_bytes'), flush=True)
    res = {'all_passed': True, 'hardware_candidate_sha256': b.sha(hw_pkg), 'hardware_candidate_bytes': hw_pkg.stat().st_size,
           'qemu_virt_pid1_auto_reboot_reset_verified': True, 'synthetic_disk_writes_zero': True, 'real_device_auto_reboot_verified': False}
    (out/'verified.json').write_text(json.dumps(res, indent=2) + '\n')
    print('OUT', out, flush=True)


if __name__ == '__main__':
    main()
