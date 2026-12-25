import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, '/mnt/e/AI2/tmp')
import elish04_build as b
import elish04_fdt_replay as f
from probe_elish_r150_qmp_display import command, connect

root = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-qemu')
img = root/'Image-qemu'
gz = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/ram-fydeos-gpt.raw')
work = Path(tempfile.mkdtemp(prefix='ramos-qemu.', dir='/home/yeisu'))
serial = work/'serial.log'
dump = work/'decoy.dtb'
shutil.copyfile('/mnt/e/AI2/tmp/elish-r150-cable/mesa-probe-_9_l4asb/qemu-virt.dtb', dump)

# Create a raw block file containing gz + pad to 1MB so gzread sees clean EOF after gzip trailer
blk = gz
print('block file bytes', blk.stat().st_size, flush=True)

lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
env = {'HOME': str(work), 'TMPDIR': str(work), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C',
       'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu')}
args = [b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg,thread=multi',
        '-cpu', 'cortex-a76', '-smp', '6', '-m', '6144', '-nodefaults', '-no-user-config', '-nic', 'none',
        '-display', 'none', '-monitor', 'none', '-no-reboot', '-S',
        '-device', 'ich9-ahci,id=ahci0',
        '-drive', f'file={blk},format=raw,if=none,id=disk0,snapshot=on',
        '-device', 'ide-hd,drive=disk0,bus=ahci0.0'] + \
       f.loader(f.trampoline(work, f.ABL_FDT), f.STUB, True) + \
       f.loader(img, f.LOAD) + f.loader(dump, f.ABL_FDT) + \
       ['-serial', f'file:{serial}', '-qmp', f'unix:{work}/qmp.sock,server=on,wait=off']

logf = (root/'qemu-console.log').open('wb')
proc = subprocess.Popen(list(map(str, args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=logf, stderr=logf)
print('qemu pid', proc.pid, flush=True)
try:
    with connect(proc, work/'qmp.sock') as sock_, sock_.makefile('rwb', buffering=0) as stream:
        json.loads(stream.readline())
        command(stream, 1, 'qmp_capabilities')
        command(stream, 2, 'cont')
        start = time.monotonic()
        last_pos = 0
        while time.monotonic() - start < 115 and proc.poll() is None:
            time.sleep(3)
            txt = serial.read_text(errors='replace') if serial.exists() else ''
            new = txt[last_pos:]
            last_pos = len(txt)
            if new:
                for line in new.splitlines():
                    if any(k in line for k in ['RAMOS', 'E04', 'chromeos_startup', 'session_manager', 'EXT4', 'loop', 'stateful', 'chrome', 'init:', 'VFS:', 'panic', 'Kernel panic', 'pivot', 'failed']):
                        print(f'T+{time.monotonic()-start:.0f}s {line[:200]}', flush=True)
            if 'RAMOS-LOGS-END' in txt[-300000:] and time.monotonic() - start > 90:
                break
        # Grab e04mark report via pmemsave before quitting
        try:
            command(stream, 99, 'pmemsave', val=0xB0000000, size=1048576, filename=str(work/'ram.bin'))
            raw = (work/'ram.bin').read_bytes()
            rep = raw[12:12+struct.unpack('<I', raw[8:12])[0]].decode('utf-8', 'replace')
            (root/'e04-report.txt').write_text(rep)
        except Exception as e:
            print('pmemsave err', e, flush=True)
        try:
            command(stream, 3, 'stop')
            command(stream, 4, 'quit')
        except Exception:
            pass
    proc.wait(timeout=15)
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait()
    logf.close()
shutil.copyfile(serial, root/'serial.log')
t = (root/'serial.log').read_text(errors='replace')
print('serial bytes', len(t), flush=True)
