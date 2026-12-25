import datetime as dt
import hashlib
import json
import re
import struct
import subprocess as sp
import sys
import time
from pathlib import Path

SERIAL = 'YOUR_SERIAL'
FB = '/mnt/d/Apps/platform-tools/fastboot.exe'
ADB = '/mnt/d/Apps/platform-tools/adb.exe'
IMG = Path('/mnt/d/YeisuQwQ/Downloads/elish.img')
IMG_WIN = r'recovery.img'
IMG_SHA = '9222c57e1c2250def7f4dfd1ebc232cd08de4c6550c5dcf2b9e5d0c4141b251f'
BASE = Path('/mnt/e/AI2/tmp/elish-r150-cable')


def now():
    return dt.datetime.now().astimezone().isoformat()


def run(argv, timeout=20):
    try:
        p = sp.run(argv, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE, timeout=timeout)
        return {'exit': p.returncode, 'timeout': False, 'stdout': p.stdout, 'stderr': p.stderr}
    except sp.TimeoutExpired as e:
        return {'exit': None, 'timeout': True, 'stdout': e.stdout or b'', 'stderr': e.stderr or b''}


def text(r):
    return (r['stdout']+r['stderr']).decode('utf-8', 'replace')


def ensure(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def main():
    ensure(IMG.is_file() and hashlib.sha256(IMG.read_bytes()).hexdigest() == IMG_SHA, 'OrangeFox image checksum mismatch')
    out = BASE/('runtime-fdt-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S'))
    out.mkdir(mode=0o755)
    rec = {'started': now(), 'serial': SERIAL, 'image': IMG_WIN, 'image_sha256': IMG_SHA,
           'boot_sent': False, 'flash': False, 'slot_change': False, 'pstore_cleared': False, 'files': {}}
    print('EVIDENCE', out, flush=True)

    def save():
        (out/'capture.json').write_text(json.dumps(rec, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')

    try:
        d = run([FB, 'devices', '-l'], 10)
        (out/'fastboot-before.log').write_bytes(d['stdout'])
        ensure(d['exit'] == 0 and re.search(r'^'+SERIAL+r'\s+fastboot(?:\s|$)', text(d), re.M), 'not in Fastboot; no boot sent')
        for key, want in [('product', 'elish'), ('current-slot', 'a')]:
            r = run([FB, '-s', SERIAL, 'getvar', key], 10)
            ensure(r['exit'] == 0 and re.search(r'^'+re.escape(key)+r':\s*'+re.escape(want)+r'\b', text(r), re.M), 'unexpected '+key)
        rec['boot_started'] = now()
        b = run([FB, '-s', SERIAL, 'boot', IMG_WIN], 60)
        (out/'temporary-boot.log').write_bytes(b['stdout']+b['stderr'])
        rec['fastboot_boot'] = {'exit': b['exit'], 'timeout': b['timeout'], 'output': text(b)}
        rec['boot_sent'] = 'Booting' in text(b)
        print('BOOT', text(b).strip(), flush=True)
        save()
        ensure(b['exit'] == 0 and not b['timeout'], 'fastboot boot failed; not retrying')

        seen = None
        deadline = time.monotonic()+75
        while time.monotonic() < deadline:
            a = run([ADB, 'devices', '-l'], 8)
            if re.search(r'^'+SERIAL+r'\s+recovery(?:\s|$)', text(a), re.M):
                seen = a
                break
            time.sleep(1)
        ensure(seen is not None, 'OrangeFox did not appear over ADB; not retrying')
        (out/'adb-devices.log').write_bytes(seen['stdout'])

        for key, want in [('ro.product.device', 'elish'), ('ro.orangefox.version', '25.01.18')]:
            r = run([ADB, '-s', SERIAL, 'shell', 'getprop', key], 10)
            got = text(r).strip()
            rec.setdefault('properties', {})[key] = got
            ensure(got == want, f'unexpected {key}: {got}')

        targets = [
            ('runtime.dtb', ['exec-out', 'cat', '/sys/firmware/fdt']),
            ('devicetree.tar', ['exec-out', 'tar', '-cf', '-', '-C', '/sys/firmware/devicetree', 'base']),
            ('iomem.txt', ['exec-out', 'cat', '/proc/iomem']),
            ('ioports.txt', ['exec-out', 'cat', '/proc/ioports']),
            ('cmdline.txt', ['exec-out', 'cat', '/proc/cmdline']),
            ('mounts.txt', ['exec-out', 'cat', '/proc/mounts']),
            ('meminfo.txt', ['exec-out', 'cat', '/proc/meminfo']),
            ('dmesg.txt', ['exec-out', 'dmesg']),
            ('sys-firmware-ls.txt', ['exec-out', 'ls', '-la', '/sys/firmware']),
        ]
        for name, args in targets:
            r = run([ADB, '-s', SERIAL]+args, 45)
            (out/name).write_bytes(r['stdout'])
            rec['files'][name] = {'exit': r['exit'], 'bytes': len(r['stdout']),
                                  'sha256': hashlib.sha256(r['stdout']).hexdigest()}
            print('PULLED', name, r['exit'], len(r['stdout']), flush=True)
        save()

        dtb = (out/'runtime.dtb').read_bytes()
        if len(dtb) >= 8 and dtb[:4] == bytes.fromhex('d00dfeed'):
            total = struct.unpack_from('>I', dtb, 4)[0]
            rec['runtime_dtb'] = {'magic': 'd00dfeed', 'totalsize': total, 'bytes': len(dtb), 'exact_size': total == len(dtb)}
            print('DTB OK totalsize', total, 'file bytes', len(dtb), flush=True)
        else:
            rec['runtime_dtb'] = {'magic': dtb[:4].hex(), 'valid': False}
            print('WARNING runtime.dtb magic invalid:', dtb[:16].hex(), flush=True)
        save()
    except Exception as e:
        rec['error'] = str(e)
        print('ERROR', str(e), file=sys.stderr, flush=True)
    finally:
        a = run([ADB, '-s', SERIAL, 'get-state'], 8)
        if a['exit'] == 0 and text(a).strip() == 'recovery':
            r = run([ADB, '-s', SERIAL, 'reboot', 'bootloader'], 15)
            rec['return_command'] = {'exit': r['exit'], 'timeout': r['timeout'], 'output': text(r)}
        deadline = time.monotonic()+35
        final = None
        while time.monotonic() < deadline:
            f = run([FB, 'devices', '-l'], 8)
            if re.search(r'^'+SERIAL+r'\s+fastboot(?:\s|$)', text(f), re.M):
                final = f
                break
            time.sleep(1)
        record_final = {'final_fastboot': final is not None}
        if final:
            (out/'fastboot-after.log').write_bytes(final['stdout'])
            for key in ('product', 'current-slot'):
                r = run([FB, '-s', SERIAL, 'getvar', key], 10)
                record_final[key] = text(r).strip().splitlines()[0] if text(r).strip() else ''
        rec.update(record_final)
        rec['finished'] = now()
        save()
        print('FINAL', record_final, 'OUT', out, flush=True)


if __name__ == '__main__':
    main()
